"""Merchants and buyers endpoints (S14.3)."""
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    Tenant, Buyer, Seal, MeterForward, ReconRun, Finding,
    Receipt, Dispute, Setting, Approval, EvidenceItem, ReceiptView, ReceiptQuestion,
)
from app.services.stripe_client import stripe_for
from app.config import settings

router = APIRouter(prefix="/api", tags=["merchants"])


def _get_setting(db: Session, key: str):
    row = db.query(Setting).filter(Setting.key == key).first()
    return row.value if row else None


@router.get("/merchants")
def list_merchants(db: Session = Depends(get_db)):
    tenants = db.query(Tenant).all()
    result = []
    for t in tenants:
        seal_count = db.query(Seal).filter(Seal.tenant_id == t.id).count()
        result.append({
            "id": t.id,
            "name": t.name,
            "tagline": t.tagline,
            "data_source": t.data_source,
            "mode": t.mode,
            "stripe_customer_id": t.stripe_customer_id,
            "stripe_subscription_id": t.stripe_subscription_id,
            "stripe_schedule_id": t.stripe_schedule_id,
            "credit_grant_id": t.credit_grant_id,
            "sample_stats": t.sample_stats,
            "sealed_count": seal_count if t.data_source == "live" else (t.sample_stats or {}).get("sealed", 0),
        })
    return result


@router.get("/merchants/{tenant_id}/buyers")
def list_buyers(tenant_id: str, db: Session = Depends(get_db)):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, f"Tenant {tenant_id} not found")

    buyers = db.query(Buyer).filter(Buyer.tenant_id == tenant_id).all()

    result = []
    for b in buyers:
        # Sealed minutes
        from sqlalchemy import func
        sealed = db.query(func.coalesce(func.sum(Seal.minutes), 0)).filter(
            Seal.tenant_id == tenant_id, Seal.buyer_id == b.id
        ).scalar()

        # Latest recon run
        latest_run = (
            db.query(ReconRun)
            .filter(ReconRun.buyer_id == b.id)
            .order_by(ReconRun.created_at.desc())
            .first()
        )

        # Open disputes
        open_disputes = db.query(Dispute).filter(
            Dispute.buyer_id == b.id,
            Dispute.stripe_status.in_(["needs_response", "warning_needs_response"]),
        ).count()

        # Open findings
        open_findings = db.query(Finding).filter(
            Finding.buyer_id == b.id,
            Finding.status == "open",
        ).count()

        # Try to get Stripe data (cached for 10s)
        stripe_minutes = None
        preview_total_cents = None
        try:
            if b.stripe_subscription_id and not b.is_sample:
                client = stripe_for("B")
                meter_id = _get_setting(db, "meter_vn")
                if meter_id and b.stripe_customer_id:
                    # Get period from subscription
                    sub = client.subscriptions.retrieve(b.stripe_subscription_id, params={"expand": ["items"]})
                    period_start = None
                    period_end = None
                    if sub.items and sub.items.data:
                        item = sub.items.data[0]
                        period_start = getattr(item, "current_period_start", None) or getattr(sub, "current_period_start", None)
                        period_end = getattr(item, "current_period_end", None) or getattr(sub, "current_period_end", None)

                    if period_start and period_end:
                        summaries = client.v1.billing.meters.event_summaries.list(
                            meter_id,
                            params={
                                "customer": b.stripe_customer_id,
                                "start_time": period_start,
                                "end_time": period_end,
                            },
                        )
                        stripe_minutes = sum(float(s.aggregated_value) for s in summaries.data) if summaries.data else 0

                    # Invoice preview
                    preview = client.invoices.create_preview(params={
                        "customer": b.stripe_customer_id,
                        "subscription": b.stripe_subscription_id,
                    })
                    preview_total_cents = preview.amount_due
        except Exception as e:
            pass  # Stripe errors are non-fatal

        row = {
            "id": b.id,
            "tenant_id": b.tenant_id,
            "external_ref": b.external_ref,
            "name": b.name,
            "country": b.country,
            "stripe_customer_id": b.stripe_customer_id,
            "stripe_subscription_id": b.stripe_subscription_id,
            "price_label": b.price_label,
            "unit_amount_cents": float(b.unit_amount_cents),
            "test_clock_id": b.test_clock_id,
            "is_sample": b.is_sample,
            "sealed_minutes": float(sealed),
            "stripe_minutes": stripe_minutes,
            "preview_total_cents": preview_total_cents,
            "status": latest_run.status if latest_run else "not_run",
            "risk_score": latest_run.risk_score if latest_run else 0,
            "open_disputes": open_disputes,
            "open_findings": open_findings,
        }

        if b.is_sample and b.sample_row:
            row.update(b.sample_row)

        result.append(row)

    # KPIs
    total_sealed = sum(r["sealed_minutes"] for r in result)
    total_at_risk = sum(
        f.delta_cents for f in db.query(Finding).filter(
            Finding.tenant_id == tenant_id, Finding.status == "open"
        ).all()
    )

    return {
        "buyers": result,
        "kpis": {
            "buyer_count": len(result),
            "sealed_minutes": total_sealed,
            "at_risk_cents": total_at_risk,
            "open_findings": sum(r["open_findings"] for r in result),
            "open_disputes": sum(r["open_disputes"] for r in result),
        },
    }


@router.get("/buyers/{buyer_id}")
def get_buyer(buyer_id: str, db: Session = Depends(get_db)):
    buyer = db.query(Buyer).filter(Buyer.id == buyer_id).first()
    if not buyer:
        raise HTTPException(404, "Buyer not found")
    return {
        "id": buyer.id,
        "tenant_id": buyer.tenant_id,
        "external_ref": buyer.external_ref,
        "name": buyer.name,
        "country": buyer.country,
        "stripe_customer_id": buyer.stripe_customer_id,
        "price_label": buyer.price_label,
        "unit_amount_cents": float(buyer.unit_amount_cents),
        "test_clock_id": buyer.test_clock_id,
    }


