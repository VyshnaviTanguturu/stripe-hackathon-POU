"""Demo control panel endpoints (S14.14)."""
from datetime import datetime, timezone
from typing import Optional

import stripe
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Setting, Tenant, Buyer
from app.services.stripe_client import stripe_for
from app.services.periods import invalidate_clock_cache

router = APIRouter(prefix="/api/demo", tags=["demo"])


def _get_setting(db: Session, key: str):
    row = db.query(Setting).filter(Setting.key == key).first()
    return row.value if row else None


@router.get("/status")
def demo_status(db: Session = Depends(get_db)):
    """Get current demo state."""
    clock_id = _get_setting(db, "clock_acme")
    clock_time = None
    clock_status = None

    if clock_id:
        try:
            client = stripe_for("B")
            clock = client.test_helpers.test_clocks.retrieve(clock_id)
            clock_time = datetime.fromtimestamp(clock.frozen_time, tz=timezone.utc).isoformat()
            clock_status = clock.status
        except Exception:
            pass

    tenant = db.query(Tenant).filter(Tenant.id == "agentnow").first()

    return {
        "clock_id": clock_id,
        "clock_time": clock_time,
        "clock_status": clock_status,
        "mode": tenant.mode if tenant else "observe",
    }


class AdvanceClockRequest(BaseModel):
    months: int = 1
    extra_hours: int = 2


@router.post("/advance-clock")
def advance_clock(req: AdvanceClockRequest, db: Session = Depends(get_db)):
    """Advance the Acme test clock."""
    clock_id = _get_setting(db, "clock_acme")
    if not clock_id:
        raise HTTPException(404, "No test clock found")

    client = stripe_for("B")
    clock = client.test_helpers.test_clocks.retrieve(clock_id)
    if clock.status == "advancing":
        return {
            "clock_id": clock_id,
            "advanced_to": datetime.fromtimestamp(clock.frozen_time, tz=timezone.utc).isoformat(),
            "status": "advancing",
            "message": "Stripe is still processing the previous clock advance; wait until it is ready.",
        }
    current = clock.frozen_time

    # Advance by months + hours
    import calendar
    from datetime import datetime, timedelta
    dt = datetime.fromtimestamp(current, tz=timezone.utc)
    # Add months
    for _ in range(req.months):
        days_in_month = calendar.monthrange(dt.year, dt.month)[1]
        dt = dt + timedelta(days=days_in_month)
    # Add extra hours
    dt = dt + timedelta(hours=req.extra_hours)

    new_time = int(dt.timestamp())
    try:
        client.test_helpers.test_clocks.advance(clock_id, params={"frozen_time": new_time})
    except stripe.error.RateLimitError as exc:
        if "advancement underway" in str(exc).lower():
            return {
                "clock_id": clock_id,
                "advanced_to": dt.isoformat(),
                "status": "advancing",
                "message": "Stripe is still processing the previous clock advance; wait until it is ready.",
            }
        raise HTTPException(status_code=502, detail=f"Stripe clock advance failed: {exc}")
    invalidate_clock_cache(clock_id)

    return {
        "clock_id": clock_id,
        "advanced_to": dt.isoformat(),
        "status": "advancing",
    }


@router.post("/use-dispute-card")
def use_dispute_card(db: Session = Depends(get_db)):
    """Switch Acme to the product-not-received dispute test card."""
    cus_acme = _get_setting(db, "cus_acme")
    sub_acme = _get_setting(db, "sub_acme")
    if not cus_acme:
        raise HTTPException(404, "Acme customer not found")

    client = stripe_for("B")
    try:
        pm = client.payment_methods.create(params={
            "type": "card",
            "card": {"token": "tok_createDisputeProductNotReceived"},
        })
        client.payment_methods.attach(pm.id, params={"customer": cus_acme})
        client.customers.update(cus_acme, params={
            "invoice_settings": {"default_payment_method": pm.id},
        })
        if sub_acme:
            client.subscriptions.update(sub_acme, params={
                "default_payment_method": pm.id,
            })
        return {"status": "ok", "payment_method": pm.id, "card": "product_not_received"}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/use-fraud-dispute-card")
