from fastapi import APIRouter, UploadFile, Depends, File, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
import pandas as pd
from typing import Any
import numpy as np
import math
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from datetime import datetime
import re
from backend.constants import COLOR_ABBREVIATIONS, STORAGE_ABBREVIATIONS
from backend.models import PricingRecord, Country, Partner, Product, get_db
from backend.models import SessionLocal
from backend.utils import (
    _build_country_cache,
    _standardise_dataframe,
    _harmonise_via_api,
    fill_product_ids_from_harmonised,
    _canon_storage,
    _canon_feature,
    _canon_color,
)
import uuid
import os
import tempfile
import threading
from collections import deque

router = APIRouter()

_JOB_LOCK = threading.Lock()
_LOAD_JOBS: dict[str, dict] = {}

def _update_job(job_id: str, **updates):
    with _JOB_LOCK:
        state = _LOAD_JOBS.get(job_id, {})
        state.update(updates)
        _LOAD_JOBS[job_id] = state

def _background_process_csv(job_id: str, filepath: str):
    db = SessionLocal()
    try:
        _update_job(job_id, status="running")
        before = db.query(PricingRecord).count()
        total_chunks = 0
        preview_buf: deque = deque(maxlen=500)
        caches = {"partner_cache": {}, "harmonise_cache": {}, "preview": preview_buf}
        for chunk in pd.read_csv(filepath, chunksize=100000):
            load_dataframe(chunk, db, caches=caches)
            total_chunks += 1
            # Publish current preview snapshot
            _update_job(job_id, chunks=total_chunks, preview_rows=list(preview_buf))
        after = db.query(PricingRecord).count()
        loaded_rows = max(0, after - before)
        _update_job(job_id, status="completed", loaded_rows=int(loaded_rows), chunks=total_chunks, preview_rows=list(preview_buf))
    except Exception as e:
        _update_job(job_id, status="failed", error=str(e))
    finally:
        try:
            os.remove(filepath)
        except Exception:
            pass
        db.close()

@router.post("/load-data")
def load_data(background: BackgroundTasks, file: UploadFile = File(...)):
    """
    Asynchronously load large CSVs (up to ~1M rows).
    Saves the upload to a temp file, processes in background chunks,
    and returns a job_id for status polling.
    """
    job_id = str(uuid.uuid4())
    _update_job(job_id, status="accepted", chunks=0, loaded_rows=0)
    # Persist upload to a temporary file
    fd, path = tempfile.mkstemp(prefix="load_", suffix=".csv")
    os.close(fd)
    with open(path, "wb") as out:
        for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
            if not chunk:
                break
            out.write(chunk)
    background.add_task(_background_process_csv, job_id, path)
    return {"status": "accepted", "job_id": job_id}

@router.get("/load-jobs/{job_id}")
def get_load_job(job_id: str):
    with _JOB_LOCK:
        state = _LOAD_JOBS.get(job_id)
    if not state:
        return JSONResponse(status_code=404, content={"error": "job not found"})
    return JSONResponse(content=jsonable_encoder(state))

@router.post("/upsert-pricing-records")
def upsert_pricing_records(file: UploadFile = File(...), db=Depends(get_db)):
    """
    Upload a CSV matching the pricing_records schema. For each row, locate by record_id and update fields.
    """
    df = pd.read_csv(file.file)
    result = upsert_pricing_records_from_df(df, db)
    return {"status": "upserted", **result}


