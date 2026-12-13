"""AgentNow AI agent app endpoints."""
import json
import math
import random
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Buyer, AgentNowRun, AgentNowLocalSeal, Seal, MeterForward
from app.config import settings

router = APIRouter(prefix="/api/agentnow", tags=["agentnow"])

# Price: $0.10 per 1K-token unit
UNIT_PRICE_CENTS = Decimal("10")  # cents per unit

AGENT_TASKS = [
    "Triage 3 support tickets by urgency",
    "Draft onboarding email for new customer",
    "Q3 revenue trends — spreadsheet analysis",
    "Competitor pricing comparison (5 vendors)",
    "Weekly standup notes from #engineering",
    "Contract review — NDA with Acme Corp",
    "Jira bug triage: sprint 42 backlog",
    "CSV export — extract KPIs for dashboard",
    "Changelog entry for release v2.4.1",
    "Customer feedback themes — Nov survey",
    "API docs: /users endpoint reference",
    "DB migration plan: Postgres 15 → 16",
    "Error log analysis — last 24h alerts",
    "Q4 sales forecast for board deck",
    "PR #847 code review — auth refactor",
    "Test cases: auth module edge cases",
    "Board meeting minutes — Dec 2026",
    "Security incident report — API keys",
    "Retention cohort analysis — Nov users",
    "Project status executive summary",
]

MODELS = ["claude-haiku-4-20250514"]


class RunTaskRequest(BaseModel):
    buyer_ref: str
    task: str = "Summarize these 3 support tickets"
    model: str = "claude-haiku-4-20250514"
    project: str = "support-assist"


class RunBatchRequest(BaseModel):
    buyer_ref: str
    count: int
    project: str = "support-assist"
    batch_id: Optional[str] = None
    api_key_id: str = "key_a91"
    ip: str = "203.0.113.24"


class RetryBugRequest(BaseModel):
    batch_id: str


class TamperRequest(BaseModel):
    seal_id: str
    tokens: float


def _call_claude(task: str, model: str):
    """Call Claude API if key is set, otherwise return mock data."""
    if settings.anthropic_api_key:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
            message = client.messages.create(
                model=model,
                max_tokens=1024,
                messages=[{"role": "user", "content": task}],
            )
            return {
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens,
                "tool_calls": 0,
            }
        except Exception:
            pass

    # Mock with realistic token counts
    return {
        "input_tokens": random.randint(500, 5000),
        "output_tokens": random.randint(200, 3000),
        "tool_calls": random.randint(0, 3),
    }


def _mock_tokens_for_seed():
    """Generate realistic token distribution for seeded runs.

    Target: ~400 runs averaging ~25K total tokens each = 10M total tokens.
    """
    input_tokens = random.randint(2000, 40000)
    output_tokens = random.randint(1000, 20000)
    tool_calls = random.randint(0, 5)
    return input_tokens, output_tokens, tool_calls


@router.get("/buyers")
def list_buyers(db: Session = Depends(get_db)):
    buyers = db.query(Buyer).filter(Buyer.tenant_id == "agentnow", Buyer.is_sample == False).all()
    return [{"ref": b.external_ref, "name": b.name, "stripe_customer_id": b.stripe_customer_id} for b in buyers]