def use_fraud_dispute_card(db: Session = Depends(get_db)):
    """Switch Acme to the fraud (CE3-eligible) dispute test card."""
    cus_acme = _get_setting(db, "cus_acme")
    sub_acme = _get_setting(db, "sub_acme")
    if not cus_acme:
        raise HTTPException(404, "Acme customer not found")

    client = stripe_for("B")
    try:
        pm = client.payment_methods.create(params={
            "type": "card",
            "card": {"token": "tok_createDisputeFraudulent"},
        })
        client.payment_methods.attach(pm.id, params={"customer": cus_acme})
        client.customers.update(cus_acme, params={
            "invoice_settings": {"default_payment_method": pm.id},
        })
        if sub_acme:
            client.subscriptions.update(sub_acme, params={
                "default_payment_method": pm.id,
            })
        return {"status": "ok", "payment_method": pm.id, "card": "fraudulent"}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/use-normal-card")
def use_normal_card(db: Session = Depends(get_db)):
    """Switch Acme back to a normal card."""
    cus_acme = _get_setting(db, "cus_acme")
    sub_acme = _get_setting(db, "sub_acme")
    if not cus_acme:
        raise HTTPException(404, "Acme customer not found")

    client = stripe_for("B")
    try:
        pm = client.payment_methods.create(params={
            "type": "card",
            "card": {"token": "tok_visa"},
        })
        client.payment_methods.attach(pm.id, params={"customer": cus_acme})
        client.customers.update(cus_acme, params={
            "invoice_settings": {"default_payment_method": pm.id},
        })
        if sub_acme:
            client.subscriptions.update(sub_acme, params={
                "default_payment_method": pm.id,
            })
        return {"status": "ok", "payment_method": pm.id}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/setup/status")
def setup_status(db: Session = Depends(get_db)):
    """Check all required Stripe objects exist."""
    required_keys = [
        "product_an", "meter_an", "price_an_standard", "price_an_volume",
        "clock_acme", "cus_acme", "cus_globex", "cus_initech",
        "sub_acme", "sub_globex", "sub_initech",
        "product_pou", "meter_pou_seals", "meter_pou_packs",
        "price_pou_monthly", "price_pou_seals", "price_pou_packs",
        "cus_agentnow",
    ]

    settings_map = {}
    for key in required_keys:
        val = _get_setting(db, key)
        settings_map[key] = {"value": val, "ok": val is not None}

    return {
        "settings": settings_map,
        "all_ok": all(s["ok"] for s in settings_map.values()),
    }


# ===== Reset =====

@router.post("/reset")
def reset_demo(db: Session = Depends(get_db)):
    """Reset all transactional data, keeping settings/tenants/buyers."""
    from app.models import (
        AgentNowRun, AgentNowLocalSeal, Seal, MeterForward, ReconRun, Finding,
        Approval, Receipt, ReceiptView, ReceiptQuestion, Dispute, EvidenceItem,
        ActivityLog, AiCache, WebhookEvent, PlatformUsage, Document,
    )

    # Order matters for foreign keys
    tables = [
        ReceiptQuestion, ReceiptView, EvidenceItem, Approval, Finding,
        ReconRun, Dispute, Receipt, PlatformUsage, MeterForward,
        AgentNowLocalSeal, Seal, AgentNowRun, AiCache, WebhookEvent,
        ActivityLog, Document,
    ]
    deleted = {}
    for model in tables:
        count = db.query(model).delete()
        deleted[model.__tablename__] = count

    # Increment nuke_epoch
    epoch_row = db.query(Setting).filter(Setting.key == "nuke_epoch").first()
    if epoch_row:
        epoch_row.value = str(int(epoch_row.value or "0") + 1)
    else:
        db.add(Setting(key="nuke_epoch", value="1"))

    db.commit()
    return {"status": "reset", "deleted": deleted, "nuke_epoch": _get_setting(db, "nuke_epoch")}


# ===== Seed Month 1 =====