@router.post("/fill-product-ids")
def fill_product_ids(file: UploadFile = File(...), db=Depends(get_db)):
    """
    Upload a CSV matching pricing_records schema. For rows with null product_id but filled
    harmonised_product_name, fill product_id by matching Product.model.
    Returns the transformed dataset.
    """
    df = pd.read_csv(file.file)
    out = fill_product_ids_from_harmonised(df, db)
    # Coerce to Python-native objects and sanitize NaN/Inf/Timestamps for JSON safety
    safe = out.copy()
    safe = safe.astype(object)
    def _clean_cell(x):
        try:
            # Nulls
            if x is None:
                return None
            # pandas NA
            try:
                if pd.isna(x):
                    return None
            except Exception:
                pass
            # Floats
            if isinstance(x, (float, np.floating)):
                if math.isnan(float(x)) or math.isinf(float(x)):
                    return None
                return float(x)
            # Ints
            if isinstance(x, (int, np.integer)):
                return int(x)
            # Datetime-like
            if hasattr(x, "isoformat"):
                try:
                    return x.isoformat()
                except Exception:
                    return str(x)
            # Other types: stringify
            return str(x)
        except Exception:
            return None
    safe = safe.applymap(_clean_cell)
    rows = safe.to_dict(orient="records")

    def _deep_sanitize(v: Any):
        try:
            # Nullish
            if v is None:
                return None
            # Pandas/NumPy NA
            try:
                if pd.isna(v):
                    return None
            except Exception:
                pass
            # Floats
            if isinstance(v, (float, np.floating)):
                fv = float(v)
                if math.isnan(fv) or math.isinf(fv):
                    return None
                return fv
            # Ints
            if isinstance(v, (int, np.integer)):
                return int(v)
            # Lists/Tuples
            if isinstance(v, (list, tuple)):
                return [_deep_sanitize(x) for x in v]
            # Dicts
            if isinstance(v, dict):
                return {str(k): _deep_sanitize(val) for k, val in v.items()}
            # Datetime-like
            if hasattr(v, "isoformat"):
                try:
                    return v.isoformat()
                except Exception:
                    return str(v)
            # Fallback to string for other objects
            return str(v)
        except Exception:
            return None

    rows = _deep_sanitize(rows)
    return JSONResponse(content=jsonable_encoder({"rows": rows}))


@router.get("/pricing-records")
def get_pricing_records(limit: int = 10, db=Depends(get_db)):
    """
    Return latest pricing_records (by valid_from desc) limited for quick UI preview.
    """
    limit = max(1, min(limit, 100))
    rows = (db.query(PricingRecord)
              .order_by(PricingRecord.valid_from.desc())
              .limit(limit)
              .all())
    def row_to_dict(r: PricingRecord) -> dict:
        return {
            "record_id": str(r.record_id) if r.record_id else None,
            "partner_id": r.partner_id,
            "country": r.country,
            "raw_product_name": r.raw_product_name,
            "product_id": r.product_id,
            "harmonised_product_name": r.harmonised_product_name,
            "payment_freq": r.payment_freq,
            "tenure": int(r.tenure) if r.tenure is not None else None,
            "price": float(r.price) if r.price is not None else None,
            "valid_from": r.valid_from.isoformat() if r.valid_from else None,
            "valid_to": r.valid_to.isoformat() if r.valid_to else None,
        }
    data = [row_to_dict(r) for r in rows]
    return JSONResponse(content=jsonable_encoder({"rows": data}))