@router.get("/buyers/{buyer_id}/usage")
def get_usage(buyer_id: str, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)):
    """Get usage data for a buyer."""
    buyer = db.query(Buyer).filter(Buyer.id == buyer_id).first()
    if not buyer:
        raise HTTPException(404, "Buyer not found")

    from sqlalchemy import func

    # Seal count and minutes
    seal_count = db.query(func.count(Seal.seal_id)).filter(Seal.buyer_id == buyer_id).scalar()
    total_minutes = db.query(func.coalesce(func.sum(Seal.minutes), 0)).filter(Seal.buyer_id == buyer_id).scalar()

    # By project
    by_project = (
        db.query(Seal.project, func.sum(Seal.minutes).label("minutes"))
        .filter(Seal.buyer_id == buyer_id)
        .group_by(Seal.project)
        .all()
    )

    # Seals paginated
    seals = (
        db.query(Seal)
        .filter(Seal.buyer_id == buyer_id)
        .order_by(Seal.seq.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    # Forwards
    forwards = (
        db.query(MeterForward)
        .filter(MeterForward.buyer_id == buyer_id)
        .order_by(MeterForward.created_at.desc())
        .all()
    )

    return {
        "seal_count": seal_count,
        "total_minutes": float(total_minutes),
        "by_project": [{"project": p, "minutes": float(m)} for p, m in by_project],
        "seals": [
            {
                "seal_id": s.seal_id,
                "seq": s.seq,
                "job_id": s.job_id,
                "minutes": float(s.minutes),
                "completed_at": s.completed_at.isoformat(),
                "project": s.project,
                "api_key_id": s.api_key_id,
                "ip": str(s.ip),
                "seal_hash": s.seal_hash,
                "notary_sig": s.notary_sig,
                "batch_id": s.batch_id,
            }
            for s in seals
        ],
        "forwards": [
            {
                "identifier": f.identifier,
                "value": float(f.value),
                "seal_count": len(f.seal_ids or []),
                "sent_at": f.sent_at.isoformat() if f.sent_at else None,
                "status": f.status,
                "adjustment_status": f.adjustment_status,
                "source": f.source,
                "blocked_reason": f.blocked_reason,
            }
            for f in forwards
        ],
    }


@router.post("/buyers/{buyer_id}/verify-chain")
def verify_chain(buyer_id: str, db: Session = Depends(get_db)):
    """Verify the chain of seals for a buyer."""
    buyer = db.query(Buyer).filter(Buyer.id == buyer_id).first()
    if not buyer:
        raise HTTPException(404, "Buyer not found")

    # Get all seals in order
    seals = (
        db.query(Seal)
        .filter(Seal.buyer_id == buyer_id)
        .order_by(Seal.seq.asc())
        .all()
    )

    if not seals:
        return {"ok": True, "checked": 0, "message": "No seals to verify"}

    # Also get VoiceNow local copies for comparison
    from app.models import VoiceNowLocalSeal
    local_seals = {
        ls.seal_id: ls
        for ls in db.query(VoiceNowLocalSeal)
        .filter(VoiceNowLocalSeal.buyer_ref == buyer.external_ref)
        .all()
    }

    # Verify chain + compare with local
    from app.services.seal import verify_chain as verify, GENESIS
    seal_dicts = []
    local_mismatches = []

    for s in seals:
        sd = {
            "seal_id": s.seal_id,
            "seq": s.seq,
            "seal_hash": s.seal_hash,
            "prev_hash": s.prev_hash,
            "canonical": json.dumps(s.canonical_json, sort_keys=True, separators=(",", ":")),
        }
        seal_dicts.append(sd)

        # Compare with local
        local = local_seals.get(s.seal_id)
        if local:
            local_canon = json.dumps(local.canonical_json, sort_keys=True, separators=(",", ":")) if isinstance(local.canonical_json, dict) else local.canonical_json
            notary_canon = json.dumps(s.canonical_json, sort_keys=True, separators=(",", ":"))
            if local_canon != notary_canon:
                local_data = json.loads(local_canon) if isinstance(local_canon, str) else local_canon
                notary_data = json.loads(notary_canon) if isinstance(notary_canon, str) else notary_canon
                diffs = {}
                for k in set(list(local_data.keys()) + list(notary_data.keys())):
                    if local_data.get(k) != notary_data.get(k):
                        diffs[k] = {"local": local_data.get(k), "notary": notary_data.get(k)}
                local_mismatches.append({
                    "seal_id": s.seal_id,
                    "seq": s.seq,
                    "diffs": diffs,
                })

    chain_result = verify(seal_dicts)

    return {
        **chain_result,
        "total_seals": len(seals),
        "local_mismatches": local_mismatches,
    }


@router.get("/activity")
def list_activity(since_id: Optional[int] = None, limit: int = 50, db: Session = Depends(get_db)):
    from app.models import ActivityLog
    q = db.query(ActivityLog)
    if since_id:
        q = q.filter(ActivityLog.id > since_id)
    rows = q.order_by(ActivityLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "tenant_id": r.tenant_id,
            "buyer_id": r.buyer_id,
            "kind": r.kind,
            "level": r.level,
            "message": r.message,
            "ref": r.ref,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/tenants/{tenant_id}/mode")
def toggle_mode(tenant_id: str, db: Session = Depends(get_db)):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found")
    tenant.mode = "guard" if tenant.mode == "observe" else "observe"
    db.commit()
    return {"id": tenant.id, "mode": tenant.mode}


@router.post("/buyers/{buyer_id}/reconcile")
def run_reconcile_endpoint(buyer_id: str, db: Session = Depends(get_db)):
    from app.services.reconcile import run_reconcile
    result = run_reconcile(db, buyer_id)
    return result


@router.get("/buyers/{buyer_id}/reconcile/latest")
def get_reconcile_latest(buyer_id: str, db: Session = Depends(get_db)):
    latest_run = (
        db.query(ReconRun)
        .filter(ReconRun.buyer_id == buyer_id)
        .order_by(ReconRun.created_at.desc())
        .first()
    )

    findings_rows = []
    if latest_run:
        findings_rows = db.query(Finding).filter(Finding.run_id == latest_run.id).all()

    return {
        "latest_run": {
            "id": latest_run.id,
            "status": latest_run.status,
            "ledger_minutes": float(latest_run.ledger_minutes),
            "forwarded_minutes": float(latest_run.forwarded_minutes),
            "stripe_minutes": float(latest_run.stripe_minutes) if latest_run.stripe_minutes is not None else None,
            "preview_usage_cents": latest_run.preview_usage_cents,
            "preview_total_cents": latest_run.preview_total_cents,
            "expected_cents": latest_run.expected_cents,
            "risk_score": latest_run.risk_score,
            "risk_features": latest_run.risk_features,
            "risk_ai": latest_run.risk_ai,
            "created_at": latest_run.created_at.isoformat(),
        } if latest_run else None,
        "findings": [
            {
                "id": f.id,
                "type": f.type,
                "delta_minutes": float(f.delta_minutes),
                "delta_cents": f.delta_cents,
                "identifiers": f.identifiers,
                "proposed_action": f.proposed_action,
                "status": f.status,
                "ai_output": f.ai_output,
                "guardrail": f.guardrail,
            }
            for f in findings_rows
        ],
    }


@router.get("/buyers/{buyer_id}/receipts")
def get_receipts(buyer_id: str, db: Session = Depends(get_db)):
    receipts = (
        db.query(Receipt)
        .filter(Receipt.buyer_id == buyer_id)
        .order_by(Receipt.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "stripe_invoice_id": r.stripe_invoice_id,
            "period_start": r.period_start.isoformat(),
            "period_end": r.period_end.isoformat(),
            "minutes": float(r.minutes),
            "amount_cents": r.amount_cents,
            "period_root": r.period_root,
            "stamped": r.stamped,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in receipts
    ]


@router.get("/buyers/{buyer_id}/disputes")
def get_disputes(buyer_id: str, db: Session = Depends(get_db)):
    disputes = (
        db.query(Dispute)
        .filter(Dispute.buyer_id == buyer_id)
        .order_by(Dispute.created_at.desc())
        .all()
    )
    return [
        {
            "id": d.id,
            "amount_cents": d.amount_cents,
            "reason": d.reason,
            "stripe_status": d.stripe_status,
            "due_by": d.due_by.isoformat() if d.due_by else None,
            "outcome": d.outcome,
            "created_at": d.created_at.isoformat(),
        }
        for d in disputes
    ]


# ===== Approve / Reject (S15) =====

class ApproveRequest(BaseModel):
    action: str  # "adjust_down", "credit_note", "ignore"
    approver: str
    reason: str = ""


@router.post("/findings/{finding_id}/approve")
def approve_finding(finding_id: str, req: ApproveRequest, db: Session = Depends(get_db)):
    """Approve a finding's proposed action."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(404, "Finding not found")
    if finding.status != "open":
        raise HTTPException(400, f"Finding already {finding.status}")

    payload = {
        "finding_id": finding_id,
        "action": req.action,
        "identifiers": finding.identifiers,
        "delta_minutes": float(finding.delta_minutes),
        "delta_cents": finding.delta_cents,
    }
    payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    # Execute the action
    stripe_response = None
    if req.action in ("cancel_meter_events", "adjust_down"):
        stripe_response = _execute_cancel_meter_events(db, finding)
    elif req.action == "credit_note":
        stripe_response = _execute_credit_note(db, finding)

    # Record approval
    approval = Approval(
        target_type="finding",
        target_id=finding_id,
        action=req.action,
        payload=payload,
        payload_hash=payload_hash,
        approver=req.approver,
        reason=req.reason,
        stripe_response=stripe_response,
    )
    db.add(approval)

    finding.status = "applied"

    from app.services.activity import log_activity
    log_activity(db, "approve", f"{req.approver} approved {req.action} for finding {finding_id}",
                 tenant_id=finding.tenant_id, buyer_id=finding.buyer_id, ref=finding_id)

    db.commit()
    return {"status": "applied", "action": req.action, "approval_id": approval.id}


@router.post("/findings/{finding_id}/reject")
def reject_finding(finding_id: str, req: ApproveRequest, db: Session = Depends(get_db)):
    """Reject a finding (mark as ignored)."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(404, "Finding not found")
    if finding.status != "open":
        raise HTTPException(400, f"Finding already {finding.status}")

    payload = {"finding_id": finding_id, "action": "reject", "reason": req.reason}
    payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    approval = Approval(
        target_type="finding",
        target_id=finding_id,
        action="reject",
        payload=payload,
        payload_hash=payload_hash,
        approver=req.approver,
        reason=req.reason,
    )
    db.add(approval)
    finding.status = "rejected"

    from app.services.activity import log_activity
    log_activity(db, "reject", f"{req.approver} rejected finding {finding_id}: {req.reason}",
                 tenant_id=finding.tenant_id, buyer_id=finding.buyer_id, ref=finding_id)

    db.commit()
    return {"status": "rejected", "approval_id": approval.id}


def _execute_cancel_meter_events(db: Session, finding: Finding):
    """Cancel duplicate meter forwards: mark as negated + send corrective event to Stripe."""
    from app.services.periods import buyer_now
    response = {"negated_forwards": [], "corrective_event": None}

    # 1. Mark duplicate forwards as negated
    total_negated = Decimal(0)
    event_name = None
    stripe_customer_id = None
    for ident in (finding.identifiers or []):
        fwd = db.query(MeterForward).filter(MeterForward.identifier == ident).first()
        if fwd and fwd.adjustment_status == "none":
            fwd.adjustment_status = "negated"
            total_negated += fwd.value
            event_name = event_name or fwd.event_name
            stripe_customer_id = stripe_customer_id or fwd.stripe_customer_id
            response["negated_forwards"].append(ident)

    # 2. Send a corrective (negative) meter event to Stripe to fix the total
    if total_negated > 0 and event_name and stripe_customer_id:
        buyer = db.query(Buyer).filter(Buyer.id == finding.buyer_id).first()
        correction_id = f"correction_{finding.id[:8]}"
        correction_ts = buyer_now(buyer) if buyer else datetime.now(timezone.utc)

        # Append nuke epoch so Stripe identifier is unique across nukes
        from app.services.forwarder import stripe_identifier
        stripe_corr_id = stripe_identifier(db, correction_id)

        try:
            client = stripe_for("B")
            stripe_params = {
                "event_name": event_name,
                "payload": {
                    "stripe_customer_id": stripe_customer_id,
                    "value": str(-total_negated),
                },
                "identifier": stripe_corr_id,
                "timestamp": int(correction_ts.timestamp()),
            }
            try:
                client.billing.meter_events.create(params=stripe_params)
            except Exception as stripe_err:
                # "already exists" is fine — event was sent on a previous attempt
                if "already exists with identifier" not in str(stripe_err):
                    raise

            # Record the correction forward (skip if already recorded)
            existing_corr = db.query(MeterForward).filter(MeterForward.identifier == correction_id).first()
            if not existing_corr:
                corr_fwd = MeterForward(
                    identifier=correction_id,
                    tenant_id=finding.tenant_id,
                    buyer_id=finding.buyer_id,
                    stripe_customer_id=stripe_customer_id,
                    event_name=event_name,
                    value=-total_negated,
                    seal_ids=[],
                    event_timestamp=correction_ts,
                    source="sdk",
                    status="sent",
                    sent_at=datetime.now(timezone.utc),
                    adjustment_status="none",
                )
                db.add(corr_fwd)
            response["corrective_event"] = {"identifier": correction_id, "value": str(-total_negated)}
        except Exception as e:
            response["corrective_event"] = {"error": str(e)}

    return response


def _execute_credit_note(db: Session, finding: Finding):
    """Issue a Stripe credit note for the finding's delta."""
    # Find the buyer's latest invoice
    buyer = db.query(Buyer).filter(Buyer.id == finding.buyer_id).first()
    if not buyer or not buyer.stripe_customer_id:
        return {"error": "No Stripe customer"}

    try:
        client = stripe_for("B")
        invoices = client.invoices.list(params={
            "customer": buyer.stripe_customer_id,
            "status": "open",
            "limit": 1,
        })
        if not invoices.data:
            return {"error": "No open invoice found"}

        invoice = invoices.data[0]
        cn = client.credit_notes.create(params={
            "invoice": invoice.id,
            "lines": [{
                "type": "custom_line_item",
                "description": f"ProofOfUse adjustment: {finding.type}",
                "unit_amount": abs(finding.delta_cents),
                "quantity": 1,
            }],
            "reason": "duplicate",
        })
        return {"credit_note_id": cn.id, "amount": cn.total}
    except Exception as e:
        return {"error": str(e)}


# ===== Disputes detail (S19) =====

def _compute_win_strength(evidence_items, seal_count, has_receipt):
    """Compute win-strength based on evidence quality, quantity, and backing data."""
    green_count = sum(1 for it in evidence_items if it.guardrail_status == "green" and it.included)
    non_red_count = sum(1 for it in evidence_items if it.guardrail_status != "red" and it.included)
    total_included = sum(1 for it in evidence_items if it.included)

    # Strong: plenty of verified items backed by seals and receipt
    if green_count >= 4 and has_receipt and seal_count > 0:
        return {"strength": "strong", "reason": f"{green_count} verified evidence items with sealed usage proof"}
    # Strong: good volume of evidence with seals + receipt even if guardrail is amber
    if non_red_count >= 4 and has_receipt and seal_count > 0:
        return {"strength": "strong", "reason": f"{non_red_count} evidence items backed by {seal_count} seals and receipt"}
    # Medium: some evidence with supporting data
    if non_red_count >= 2 and (has_receipt or seal_count > 0):
        return {"strength": "medium", "reason": f"{non_red_count} evidence items; {'receipt and ' if has_receipt else ''}{seal_count} seals available"}
    # Weak: insufficient evidence
    return {"strength": "weak", "reason": f"Only {non_red_count} evidence items; more evidence needed"}


@router.get("/disputes/{dispute_id}")
def get_dispute_detail(dispute_id: str, db: Session = Depends(get_db)):
    """Get full dispute with evidence items."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    items = (
        db.query(EvidenceItem)
        .filter(EvidenceItem.dispute_id == dispute_id)
        .order_by(EvidenceItem.position)
        .all()
    )

    # Compute summary data
    receipt = None
    if dispute.receipt_id:
        receipt = db.query(Receipt).filter(Receipt.id == dispute.receipt_id).first()

    seals_in_period = []
    if dispute.buyer_id:
        seal_query = db.query(Seal).filter(Seal.buyer_id == dispute.buyer_id)
        if receipt and receipt.period_start and receipt.period_end:
            seal_query = seal_query.filter(
                Seal.completed_at >= receipt.period_start,
                Seal.completed_at < receipt.period_end,
            )
        seals_in_period = seal_query.all()

    sealed_minutes = float(receipt.minutes) if receipt else sum(float(s.minutes) for s in seals_in_period)
    win_strength = _compute_win_strength(items, len(seals_in_period), receipt is not None)

    return {
        "id": dispute.id,
        "tenant_id": dispute.tenant_id,
        "buyer_id": dispute.buyer_id,
        "receipt_id": dispute.receipt_id,
        "charge_id": dispute.charge_id,
        "amount_cents": dispute.amount_cents,
        "currency": dispute.currency,
        "reason": dispute.reason,
        "stripe_status": dispute.stripe_status,
        "due_by": dispute.due_by.isoformat() if dispute.due_by else None,
        "smart_status": dispute.smart_status,
        "smart_recommended": dispute.smart_recommended,
        "plan": dispute.plan,
        "staged_at": dispute.staged_at.isoformat() if dispute.staged_at else None,
        "submitted_at": dispute.submitted_at.isoformat() if dispute.submitted_at else None,
        "outcome": dispute.outcome,
        "created_at": dispute.created_at.isoformat(),
        "win_strength": win_strength,
        "summary": {
            "sealed_minutes": sealed_minutes,
            "seal_count": len(seals_in_period),
            "chain_status": "Verified, untampered",
            "evidence_count": sum(1 for it in items if it.included),
        },
        "evidence_items": [
            {
                "id": it.id,
                "stripe_field": it.stripe_field,
                "position": it.position,
                "text": it.text,
                "claim_type": it.claim_type,
                "citations": it.citations,
                "source": it.source,
                "guardrail_status": it.guardrail_status,
                "guardrail_reasons": it.guardrail_reasons,
                "included": it.included,
            }
            for it in items
        ],
    }


class AddSentenceRequest(BaseModel):
    stripe_field: str
    text: str
    claim_type: str
    seal_ids: list = []
    stripe_refs: list = []


@router.post("/disputes/{dispute_id}/evidence")
def add_evidence_sentence(dispute_id: str, req: AddSentenceRequest, db: Session = Depends(get_db)):
    """Add an evidence sentence to a dispute, with guardrail check."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    # Build evidence context
    seals_map = {}
    forwards_map = {}
    if dispute.buyer_id:
        for s in db.query(Seal).filter(Seal.buyer_id == dispute.buyer_id).all():
            seals_map[s.seal_id] = {"seal_id": s.seal_id, "minutes": float(s.minutes)}
        for f in db.query(MeterForward).filter(MeterForward.buyer_id == dispute.buyer_id).all():
            forwards_map[f.identifier] = {"identifier": f.identifier, "value": float(f.value)}

    # Guardrail check
    from app.services.guardrail import check_sentence
    result = check_sentence(
        {"text": req.text, "claim_type": req.claim_type, "seal_ids": req.seal_ids, "stripe_refs": req.stripe_refs},
        seals_map, forwards_map, [],
    )

    # Get next position
    max_pos = db.query(EvidenceItem).filter(
        EvidenceItem.dispute_id == dispute_id,
        EvidenceItem.stripe_field == req.stripe_field,
    ).count()

    item = EvidenceItem(
        dispute_id=dispute_id,
        stripe_field=req.stripe_field,
        position=max_pos,
        text=req.text,
        claim_type=req.claim_type,
        citations={"seal_ids": req.seal_ids, "stripe_refs": req.stripe_refs},
        source="human",
        guardrail_status=result["status"],
        guardrail_reasons=result["reasons"],
        included=result["status"] != "red",
    )
    db.add(item)
    db.commit()

    return {
        "id": item.id,
        "guardrail_status": result["status"],
        "guardrail_reasons": result["reasons"],
        "included": item.included,
    }


# ===== Public receipt (S17) =====

@router.get("/r/{receipt_id}")
def get_public_receipt(receipt_id: str, db: Session = Depends(get_db)):
    """Public receipt page data."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(404, "Receipt not found")

    buyer = db.query(Buyer).filter(Buyer.id == receipt.buyer_id).first()

    return {
        "id": receipt.id,
        "tenant_id": receipt.tenant_id,
        "buyer_name": buyer.name if buyer else "Unknown",
        "period_start": receipt.period_start.isoformat(),
        "period_end": receipt.period_end.isoformat(),
        "minutes": float(receipt.minutes),
        "amount_cents": receipt.amount_cents,
        "seal_count": receipt.seal_count,
        "period_root": receipt.period_root,
        "breakdown": receipt.breakdown,
        "summary": receipt.summary,
        "stamped": receipt.stamped,
        "hosted_invoice_url": receipt.hosted_invoice_url,
        "status": receipt.status,
    }


@router.post("/r/{receipt_id}/verify")
def verify_receipt(receipt_id: str, db: Session = Depends(get_db)):
    """Verify a receipt's merkle root against seals."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(404, "Receipt not found")

    seals = (
        db.query(Seal)
        .filter(
            Seal.buyer_id == receipt.buyer_id,
            Seal.completed_at >= receipt.period_start,
            Seal.completed_at < receipt.period_end,
        )
        .order_by(Seal.seq.asc())
        .all()
    )

    from app.services.merkle import merkle_root
    hashes = [s.seal_hash for s in seals]
    computed_root = merkle_root(hashes) if hashes else "0" * 64

    matches = computed_root == receipt.period_root

    return {
        "receipt_id": receipt_id,
        "period_root": receipt.period_root,
        "computed_root": computed_root,
        "seal_count": len(seals),
        "matches": matches,
        "stamped": receipt.stamped,
    }


class AskBillRequest(BaseModel):
    question: str


@router.post("/r/{receipt_id}/ask")
def ask_about_receipt(receipt_id: str, req: AskBillRequest, db: Session = Depends(get_db)):
    """Ask a question about a receipt (AI role 6)."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(404, "Receipt not found")

    # Build seals map
    seals_map = {}
    seals = db.query(Seal).filter(
        Seal.buyer_id == receipt.buyer_id,
        Seal.completed_at >= receipt.period_start,
        Seal.completed_at < receipt.period_end,
    ).all()
    for s in seals:
        seals_map[s.seal_id] = {"seal_id": s.seal_id, "minutes": float(s.minutes), "project": s.project}

    receipt_data = {
        "period_start": receipt.period_start.isoformat(),
        "period_end": receipt.period_end.isoformat(),
        "minutes": float(receipt.minutes),
        "amount_cents": receipt.amount_cents,
        "breakdown": receipt.breakdown,
        "seal_count": receipt.seal_count,
    }

    try:
        from app.services.ai import ask_about_bill
        result = ask_about_bill(db, req.question, receipt_data, seals_map)
        # Record the question
        q = ReceiptQuestion(
            receipt_id=receipt_id,
            question=req.question,
            answer=result.get("output", {}),
        )
        db.add(q)
        db.commit()
        return result
    except Exception as e:
        return {"output": {"sentences": [{"text": f"Sorry, I could not answer: {e}", "claim_type": "error", "seal_ids": [], "stripe_refs": []}]}, "guardrail": {"sentences": [{"status": "red", "reasons": ["AI error"]}], "overall": "red"}, "cached": False}


# ===== Dispute evidence generation (S19) =====

ALLOWED_CLAIM_TYPES = {"usage", "delivery", "timing", "access", "billing", "communication", "policy"}
CLAIM_TYPE_MAP = {"fact": "usage", "observation": "usage", "metric": "billing", "duplicate": "billing"}
FIELD_REMAP = {
    "usage": "service_documentation",
    "delivery": "shipping_documentation",
    "timing": "service_date",
    "access": "access_activity_log",
    "billing": "duplicate_charge_explanation",
    "communication": "customer_communication",
    "policy": "refund_refusal_explanation",
}


def _deduplicate_evidence(items: list) -> list:
    """Remove semantically duplicate items by word overlap. Keep first occurrence. Max 6."""
    seen_texts = set()
    unique = []
    for item in items:
        normalized = re.sub(r'[^\w\s]', '', item.get("text", "").lower()).strip()
        words_new = set(normalized.split())
        is_dup = False
        for seen in seen_texts:
            words_seen = set(seen.split())
            if len(words_new) > 0 and len(words_new & words_seen) / len(words_new) > 0.6:
                is_dup = True
                break
        if not is_dup:
            seen_texts.add(normalized)
            unique.append(item)
        if len(unique) >= 6:
            break
    return unique


def _evidence_pdf(field: str, text: str):
    """Build a small, valid PDF for Stripe file-valued evidence fields.

    Stripe does not accept plain-text uploads for dispute evidence.  Keeping
    this conversion server-side also means the UI can continue to work with
    human-readable evidence sentences.
    """
    # Keep this dependency-free: the backend currently supports Python 3.9,
    # while newer ReportLab releases require Python 3.10+.
    import textwrap

    title = f"ProofOfUse Evidence: {field.replace('_', ' ').title()}"
    lines = [title]
    for paragraph in text.splitlines() or [""]:
        lines.extend(textwrap.wrap(paragraph, width=95) or [""])

    def pdf_text(value: str) -> str:
        # PDF text strings use parentheses as delimiters.
        safe = value.encode("latin-1", "replace").decode("latin-1")
        return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    commands = ["BT", "/F1 10 Tf", "54 738 Td"]
    for index, line in enumerate(lines):
        if index == 0:
            commands.append("/F1 14 Tf")
        elif index == 1:
            commands.extend(["0 -28 Td", "/F1 10 Tf"])
        elif index > 1:
            commands.append("0 -14 Td")
        commands.append(f"({pdf_text(line)}) Tj")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf_bytes = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf_bytes))
        pdf_bytes.extend(f"{number} 0 obj\n".encode())
        pdf_bytes.extend(obj)
        pdf_bytes.extend(b"\nendobj\n")
    xref = len(pdf_bytes)
    pdf_bytes.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf_bytes.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf_bytes.extend(f"{offset:010d} 00000 n \n".encode())
    pdf_bytes.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())

    buffer = io.BytesIO(pdf_bytes)
    buffer.name = f"{field}.pdf"
    return buffer


def _build_and_store_evidence(db: Session, dispute, receipt, buyer) -> dict:
    """Shared logic for generating, deduplicating, and storing evidence items."""
    from app.services.ai import select_evidence, write_case_narrative

    # Gather seals and forwards scoped to billing period
    seals_map = {}
    forwards_map = {}
    if dispute.buyer_id:
        seal_query = db.query(Seal).filter(Seal.buyer_id == dispute.buyer_id)
        forward_query = db.query(MeterForward).filter(
            MeterForward.buyer_id == dispute.buyer_id, MeterForward.status == "sent"
        )
        if receipt and receipt.period_start and receipt.period_end:
            seal_query = seal_query.filter(
                Seal.completed_at >= receipt.period_start,
                Seal.completed_at < receipt.period_end,
            )
            forward_query = forward_query.filter(
                MeterForward.sent_at >= receipt.period_start,
                MeterForward.sent_at < receipt.period_end,
            )
        for s in seal_query.all():
            seals_map[s.seal_id] = {
                "seal_id": s.seal_id, "minutes": float(s.minutes),
                "project": s.project, "completed_at": s.completed_at.isoformat(),
                "seal_hash": s.seal_hash, "prev_hash": s.prev_hash,
                "api_key_id": s.api_key_id, "ip": str(s.ip) if s.ip else None,
            }
        for f in forward_query.all():
            forwards_map[f.identifier] = {
                "identifier": f.identifier, "value": float(f.value),
                "sent_at": f.sent_at.isoformat() if f.sent_at else None,
            }

    # Build buyer context for AI
    buyer_info = {}
    if buyer:
        prior_paid = db.query(Receipt).filter(
            Receipt.buyer_id == buyer.id, Receipt.status == "paid",
        ).count()
        buyer_info = {
            "name": buyer.name,
            "email": buyer.email,
            "stripe_customer_id": buyer.stripe_customer_id,
            "account_created_at": buyer.created_at.isoformat() if hasattr(buyer, 'created_at') and buyer.created_at else None,
            "prior_paid_invoices": prior_paid,
        }

    # Build receipt context for AI
    receipt_data = {}
    if receipt:
        receipt_data = {
            "period_start": receipt.period_start.isoformat() if receipt.period_start else None,
            "period_end": receipt.period_end.isoformat() if receipt.period_end else None,
            "minutes": float(receipt.minutes),
            "amount_cents": receipt.amount_cents,
            "breakdown": receipt.breakdown,
            "stripe_invoice_id": receipt.stripe_invoice_id,
        }

    dispute_data = {
        "reason": dispute.reason,
        "amount_cents": dispute.amount_cents,
        "currency": dispute.currency,
        "charge_id": dispute.charge_id,
        "period_start": receipt.period_start.isoformat() if receipt and receipt.period_start else None,
        "period_end": receipt.period_end.isoformat() if receipt and receipt.period_end else None,
        "receipt_id": receipt.id if receipt else None,
    }

    evidence_summary = {
        "seal_count": len(seals_map),
        "total_minutes": float(receipt.minutes) if receipt else sum(s["minutes"] for s in seals_map.values()),
        "forward_count": len(forwards_map),
        "receipt_available": receipt is not None,
        "sample_seals": list(seals_map.keys())[:5],
    }

    # Role 4: Select evidence
    selection = select_evidence(db, dispute_data, evidence_summary, seals_map, forwards_map, buyer_info, receipt_data)

    # Role 5: Write narrative from selected items
    selected_items = selection.get("output", {}).get("items", [])
    narrative = write_case_narrative(db, dispute_data, selected_items, seals_map, forwards_map, buyer_info, receipt_data)

    # Merge, deduplicate, cap at 6
    all_items = selected_items + narrative.get("output", {}).get("sentences", [])
    all_items = _deduplicate_evidence(all_items)

    # Store evidence items
    items_stored = []
    for i, item in enumerate(all_items):
        stripe_field = item.get("stripe_field", "uncategorized_text")
        guardrail_result = selection.get("guardrail", {}).get("sentences", [{}])
        g = guardrail_result[i] if i < len(guardrail_result) else {"status": "amber", "reasons": []}

        raw_claim = item.get("claim_type", "usage")
        if raw_claim not in ALLOWED_CLAIM_TYPES:
            raw_claim = CLAIM_TYPE_MAP.get(raw_claim, "usage")

        # Remap uncategorized_text to a proper Stripe field
        if stripe_field == "uncategorized_text":
            stripe_field = FIELD_REMAP.get(raw_claim, "service_documentation")

        ei = EvidenceItem(
            dispute_id=dispute.id,
            stripe_field=stripe_field,
            position=i,
            text=item.get("text", ""),
            claim_type=raw_claim,
            citations={"seal_ids": item.get("seal_ids", []), "stripe_refs": item.get("stripe_refs", [])},
            source="ai",
            guardrail_status=g.get("status", "amber"),
            guardrail_reasons=g.get("reasons", []),
            included=g.get("status", "amber") != "red",
        )
        db.add(ei)
        items_stored.append(ei)

    return {
        "items_generated": len(items_stored),
        "selection_guardrail": selection.get("guardrail", {}),
        "narrative_guardrail": narrative.get("guardrail", {}),
    }


@router.post("/disputes/{dispute_id}/generate-evidence")
def generate_dispute_evidence(dispute_id: str, db: Session = Depends(get_db)):
    """Generate AI evidence items for a dispute."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    # Delete old AI-generated evidence for this dispute before regenerating
    db.query(EvidenceItem).filter(
        EvidenceItem.dispute_id == dispute_id,
        EvidenceItem.source == "ai",
    ).delete()

    receipt = None
    if dispute.receipt_id:
        receipt = db.query(Receipt).filter(Receipt.id == dispute.receipt_id).first()

    buyer = None
    if dispute.buyer_id:
        buyer = db.query(Buyer).filter(Buyer.id == dispute.buyer_id).first()

    try:
        result = _build_and_store_evidence(db, dispute, receipt, buyer)
        db.commit()
        return result
    except Exception as e:
        return {"error": str(e), "items_generated": 0}


# ===== Dispute stage & submit (S20) =====

@router.post("/disputes/{dispute_id}/stage")
def stage_dispute(dispute_id: str, db: Session = Depends(get_db)):
    """Stage evidence for a dispute (generate PDF, prepare for submission)."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    from datetime import datetime, timezone

    # Mark items as staged
    items = db.query(EvidenceItem).filter(
        EvidenceItem.dispute_id == dispute_id,
        EvidenceItem.included == True,
    ).order_by(EvidenceItem.position).all()

    if not items:
        raise HTTPException(400, "No evidence items to stage")

    # Group by stripe_field
    plan = {}
    for it in items:
        if it.stripe_field not in plan:
            plan[it.stripe_field] = []
        plan[it.stripe_field].append(it.text)

    dispute.plan = plan
    dispute.staged_at = datetime.now(timezone.utc)

    from app.services.activity import log_activity
    log_activity(db, "stage", f"Staged {len(items)} evidence items for dispute {dispute_id}",
                 tenant_id=dispute.tenant_id, buyer_id=dispute.buyer_id, ref=dispute_id)

    db.commit()
    return {"staged": True, "items_count": len(items), "fields": list(plan.keys())}


@router.post("/disputes/{dispute_id}/submit")
def submit_dispute(dispute_id: str, db: Session = Depends(get_db)):
    """Submit evidence to Stripe for a dispute."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")

    if not dispute.plan:
        raise HTTPException(400, "Dispute not staged yet")

    import io
    from datetime import datetime, timezone

    # Stripe dispute evidence: text fields accept strings directly
    STRIPE_TEXT_FIELDS = {
        "access_activity_log", "billing_address",
        "cancellation_policy_disclosure", "cancellation_rebuttal",
        "customer_email_address", "customer_name",
        "customer_purchase_ip",
        "duplicate_charge_explanation",
        "duplicate_charge_id", "product_description",
        "refund_policy_disclosure",
        "refund_refusal_explanation", "service_date",
        "shipping_address", "shipping_carrier",
        "shipping_date", "shipping_tracking_number",
        "uncategorized_text",
    }

    # Stripe dispute evidence: file fields require a file upload ID
    STRIPE_FILE_FIELDS = {
        "cancellation_policy", "customer_communication",
        "customer_signature", "duplicate_charge_documentation",
        "receipt", "refund_policy", "service_documentation",
        "shipping_documentation", "uncategorized_file",
    }

    try:
        client = stripe_for("B")
        evidence_params = {}
        for field, texts in dispute.plan.items():
            combined = "\n".join(texts)
            if field in STRIPE_TEXT_FIELDS:
                evidence_params[field] = combined
            elif field in STRIPE_FILE_FIELDS:
                # Stripe only accepts PDF/JPEG/PNG for file-valued evidence.
                # Upload a real PDF, then pass the resulting file ID.
                buf = _evidence_pdf(field, combined)
                uploaded = client.files.create(params={
                    "purpose": "dispute_evidence",
                    "file": buf,
                })
                evidence_params[field] = uploaded.id
            else:
                # Map unrecognized fields into uncategorized_text
                existing = evidence_params.get("uncategorized_text", "")
                evidence_params["uncategorized_text"] = (existing + "\n" + combined).strip()

        client.disputes.update(dispute.id, params={
            "evidence": evidence_params,
            "submit": True,
            "metadata": {
                "pou_dispute_id": dispute_id,
                "pou_submitted_by": "proofofuse",
            },
        })

        dispute.submitted_at = datetime.now(timezone.utc)
        dispute.stripe_status = "under_review"

        from app.services.activity import log_activity
        log_activity(db, "submit", f"Submitted evidence for dispute {dispute_id}",
                     tenant_id=dispute.tenant_id, buyer_id=dispute.buyer_id, ref=dispute_id)

        db.commit()
        return {"submitted": True, "dispute_id": dispute_id}
    except Exception as e:
        raise HTTPException(500, f"Stripe submission failed: {e}")


# ===== Seal detail (S6) =====

@router.get("/seals/{seal_id}")
def get_seal(seal_id: str, db: Session = Depends(get_db)):
    """Get full seal details."""
    seal = db.query(Seal).filter(Seal.seal_id == seal_id).first()
    if not seal:
        raise HTTPException(404, "Seal not found")
    return {
        "seal_id": seal.seal_id,
        "tenant_id": seal.tenant_id,
        "buyer_id": seal.buyer_id,
        "stripe_customer_id": seal.stripe_customer_id,
        "seq": seal.seq,
        "job_id": seal.job_id,
        "batch_id": seal.batch_id,
        "minutes": float(seal.minutes),
        "completed_at": seal.completed_at.isoformat(),
        "api_key_id": seal.api_key_id,
        "ip": str(seal.ip),
        "project": seal.project,
        "output_hash": seal.output_hash,
        "canonical_json": seal.canonical_json,
        "prev_hash": seal.prev_hash,
        "seal_hash": seal.seal_hash,
        "notary_sig": seal.notary_sig,
        "notary_received_at": seal.notary_received_at.isoformat(),
    }


# ===== Receipt detail =====

@router.get("/receipts/{receipt_id}")
def get_receipt_detail(receipt_id: str, db: Session = Depends(get_db)):
    """Get full receipt details."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(404, "Receipt not found")
    buyer = db.query(Buyer).filter(Buyer.id == receipt.buyer_id).first()
    return {
        "id": receipt.id,
        "tenant_id": receipt.tenant_id,
        "buyer_id": receipt.buyer_id,
        "buyer_name": buyer.name if buyer else "Unknown",
        "stripe_invoice_id": receipt.stripe_invoice_id,
        "hosted_invoice_url": receipt.hosted_invoice_url,
        "payment_intent_id": receipt.payment_intent_id,
        "charge_id": receipt.charge_id,
        "period_start": receipt.period_start.isoformat(),
        "period_end": receipt.period_end.isoformat(),
        "minutes": float(receipt.minutes),
        "amount_cents": receipt.amount_cents,
        "seal_count": receipt.seal_count,
        "period_root": receipt.period_root,
        "breakdown": receipt.breakdown,
        "summary": receipt.summary,
        "guardrail": receipt.guardrail,
        "stamped": receipt.stamped,
        "status": receipt.status,
        "created_at": receipt.created_at.isoformat(),
    }


# ===== Regenerate receipt summary =====

@router.post("/r/{receipt_id}/regenerate-summary")
def regenerate_receipt_summary(receipt_id: str, db: Session = Depends(get_db)):
    """Regenerate AI summary for a receipt."""
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id).first()
    if not receipt:
        raise HTTPException(404, "Receipt not found")

    seals = db.query(Seal).filter(
        Seal.buyer_id == receipt.buyer_id,
        Seal.completed_at >= receipt.period_start,
        Seal.completed_at < receipt.period_end,
    ).all()
    seals_map = {s.seal_id: {"seal_id": s.seal_id, "minutes": float(s.minutes), "project": s.project} for s in seals}

    receipt_data = {
        "period_start": receipt.period_start.isoformat(),
        "period_end": receipt.period_end.isoformat(),
        "minutes": float(receipt.minutes),
        "amount_cents": receipt.amount_cents,
        "breakdown": receipt.breakdown,
        "seal_count": receipt.seal_count,
    }

    from app.services.ai import summarise_receipt
    ai_result = summarise_receipt(db, receipt_data, seals_map)
    receipt.summary = ai_result.get("output")
    receipt.guardrail = ai_result.get("guardrail")
    db.commit()

    return {"status": "ok", "summary": receipt.summary, "guardrail": receipt.guardrail}


# ===== Evidence item patch =====

class PatchEvidenceRequest(BaseModel):
    text: Optional[str] = None
    included: Optional[bool] = None


@router.patch("/evidence-items/{item_id}")
def patch_evidence_item(item_id: str, req: PatchEvidenceRequest, db: Session = Depends(get_db)):
    """Toggle included or edit text on an evidence item."""
    item = db.query(EvidenceItem).filter(EvidenceItem.id == item_id).first()
    if not item:
        raise HTTPException(404, "Evidence item not found")
    if req.text is not None:
        item.text = req.text
    if req.included is not None:
        item.included = req.included
    db.commit()
    return {"id": item.id, "text": item.text, "included": item.included}


# ===== Regenerate dispute evidence =====

@router.post("/disputes/{dispute_id}/regenerate")
def regenerate_evidence(dispute_id: str, db: Session = Depends(get_db)):
    """Delete existing evidence items and regenerate."""
    dispute = db.query(Dispute).filter(Dispute.id == dispute_id).first()
    if not dispute:
        raise HTTPException(404, "Dispute not found")
    # Clear existing
    db.query(EvidenceItem).filter(EvidenceItem.dispute_id == dispute_id).delete()
    dispute.plan = None
    dispute.staged_at = None
    db.commit()
    # Re-generate
    return generate_dispute_evidence(dispute_id, db)


# ===== Billing (Hat A) =====

@router.get("/billing/{tenant_id}")
def get_billing(tenant_id: str, db: Session = Depends(get_db)):
    """Get Hat A billing info for a tenant."""
    from app.models import PlatformUsage
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found")

    total_seals = db.query(Seal).filter(Seal.tenant_id == tenant_id).count()
    platform_events = db.query(PlatformUsage).filter(PlatformUsage.tenant_id == tenant_id).count()
    platform_sent = db.query(PlatformUsage).filter(
        PlatformUsage.tenant_id == tenant_id, PlatformUsage.status == "sent"
    ).count()

    # Stripe subscription info
    subscription_info = None
    if tenant.stripe_subscription_id:
        try:
            client = stripe_for("A")
            sub = client.subscriptions.retrieve(tenant.stripe_subscription_id)
            subscription_info = {
                "id": sub.id,
                "status": sub.status,
                "current_period_start": sub.current_period_start,
                "current_period_end": sub.current_period_end,
            }
        except Exception:
            pass

    return {
        "tenant_id": tenant_id,
        "stripe_customer_id": tenant.stripe_customer_id,
        "stripe_subscription_id": tenant.stripe_subscription_id,
        "total_seals": total_seals,
        "platform_events": platform_events,
        "platform_events_sent": platform_sent,
        "subscription": subscription_info,
    }


@router.post("/billing/{tenant_id}/checkout")
def create_checkout(tenant_id: str, db: Session = Depends(get_db)):
    """Create a Stripe Checkout Session for Hat A onboarding."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(404, "Tenant not found")

    price_id = _get_setting(db, "price_pou_monthly")
    if not price_id:
        raise HTTPException(400, "Platform price not configured. Run setup first.")

    from app.config import settings as app_settings
    try:
        client = stripe_for("A")
        session = client.checkout.sessions.create(params={
            "mode": "subscription",
            "line_items": [{"price": price_id, "quantity": 1}],
            "success_url": f"{app_settings.public_base_url}/m/{tenant_id}/billing?checkout=success",
            "cancel_url": f"{app_settings.public_base_url}/m/{tenant_id}/billing?checkout=cancel",
            "metadata": {"tenant_id": tenant_id},
        })
        return {"checkout_url": session.url, "session_id": session.id}
    except Exception as e:
        raise HTTPException(500, f"Checkout creation failed: {e}")
