"""Canonical JSON, SHA-256 hash chain, verify."""
import hashlib
import json
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional

CANON_FIELDS = [
    "tenant_id", "stripe_customer_id", "buyer_ref", "seq", "job_id", "batch_id",
    "tokens", "model", "input_tokens", "output_tokens", "tool_calls",
    "completed_at", "api_key_id", "ip", "project", "output_hash",
]

GENESIS = "0" * 64

def to_utc_iso(dt) -> str:
    if isinstance(dt, str):
        return dt if dt.endswith("Z") else dt
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def canonical(record: dict) -> str:
    d = {k: record[k] for k in CANON_FIELDS}
    d["tokens"] = f"{Decimal(str(d['tokens'])):.3f}"
    d["completed_at"] = to_utc_iso(d["completed_at"])
    d["input_tokens"] = int(d["input_tokens"])
    d["output_tokens"] = int(d["output_tokens"])
    d["tool_calls"] = int(d["tool_calls"])
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def seal_hash(prev_hash: str, canonical_str: str) -> str:
    return hashlib.sha256((prev_hash + canonical_str).encode("utf-8")).hexdigest()

def output_hash(job_id: str, tokens) -> str:
    text = f"agent_run:{job_id}:{tokens}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def verify_chain(seals: list) -> dict:
    """Verify a chain of seals. Returns {ok, checked, first_break}."""
    prev = GENESIS
    for i, s in enumerate(seals):
        if "canonical" in s:
            c = s["canonical"]
        else:
            c = canonical(s)
        expected = seal_hash(prev, c)
        if expected != s["seal_hash"]:
            return {
                "ok": False,
                "checked": i,
                "first_break": {
                    "seq": s["seq"],
                    "seal_id": s.get("seal_id", ""),
                    "expected_hash": expected,
                    "actual_hash": s["seal_hash"],
                },
            }
        prev = s["seal_hash"]
    return {"ok": True, "checked": len(seals)}