@router.get("/pricing-records/search")
def search_pricing_records(
    record_id: str | None = None,
    partner_name: str | None = None,
    country: str | None = None,
    harmonised_like: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 1000,
    db=Depends(get_db),
):
    """
    Search pricing_records by multiple filters.
    - record_id: exact UUID string
    - partner_name: case-insensitive contains on Partner.name
    - country: exact country code
    - harmonised_like: case-insensitive contains on harmonised_product_name
    - date coverage: record validity must fully cover [start_date, end_date]
      i.e., valid_from <= start_date and (valid_to is null or valid_to >= end_date)
      If only start_date provided: valid_from <= start_date
      If only end_date provided: valid_to is null or valid_to >= end_date
    """
    q = (db.query(PricingRecord)
           .join(Partner, PricingRecord.partner_id == Partner.partner_id)
           .order_by(PricingRecord.valid_from.desc()))
    if record_id:
        try:
            import uuid as _uuid
            q = q.filter(PricingRecord.record_id == _uuid.UUID(record_id))
        except Exception:
            return JSONResponse(content=jsonable_encoder({"rows": []}))
    if partner_name:
        q = q.filter(Partner.name.ilike(f"%{partner_name.strip()}%"))
    if country:
        q = q.filter(PricingRecord.country == country)
    if harmonised_like:
        q = q.filter(PricingRecord.harmonised_product_name.ilike(f"%{harmonised_like.strip()}%"))
    # Date coverage
    import datetime as _dt
    sd = None
    ed = None
    try:
        if start_date:
            sd = _dt.datetime.fromisoformat(start_date)
    except Exception:
        sd = None
    try:
        if end_date:
            ed = _dt.datetime.fromisoformat(end_date)
    except Exception:
        ed = None
    if sd and ed:
        q = q.filter(PricingRecord.valid_from >= sd).filter(
            or_(PricingRecord.valid_to.is_(None), PricingRecord.valid_to <= ed)
        )
    elif sd:
        q = q.filter(PricingRecord.valid_from >= sd)
    elif ed:
        q = q.filter(or_(PricingRecord.valid_to.is_(None), PricingRecord.valid_to <= ed))
    rows = q.limit(max(1, min(limit, 10000))).all()
    def row_to_dict(r: PricingRecord) -> dict:
        return {
            "record_id": str(r.record_id) if r.record_id else None,
            "partner_id": r.partner_id,
            "country": r.country,
            "raw_product_name": r.raw_product_name,
            "product_id": r.product_id,
            "harmonised_product_name": r.harmonised_product_name,
            "payment_freq": r.payment_freq,
            "tenure": int(r.tenure) if r.tenure is not None else None,
            "price": float(r.price) if r.price is not None else None,
            "valid_from": r.valid_from.isoformat() if r.valid_from else None,
            "valid_to": r.valid_to.isoformat() if r.valid_to else None,
        }
    data = [row_to_dict(r) for r in rows]
    return JSONResponse(content=jsonable_encoder({"rows": data}))

@router.get("/pricing-records/export")
def export_pricing_records_csv(
    record_id: str | None = None,
    partner_name: str | None = None,
    country: str | None = None,
    harmonised_like: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 10000,
    db=Depends(get_db),
):
    # Reuse search logic
    res = search_pricing_records(
        record_id=record_id,
        partner_name=partner_name,
        country=country,
        harmonised_like=harmonised_like,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        db=db,
    )
    rows = res.body if hasattr(res, "body") else None
    # When using JSONResponse, content is in .body bytes; decode to get JSON
    import json as _json
    try:
        parsed = _json.loads(rows.decode("utf-8"))
        items = parsed.get("rows", [])
    except Exception:
        items = []
    import io as _io, csv as _csv
    output = _io.StringIO()
    writer = _csv.writer(output)
    headers = [
        "record_id", "partner_id", "country", "raw_product_name",
        "product_id", "harmonised_product_name",
        "payment_freq", "tenure", "price", "valid_from", "valid_to"
    ]
    writer.writerow(headers)
    for r in items:
        writer.writerow([
            r.get("record_id"), r.get("partner_id"), r.get("country"), r.get("raw_product_name"),
            r.get("product_id"), r.get("harmonised_product_name"),
            r.get("payment_freq"), r.get("tenure"), r.get("price"), r.get("valid_from"), r.get("valid_to")
        ])
    output.seek(0)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="pricing_records.csv"'
    })

