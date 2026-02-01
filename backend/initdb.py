import sys
from pathlib import Path
from typing import Iterable, Optional, Set

import pandas as pd
import re
from sqlalchemy.orm import Session
from sqlalchemy import delete
from sqlalchemy import inspect
from sqlalchemy.schema import CreateSchema
from sqlalchemy.exc import ProgrammingError

from backend.models import Base, SessionLocal, engine, Country, Product, Rule
from backend.constants import PRODUCT_REF_PATH,COLOR_ABBREVIATIONS,STORAGE_ABBREVIATIONS


def _norm_lower(s: str) -> str:
    return (s or "").strip().lower()


def _parse_model_and_feature(category: str, short_desc_lc: str) -> tuple[str, str, str]:
    """
    Returns (model, feature, storage) - all lowercase strings (empty if not found)
    Rules:
      - iphone: last token is storage (e.g., 128gb, 1tb); remove it to form model
      - ipad: last token is feature (e.g., wifi, wi-fi, cell, cellular); remove it to form model
      - airpods: if 'anc', 'non-anc' or 'wired' present, move to feature and remove from model
    Storage also returned for convenience.
    """
    tokens = [t for t in short_desc_lc.split() if t]
    model = short_desc_lc
    feature = ""
    storage = ""
    cat = (category or "").lower()

    def is_storage(tok: str) -> bool:
        return bool(re.fullmatch(r"(?:\d{2,3}gb|[12]tb)", tok))

    if "iphone" in cat:
        if tokens:
            last = tokens[-1]
            if is_storage(last):
                storage = last
                model = " ".join(tokens[:-1]).strip()
            else:
                model = short_desc_lc
        return model, feature, storage

    if "ipad" in cat:
        if tokens:
            last = tokens[-1]
            last_norm = last.replace("-", "")
            if last_norm in {"wifi", "wifi+", "wificellular", "cell", "cellular"} or last in {"wi-fi"}:
                feature = "wifi" if "wi" in last else ("cellular" if "cell" in last_norm else last_norm)
                model = " ".join(tokens[:-1]).strip()
            else:
                model = short_desc_lc
        return model, feature, storage

    if "airpods" in cat:
        t = short_desc_lc
        # Normalize generation phrases to a compact form e.g., "(4th gen)" -> "4"
        t = re.sub(r"\(\s*(\d+)(?:st|nd|rd|th)?\s*gen(?:eration)?\s*\)", r"\1", t)
        t = re.sub(r"\b(\d+)(?:st|nd|rd|th)?\s*gen(?:eration)?\b", r"\1", t)
        # Feature: only persist 'anc'; ignore 'non-anc' and 'wired' in Product.feature
        if "anc" in t and "non-anc" not in t:
            feature = "anc"
            t = t.replace("anc", " ").strip()
        elif "wired" in t:
            feature = "wired"
            t = t.replace("wired", " ").strip()
        else:
            feature = ""
            t = t.replace("non-anc", " ").strip()
            
        model = " ".join(t.split())
        return model, feature, storage

    return short_desc_lc, feature, storage


def _get_product_color(category: str, long_desc: str) -> str:
    """
      - AirPods / AirPods Pro: return empty string
      - AirPods Max: extract color
      - iPad / iPhone: extract color
      - else: empty string
    """
    cat = (category or "").lower()
    text = (long_desc or "").lower()

    if "airpods" in cat and "max" not in text:
        return ""

    for abbr, name in COLOR_ABBREVIATIONS.items():
        if abbr in text:
            return COLOR_ABBREVIATIONS[abbr]
    return ""

def _get_product_storage(category: str, long_desc: str) -> str:
    """
      - AirPods: return empty string
      - iPad / iPhone: extract storage if present (128GB/256GB/512GB/1TB/2TB)
    """
    cat = (category or "").lower()
    text = (long_desc or "").lower()

    if "airpods" in cat:
        return ""

    if not ("ipad" in cat or "iphone" in cat):
        return ""

    for key, canonical in STORAGE_ABBREVIATIONS.items():
        if key in text:
            return canonical

    # Fallback regex
    m = re.search(r"\b(128|256|512)\s*gb\b", text)
    if m:
        return f"{m.group(1)}GB"
    m = re.search(r"\b(1|2)\s*tb\b", text)
    if m:
        return f"{m.group(1)}TB"
    return ""



def _seed_products(session: Session) -> None:
    if not PRODUCT_REF_PATH:
        print(f"[initdb] Skipping product seed; file not found: {PRODUCT_REF_PATH}")
        return

    # Overwrite data
    session.execute(delete(Product))
    session.commit()

    df = pd.read_csv(
        PRODUCT_REF_PATH,
        usecols=[
            "Product Category",
            "Product Short Description",
            "Product Long Description",
            "Product ID",
        ],
    )
    # Vectorized normalization
    df = df.drop_duplicates(subset=['Product Category','Product Short Description','Product Long Description'])
    df["_category"] = df["Product Category"].astype("string").fillna("").str.strip().str.lower()
    df["_short"] = df["Product Short Description"].astype("string").fillna("").str.strip().str.lower()
    df["_long"] = df["Product Long Description"].astype("string").fillna("").str.strip().str.lower()

    inserted = 0
    seen: Set[tuple] = set()
    for _, row in df[["_category","_short","_long","Product ID"]].iterrows():
        try:
            product_id = int(row["Product ID"])
        except Exception:
            continue

        category = row["_category"]
        short_desc = row["_short"]
        long_desc = row["_long"]

        color = _norm_lower(_get_product_color(category, long_desc))
        storage = _norm_lower(_get_product_storage(category, long_desc))
        # Derive model/feature from short_desc rules (may refine storage/feature)
        model, feature, storage2 = _parse_model_and_feature(category, short_desc)
        storage = storage2 or storage

        key = (category, model, storage, color, feature, short_desc, long_desc)
        if key in seen:
            continue
        seen.add(key)

        product = Product(
            product_id=product_id,
            category=category,
            model=model,
            storage=storage,
            color=color,
            feature=feature,
            short_desc=short_desc,
            long_desc=long_desc,
        )
        session.add(product)
        inserted += 1

    session.commit()
    print(f"[initdb] Seeded products: +{inserted}")


def _seed_countries(session: Session) -> None:
    # Overwrite data
    session.execute(delete(Country))
    session.commit()

    name_to_code = {
        "Australia": "AU",
        "New Zealand": "NZ",
    }

    inserted = 0
    for name, code in name_to_code.items():
        code = code[:2]

        existing = session.get(Country, code)
        if existing:
            continue

        session.add(Country(code=code, name=name))
        inserted += 1

    session.commit()
    print(f"[initdb] Seeded countries: +{inserted}")


def init_db(session: Optional[Session] = None, *, seed_products: bool = True, seed_countries: bool = True, seed_rules: bool = False) -> None:
    """
    `python -m app.initdb`.
    """
    Base.metadata.create_all(bind=engine)

    created_session = False
    if session is None:
        session = SessionLocal()
        created_session = True

    try:
        if seed_products:
            _seed_products(session)
        if seed_countries:
            _seed_countries(session)
        if seed_rules:
            _seed_rules(session)
    finally:
        if created_session:
            session.close()


def main(argv: Optional[Iterable[str]] = None) -> int:
    print("[initdb] Initialising database and seeding reference data...")
    init_db()
    print("[initdb] Complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