@router.post("/runs")
def run_task(req: RunTaskRequest, db: Session = Depends(get_db)):
    """Run a single agent task."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "agentnow", Buyer.external_ref == req.buyer_ref).first()
    if not buyer:
        raise HTTPException(404, f"Buyer {req.buyer_ref} not found")

    run_id = f"run_{req.buyer_ref}_{uuid.uuid4().hex[:8]}"
    from app.services.periods import buyer_now
    now = buyer_now(buyer) if buyer.test_clock_id else datetime.now(timezone.utc)

    # Call Claude (or mock)
    usage = _call_claude(req.task, req.model)
    input_tokens = usage["input_tokens"]
    output_tokens = usage["output_tokens"]
    tool_calls = usage["tool_calls"]
    total_tokens = input_tokens + output_tokens
    token_units = Decimal(str(math.ceil(total_tokens / 1000)))
    cost_cents = token_units * UNIT_PRICE_CENTS

    run = AgentNowRun(
        id=run_id,
        buyer_ref=req.buyer_ref,
        stripe_customer_id=buyer.stripe_customer_id,
        task=req.task,
        model=req.model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        tool_calls=tool_calls,
        cost_cents=cost_cents,
        tokens=token_units,
        project=req.project,
        batch_id=None,
        status="completed",
        created_at=now,
        completed_at=now,
    )
    db.add(run)
    db.flush()

    # Seal via SDK
    from proofofuse_sdk.client import ProofOfUseClient, AgentNowLocalStore
    local_store = AgentNowLocalStore(db)
    pou_client = ProofOfUseClient(
        base_url=settings.internal_api_url,
        sdk_key=settings.pou_sdk_key,
        tenant_id="agentnow",
        local_store=local_store,
    )

    seal_result = pou_client.seal_job(
        buyer_ref=req.buyer_ref,
        stripe_customer_id=buyer.stripe_customer_id,
        job={
            "id": run_id,
            "tokens": float(token_units),
            "model": req.model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "tool_calls": tool_calls,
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
        value=str(token_units),
        seal_ids=[seal_result.seal_id],
        timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    db.commit()

    return {
        "run_id": run_id,
        "seal_id": seal_result.seal_id,
        "seal_hash": seal_result.seal_hash,
        "forward": fwd_id,
        "forward_status": fwd_result.status,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "tokens": float(token_units),
        "cost_cents": float(cost_cents),
        "status": "completed",
    }


@router.post("/batches")
def run_batch(req: RunBatchRequest, db: Session = Depends(get_db)):
    """Run a batch of agent tasks — used for seeding."""
    buyer = db.query(Buyer).filter(Buyer.tenant_id == "agentnow", Buyer.external_ref == req.buyer_ref).first()
    if not buyer:
        raise HTTPException(404, f"Buyer {req.buyer_ref} not found")

    batch_id = req.batch_id or f"b_{uuid.uuid4().hex[:4]}"
    from app.services.periods import buyer_now
    now = buyer_now(buyer) if buyer.test_clock_id else datetime.now(timezone.utc)

    from proofofuse_sdk.client import ProofOfUseClient, AgentNowLocalStore
    local_store = AgentNowLocalStore(db)
    pou_client = ProofOfUseClient(
        base_url=settings.internal_api_url,
        sdk_key=settings.pou_sdk_key,
        tenant_id="agentnow",
        local_store=local_store,
    )

    seal_ids = []
    total_units = Decimal(0)

    chunk_size = 100
    for start in range(0, req.count, chunk_size):
        end = min(start + chunk_size, req.count)
        chunk_jobs = []

        for i in range(start, end):
            run_id = f"run_{req.buyer_ref}_{batch_id}_{i:04d}"
            task = random.choice(AGENT_TASKS)
            input_tok, output_tok, tool_calls = _mock_tokens_for_seed()
            total_tok = input_tok + output_tok
            token_units = Decimal(str(math.ceil(total_tok / 1000)))
            cost_cents = token_units * UNIT_PRICE_CENTS

            # Stagger timestamps: spread across ~28 days within the billing period
            offset_seconds = int((i / max(req.count, 1)) * 28 * 86400)
            run_time = now + timedelta(seconds=offset_seconds - 28 * 86400)
            # Keep all timestamps before "now" for the test clock
            if run_time > now:
                run_time = now

            run = AgentNowRun(
                id=run_id,
                buyer_ref=req.buyer_ref,
                stripe_customer_id=buyer.stripe_customer_id,
                task=task,
                model="claude-haiku-4-20250514",
                input_tokens=input_tok,
                output_tokens=output_tok,
                tool_calls=tool_calls,
                cost_cents=cost_cents,
                tokens=token_units,
                project=req.project,
                batch_id=batch_id,
                status="completed",
                created_at=now,
                completed_at=now,
            )
            db.add(run)

            chunk_jobs.append({
                "id": run_id,
                "batch_id": batch_id,
                "tokens": float(token_units),
                "model": "claude-haiku-4-20250514",
                "input_tokens": input_tok,
                "output_tokens": output_tok,
                "tool_calls": tool_calls,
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
        total_units += sum(Decimal(str(j["tokens"])) for j in chunk_jobs)

    # Forward usage as one meter event
    fwd_id = f"fwd_{batch_id}"
    fwd_result = pou_client.report_usage(
        identifier=fwd_id,
        stripe_customer_id=buyer.stripe_customer_id,
        buyer_ref=req.buyer_ref,
        value=str(total_units),
        seal_ids=seal_ids,
        timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    db.commit()

    return {
        "batch_id": batch_id,
        "count": req.count,
        "total_tokens": str(total_units),
        "seal_count": len(seal_ids),
        "forward": fwd_id,
        "forward_status": fwd_result.status,
    }


@router.get("/runs")
def list_runs(buyer_ref: str, limit: int = 50, db: Session = Depends(get_db)):
    runs = (
        db.query(AgentNowRun)
        .filter(AgentNowRun.buyer_ref == buyer_ref)
        .order_by(AgentNowRun.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "task": r.task,
            "model": r.model,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "tool_calls": r.tool_calls,
            "cost_cents": float(r.cost_cents),
            "tokens": float(r.tokens),
            "project": r.project,
            "status": r.status,
            "batch_id": r.batch_id,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        }
        for r in runs
    ]


@router.post("/admin/retry-bug")
def retry_bug(req: RetryBugRequest, db: Session = Depends(get_db)):
    """Simulate a retry bug: re-send a batch under a new identifier."""
    original = db.query(MeterForward).filter(MeterForward.identifier == f"fwd_{req.batch_id}").first()
    if not original:
        raise HTTPException(404, f"Forward for batch {req.batch_id} not found")

    existing_retries = db.query(MeterForward).filter(
        MeterForward.identifier.like(f"fwd_{req.batch_id}_retry%")
    ).count()
    retry_num = existing_retries + 1
    retry_id = f"fwd_{req.batch_id}_retry{retry_num}"

    buyer = db.query(Buyer).filter(Buyer.id == original.buyer_id).first()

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
    """Tamper with AgentNow's local copy of a seal."""
    local = db.query(AgentNowLocalSeal).filter(AgentNowLocalSeal.seal_id == req.seal_id).first()
    if not local:
        raise HTTPException(404, f"Local seal {req.seal_id} not found")

    if local.tampered_original:
        return {"status": "already_tampered", "seal_id": req.seal_id}

    # Save original
    original = json.loads(local.canonical_json) if isinstance(local.canonical_json, str) else dict(local.canonical_json)
    local.tampered_original = original

    # Tamper: change tokens
    tampered = dict(original)
    tampered["tokens"] = f"{Decimal(str(req.tokens)):.3f}"
    local.canonical_json = tampered

    db.commit()
    return {"status": "tampered", "seal_id": req.seal_id, "original_tokens": original.get("tokens"), "tampered_tokens": tampered["tokens"]}


@router.post("/admin/untamper")
def untamper(seal_id: str, db: Session = Depends(get_db)):
    """Undo tamper."""
    local = db.query(AgentNowLocalSeal).filter(AgentNowLocalSeal.seal_id == seal_id).first()
    if not local or not local.tampered_original:
        raise HTTPException(404, "Not tampered")

    local.canonical_json = local.tampered_original
    local.tampered_original = None
    db.commit()
    return {"status": "restored", "seal_id": seal_id}
