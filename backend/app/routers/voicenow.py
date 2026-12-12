"""VoiceNow fake app endpoints (S7.2)."""
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Buyer, VoiceNowJob, VoiceNowLocalSeal, Seal, MeterForward
from app.config import settings

router = APIRouter(prefix="/api/voicenow", tags=["voicenow"])


class RunJobRequest(BaseModel):
    buyer_ref: str
    minutes: float
    project: str = "support-assist"
    filename: str = "recording.mp3"


class RunBatchRequest(BaseModel):
    buyer_ref: str
    count: int
    minutes: float
    project: str = "support-assist"
    batch_id: Optional[str] = None
    api_key_id: str = "key_a91"
    ip: str = "203.0.113.24"


class RetryBugRequest(BaseModel):
    batch_id: str


class TamperRequest(BaseModel):
    seal_id: str
    minutes: float


@router.get("/buyers")
def list_buyers(db: Session = Depends(get_db)):
    buyers = db.query(Buyer).filter(Buyer.tenant_id == "voicenow", Buyer.is_sample == False).all()
    return [{"ref": b.external_ref, "name": b.name, "stripe_customer_id": b.stripe_customer_id} for b in buyers]


@router.post("/jobs")
def run_job(req: RunJobRequest, db: Session = Depends(get_db)):
    """Run a single transcription job."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "voicenow", Buyer.external_ref == req.buyer_ref).first()
    if not buyer:
        raise HTTPException(404, f"Buyer {req.buyer_ref} not found")

    job_id = f"job_{req.buyer_ref}_{uuid.uuid4().hex[:8]}"
    # Use test-clock time for test-clock buyers so timestamps fall within billing period
    from app.services.periods import buyer_now
    now = buyer_now(buyer) if buyer.test_clock_id else datetime.now(timezone.utc)

    job = VoiceNowJob(
        id=job_id,
        buyer_ref=req.buyer_ref,
        stripe_customer_id=buyer.stripe_customer_id,
        filename=req.filename,
        minutes=Decimal(str(req.minutes)),
        project=req.project,
        batch_id=None,
        status="completed",
        created_at=now,
        completed_at=now,
    )
    db.add(job)
    db.flush()

    # Seal via SDK (inline for hackathon — normally this is an HTTP call)
    from proofofuse_sdk.client import ProofOfUseClient, VoiceNowLocalStore
    local_store = VoiceNowLocalStore(db)
    pou_client = ProofOfUseClient(
        base_url=settings.internal_api_url,
        sdk_key=settings.pou_sdk_key,
        tenant_id="voicenow",
        local_store=local_store,
    )

    seal_result = pou_client.seal_job(
        buyer_ref=req.buyer_ref,
        stripe_customer_id=buyer.stripe_customer_id,
        job={
            "id": job_id,
            "minutes": req.minutes,
            "completed_at": now,
            "api_key_id": "key_a91",
            "ip": "203.0.113.24",
            "project": req.project,
        },
    )

    # Forward usage
    fwd_id = f"fwd_{seal_result.seal_id}"
    fwd_result = pou_client.report_usage(
        identifier=fwd_id,
        stripe_customer_id=buyer.stripe_customer_id,
        buyer_ref=req.buyer_ref,
        value=str(req.minutes),
        seal_ids=[seal_result.seal_id],
        timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    db.commit()

    return {
        "job_id": job_id,
        "seal_id": seal_result.seal_id,
        "seal_hash": seal_result.seal_hash,
        "forward": fwd_id,
        "forward_status": fwd_result.status,
        "status": "completed",
    }


@router.post("/batches")
def run_batch(req: RunBatchRequest, db: Session = Depends(get_db)):
    """Run a batch of jobs — used for seeding."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "voicenow", Buyer.external_ref == req.buyer_ref).first()
    if not buyer:
        raise HTTPException(404, f"Buyer {req.buyer_ref} not found")

    batch_id = req.batch_id or f"b_{uuid.uuid4().hex[:4]}"
    # Use test-clock time for test-clock buyers so timestamps fall within billing period
    from app.services.periods import buyer_now
    now = buyer_now(buyer) if buyer.test_clock_id else datetime.now(timezone.utc)
    jobs_data = []
    seal_ids = []
    total_minutes = Decimal(0)

    from proofofuse_sdk.client import ProofOfUseClient, VoiceNowLocalStore
    local_store = VoiceNowLocalStore(db)
    pou_client = ProofOfUseClient(
        base_url=settings.internal_api_url,
        sdk_key=settings.pou_sdk_key,
        tenant_id="voicenow",
        local_store=local_store,
    )

    # Create jobs in chunks to manage memory
    chunk_size = 100
    for start in range(0, req.count, chunk_size):
        end = min(start + chunk_size, req.count)
        chunk_jobs = []

        for i in range(start, end):
            job_id = f"job_{req.buyer_ref}_{batch_id}_{i:04d}"
            job = VoiceNowJob(
                id=job_id,
                buyer_ref=req.buyer_ref,
                stripe_customer_id=buyer.stripe_customer_id,
                filename=f"audio-{batch_id}-{i:04d}.mp3",
                minutes=Decimal(str(req.minutes)),
                project=req.project,
                batch_id=batch_id,
                status="completed",
                created_at=now,
                completed_at=now,
            )
            db.add(job)

            chunk_jobs.append({
                "id": job_id,
                "batch_id": batch_id,
                "minutes": req.minutes,
                "completed_at": now,
                "api_key_id": req.api_key_id,
                "ip": req.ip,
                "project": req.project,
            })

        db.flush()

        # Seal chunk
        seal_results = pou_client.seal_jobs(
            buyer_ref=req.buyer_ref,
            stripe_customer_id=buyer.stripe_customer_id,
            jobs=chunk_jobs,
        )
        for sr in seal_results:
            seal_ids.append(sr.seal_id)
        total_minutes += Decimal(str(req.minutes)) * len(chunk_jobs)

    # Forward usage as one meter event
    fwd_id = f"fwd_{batch_id}"
    fwd_result = pou_client.report_usage(
        identifier=fwd_id,
        stripe_customer_id=buyer.stripe_customer_id,
        buyer_ref=req.buyer_ref,
        value=str(total_minutes),
        seal_ids=seal_ids,
        timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    db.commit()

    return {
        "batch_id": batch_id,
        "count": req.count,
        "total_minutes": str(total_minutes),
        "seal_count": len(seal_ids),
        "forward": fwd_id,
        "forward_status": fwd_result.status,
    }


@router.get("/jobs")
def list_jobs(buyer_ref: str, limit: int = 50, db: Session = Depends(get_db)):
    jobs = (
        db.query(VoiceNowJob)
        .filter(VoiceNowJob.buyer_ref == buyer_ref)
        .order_by(VoiceNowJob.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": j.id,
            "filename": j.filename,
            "minutes": float(j.minutes),
            "project": j.project,
            "status": j.status,
            "batch_id": j.batch_id,
            "completed_at": j.completed_at.isoformat() if j.completed_at else None,
        }
        for j in jobs
    ]


@router.post("/admin/retry-bug")
def retry_bug(req: RetryBugRequest, db: Session = Depends(get_db)):
    """Simulate a retry bug: re-send a batch under a new identifier."""
    # Find the original forward
    original = db.query(MeterForward).filter(MeterForward.identifier == f"fwd_{req.batch_id}").first()
    if not original:
        raise HTTPException(404, f"Forward for batch {req.batch_id} not found")

    # Unique identifier per retry attempt (allows firing multiple times)
    existing_retries = db.query(MeterForward).filter(
        MeterForward.identifier.like(f"fwd_{req.batch_id}_retry%")
    ).count()
    retry_num = existing_retries + 1
    retry_id = f"fwd_{req.batch_id}_retry{retry_num}"

    buyer = db.query(Buyer).filter(Buyer.id == original.buyer_id).first()

    # Use the buyer's clock time (buyer_now) so the duplicate falls
    # within the billing period AND is accepted by Stripe's test clock.
    from app.services.periods import buyer_now
    ts_now = buyer_now(buyer)
    retry_ts = ts_now.strftime("%Y-%m-%dT%H:%M:%SZ")

    from app.services.forwarder import forward_usage, DoubleClaimError
    try:
        result = forward_usage(
            db=db,
            tenant_id=original.tenant_id,
            buyer_ref=buyer.external_ref,
            stripe_customer_id=original.stripe_customer_id,
            identifier=retry_id,
            value=str(original.value),
            seal_ids=original.seal_ids,
            timestamp=retry_ts,
            source="retry_bug",
            include_stripe_timestamp=True,
        )
        return {"identifier": retry_id, "status": result["status"], "mode": result["mode"]}
    except DoubleClaimError as e:
        return {"identifier": retry_id, "status": "blocked", "reason": str(e)}


@router.post("/admin/tamper")
def tamper(req: TamperRequest, db: Session = Depends(get_db)):
    """Tamper with VoiceNow's local copy of a seal."""
    local = db.query(VoiceNowLocalSeal).filter(VoiceNowLocalSeal.seal_id == req.seal_id).first()
    if not local:
        raise HTTPException(404, f"Local seal {req.seal_id} not found")

    if local.tampered_original:
        return {"status": "already_tampered", "seal_id": req.seal_id}

    # Save original
    original = json.loads(local.canonical_json) if isinstance(local.canonical_json, str) else dict(local.canonical_json)
    local.tampered_original = original

    # Tamper: change minutes
    tampered = dict(original)
    tampered["minutes"] = f"{Decimal(str(req.minutes)):.3f}"
    local.canonical_json = tampered

    db.commit()
    return {"status": "tampered", "seal_id": req.seal_id, "original_minutes": original.get("minutes"), "tampered_minutes": tampered["minutes"]}


@router.post("/admin/untamper")
def untamper(seal_id: str, db: Session = Depends(get_db)):
    """Undo tamper."""
    local = db.query(VoiceNowLocalSeal).filter(VoiceNowLocalSeal.seal_id == seal_id).first()
    if not local or not local.tampered_original:
        raise HTTPException(404, "Not tampered")

    local.canonical_json = local.tampered_original
    local.tampered_original = None
    db.commit()
    return {"status": "restored", "seal_id": seal_id}