def load_dataframe(df: pd.DataFrame, db: Session, caches: dict | None = None):
    country_cache = _build_country_cache(db)
    std = _standardise_dataframe(df, country_cache)

    # Map partner_name -> partner_id
    partner_cache: dict[str, int] = (caches.get("partner_cache") if caches else {}) or {}
    preview_buf: deque | None = (caches.get("preview") if caches else None)

    def get_partner_id(name: Any) -> Any:
        if not name:
            return None
        key = str(name).strip().lower()
        if key in partner_cache:
            return partner_cache[key]
        existing = db.query(Partner).filter(Partner.name.ilike(str(name).strip())).one_or_none()
        if existing:
            partner_cache[key] = existing.partner_id
            return existing.partner_id
        new_partner = Partner(name=str(name).strip())
        db.add(new_partner)
        db.flush()
        partner_cache[key] = new_partner.partner_id
        return new_partner.partner_id

    std["partner_id"] = std["partner_name"].apply(get_partner_id)

    # Harmonise via API: take top-1 model and product_id only if score >= 80
    harmonise_cache: dict[str, tuple[Any, Any]] = (caches.get("harmonise_cache") if caches else {}) or {}
    def resolve_model_and_pid(raw_name: Any) -> tuple[Any, Any]:
        key = (str(raw_name) if raw_name is not None else "").strip().lower()
        if key in harmonise_cache:
            return harmonise_cache[key]
        res = _harmonise_via_api(raw_name)
        def _take(obj: dict) -> tuple[Any, Any]:
            try:
                score = int(obj.get("score", 0))
            except Exception:
                score = 0
            if score >= 80:
                model_val = obj.get("model")
                model_out = str(model_val).strip().lower() if model_val else None
                pid_val = obj.get("product_id")
                try:
                    pid_out = int(pid_val) if pid_val is not None else None
                except Exception:
                    pid_out = None
                out = (model_out, pid_out)
                harmonise_cache[key] = out
                return out
            out = (None, None)
            harmonise_cache[key] = out
            return out
        if isinstance(res, dict):
            return _take(res)
        if isinstance(res, list) and res:
            return _take(res[0])
        out = (None, None)
        harmonise_cache[key] = out
        return out
    std[["harmonised_model", "product_id"]] = std["raw_product_name"].apply(lambda n: pd.Series(resolve_model_and_pid(n)))

    # Derive color/storage/feature from raw name
    def derive_color(text: Any) -> Any:
        t = (str(text) if text is not None else "").lower()
        for key, full in COLOR_ABBREVIATIONS.items():
            if key in t:
                return full
        if "airpods" in t:
            return ""
        return None

    def derive_storage(text: Any) -> Any:
        t = (str(text) if text is not None else "").lower()
        for key, canon in STORAGE_ABBREVIATIONS.items():
            if key in t:
                return canon.lower()
        m = re.search(r"\b(128|256|512)\s*gb\b", t)
        if m:
            return f"{m.group(1)}gb"
        m = re.search(r"\b(1|2)\s*tb\b", t)
        if m:
            return f"{m.group(1)}tb"
        if "airpods" in t:
            return ""
        return None

    def derive_feature(text: Any) -> str:
        t = (str(text) if text is not None else "").lower()
        if "non-anc" in t or "non anc" in t:
            return ""
        if "active noise cancellation" in t or re.search(r"\banc\b", t):
            return "anc"
        if "lightning charging case" in t or "wired" in t:
            return "wired"
        if "cellular" in t or re.search(r"\bcell\b", t):
            return "cellular"
        if "wifi" in t or "wi-fi" in t or "wi fi" in t:
            return "wifi"
        return ""


    std["derived_color"] = std["raw_product_name"].apply(_canon_color)
    std["derived_storage"] = std["raw_product_name"].apply(_canon_storage)
    std["derived_feature"] = std["raw_product_name"].apply(_canon_feature)
    std["product_id"] = pd.to_numeric(std["product_id"], errors="coerce").astype("Int64")
    std["partner_id"] = pd.to_numeric(std["partner_id"], errors="coerce").astype("Int64")
    std["tenure"] = pd.to_numeric(std["tenure"], errors="coerce").astype("Int64")
    std["price"] = pd.to_numeric(std["price"], errors="coerce")
    std["country_code"] = std["country_code"].astype("string")
    std["payment_freq"] = std["payment_freq"].astype("string")

    std = std.sort_values(by="crawl_ts", kind="stable")
    open_cache: dict[tuple, PricingRecord] | dict = {}

    for _, row in std.iterrows():
        harmonised_name = row.get("harmonised_model")
        ts = row.get("crawl_ts")
        if pd.isna(ts):
            continue
        valid_from = ts.to_pydatetime().replace(tzinfo=None) if hasattr(ts, "to_pydatetime") else ts

        pid = row.get("product_id")
        pid = None if pd.isna(pid) else int(pid)
        term = row.get("tenure")
        term = None if pd.isna(term) else int(term)
        price_val = row.get("price")
        price_val = None if pd.isna(price_val) else float(price_val)

        partner_id = int(row.get("partner_id")) if not pd.isna(row.get("partner_id")) else None
        country = row.get("country_code")
        raw_name = row.get("raw_product_name")
        pay_freq = row.get("payment_freq")

        if partner_id is None or not country or not raw_name:
            continue

        duplicate = (db.query(PricingRecord.record_id)
                       .filter(
                           PricingRecord.partner_id == partner_id,
                           PricingRecord.country == country,
                           PricingRecord.raw_product_name == raw_name,
                           PricingRecord.payment_freq == pay_freq,
                           PricingRecord.tenure.is_(None) if term is None else PricingRecord.tenure == term,
                           PricingRecord.price.is_(None) if price_val is None else PricingRecord.price == price_val,
                           PricingRecord.valid_from <= valid_from,
                           or_(
                               and_(PricingRecord.valid_to.isnot(None), PricingRecord.valid_to >= valid_from),
                               and_(PricingRecord.valid_to.is_(None), PricingRecord.valid_from < valid_from),
                           ),
                       )
                       .first())
        if duplicate:
            continue

        key = (partner_id, country, raw_name)
        prev_rec = (db.query(PricingRecord)
                      .filter(
                          PricingRecord.partner_id == partner_id,
                          PricingRecord.country == country,
                          PricingRecord.raw_product_name == raw_name,
                          PricingRecord.valid_from < valid_from,
                          or_(PricingRecord.valid_to.is_(None), PricingRecord.valid_to > valid_from),
                      )
                      .order_by(PricingRecord.valid_from.desc())
                      .first())
        next_rec = (db.query(PricingRecord)
                      .filter(
                          PricingRecord.partner_id == partner_id,
                          PricingRecord.country == country,
                          PricingRecord.raw_product_name == raw_name,
                          PricingRecord.valid_from > valid_from,
                      )
                      .order_by(PricingRecord.valid_from.asc())
                      .first())

        handled = False
        if prev_rec or next_rec:
            if prev_rec:
                same_prev = (
                    prev_rec.payment_freq == pay_freq and
                    ((prev_rec.tenure is None and term is None) or prev_rec.tenure == term) and
                    ((prev_rec.price is None and price_val is None) or (prev_rec.price is not None and price_val is not None and float(prev_rec.price) == float(price_val))) and
                    ((prev_rec.product_id is None and pid is None) or prev_rec.product_id == pid)
                )
                if same_prev:
                    handled = True
                else:
                    prev_rec.valid_to = valid_from
                    db.flush()

            if handled:
                continue

            if next_rec:
                same_next = (
                    next_rec.payment_freq == pay_freq and
                    ((next_rec.tenure is None and term is None) or next_rec.tenure == term) and
                    ((next_rec.price is None and price_val is None) or (next_rec.price is not None and price_val is not None and float(next_rec.price) == float(price_val))) and
                    ((next_rec.product_id is None and pid is None) or next_rec.product_id == pid)
                )
                if same_next:
                    next_rec.valid_from = valid_from
                    db.flush()
                    if next_rec.valid_to is None:
                        open_cache[key] = next_rec
                    continue

            new_valid_to = next_rec.valid_from if next_rec else None
            new_rec = PricingRecord(
                partner_id=partner_id,
                country=country,
                raw_product_name=raw_name,
                product_id=pid,
                harmonised_product_name=harmonised_name,
                payment_freq=pay_freq,
                tenure=term,
                price=price_val,
                valid_from=valid_from,
                valid_to=new_valid_to,
            )
            db.add(new_rec)
            if preview_buf is not None:
                try:
                    preview_buf.append({
                        "record_id": None,  # not yet assigned until flush/commit
                        "partner_id": partner_id,
                        "country": country,
                        "raw_product_name": raw_name,
                        "product_id": pid,
                        "harmonised_product_name": harmonised_name,
                        "payment_freq": pay_freq,
                        "tenure": term,
                        "price": price_val,
                        "valid_from": valid_from.isoformat() if hasattr(valid_from, "isoformat") else str(valid_from),
                        "valid_to": new_valid_to.isoformat() if (new_valid_to and hasattr(new_valid_to, "isoformat")) else None,
                    })
                except Exception:
                    pass
            if new_valid_to is None:
                open_cache[key] = new_rec
            else:
                if next_rec and next_rec.valid_to is None:
                    open_cache[key] = next_rec
                else:
                    if key in open_cache:
                        open_cache[key] = None
            continue

        open_rec = open_cache.get(key)
        if open_rec is None:
            open_rec = (db.query(PricingRecord)
                          .filter(
                              PricingRecord.partner_id == partner_id,
                              PricingRecord.country == country,
                              PricingRecord.raw_product_name == raw_name,
                              PricingRecord.valid_to.is_(None),
                          )
                          .order_by(PricingRecord.valid_from.desc())
                          .first())
            open_cache[key] = open_rec

        if open_rec:
            tuple_same_ignore_pid = (
                open_rec.payment_freq == pay_freq and
                ((open_rec.tenure is None and term is None) or open_rec.tenure == term) and
                ((open_rec.price is None and price_val is None) or (open_rec.price is not None and price_val is not None and float(open_rec.price) == float(price_val)))
            )
            open_start = open_rec.valid_from
            if tuple_same_ignore_pid and open_start and valid_from > open_start:
                continue

        if open_rec:
            same_attrs = (
                open_rec.payment_freq == pay_freq and
                ((open_rec.tenure is None and term is None) or open_rec.tenure == term) and
                ((open_rec.price is None and price_val is None) or (open_rec.price is not None and price_val is not None and float(open_rec.price) == float(price_val))) and
                ((open_rec.product_id is None and pid is None) or open_rec.product_id == pid)
            )
            if same_attrs:
                continue
            open_rec.valid_to = valid_from
            db.flush()

        new_rec = PricingRecord(
            partner_id=partner_id,
            country=country,
            raw_product_name=raw_name,
            product_id=pid,
            harmonised_product_name=harmonised_name,
            payment_freq=pay_freq,
            tenure=term,
            price=price_val,
            valid_from=valid_from,
            valid_to=None,
        )
        db.add(new_rec)
        if preview_buf is not None:
            try:
                preview_buf.append({
                    "record_id": None,
                    "partner_id": partner_id,
                    "country": country,
                    "raw_product_name": raw_name,
                    "product_id": pid,
                    "harmonised_product_name": harmonised_name,
                    "payment_freq": pay_freq,
                    "tenure": term,
                    "price": price_val,
                    "valid_from": valid_from.isoformat() if hasattr(valid_from, "isoformat") else str(valid_from),
                    "valid_to": None,
                })
            except Exception:
                pass
        open_cache[key] = new_rec
    db.commit()


