from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Tuple
from rapidfuzz import process, fuzz
import pandas as pd
from backend.models import Product, get_db
from backend.constants import COLOR_ABBREVIATIONS, STORAGE_ABBREVIATIONS
from backend.utils import (
    _canon_storage,
    _canon_feature,
    _canon_color,
    _build_std_description,
    standardize_text,
    extract_attributes
)

router = APIRouter()


@router.get("/harmonise-product")
def harmonise(product_name: str, k: int = 5, db: Session = Depends(get_db)):
    try:
        # 1. Standardize Input
        std_product_name = standardize_text(product_name)
        input_attrs = extract_attributes(std_product_name)
        
        product_ref_df = pd.read_sql_query("SELECT * FROM product", db.bind)

        # Compute std_description on the full product set
        product_ref_df["std_description"] = product_ref_df.apply(_build_std_description, axis=1)
        
        # 2. Attribute-based Filtering (Clustering)
        filtered_df = product_ref_df.copy()
        
        # Filter by Family (e.g., "iPhone", "iPad")
        if input_attrs['family']:
             filtered_df = filtered_df[filtered_df['std_description'].str.contains(input_attrs['family'].lower())]
        
        # Filter by Storage (e.g., "256GB")
        if input_attrs['storage']:
             filtered_df = filtered_df[filtered_df['std_description'].str.contains(input_attrs['storage'].lower())]
             
        # If filtering resulted in empty set, fallback to relaxed constraints
        if filtered_df.empty:
            # Try relaxing storage constraint, keep family
            if input_attrs['family']:
                 filtered_df = product_ref_df.copy()
                 filtered_df = filtered_df[filtered_df['std_description'].str.contains(input_attrs['family'].lower())]
            
            # If still empty, fallback to full set
            if filtered_df.empty:
                filtered_df = product_ref_df.copy()

        # 3. Feature-aware fuzzy matching with rescoring
        # Prefer candidates that include matching feature tokens (e.g., anc)
        rows_with_scores: list[tuple[int, int]] = []  # (idx, final_score)
        input_feature = (input_attrs.get("feature") or "").strip().lower()
        input_storage = (input_attrs.get("storage") or "").strip().lower()
        input_color = (input_attrs.get("color") or "").strip().lower()
        input_family = ((input_attrs.get("family") or "") or "").strip().lower()
        for idx, row in filtered_df.iterrows():
            cand_text = str(row.get("std_description") or "").strip().lower()
            cand_model = str(row.get("model") or "")
            cand_family = (extract_attributes(cand_model)["family"] or "").strip().lower()
            base = fuzz.token_set_ratio(std_product_name, cand_text)
            boost = 0
            penalty = 0
            requested = 0
            matched = 0
            # Feature
            if input_feature:
                requested += 1
                if input_feature in cand_text:
                    # Strong preference for exact feature match, e.g., anc
                    boost += 40
                    matched += 1
                else:
                    # Slight penalty when input requests a feature not present
                    penalty += 15
            # Storage
            if input_storage:
                requested += 1
                if input_storage in cand_text:
                    # Prefer exact storage match (e.g., 256gb, 1tb)
                    boost += 12
                    matched += 1
                else:
                    penalty += 6
            # Color
            if input_color:
                requested += 1
                if input_color in cand_text:
                    # Prefer matching color (e.g., white titanium)
                    boost += 8
                    matched += 1
                else:
                    penalty += 4
            # Family
            if input_family:
                requested += 1
                if cand_family == input_family:
                    boost += 12
                    matched += 1
                else:
                    penalty += 10
            # Penalise proportionally when many requested attributes miss
            if requested > 0:
                misses = requested - matched
                penalty += misses * 8
            final = max(0, min(100, int(base + boost - penalty)))
            rows_with_scores.append((idx, final))
        rows_with_scores.sort(key=lambda x: x[1], reverse=True)
        top = rows_with_scores[: max(1, k)]

        results = []
        for idx, score in top:
            product_info = filtered_df.loc[idx]
            results.append({
                "product_id": int(product_info['product_id']),
                "product_description": product_info['long_desc'],
                "model": product_info['model'],
                "score": int(score),
                "standardized_input": std_product_name
            })
            
        return results
    except Exception as e:
        print(f"Error in harmonise_product: {e}")
        raise HTTPException(status_code=500, detail=str(e))

