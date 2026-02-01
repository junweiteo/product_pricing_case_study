from fastapi import APIRouter, Depends, Query, Body
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.encoders import jsonable_encoder
from typing import Any, Dict, List, DefaultDict, Tuple, Callable
from collections import defaultdict
import io
import csv
import uuid
import math
import numpy as np
import pandas as pd
from backend.models import PricingRecord, BadRecord, DQOutput, Rule, Partner, get_db
from backend.utils import _checks

router = APIRouter()

@router.post("/compute-dq")
def compute_dq(
    db=Depends(get_db),
    partner_name: str | None = Query(default=None),
    country: str | None = Query(default=None),
    harmonised_like: str | None = Query(default=None),
    payment_freq: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
):
    q = db.query(PricingRecord).join(Partner, PricingRecord.partner_id == Partner.partner_id)
    if partner_name:
        q = q.filter(Partner.name.ilike(f"%{partner_name.strip()}%"))
    if country:
        q = q.filter(PricingRecord.country == country)
    if harmonised_like:
        q = q.filter(PricingRecord.harmonised_product_name.ilike(f"%{harmonised_like.strip()}%"))
    if payment_freq:
        q = q.filter(PricingRecord.payment_freq == payment_freq)
    # Date-only range: valid_from >= start_date and valid_to <= end_date
    import datetime as _dt
    sd_dt = None
    ed_dt = None
    try:
        if start_date:
            sd_dt = _dt.datetime.fromisoformat(start_date)
    except Exception:
        sd_dt = None
    try:
        if end_date:
            ed_dt = _dt.datetime.fromisoformat(end_date)
            # Snap end date to end-of-day
            ed_dt = ed_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    except Exception:
        ed_dt = None
    if sd_dt:
        q = q.filter(PricingRecord.valid_from >= sd_dt)
    if ed_dt:
        q = q.filter(PricingRecord.valid_to.isnot(None)).filter(PricingRecord.valid_to <= ed_dt)
    records = q.all()
    summary = run_dq_checks(records, db, filters=None)
    return summary


@router.get("/dq/export-bad")
def export_bad(dq_id: str, db=Depends(get_db)):
    # Join bad_records to pricing_records by record_id for this dq_id
    rows = (
        db.query(PricingRecord)
          .join(BadRecord, BadRecord.record_id == PricingRecord.record_id)
          .filter(BadRecord.dq_id == dq_id)
          .all()
    )
    # Prepare CSV
    output = io.StringIO()
    writer = csv.writer(output)
    headers = [
        "record_id", "partner_id", "country", "raw_product_name",
        "product_id", "harmonised_product_name",
        "payment_freq", "tenure", "price", "valid_from", "valid_to"
    ]
    writer.writerow(headers)
    for r in rows:
        writer.writerow([
            str(r.record_id), r.partner_id, r.country, r.raw_product_name,
            r.product_id, r.harmonised_product_name,
            r.payment_freq, r.tenure, r.price, r.valid_from, r.valid_to
        ])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="bad_records_{dq_id}.csv"'
    })


@router.get("/dq/bad-records")
def bad_records(dq_id: str, limit: int = 10, db=Depends(get_db)):
    limit = max(1, min(limit, 100))
    rows = (
        db.query(PricingRecord)
          .join(BadRecord, BadRecord.record_id == PricingRecord.record_id)
          .filter(BadRecord.dq_id == dq_id)
          .limit(limit)
          .all()
    )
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

def run_dq_checks(records: List[PricingRecord], db, *, filters: Dict[str, Any] | None = None) -> Dict[str, Any]:
    if filters:
        def keep(r: PricingRecord) -> bool:
            for k, v in filters.items():
                if v is None:
                    continue
                if getattr(r, k, None) != v:
                    return False
            return True
        records = [r for r in records if keep(r)]

    checks = _checks()
    totals = {
        "total_records": len(records),
        "checks": {name: {"passed": 0, "failed": 0, "sample_fail_record_ids": []} for name, _, _, _ in checks},
    }
    name_to_rule_id: Dict[str, int] = {}
    for rule in db.query(Rule).all():
        name_to_rule_id[rule.name] = rule.rule_id
    for name, target_field, description, _ in checks:
        if name not in name_to_rule_id:
            rr = Rule(name=name, target_field=target_field, description=description)
            db.add(rr)
            db.flush()
            name_to_rule_id[name] = rr.rule_id
    db.commit()

    dq_id = uuid.uuid4()
    record_fail_reasons: DefaultDict[Any, List[str]] = defaultdict(list)
    record_fail_rule_ids: DefaultDict[Any, List[int]] = defaultdict(list)

    for r in records:
        for name, _, _, fn in checks:
            ok, msg = fn(r)
            if ok:
                totals["checks"][name]["passed"] += 1
            else:
                totals["checks"][name]["failed"] += 1
                if len(totals["checks"][name]["sample_fail_record_ids"]) < 10:
                    totals["checks"][name]["sample_fail_record_ids"].append(str(r.record_id))
                record_fail_reasons[r.record_id].append(f"{name}: {msg}")
                record_fail_rule_ids[r.record_id].append(name_to_rule_id[name])

    for name, _, _, _ in checks:
        agg = totals["checks"][name]
        status = "PASS" if agg["failed"] == 0 else "FAIL"
        db.add(DQOutput(
            dq_id=dq_id,
            rule_id=name_to_rule_id[name],
            status=status,
            num_affected_records=agg["failed"],
            total_records=totals["total_records"],
        ))
    db.commit()

    bad_count = 0
    for r in records:
        if r.record_id in record_fail_reasons:
            db.add(BadRecord(
                record_id=r.record_id,
                dq_id=dq_id,
                failed_rule_ids=sorted(set(record_fail_rule_ids[r.record_id])),
            ))
            bad_count += 1
    db.commit()

    summary_rows = []
    total = totals["total_records"] or 1
    for name, agg in totals["checks"].items():
        passed = agg["passed"]
        failed = agg["failed"]
        summary_rows.append({
            "check_name": name,
            "passed": passed,
            "failed": failed,
            "pass_rate_pct": round(100.0 * passed / total, 2),
            "fail_rate_pct": round(100.0 * failed / total, 2),
            "sample_fail_record_ids": agg["sample_fail_record_ids"],
        })

    return {
        "total_records": totals["total_records"],
        "dq_id": str(dq_id),
        "bad_records": bad_count,
        "results": summary_rows,
    }
