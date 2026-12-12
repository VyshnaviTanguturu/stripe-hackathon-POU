"""Forward usage to Stripe (guard/observe logic, meter events, platform usage)."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List

from sqlalchemy.orm import Session

from app.models import MeterForward, Seal, Tenant, Buyer, PlatformUsage, Setting
from app.services.stripe_client import stripe_for
from app.services.activity import log_activity


def get_event_name(db: Session) -> str:
    row = db.query(Setting).filter(Setting.key == "meter_vn_event_name").first()
    return row.value if row else "vn_transcription_minutes"


def stripe_identifier(db: Session, identifier: str) -> str:
    """Append nuke epoch to identifier so Stripe IDs are unique across nukes."""
    row = db.query(Setting).filter(Setting.key == "nuke_epoch").first()
    return f"{identifier}_{row.value}" if row and row.value else identifier


def forward_usage(
    db: Session,
    tenant_id: str,
    buyer_ref: str,
    stripe_customer_id: str,
    identifier: str,
    value: str,
    seal_ids: List[str],
    timestamp: str,
    source: str = "sdk",
    include_stripe_timestamp: bool = False,
) -> dict:
    """Forward usage to Stripe through ProofOfUse. Implements S7.1 meter-events logic."""

    # 1. Idempotent: if identifier already exists, return existing row
    existing = db.query(MeterForward).filter(MeterForward.identifier == identifier).first()
    if existing:
        return {
            "identifier": existing.identifier,
            "status": existing.status,
            "claimed_seal_ids": [],
            "mode": "observe",
        }

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    buyer = db.query(Buyer).filter(Buyer.tenant_id == tenant_id, Buyer.external_ref == buyer_ref).first()
    if not buyer:
        raise ValueError(f"Buyer {buyer_ref} not found for tenant {tenant_id}")

    event_name = get_event_name(db)

    # 2. Check for double-claims: seal IDs already in another active sent forward
    claimed = []
    if seal_ids:
        active_forwards = (
            db.query(MeterForward)
            .filter(
                MeterForward.tenant_id == tenant_id,
                MeterForward.status == "sent",
                MeterForward.adjustment_status.notin_(["cancelled", "negated"]),
                MeterForward.identifier != identifier,
            )
            .all()
        )
        for fwd in active_forwards:
            overlap = set(fwd.seal_ids or []) & set(seal_ids)
            if overlap:
                claimed.append({"identifier": fwd.identifier, "seal_ids": list(overlap)})

    # 3. Guard mode: block double-claims
    if tenant and tenant.mode == "guard" and claimed:
        claimed_by = claimed[0]["identifier"]
        row = MeterForward(
            identifier=identifier,
            tenant_id=tenant_id,
            buyer_id=buyer.id,
            stripe_customer_id=stripe_customer_id,
            event_name=event_name,
            value=Decimal(value),
            seal_ids=seal_ids,
            event_timestamp=timestamp,
            source=source,
            status="blocked",
            blocked_reason=f"seals already billed by {claimed_by}",
        )
        db.add(row)
        log_activity(db, "blocked", f"Blocked {identifier}: seals already billed by {claimed_by}",
                     level="warning", tenant_id=tenant_id, buyer_id=buyer.id, ref=identifier)
        db.commit()
        raise DoubleClaimError(identifier, claimed_by)

    # 4. Send to Stripe
    row = MeterForward(
        identifier=identifier,
        tenant_id=tenant_id,
        buyer_id=buyer.id,
        stripe_customer_id=stripe_customer_id,
        event_name=event_name,
        value=Decimal(value),
        seal_ids=seal_ids,
        event_timestamp=timestamp,
        source=source,
        status="pending",
    )
    db.add(row)
    db.flush()

    try:
        client = stripe_for("B")
        stripe_params = {
            "event_name": event_name,
            "payload": {
                "stripe_customer_id": stripe_customer_id,
                "value": value,
            },
            "identifier": stripe_identifier(db, identifier),
        }
        # Always send a timestamp so test-clock customers aggregate correctly.
        # For test-clock buyers, use buyer_now() (the clock's frozen_time);
        # for non-clock buyers, use the caller's timestamp or real time.
        from app.services.periods import buyer_now
        if buyer.test_clock_id:
            stripe_params["timestamp"] = int(buyer_now(buyer).timestamp())
        elif include_stripe_timestamp and timestamp:
            try:
                ts_dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
                stripe_params["timestamp"] = int(ts_dt.timestamp())
            except (ValueError, TypeError):
                pass
        client.billing.meter_events.create(params=stripe_params)
        row.status = "sent"
        row.sent_at = datetime.now(timezone.utc)
    except Exception as e:
        err_msg = str(e)
        # Stripe says the event already exists → treat as success (idempotent)
        if "already exists with identifier" in err_msg:
            row.status = "sent"
            row.sent_at = datetime.now(timezone.utc)
        else:
            row.status = "failed"
            row.stripe_error = err_msg

    # 5. Report platform usage (Hat A)
    _report_platform_usage(db, tenant_id, len(seal_ids), identifier)

    # 6. Activity
    log_activity(db, "forward", f"Forwarded {value} min for {buyer_ref} ({identifier}) → {row.status}",
                 tenant_id=tenant_id, buyer_id=buyer.id, ref=identifier)

    db.commit()

    return {
        "identifier": identifier,
        "status": row.status,
        "claimed_seal_ids": [s for c in claimed for s in c["seal_ids"]] if claimed else [],
        "mode": tenant.mode if tenant else "observe",
    }


def _report_platform_usage(db: Session, tenant_id: str, seal_count: int, forward_identifier: str):
    """Report sealed events to Hat A meter."""
    pse_id = f"pse_{forward_identifier}"
    existing = db.query(PlatformUsage).filter(PlatformUsage.identifier == pse_id).first()
    if existing:
        return

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant or not tenant.stripe_customer_id:
        return

    status = "sent"
    stripe_error = None
    try:
        client = stripe_for("A")
        client.billing.meter_events.create(params={
            "event_name": "pou_sealed_events",
            "payload": {
                "stripe_customer_id": tenant.stripe_customer_id,
                "value": str(seal_count),
            },
            "identifier": stripe_identifier(db, pse_id),
        })
    except Exception as e:
        status = "failed"
        stripe_error = str(e)

    pu = PlatformUsage(
        identifier=pse_id,
        tenant_id=tenant_id,
        meter="pou_sealed_events",
        value=seal_count,
        status=status,
        stripe_error=stripe_error,
    )
    db.add(pu)
    db.flush()


class DoubleClaimError(Exception):
    def __init__(self, identifier: str, claimed_by: str):
        self.identifier = identifier
        self.claimed_by = claimed_by
        super().__init__(f"Seals already billed by {claimed_by}")