@router.post("/seed-month1")
def seed_month1(db: Session = Depends(get_db)):
    """Create a batch of 400 agent runs for Acme and reconcile."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "agentnow", Buyer.external_ref == "acme").first()
    if not buyer:
        raise HTTPException(404, "Acme buyer not found")

    import requests
    batch_id = f"seed_{int(datetime.now(timezone.utc).timestamp())}"

    # Create batch via internal API
    batch_resp = requests.post(f"{settings.internal_api_url}/api/voicenow/batches", json={
        "buyer_ref": "acme",
        "count": 400,
        "project": "support-assist",
        "batch_id": batch_id,
    })
    batch_data = batch_resp.json()

    # Quick reconcile
    import time
    time.sleep(1)
    recon_resp = requests.post(f"{settings.internal_api_url}/api/buyers/{buyer.id}/reconcile")
    recon_data = recon_resp.json()

    return {
        "batch": batch_data,
        "reconcile": recon_data,
    }


# ===== Live Jobs =====

@router.post("/live-runs")
def live_runs(db: Session = Depends(get_db)):
    """Create 3 quick agent runs for Acme one at a time."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "agentnow", Buyer.external_ref == "acme").first()
    if not buyer:
        raise HTTPException(404, "Acme buyer not found")

    import requests
    tasks = [
        "Summarize these 3 support tickets",
        "Draft a customer onboarding email",
        "Analyze Q3 revenue trends from this spreadsheet",
    ]
    results = []
    for i in range(3):
        resp = requests.post(f"{settings.internal_api_url}/api/voicenow/jobs", json={
            "buyer_ref": "acme",
            "task": task,
            "project": "live-demo",
        })
        results.append(resp.json())

    return {"runs": results, "count": len(results)}


# ===== Retry Bug Proxy =====

@router.post("/retry-bug")
def retry_bug_proxy(db: Session = Depends(get_db)):
    """Fire retry bug for the latest batch."""
    from app.models import AgentNowRun
    latest = db.query(AgentNowRun).filter(
        AgentNowRun.batch_id.isnot(None)
    ).order_by(AgentNowRun.created_at.desc()).first()

    if not latest or not latest.batch_id:
        raise HTTPException(404, "No batch found")

    import requests
    resp = requests.post(f"{settings.internal_api_url}/api/voicenow/admin/retry-bug", json={
        "batch_id": latest.batch_id,
    })
    return resp.json()


# ===== Replay Last Webhook =====

@router.post("/replay-last-webhook")
def replay_last_webhook(db: Session = Depends(get_db)):
    """Re-process the most recent webhook event."""
    from app.models import WebhookEvent
    latest = db.query(WebhookEvent).order_by(WebhookEvent.received_at.desc()).first()
    if not latest:
        raise HTTPException(404, "No webhook events found")

    import requests
    resp = requests.post(f"{settings.internal_api_url}/api/webhooks/stripe",
                         json=latest.payload,
                         headers={"Content-Type": "application/json"})
    return {
        "replayed": latest.type,
        "original_id": latest.id,
        "result": resp.json(),
    }


# ===== AI Cache Management =====

@router.get("/ai-cache")
def ai_cache_stats(db: Session = Depends(get_db)):
    """Get AI cache statistics."""
    from app.models import AiCache
    from sqlalchemy import func
    total = db.query(AiCache).count()
    by_role = db.query(AiCache.role, func.count()).group_by(AiCache.role).all()
    return {
        "total": total,
        "by_role": {role: count for role, count in by_role},
    }


@router.delete("/ai-cache")
def clear_ai_cache(db: Session = Depends(get_db)):
    """Clear all AI cache entries."""
    from app.models import AiCache
    count = db.query(AiCache).delete()
    db.commit()
    return {"deleted": count}


@router.post("/link-disputes")
def link_disputes(db: Session = Depends(get_db)):
    """Link disputes to receipts by matching buyer_id + amount_cents."""
    from app.models import Dispute, Receipt
    disputes = db.query(Dispute).filter(Dispute.receipt_id == None).all()
    linked = []
    for d in disputes:
        receipt = db.query(Receipt).filter(
            Receipt.buyer_id == d.buyer_id,
            Receipt.amount_cents == d.amount_cents,
        ).first()
        if receipt:
            d.receipt_id = receipt.id
            linked.append({"dispute": d.id, "receipt": receipt.id})
    db.commit()
    return {"linked": linked, "count": len(linked)}
