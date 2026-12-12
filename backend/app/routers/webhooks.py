"""Webhook endpoint (S7.3)."""
import json
from datetime import datetime, timezone
from typing import Optional

import stripe
from fastapi import APIRouter, Request, HTTPException
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.config import settings
from app.models import WebhookEvent
from app.services.activity import log_activity

router = APIRouter(tags=["webhooks"])


def _detect_hat(event: dict) -> Optional[str]:
    """Detect hat from customer metadata."""
    obj = event.get("data", {}).get("object", {})
    # Check for pou_hat in customer metadata
    cus_metadata = None
    if "metadata" in obj:
        cus_metadata = obj["metadata"]
    elif "customer_details" in obj:
        return None  # We'll need to look up

    if cus_metadata:
        return cus_metadata.get("pou_hat")

    # Infer from event type
    event_type = event.get("type", "")
    if "test_helpers" in event_type:
        return "B"
    if event_type.startswith("checkout.session"):
        return "A"

    return None


def _get_object_id(event: dict) -> Optional[str]:
    obj = event.get("data", {}).get("object", {})
    return obj.get("id")


@router.post("/api/webhooks/stripe")
async def stripe_webhook(request: Request):
    body = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    if not settings.stripe_webhook_secret:
        # During dev without stripe listen, still process
        try:
            event = json.loads(body)
        except Exception:
            raise HTTPException(400, "Invalid payload")
    else:
        try:
            event = stripe.Webhook.construct_event(
                payload=body,
                sig_header=sig_header,
                secret=settings.stripe_webhook_secret,
            )
            # stripe-python returns a stripe.Event resource here, while the
            # handlers below intentionally operate on plain JSON dictionaries.
            # Convert only after signature verification so the exact raw body
            # is still used for authentication.
            if hasattr(event, "to_dict"):
                event = event.to_dict()
            # stripe-python can represent some numeric fields as Decimal.
            # PostgreSQL JSONB uses the standard JSON encoder, so normalize
            # the verified event before persisting it and passing it to handlers.
            event = json.loads(json.dumps(event, default=str))
        except stripe.SignatureVerificationError:
            raise HTTPException(400, "Invalid signature")
        except Exception as e:
            raise HTTPException(400, str(e))

    event_id = event.get("id", "")
    event_type = event.get("type", "")

    db = SessionLocal()
    try:
        # Deduplicate
        existing = db.query(WebhookEvent).filter(WebhookEvent.id == event_id).first()
        if existing:
            return {"status": "duplicate", "id": event_id}

        hat = _detect_hat(event)
        object_id = _get_object_id(event)

        # Store
        wh = WebhookEvent(
            id=event_id,
            type=event_type,
            hat=hat,
            object_id=object_id,
            payload=event,
            status="received",
        )
        db.add(wh)
        db.flush()

        # Process
        try:
            _handle_event(db, event_type, event, hat, object_id)
            wh.status = "processed"
            wh.processed_at = datetime.now(timezone.utc)
            wh.summary = f"Processed {event_type}"
        except SkipEvent as e:
            wh.status = "ignored"
            wh.summary = str(e)
        except Exception as e:
            wh.status = "error"
            wh.error = str(e)
            import traceback
            traceback.print_exc()

        log_activity(db, "webhook", f"{event_type} → {wh.status}",
                     level="success" if wh.status == "processed" else "warning" if wh.status == "ignored" else "error",
                     ref=event_id)
        db.commit()

    except Exception as e:
        db.rollback()
        import traceback
        traceback.print_exc()
    finally:
        db.close()

    return {"status": "ok", "id": event_id}


class SkipEvent(Exception):
    pass


