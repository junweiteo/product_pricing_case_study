import base64
import io
import json
import math
import re
import uuid
from collections import defaultdict
from typing import Any, DefaultDict, Dict, List, Optional, Tuple, Callable
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from backend.constants import COLOR_ABBREVIATIONS, STORAGE_ABBREVIATIONS
from backend.models import BadRecord, Country, DQOutput, PricingRecord, Product, Rule


# =========================
# Harmoniser helpers
# =========================

def standardize_text(text: str) -> str:
    """
    Standardizes product text by expanding abbreviations and removing noise.
    """
    if not text:
        return ""
    
    text = text.lower()
    
    # Expand abbreviations
    text = re.sub(r'\bip\b', 'iphone', text)
    text = re.sub(r'\bip(\d+)', r'iphone \1', text) # Handle iP15 -> iPhone 15
    text = re.sub(r'\bpm\b', 'pro max', text)
    
    # Remove noise
    text = re.sub(r'\bapple\b', '', text)
    text = re.sub(r'\b5g\b', '', text)
    
    # Normalize spaces
    text = re.sub(r'\s+', ' ', text).strip()

    # Normalize model-specific tokens:
    # - 3rd -> 3, 2nd -> 2, etc.
    text = re.sub(r'\b(\d+)(?:st|nd|rd|th)\b', r'\1', text)
    # active noise cancellation -> anc
    text = text.replace("active noise cancellation","anc")
    # - wi-fi / wi fi -> wifi
    text = text.replace("wi-fi", "wifi").replace("wi fi", "wifi")
    # - cellular -> cell
    text = re.sub(r'\bcellular\b', 'cell', text)
    # - PM (handled in standardize_text as lowercase pm) -> pro max (defensive)
    text = re.sub(r'\bpm\b', 'pro max', text)
    # - standalone P -> pro (defensive; ensure token boundary)
    text = re.sub(r'\bp\b', 'pro', text)
    # Clean up spaces
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text

def extract_attributes(text: str):

    """
    Extracts key attributes (Model, Storage) from product text.
    """
    text = standardize_text(text)
    
    attributes = {
        "model": None,
        "family": None,
        "storage": None,
        "color": None,
        "feature": None
    }
    
    # Extract Storage
    attributes["storage"] = _canon_storage(text)
    attributes["color"] = _canon_color(text)
    attributes["feature"] = _canon_feature(text)
        
    # Extract Family (iPhone, iPad, AirPods)
    if "iphone" in text:
        attributes["family"] = "iPhone"
    elif "ipad" in text:
        attributes["family"] = "iPad"
    elif "airpods" in text:
        attributes["family"] = "AirPods"
        
    # Extract Model (Simplified for this assignment)
    # This is a heuristic approach. In a real system, we might use Named Entity Recognition (NER).
    # We try to capture the model name by removing known attributes.
    model_text = text
    if attributes["family"]:
        model_text = model_text.replace(attributes["family"].lower(), "")
    
    return attributes

