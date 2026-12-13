"""SDK endpoints — called by the ProofOfUse SDK only."""
import hashlib
import json as _json
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.config import settings
from app.models import Tenant, Buyer, Seal
from app.services.seal import canonical, seal_hash as compute_seal_hash
from app.services.notary import notary_sig
from app.services.activity import log_activity

router = APIRouter(prefix="/api/sdk", tags=["sdk"])


def verify_sdk_key(x_pou_key: Optional[str] = Header(None)):
    if not x_pou_key or x_pou_key != settings.pou_sdk_key:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHORIZED", "message": "Invalid SDK key"})


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class SealInput(BaseModel):
    seal_id: str
    seq: int
    job_id: str
    batch_id: Optional[str] = None
    tokens: str
    model: str
    input_tokens: int
    output_tokens: int
    tool_calls: int
    completed_at: str
    api_key_id: str
    ip: str
    project: str
    output_hash: str
    prev_hash: str
    seal_hash: str
    canonical: str


class SealsRequest(BaseModel):
    tenant_id: str
    buyer_ref: str
    stripe_customer_id: str
    seals: List[SealInput]


class MeterEventRequest(BaseModel):
    tenant_id: str
    buyer_ref: str
    stripe_customer_id: str
    identifier: str
    value: str
    seal_ids: List[str]
    timestamp: str
    source: str = "sdk"


# ---------------------------------------------------------------------------
# POST /api/sdk/seals
# ---------------------------------------------------------------------------

@router.post("/seals", status_code=201, dependencies=[Depends(verify_sdk_key)])
def notarise_seals(req: SealsRequest, db: Session = Depends(get_db)):
    # Validate tenant and buyer
    tenant = db.query(Tenant).filter(Tenant.id == req.tenant_id).first()
    if not tenant:
        raise HTTPException(404, {"code": "TENANT_NOT_FOUND", "message": f"Tenant {req.tenant_id} not found"})

    buyer = (
        db.query(Buyer)
        .filter(Buyer.tenant_id == req.tenant_id, Buyer.external_ref == req.buyer_ref)
        .first()
    )
    if not buyer:
        raise HTTPException(404, {"code": "BUYER_NOT_FOUND", "message": f"Buyer {req.buyer_ref} not found"})

    if buyer.stripe_customer_id != req.stripe_customer_id:
        raise HTTPException(422, {"code": "CUSTOMER_MISMATCH", "message": "stripe_customer_id does not match buyer"})

    # Get the last seal for this buyer
    last_seal = (
        db.query(Seal)
        .filter(Seal.tenant_id == req.tenant_id, Seal.buyer_id == buyer.id)
        .order_by(Seal.seq.desc())
        .first()
    )
    expected_seq = (last_seal.seq + 1) if last_seal else 1
    expected_prev = last_seal.seal_hash if last_seal else ("0" * 64)

    items = []
    for s in req.seals:
        # Idempotency: if seal already exists with same hash, return existing data.
        # If hash differs, it's an orphan from a failed transaction — replace it.
        existing = db.query(Seal).filter(Seal.seal_id == s.seal_id).first()
        if existing:
            if existing.seal_hash == s.seal_hash:
                items.append({
                    "seal_id": existing.seal_id,
                    "notary_sig": existing.notary_sig,
                    "notary_received_at": existing.notary_received_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                })
                expected_seq = existing.seq + 1
                expected_prev = existing.seal_hash
                continue
            else:
                # Orphan seal from a failed transaction — delete and re-create
                db.delete(existing)
                db.flush()
                # Recompute expected seq/prev after deletion
                new_last = (
                    db.query(Seal)
                    .filter(Seal.tenant_id == req.tenant_id, Seal.buyer_id == buyer.id)
                    .order_by(Seal.seq.desc())
                    .first()
                )
                expected_seq = (new_last.seq + 1) if new_last else 1
                expected_prev = new_last.seal_hash if new_last else ("0" * 64)

        # Check seq
        if s.seq != expected_seq:
            raise HTTPException(409, {"code": "SEQ_GAP", "message": f"Expected seq {expected_seq}, got {s.seq}"})

        # Check prev_hash
        if s.prev_hash != expected_prev:
            raise HTTPException(409, {"code": "CHAIN_MISMATCH", "message": "prev_hash does not match"})

        # Recompute canonical and hash
        record = {
            "tenant_id": req.tenant_id,
            "stripe_customer_id": req.stripe_customer_id,
            "buyer_ref": req.buyer_ref,
            "seq": s.seq,
            "job_id": s.job_id,
            "batch_id": s.batch_id,
            "tokens": s.tokens,
            "model": s.model,
            "input_tokens": s.input_tokens,
            "output_tokens": s.output_tokens,
            "tool_calls": s.tool_calls,
            "completed_at": s.completed_at,
            "api_key_id": s.api_key_id,
            "ip": s.ip,
            "project": s.project,
            "output_hash": s.output_hash,
        }
        recomputed_canonical = canonical(record)
        recomputed_hash = compute_seal_hash(s.prev_hash, recomputed_canonical)

        if recomputed_hash != s.seal_hash:
            raise HTTPException(422, {"code": "HASH_INVALID", "message": f"Recomputed hash does not match for seal {s.seal_id}"})

        # Sign
        received_at = datetime.now(timezone.utc)
        received_at_iso = received_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        sig = notary_sig(req.tenant_id, s.seal_id, s.seal_hash, received_at_iso)

        # Insert
        seal_row = Seal(
            seal_id=s.seal_id,
            tenant_id=req.tenant_id,
            buyer_id=buyer.id,
            stripe_customer_id=req.stripe_customer_id,
            seq=s.seq,
            job_id=s.job_id,
            batch_id=s.batch_id,
            tokens=s.tokens,
            completed_at=s.completed_at,
            api_key_id=s.api_key_id,
            ip=s.ip,
            project=s.project,
            output_hash=s.output_hash,
            canonical_json=_json.loads(recomputed_canonical),
            prev_hash=s.prev_hash,
            seal_hash=s.seal_hash,
            notary_sig=sig,
            notary_received_at=received_at,
        )
        db.add(seal_row)

        items.append({
            "seal_id": s.seal_id,
            "notary_sig": sig,
            "notary_received_at": received_at_iso,
        })

        expected_seq = s.seq + 1
        expected_prev = s.seal_hash

    log_activity(db, "seal", f"Notarised {len(req.seals)} seal(s) for {req.buyer_ref}",
                 tenant_id=req.tenant_id, buyer_id=buyer.id, ref=req.seals[-1].seal_id if req.seals else None)
    db.commit()
    return {"items": items}


# ---------------------------------------------------------------------------
# POST /api/sdk/meter-events
# ---------------------------------------------------------------------------

@router.post("/meter-events", status_code=201, dependencies=[Depends(verify_sdk_key)])
def forward_meter_event(req: MeterEventRequest, db: Session = Depends(get_db)):
    from app.services.forwarder import forward_usage, DoubleClaimError
    try:
        result = forward_usage(
            db=db,
            tenant_id=req.tenant_id,
            buyer_ref=req.buyer_ref,
            stripe_customer_id=req.stripe_customer_id,
            identifier=req.identifier,
            value=req.value,
            seal_ids=req.seal_ids,
            timestamp=req.timestamp,
            source=req.source,
        )
        return result
    except DoubleClaimError as e:
        raise HTTPException(409, {
            "code": "DOUBLE_CLAIM",
            "message": str(e),
            "details": {"claimed_by": e.claimed_by},
        })
