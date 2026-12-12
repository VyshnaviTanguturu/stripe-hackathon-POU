"""Reconciliation engine (S9)."""
import json
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import (
    Seal, MeterForward, Buyer, Tenant, Setting, ReconRun, Finding, Receipt,
)
from app.services.stripe_client import stripe_for
from app.services.periods import get_billing_period, buyer_now
from app.services.risk import compute_risk
from app.services.activity import log_activity


def get_event_name_and_meter(db: Session) -> Tuple[str, Optional[str]]:
    event_name_row = db.query(Setting).filter(Setting.key == "meter_vn_event_name").first()
    meter_row = db.query(Setting).filter(Setting.key == "meter_vn").first()
    return (
        event_name_row.value if event_name_row else "vn_transcription_minutes",
        meter_row.value if meter_row else None,
    )


def run_reconcile(db: Session, buyer_id: str) -> dict:
    """Run reconciliation for a buyer."""
    buyer = db.query(Buyer).filter(Buyer.id == buyer_id).first()
    if not buyer:
        raise ValueError(f"Buyer {buyer_id} not found")

    tenant = db.query(Tenant).filter(Tenant.id == buyer.tenant_id).first()

    # Get billing period
    period = get_billing_period(buyer)
    if not period:
        # Fallback: last 30 days
        now = buyer_now(buyer)
        period = (now - timedelta(days=30), now)

    period_start, period_end = period
    event_name, meter_id = get_event_name_and_meter(db)

    # L: sum of sealed minutes in period
    ledger_minutes = db.query(func.coalesce(func.sum(Seal.minutes), Decimal(0))).filter(
        Seal.buyer_id == buyer_id,
        Seal.completed_at >= period_start,
        Seal.completed_at < period_end,
    ).scalar()

    # F: sum of forwarded values
    forwarded_minutes = db.query(func.coalesce(func.sum(MeterForward.value), Decimal(0))).filter(
        MeterForward.buyer_id == buyer_id,
        MeterForward.status == "sent",
        MeterForward.event_timestamp >= period_start,
        MeterForward.event_timestamp < period_end,
    ).scalar()

    # S: Stripe meter event summaries
    stripe_minutes = None
    preview_usage_cents = None
    preview_total_cents = None

    try:
        client = stripe_for("B")
        if meter_id and buyer.stripe_customer_id:
            summaries = client.v1.billing.meters.event_summaries.list(
                meter_id,
                params={
                    "customer": buyer.stripe_customer_id,
                    "start_time": int(period_start.timestamp()),
                    "end_time": int(period_end.timestamp()),
                },
            )
            stripe_minutes = Decimal(str(sum(float(s.aggregated_value) for s in summaries.data))) if summaries.data else Decimal(0)

        if buyer.stripe_subscription_id:
            preview = client.invoices.create_preview(params={
                "customer": buyer.stripe_customer_id,
                "subscription": buyer.stripe_subscription_id,
            })
            preview_total_cents = preview.amount_due
            # Find the usage line
            for line in (preview.lines.data if preview.lines else []):
                if hasattr(line, 'quantity') and line.quantity:
                    preview_usage_cents = line.amount
    except Exception as e:
        pass  # Non-fatal

    # Expected cents
    expected_cents = int(ledger_minutes * buyer.unit_amount_cents)

    # Determine status
    if ledger_minutes == 0 and (stripe_minutes is None or stripe_minutes == 0):
        status = "no_usage"
    elif stripe_minutes is not None and stripe_minutes == ledger_minutes:
        status = "matched"
    elif stripe_minutes is None:
        status = "pending_aggregation"
    else:
        status = "mismatch"

    # Analyze findings
    findings = []
    active_forwards = db.query(MeterForward).filter(
        MeterForward.buyer_id == buyer_id,
        MeterForward.status == "sent",
        MeterForward.adjustment_status.notin_(["cancelled", "negated"]),
        MeterForward.event_timestamp >= period_start,
        MeterForward.event_timestamp < period_end,
    ).all()

    if status == "mismatch" and stripe_minutes is not None:
        # --- DUPLICATE_USAGE: S > L, check for duplicate forwards ---
        if stripe_minutes > ledger_minutes:
            seal_to_forwards = {}
            for fwd in active_forwards:
                for sid in (fwd.seal_ids or []):
                    seal_to_forwards.setdefault(sid, []).append(fwd.identifier)

            duplicate_identifiers = set()
            for sid, fwds in seal_to_forwards.items():
                if len(fwds) > 1:
                    for f in fwds[1:]:
                        duplicate_identifiers.add(f)

            if duplicate_identifiers:
                delta_minutes = stripe_minutes - ledger_minutes
                delta_cents = int(delta_minutes * buyer.unit_amount_cents)
                dup_forwards = [f for f in active_forwards if f.identifier in duplicate_identifiers]
                dup_seal_ids = []
                for f in dup_forwards:
                    dup_seal_ids.extend(f.seal_ids or [])

                findings.append({
                    "type": "DUPLICATE_USAGE",
                    "delta_minutes": delta_minutes,
                    "delta_cents": delta_cents,
                    "identifiers": list(duplicate_identifiers),
                    "seal_ids": list(set(dup_seal_ids)),
                    "proposed_action": "cancel_meter_events",
                    "facts": {
                        "forwards": [
                            {
                                "identifier": f.identifier,
                                "value": float(f.value),
                                "sent_at": f.sent_at.isoformat() if f.sent_at else None,
                                "source": f.source,
                                "seal_count": len(f.seal_ids or []),
                                "sample_seal_ids": (f.seal_ids or [])[:5],
                            }
                            for f in dup_forwards
                        ],
                    },
                })

        # --- MISSING_USAGE: S < L, sealed locally but Stripe shows less ---
        if stripe_minutes < ledger_minutes:
            delta_minutes = ledger_minutes - stripe_minutes
            delta_cents = int(delta_minutes * buyer.unit_amount_cents)
            # Check for failed forwards
            failed_forwards = db.query(MeterForward).filter(
                MeterForward.buyer_id == buyer_id,
                MeterForward.status == "failed",
                MeterForward.event_timestamp >= period_start,
                MeterForward.event_timestamp < period_end,
            ).all()
            findings.append({
                "type": "MISSING_USAGE",
                "delta_minutes": delta_minutes,
                "delta_cents": delta_cents,
                "identifiers": [f.identifier for f in failed_forwards],
                "seal_ids": [],
                "proposed_action": "investigate",
                "facts": {
                    "ledger_minutes": float(ledger_minutes),
                    "stripe_minutes": float(stripe_minutes),
                    "failed_forwards": len(failed_forwards),
                },
            })

    # --- ORPHAN_USAGE: F > L, more forwarded than sealed ---
    if forwarded_minutes > ledger_minutes and ledger_minutes > 0:
        orphan_delta = forwarded_minutes - ledger_minutes
        orphan_cents = int(orphan_delta * buyer.unit_amount_cents)
        if orphan_cents > 0:
            findings.append({
                "type": "ORPHAN_USAGE",
                "delta_minutes": orphan_delta,
                "delta_cents": orphan_cents,
                "identifiers": [f.identifier for f in active_forwards],
                "seal_ids": [],
                "proposed_action": "cancel_meter_events",
                "facts": {
                    "forwarded_minutes": float(forwarded_minutes),
                    "ledger_minutes": float(ledger_minutes),
                    "forward_count": len(active_forwards),
                },
            })

    # Risk score
    risk_result = compute_risk(db, buyer, ledger_minutes, stripe_minutes, preview_total_cents, period_start, period_end)

    # Create run
    run = ReconRun(
        tenant_id=buyer.tenant_id,
        buyer_id=buyer_id,
        period_start=period_start,
        period_end=period_end,
        ledger_minutes=ledger_minutes,
        forwarded_minutes=forwarded_minutes,
        stripe_minutes=stripe_minutes,
        preview_usage_cents=preview_usage_cents,
        preview_total_cents=preview_total_cents,
        expected_cents=expected_cents,
        status=status,
        risk_score=risk_result["score"],
        risk_features=risk_result["features"],
    )
    db.add(run)
    db.flush()

    # Build evidence maps for AI
    seals_map = {}
    forwards_map = {}
    for s in db.query(Seal).filter(Seal.buyer_id == buyer_id, Seal.completed_at >= period_start, Seal.completed_at < period_end).all():
        seals_map[s.seal_id] = {"seal_id": s.seal_id, "minutes": float(s.minutes), "project": s.project}
    for f in active_forwards:
        forwards_map[f.identifier] = {"identifier": f.identifier, "value": float(f.value)}

    # Create findings
    finding_rows = []
    for fd in findings:
        finding = Finding(
            run_id=run.id,
            tenant_id=buyer.tenant_id,
            buyer_id=buyer_id,
            type=fd["type"],
            delta_minutes=fd["delta_minutes"],
            delta_cents=fd["delta_cents"],
            identifiers=fd["identifiers"],
            seal_ids=fd["seal_ids"],
            facts=fd["facts"],
            proposed_action=fd["proposed_action"],
            status="open",
        )
        db.add(finding)
        db.flush()
        finding_rows.append((finding, fd))

    # Wire AI role 1: explain each finding (non-fatal)
    try:
        from app.services.ai import explain_anomaly
        for finding, fd in finding_rows:
            ai_result = explain_anomaly(db, fd, seals_map, forwards_map)
            finding.ai_output = ai_result.get("output")
            finding.guardrail = ai_result.get("guardrail")
    except Exception:
        pass  # AI failure is non-fatal

    # Wire AI role 2: predict risk (non-fatal)
    try:
        from app.services.ai import predict_risk
        ai_risk = predict_risk(db, risk_result["features"], risk_result["score"], seals_map, forwards_map)
        run.risk_ai = ai_risk.get("output")
    except Exception:
        pass  # AI failure is non-fatal

    log_activity(db, "reconcile", f"Reconciliation: {status}, risk {risk_result['score']}",
                 tenant_id=buyer.tenant_id, buyer_id=buyer_id, ref=run.id)
    db.commit()

    return {
        "run_id": run.id,
        "status": status,
        "risk_score": risk_result["score"],
        "findings_count": len(findings),
    }