def _handle_event(db: Session, event_type: str, event: dict, hat: Optional[str], object_id: Optional[str]):
    """Route events to handlers. Most are stubs for now — filled in later steps."""
    obj = event.get("data", {}).get("object", {})

    if event_type == "invoice.created":
        _handle_invoice_created(db, obj, hat)
    elif event_type == "invoice.finalized":
        _handle_invoice_finalized(db, obj, hat)
    elif event_type == "invoice.paid":
        _handle_invoice_paid(db, obj, hat)
    elif event_type == "charge.dispute.created":
        _handle_dispute_created(db, obj, hat)
    elif event_type == "charge.dispute.closed":
        _handle_dispute_closed(db, obj, hat)
    elif event_type == "charge.dispute.updated":
        _handle_dispute_updated(db, obj, hat)
    elif event_type == "test_helpers.test_clock.ready":
        log_activity(db, "clock", f"Test clock ready: {object_id}")
    elif event_type == "customer.subscription.created":
        log_activity(db, "subscription", f"Subscription created: {object_id}", ref=object_id)
    elif event_type == "checkout.session.completed":
        _handle_checkout_completed(db, obj)
    elif event_type == "billing.alert.triggered":
        _handle_billing_alert(db, obj)
    else:
        raise SkipEvent(f"Unhandled event type: {event_type}")


def _handle_invoice_created(db: Session, invoice: dict, hat: Optional[str]):
    """Handle invoice.created — create receipt and stamp seal root on draft (Step 16)."""
    invoice_id = invoice.get("id", "")
    log_activity(db, "invoice", f"Invoice created: {invoice_id} (hat {hat})", ref=invoice_id)

    # Only process Hat B (VoiceNow → buyer) invoices
    if hat == "A":
        return

    try:
        from app.services.receipts import create_receipt_from_invoice, stamp_receipt
        receipt = create_receipt_from_invoice(db, invoice)
        if receipt:
            stamp_receipt(db, receipt.id)
    except Exception as e:
        log_activity(db, "receipt_error", f"Failed to create/stamp receipt for {invoice_id}: {e}",
                     level="error", ref=invoice_id)


def _handle_invoice_finalized(db: Session, invoice: dict, hat: Optional[str]):
    """Handle invoice.finalized — set receipt status to 'open' and store hosted URL."""
    invoice_id = invoice.get("id", "")
    log_activity(db, "invoice", f"Invoice finalized: {invoice_id} (hat {hat})", ref=invoice_id)

    if hat == "A":
        return

    from app.models import Receipt
    receipt = db.query(Receipt).filter(Receipt.stripe_invoice_id == invoice_id).first()
    if receipt:
        receipt.status = "open"
        hosted_url = invoice.get("hosted_invoice_url")
        if hosted_url:
            receipt.hosted_invoice_url = hosted_url


def _handle_invoice_paid(db: Session, invoice: dict, hat: Optional[str]):
    """Handle invoice.paid — update receipt status (Step 16)."""
    invoice_id = invoice.get("id", "")
    log_activity(db, "invoice", f"Invoice paid: {invoice_id} (hat {hat})", ref=invoice_id)

    from app.models import Receipt
    receipt = db.query(Receipt).filter(Receipt.stripe_invoice_id == invoice_id).first()
    if receipt:
        receipt.status = "paid"
        receipt.payment_intent_id = invoice.get("payment_intent")
        receipt.charge_id = invoice.get("charge")


def _handle_dispute_created(db: Session, dispute_obj: dict, hat: Optional[str]):
    """Handle charge.dispute.created — create dispute record (Step 19)."""
    dispute_id = dispute_obj.get("id", "")
    charge_id = dispute_obj.get("charge", "")
    payment_intent_id = dispute_obj.get("payment_intent")
    amount = dispute_obj.get("amount", 0)
    currency = dispute_obj.get("currency", "usd")
    reason = dispute_obj.get("reason", "unknown")
    status = dispute_obj.get("status", "needs_response")
    due_by_ts = dispute_obj.get("evidence_details", {}).get("due_by")

    log_activity(db, "dispute", f"Dispute created: {dispute_id}, reason: {reason}, amount: {amount}",
                 level="warning", ref=dispute_id)

    from app.models import Dispute, Buyer, Receipt
    from datetime import datetime, timezone

    # Find buyer from charge / payment_intent
    buyer = None
    tenant_id = None
    receipt_id = None

    if payment_intent_id:
        receipt = db.query(Receipt).filter(Receipt.payment_intent_id == payment_intent_id).first()
        if receipt:
            buyer = db.query(Buyer).filter(Buyer.id == receipt.buyer_id).first()
            receipt_id = receipt.id

    if not buyer and charge_id:
        receipt = db.query(Receipt).filter(Receipt.charge_id == charge_id).first()
        if receipt:
            buyer = db.query(Buyer).filter(Buyer.id == receipt.buyer_id).first()
            receipt_id = receipt.id

    if buyer:
        tenant_id = buyer.tenant_id

    # Avoid duplicates
    existing = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if existing:
        return

    due_by = datetime.fromtimestamp(due_by_ts, tz=timezone.utc) if due_by_ts else None

    d = Dispute(
        id=dispute_id,
        tenant_id=tenant_id or "voicenow",
        buyer_id=buyer.id if buyer else None,
        receipt_id=receipt_id,
        charge_id=charge_id,
        payment_intent_id=payment_intent_id,
        invoice_id=dispute_obj.get("invoice"),
        amount_cents=amount,
        currency=currency,
        reason=reason,
        stripe_status=status,
        due_by=due_by,
    )
    db.add(d)


