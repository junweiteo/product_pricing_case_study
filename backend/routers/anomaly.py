from fastapi import APIRouter, Body
from fastapi import Depends, Query
import base64
import io
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sqlalchemy.orm import Session
from typing import Any, List, Dict
from backend.models import get_db, PricingRecord, Product, Partner
import pandas as pd
import plotly.express as px

router = APIRouter()

@router.post("/detect-anomalies")
def detect_anomalies(prices: list[float] = Body(...)):
    mean = np.mean(prices)
    std = np.std(prices)

    results = []
    for p in prices:
        z = (p - mean) / std if std > 0 else 0
        severity = "LOW"
        if abs(z) >= 3:
            severity = "HIGH"
        elif abs(z) >= 2:
            severity = "MEDIUM"

        results.append((float(p), float(z), severity))

    fig, ax = plt.subplots()
    ax.hist(prices)
    buf = io.BytesIO()
    plt.savefig(buf, format="png")
    plt.close()

    plot_b64 = base64.b64encode(buf.getvalue()).decode()
    return {"results": results, "plot_b64": plot_b64}


@router.get("/pricing-anomalies")
def pricing_anomalies(
    partner_name: str | None = Query(default=None),
    country: str | None = Query(default=None),
    payment_freq: str | None = Query(default=None),
    harmonised_like: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    min_points: int = Query(default=10, ge=3, le=10000),
    db: Session = Depends(get_db),
):
    """
    Detect pricing anomalies on PricingRecord.price using robust z-scores.
    Returns per-record scores with severity and a base64 PNG visualization.
    """
    q = db.query(PricingRecord).outerjoin(Product, Product.product_id == PricingRecord.product_id).join(Partner, PricingRecord.partner_id == Partner.partner_id)
    if partner_name:
        q = q.filter(Partner.name.ilike(f"%{partner_name.strip()}%"))
    if country is not None:
        q = q.filter(PricingRecord.country == country)
    if payment_freq is not None:
        q = q.filter(PricingRecord.payment_freq == payment_freq)
    if harmonised_like:
        q = q.filter(PricingRecord.harmonised_product_name.ilike(f"%{harmonised_like.strip()}%"))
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
            ed_dt = ed_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
    except Exception:
        ed_dt = None
    if sd_dt:
        q = q.filter(PricingRecord.valid_from >= sd_dt)
    if ed_dt:
        q = q.filter(PricingRecord.valid_to.isnot(None)).filter(PricingRecord.valid_to <= ed_dt)
    rows: List[PricingRecord] = q.order_by(PricingRecord.valid_from.asc()).all()

    series = []
    for r in rows:
        if r.price is None or r.valid_from is None:
            continue
        try:
            unit_price = float(r.price)
            t = r.tenure if r.tenure is not None else 1
            try:
                t = int(t)
            except Exception:
                t = 1
            t = max(1, t)
            total_price = unit_price * t
            series.append((r.record_id, float(total_price), r.valid_from))
        except Exception:
            continue

    if len(series) < min_points:
        return {
            "total_points": len(series),
            "anomalies": [],
            "summary": {"message": "Not enough points to compute anomalies"},
            "series": {"x": [], "y": [], "anomaly_indices": {"MEDIUM": [], "HIGH": []}},
        }

    prices = np.array([p for _, p, _ in series], dtype=float)
    # Robust z-score using MAD
    median = float(np.median(prices))
    mad = float(np.median(np.abs(prices - median)))
    if mad <= 0:
        # Fallback to std z-score
        mean = float(np.mean(prices))
        std = float(np.std(prices))
        zscores = np.zeros_like(prices) if std <= 0 else (prices - mean) / std
        method = "std"
        center = mean
        scale = std
    else:
        zscores = 0.6745 * (prices - median) / mad
        method = "mad"
        center = median
        scale = mad

    def severity_of(z: float) -> str:
        az = abs(z)
        if az >= 3.5:
            return "HIGH"
        if az >= 2.5:
            return "MEDIUM"
        return "LOW"

    anomalies: List[Dict[str, Any]] = []
    for (rec_id, price, ts), z in zip(series, zscores.tolist()):
        sev = severity_of(z)
        anomalies.append({
            "record_id": str(rec_id),
            "price": float(price),
            "timestamp": ts.isoformat(),
            "z": float(z),
            "severity": sev,
        })

    # Prepare series for Plotly on the frontend
    xs = [ts.isoformat() for _, _, ts in series]
    ys = [p for _, p, _ in series]
    med_idx = [i for i, a in enumerate(anomalies) if a["severity"] == "MEDIUM"]
    high_idx = [i for i, a in enumerate(anomalies) if a["severity"] == "HIGH"]

    # Plotly Express bubble plot figure spec
    df = pd.DataFrame({
        "timestamp": xs,
        "total_price": ys,
        "severity": [a["severity"] for a in anomalies],
    })
    size_map = {"LOW": 6, "MEDIUM": 14, "HIGH": 22}
    df["size_val"] = df["severity"].map(size_map).fillna(6)
    fig = px.scatter(
        df,
        x="timestamp",
        y="total_price",
        color="severity",
        size="size_val",
        size_max=24,
        title="Total price (tenure × price) over time",
        labels={"timestamp": "valid_from", "total_price": "total_price"},
        color_discrete_map={"LOW": "#9da9b5", "MEDIUM": "#f0ad4e", "HIGH": "#d9534f"},
    )
    fig.update_layout(margin=dict(t=40, r=20, l=45, b=40), showlegend=True)
    fig_json = fig.to_json()

    summary = {
        "method": method,
        "center": center,
        "scale": scale,
        "counts": {
            "LOW": sum(1 for a in anomalies if a["severity"] == "LOW"),
            "MEDIUM": sum(1 for a in anomalies if a["severity"] == "MEDIUM"),
            "HIGH": sum(1 for a in anomalies if a["severity"] == "HIGH"),
        },
    }
    # Sort anomalies by severity then |z| desc
    sev_rank = {"HIGH": 2, "MEDIUM": 1, "LOW": 0}
    anomalies.sort(key=lambda a: (sev_rank.get(a["severity"], 0), abs(a["z"])), reverse=True)
    return {
        "total_points": len(series),
        "anomalies": anomalies,
        "summary": summary,
        "series": {"x": xs, "y": ys, "anomaly_indices": {"MEDIUM": med_idx, "HIGH": high_idx}},
        "fig_json": fig_json,
    }