"""Shared canonical JSON and SHA-256 helpers (same algorithm as backend)."""
import hashlib
import json
from decimal import Decimal
from datetime import datetime, timezone

CANON_FIELDS = [
    "tenant_id", "stripe_customer_id", "buyer_ref", "seq", "job_id", "batch_id",
    "minutes", "completed_at", "api_key_id", "ip", "project", "output_hash",
]

GENESIS = "0" * 64


def to_utc_iso(dt) -> str:
    if isinstance(dt, str):
        return dt if dt.endswith("Z") else dt
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical(record: dict) -> str:
    d = {k: record[k] for k in CANON_FIELDS}
    d["minutes"] = f"{Decimal(str(d['minutes'])):.3f}"
    d["completed_at"] = to_utc_iso(d["completed_at"])
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def seal_hash(prev_hash: str, canonical_str: str) -> str:
    return hashlib.sha256((prev_hash + canonical_str).encode("utf-8")).hexdigest()


def output_hash(job_id: str, minutes) -> str:
    text = f"transcript:{job_id}:{minutes}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