def _handle_dispute_closed(db: Session, dispute_obj: dict, hat: Optional[str]):
    """Handle charge.dispute.closed — update outcome (Step 19)."""
    dispute_id = dispute_obj.get("id", "")
    outcome = dispute_obj.get("status", "unknown")
    log_activity(db, "dispute", f"Dispute closed: {dispute_id} → {outcome}",
                 level="success" if outcome == "won" else "warning", ref=dispute_id)

    from app.models import Dispute
    d = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if d:
        d.stripe_status = outcome
        d.outcome = outcome


def _handle_dispute_updated(db: Session, dispute_obj: dict, hat: Optional[str]):
    """Handle charge.dispute.updated — sync status."""
    dispute_id = dispute_obj.get("id", "")
    log_activity(db, "dispute", f"Dispute updated: {dispute_id}", ref=dispute_id)

    from app.models import Dispute
    d = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if d:
        d.stripe_status = dispute_obj.get("status", d.stripe_status)
        # Check for Smart Disputes recommendation
        evidence_details = dispute_obj.get("evidence_details", {})
        enhanced = evidence_details.get("enhanced_eligibility", {})
        if enhanced.get("status") == "requires_action":
            d.smart_status = "requires_action"
            d.smart_recommended = enhanced


def _handle_billing_alert(db: Session, alert: dict):
    """Handle billing.alert.triggered (Step 18)."""
    alert_id = alert.get("id", "")
    customer = alert.get("customer", "")
    title = alert.get("title", "Billing alert")

    log_activity(db, "alert", f"Billing alert: {title} for {customer}",
                 level="warning", ref=alert_id)

    # Find buyer and auto-reconcile
    from app.models import Buyer
    buyer = db.query(Buyer).filter(Buyer.stripe_customer_id == customer).first()
    if buyer:
        try:
            from app.services.reconcile import run_reconcile
            run_reconcile(db, buyer.id)
            log_activity(db, "alert", f"Auto-reconcile triggered for {buyer.name} by billing alert",
                         tenant_id=buyer.tenant_id, buyer_id=buyer.id, ref=alert_id)
        except Exception as e:
            log_activity(db, "alert_error", f"Auto-reconcile failed: {e}",
                         level="error", tenant_id=buyer.tenant_id, buyer_id=buyer.id, ref=alert_id)


def _handle_checkout_completed(db: Session, session: dict):
    """Handle checkout.session.completed — provision Hat A tenant (Step 21)."""
    session_id = session.get("id", "")
    customer_id = session.get("customer", "")
    subscription_id = session.get("subscription", "")
    metadata = session.get("metadata", {})

    log_activity(db, "checkout", f"Checkout completed: {session_id}, customer: {customer_id}", ref=session_id)

    # Provision tenant if metadata has tenant info
    tenant_id = metadata.get("tenant_id")
    if tenant_id:
        from app.models import Tenant
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if tenant:
            tenant.stripe_customer_id = customer_id
            tenant.stripe_subscription_id = subscription_id
            log_activity(db, "provision", f"Provisioned tenant {tenant_id} from checkout",
                         tenant_id=tenant_id, ref=session_id)