# Build std_description from attributes (family, storage, color, feature)
def _canon_storage(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return ""
    # Map known abbreviations first
    for key, canon in STORAGE_ABBREVIATIONS.items():
        if key in t:
            return canon.lower()
    # Numeric forms without units: 128, 256, 512, 1t, 2t
    m = re.search(r"\b(128|256|512)\b", t)
    if m:
        return f"{m.group(1)}gb"
    m = re.search(r"\b(1|2)\s*t\b", t)
    if m:
        return f"{m.group(1)}tb"
    # With units but non-standard spacing
    m = re.search(r"\b(128|256|512)\s*gb\b", t)
    if m:
        return f"{m.group(1)}gb"
    m = re.search(r"\b(1|2)\s*tb\b", t)
    if m:
        return f"{m.group(1)}tb"
    return ""

def _canon_feature(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return ""
    if "active noise cancellation" in t or " anc" in t:
        return "anc"
    if "wired" in t or "lightning charging case" in t:
        return "wired"
    if "wifi" in t or "wi-fi" in t or "wi fi" in t or "wf" in t:
        return "wifi"
    if "cellular" in t or "cell" in t:
        return "cellular"
    return ""

def _canon_color(text: str) -> str:
    t = (text or "").strip().lower()
    if not t:
        return ""
    for key, full in COLOR_ABBREVIATIONS.items():
        if key in t:
            return full
    return ""

def _build_std_description(row) -> str:
    model = (row.get("model") or "")
    storage = (row.get("storage") or "")
    color = (row.get("color") or "")
    feature = (row.get("feature") or "")
    short_desc = (row.get("short_desc") or "")
    # Build a combined text to detect attributes if missing
    combo = " ".join([model, storage, color, feature, short_desc]).strip().lower()
    st = _canon_storage(storage or combo)
    col = _canon_color(color or combo)
    feat = _canon_feature(feature or combo.replace("non-anc", ""))
    parts = [p for p in [model, st, col, feat] if p]
    return " ".join(parts)


# =========================
# Loader helpers
# =========================
def _build_country_cache(db: Session) -> Dict[str, Dict[str, str]]:
    rows = db.query(Country.code, Country.name).all()
    name_to_code: Dict[str, str] = {}
    code_to_name: Dict[str, str] = {}
    for code, name in rows:
        if code:
            code_to_name[str(code).strip().upper()] = str(name).strip() if name else None
        if name:
            name_to_code[str(name).strip().lower()] = str(code).strip() if code else None
    return {"name_to_code": name_to_code, "code_to_name": code_to_name}


def _resolve_country(value: Optional[str], cache: Dict[str, Dict[str, str]]) -> Tuple[Optional[str], Optional[str]]:
    if value is None:
        return None, None
    raw = str(value).strip()
    if len(raw) == 2:
        code = raw.upper()
        name = cache["code_to_name"].get(code)
        if name:
            return code, name
    code = cache["name_to_code"].get(raw.lower())
    if code:
        return code, raw
    return None, raw


def _harmonise_via_api(name: Optional[str]) -> Optional[Dict[str, Any]]:
    if not name:
        return None
    qs = urlencode({"product_name": str(name), "k": 1})
    url = f"http://localhost:8000/harmonise-product?{qs}"
    req = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and data:
                return data[0]
    except Exception:
        return None
    return None


def _detect_payment_fields(row: pd.Series) -> Tuple[str, int, Optional[float]]:
    cols = {c.lower() for c in row.index}
    if {"monthly_instalment_amt", "instalment_month"}.issubset(cols):
        freq = "monthly"
        try:
            unit = float(row.get("MONTHLY_INSTALMENT_AMT") or row.get("monthly_instalment_amt"))
        except Exception:
            unit = None
        try:
            term = int(row.get("INSTALMENT_MONTH") or row.get("instalment_month"))
        except Exception:
            term = None
        term = term if term is not None else 0
        return freq, term, unit
    if "full price" in cols:
        freq = "once"
        try:
            unit = float(row.get("FULL PRICE") or row.get("full price"))
        except Exception:
            unit = None
        return freq, 1, unit
    return "once", 1, None


def _standardise_dataframe(df: pd.DataFrame, country_cache: Dict[str, Dict[str, str]]) -> pd.DataFrame:
    df = df.copy()

    def get_col(row: pd.Series, *names: str) -> Optional[str]:
        for n in names:
            if n in row:
                return row.get(n)
            if n.lower() in row:
                return row.get(n.lower())
        return None

    out: Dict[str, list] = {
        "partner_name": [],
        "country_code": [],
        "raw_product_name": [],
        "payment_freq": [],
        "tenure": [],
        "price": [],
        "crawl_ts": [],
    }
    for _, row in df.iterrows():
        partner = get_col(row, "PARTNER", "partner")
        country_raw = get_col(row, "COUNTRY_VAL", "country", "country_val", "country_name")
        product_raw = get_col(row, "PRODUCT_NAME_VAL", "product_name_val", "Product", "product_name")
        crawl_ts = get_col(row, "CRAWL_TS", "crawl_ts")

        freq, term, unit = _detect_payment_fields(row)
        if unit is None:
            total = None
        else:
            if freq in {"monthly", "weekly"} and term:
                total = unit * term
            else:
                total = unit

        code, _ = _resolve_country(country_raw, country_cache)

        out["partner_name"].append(partner)
        out["country_code"].append(code)
        out["raw_product_name"].append(product_raw)
        out["payment_freq"].append(freq)
        out["tenure"].append(term)
        out["price"].append(unit)
        out["crawl_ts"].append(crawl_ts)

    std = pd.DataFrame.from_dict(out)
    std["crawl_ts"] = pd.to_datetime(std["crawl_ts"], errors="coerce", utc=True)
    return std


def _deduplicate_with_validity(std: pd.DataFrame) -> pd.DataFrame:
    keys = ["country_code", "partner_id", "payment_freq", "tenure", "price", "product_id"]
    grouped = std.groupby(keys, dropna=False)["crawl_ts"]
    spans = grouped.agg(valid_from="min", valid_to="max").reset_index()
    deduped = std.drop_duplicates(subset=keys).merge(spans, on=keys, how="left")
    return deduped


def fill_product_ids_from_harmonised(df: pd.DataFrame, db: Session) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    if "harmonised_product_name" not in out.columns:
        return out
    if "product_id" not in out.columns:
        out["product_id"] = pd.NA
    names = (out["harmonised_product_name"]
               .astype("string")
               .fillna("")
               .str.strip()
               .str.lower())
    need_fill = out["product_id"].isna() & names.ne("")
    if not need_fill.any():
        return out
    wanted = sorted(names[need_fill].unique().tolist())
    if not wanted:
        return out
    rows = (db.query(Product.model, Product.product_id)
              .filter(Product.model.in_(wanted))
              .all())
    model_to_pid: Dict[str, int] = {}
    for model, pid in rows:
        key = (model or "").strip().lower()
        if not key:
            continue
        if key not in model_to_pid:
            try:
                model_to_pid[key] = int(pid)
            except Exception:
                continue
    mapped = names.map(model_to_pid)
    assign_mask = need_fill & mapped.notna()
    out.loc[assign_mask, "product_id"] = mapped[assign_mask].astype("Int64")
    return out


# =========================
# DQ helpers
# =========================
Check = Tuple[str, str, str, Callable[[PricingRecord], Tuple[bool, str]]]


def _is_positive(value: Any) -> bool:
    try:
        return value is not None and float(value) > 0
    except Exception:
        return False


def _is_none_or_non_negative_int(value: Any) -> bool:
    if value is None:
        return True
    try:
        return int(value) >= 0
    except Exception:
        return False


def _valid_to_after_from(valid_from, valid_to) -> bool:
    if valid_to is None or valid_from is None:
        return True
    try:
        return valid_to >= valid_from
    except Exception:
        return False


def _monthly_tenure_ok(freq: Any, tenure: Any) -> bool:
    if str(freq).lower() != "monthly":
        return True
    try:
        return tenure is not None and int(tenure) > 0
    except Exception:
        return False


def _checks() -> List[Check]:
    return [
        ("not_null_partner", "partner_id", "partner_id is null", lambda r: (r.partner_id is not None, "partner_id is null")),
        ("not_null_product", "product_id", "product_id is null", lambda r: (r.product_id is not None, "product_id is null")),
        ("not_null_country", "country", "country is null/empty", lambda r: (bool(r.country), "country is null/empty")),
        ("country_format", "country", "country not 2-3 chars", lambda r: (bool(r.country) and len(str(r.country)) in (2, 3), "country not 2-3 chars")),
        ("not_null_valid_from", "valid_from", "valid_from is null", lambda r: (r.valid_from is not None, "valid_from is null")),
        ("price_positive", "price", "price is null/<=0", lambda r: (_is_positive(r.price), "price is null/<=0")),
        ("tenure_non_negative", "tenure", "tenure negative/not int", lambda r: (_is_none_or_non_negative_int(r.tenure), "tenure negative/not int")),
        ("valid_to_after_from", "valid_to", "valid_to < valid_from", lambda r: (_valid_to_after_from(r.valid_from, r.valid_to), "valid_to < valid_from")),
        ("monthly_requires_tenure", "tenure", "monthly requires tenure>0", lambda r: (_monthly_tenure_ok(r.payment_freq, r.tenure), "monthly requires tenure>0")),
    ]

