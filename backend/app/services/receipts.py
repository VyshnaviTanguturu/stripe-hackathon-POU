"""Receipt creation and stamping (S16)."""
import json
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, Dict

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import Receipt, Seal, Buyer, MeterForward, Setting
from app.services.merkle import merkle_root, short_root
from app.services.activity import log_activity


def create_receipt_from_invoice(db: Session, invoice: Dict) -> Optional[Receipt]:
    """Create a receipt from a Stripe invoice.created event.

    Args:
        invoice: Stripe invoice object (as dict).
    Returns:
        The created Receipt, or None if not applicable.
    """
    invoice_id = invoice.get("id", "")
    customer_id = invoice.get("customer", "")
    # Stripe's current invoice payload nests subscription details under
    # parent.subscription_details. Keep the legacy top-level field as the
    # first choice for older API versions and test fixtures.
    subscription_id = invoice.get("subscription", "")
    if not subscription_id:
        subscription_id = (
            invoice.get("parent", {})
            .get("subscription_details", {})
            .get("subscription", "")
        )
    if not subscription_id:
        lines = invoice.get("lines", {}).get("data", [])
        first_line_parent = lines[0].get("parent", {}) if lines else {}
        subscription_id = (
            first_line_parent
            .get("subscription_item_details", {})
            .get("subscription", "")
        )

    if not customer_id or not subscription_id:
        return None

    # Find buyer by stripe_customer_id
    buyer = db.query(Buyer).filter(Buyer.stripe_customer_id == customer_id).first()
    if not buyer:
        return None

    # Avoid duplicates
    existing = db.query(Receipt).filter(Receipt.stripe_invoice_id == invoice_id).first()
    if existing:
        return existing

    # Period from invoice lines
    period_start_ts = invoice.get("period_start") or invoice.get("lines", {}).get("data", [{}])[0].get("period", {}).get("start")
    period_end_ts = invoice.get("period_end") or invoice.get("lines", {}).get("data", [{}])[0].get("period", {}).get("end")

    if period_start_ts and period_end_ts:
        period_start = datetime.fromtimestamp(period_start_ts, tz=timezone.utc)
        period_end = datetime.fromtimestamp(period_end_ts, tz=timezone.utc)
    else:
        period_start = datetime.now(timezone.utc)
        period_end = datetime.now(timezone.utc)

    # Get seals for this period
    seals = (
        db.query(Seal)
        .filter(
            Seal.buyer_id == buyer.id,
            Seal.completed_at >= period_start,
            Seal.completed_at < period_end,
        )
        .order_by(Seal.seq.asc())
        .all()
    )

    total_minutes = sum(float(s.minutes) for s in seals)
    seal_hashes = [s.seal_hash for s in seals]
    root = merkle_root(seal_hashes) if seal_hashes else "0" * 64

    # Build breakdown
    by_project = {}
    for s in seals:
        p = s.project
        if p not in by_project:
            by_project[p] = {"minutes": 0, "seal_count": 0}
        by_project[p]["minutes"] += float(s.minutes)
        by_project[p]["seal_count"] += 1

    amount_cents = invoice.get("amount_due", 0)

    # Receipt ID: BUYER_REF-YYYY-MM (e.g., ACME-2026-12)
    receipt_id = f"{buyer.external_ref.upper()}-{period_start.strftime('%Y-%m')}"
    # Avoid duplicate receipt IDs for same buyer+period (e.g., mid-cycle invoice)
    existing_by_id = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if existing_by_id:
        receipt_id = f"{receipt_id}-{invoice_id[-6:]}"

    receipt = Receipt(
        id=receipt_id,
        tenant_id=buyer.tenant_id,
        buyer_id=buyer.id,
        stripe_invoice_id=invoice_id,
        hosted_invoice_url=invoice.get("hosted_invoice_url"),
        payment_intent_id=invoice.get("payment_intent"),
        period_start=period_start,
        period_end=period_end,
        minutes=Decimal(str(total_minutes)),
        amount_cents=amount_cents,
        seal_count=len(seals),
        period_root=root,
        breakdown=by_project,
        stamped=False,
        status="draft",
    )
    db.add(receipt)

    log_activity(db, "receipt", f"Receipt created for {buyer.name}: {total_minutes:.0f} min, ${amount_cents/100:.2f}",
                 tenant_id=buyer.tenant_id, buyer_id=buyer.id, ref=receipt.id)

    db.commit()

    # Wire AI role 3: generate receipt summary (non-fatal)
    try:
        from app.services.ai import summarise_receipt
        seals_map = {s.seal_id: {"seal_id": s.seal_id, "minutes": float(s.minutes), "project": s.project} for s in seals}
        receipt_data = {
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "minutes": float(total_minutes),
            "amount_cents": amount_cents,
            "breakdown": by_project,
            "seal_count": len(seals),
        }
        ai_result = summarise_receipt(db, receipt_data, seals_map)
        receipt.summary = ai_result.get("output")
        receipt.guardrail = ai_result.get("guardrail")
        db.commit()
    except Exception as e:
        log_activity(db, "ai_error", f"Receipt summary failed for {receipt.id}: {e}",
                     level="warning", tenant_id=buyer.tenant_id, buyer_id=buyer.id, ref=receipt.id)

    return receipt


def stamp_receipt(db: Session, receipt_id: str) -> Optional[Receipt]:
    """Stamp a receipt's merkle root onto the Stripe invoice metadata, custom_fields, and footer."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt or receipt.stamped:
        return receipt

    try:
        from app.services.stripe_client import stripe_for
        from app.config import settings as app_settings
        client = stripe_for("B")

        # Only stamp if invoice is still draft
        inv = client.invoices.retrieve(receipt.stripe_invoice_id)
        if inv.status != "draft":
            log_activity(db, "stamp_skip", f"Invoice {receipt.stripe_invoice_id} is {inv.status}, skipping stamp",
                         tenant_id=receipt.tenant_id, buyer_id=receipt.buyer_id, ref=receipt.id)
            return receipt

        sr = short_root(receipt.period_root)
        verify_url = f"{app_settings.public_base_url}/r/{receipt.id}"

        client.invoices.update(receipt.stripe_invoice_id, params={
            "metadata": {
                "pou_period_root": receipt.period_root,
                "pou_seal_count": str(receipt.seal_count),
                "pou_minutes": str(float(receipt.minutes)),
                "pou_receipt_id": receipt.id,
            },
            "custom_fields": [
                {"name": "POU Receipt", "value": receipt.id[:26]},
                {"name": "Merkle Root", "value": sr[:26]},
            ],
            "footer": f"Verified by ProofOfUse | {verify_url}",
        })
        receipt.stamped = True
        log_activity(db, "stamp", f"Stamped merkle root {sr} on {receipt.stripe_invoice_id}",
                     tenant_id=receipt.tenant_id, buyer_id=receipt.buyer_id, ref=receipt.id)
        db.commit()
    except Exception as e:
        log_activity(db, "stamp_error", f"Failed to stamp {receipt.id}: {e}",
                     level="error", tenant_id=receipt.tenant_id, buyer_id=receipt.buyer_id, ref=receipt.id)
        db.commit()

    return receipt