def upsert_pricing_records_from_df(df: pd.DataFrame, db: Session) -> dict:
    for col in ("valid_from", "valid_to"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce", utc=False)

    def to_none(v: Any):
        try:
            if pd.isna(v):
                return None
        except Exception:
            pass
        return v

    updated = 0
    not_found = 0
    for _, row in df.iterrows():
        rec_id_raw = row.get("record_id")
        if rec_id_raw is None or (isinstance(rec_id_raw, float) and pd.isna(rec_id_raw)):
            continue
        try:
            rec_id = uuid.UUID(str(rec_id_raw))
        except Exception:
            continue

        existing = db.query(PricingRecord).filter(PricingRecord.record_id == rec_id).one_or_none()
        if not existing:
            not_found += 1
            continue

        fields = [
            "partner_id",
            "country",
            "raw_product_name",
            "product_id",
            "harmonised_product_name",
            "payment_freq",
            "tenure",
            "price",
            "valid_from",
            "valid_to",
        ]
        for f in fields:
            if f in df.columns:
                val = to_none(row.get(f))
                if f in ("partner_id", "product_id", "tenure") and val is not None:
                    try:
                        val = int(val)
                    except Exception:
                        pass
                if f == "price" and val is not None:
                    try:
                        val = float(val)
                    except Exception:
                        pass
                if f in ("valid_from", "valid_to") and val is not None and hasattr(val, "to_pydatetime"):
                    try:
                        val = val.to_pydatetime()
                    except Exception:
                        pass
                setattr(existing, f, val)
        updated += 1
    db.commit()
    return {"updated": updated, "not_found": not_found}
