"""Dispute-risk score (S12)."""
from decimal import Decimal
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import Buyer, Receipt, Dispute, MeterForward, Seal


def compute_risk(
    db: Session,
    buyer: Buyer,
    ledger_minutes: Decimal,
    stripe_minutes: Optional[Decimal],
    preview_total_cents: Optional[int],
    period_start: datetime,
    period_end: datetime,
) -> dict:
    """Compute dispute-risk score. Pure function of features; capped at 100."""
    features = {}
    score = 0

    S = stripe_minutes or Decimal(0)
    L = ledger_minutes or Decimal(0)

    # unproven_units: S > L
    if S > L:
        features["unproven_units"] = {"value": float(S - L), "points": 35}
        score += 35

        # unproven_share: +1 per percent of (S-L)/L, max 25
        if L > 0:
            pct = int(((S - L) / L) * 100)
            share_points = min(pct, 25)
            features["unproven_share"] = {"value": pct, "points": share_points}
            score += share_points
    else:
        features["unproven_units"] = {"value": 0, "points": 0}
        features["unproven_share"] = {"value": 0, "points": 0}

    # usage_jump: L >= 2× previous period L
    prev_receipt = (
        db.query(Receipt)
        .filter(Receipt.buyer_id == buyer.id, Receipt.period_end <= period_start)
        .order_by(Receipt.period_end.desc())
        .first()
    )
    if prev_receipt and prev_receipt.minutes > 0 and L >= 2 * prev_receipt.minutes:
        features["usage_jump"] = {"value": float(L), "points": 20}
        score += 20
    else:
        features["usage_jump"] = {"value": float(L), "points": 0}

    # invoice_jump: preview >= 1.5× previous invoice
    if prev_receipt and prev_receipt.amount_cents > 0 and preview_total_cents:
        if preview_total_cents >= 1.5 * prev_receipt.amount_cents:
            features["invoice_jump"] = {"value": preview_total_cents, "points": 15}
            score += 15
        else:
            features["invoice_jump"] = {"value": preview_total_cents, "points": 0}
    else:
        features["invoice_jump"] = {"value": preview_total_cents or 0, "points": 0}

    # alert_fired: check activity table (placeholder — needs billing.alert.triggered webhook)
    features["alert_fired"] = {"value": 0, "points": 0}

    # receipt_unopened: latest receipt not viewed before charge
    latest_receipt = (
        db.query(Receipt)
        .filter(Receipt.buyer_id == buyer.id)
        .order_by(Receipt.created_at.desc())
        .first()
    )
    if not latest_receipt:
        features["receipt_unopened"] = {"value": 1, "points": 10}
        score += 10
    else:
        from app.models import ReceiptView
        view = db.query(ReceiptView).filter(ReceiptView.receipt_id == latest_receipt.id).first()
        if not view:
            features["receipt_unopened"] = {"value": 1, "points": 10}
            score += 10
        else:
            features["receipt_unopened"] = {"value": 0, "points": 0}

    # prior_dispute
    prior = db.query(Dispute).filter(Dispute.buyer_id == buyer.id).count()
    if prior > 0:
        features["prior_dispute"] = {"value": prior, "points": 20}
        score += 20
    else:
        features["prior_dispute"] = {"value": 0, "points": 0}

    # first_invoice
    receipt_count = db.query(Receipt).filter(Receipt.buyer_id == buyer.id).count()
    if receipt_count == 0:
        features["first_invoice"] = {"value": 1, "points": 5}
        score += 5
    else:
        features["first_invoice"] = {"value": 0, "points": 0}

    score = min(score, 100)

    return {"score": score, "features": features}
