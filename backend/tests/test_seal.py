"""Tests for seal services (S15)."""
import json
from datetime import datetime, timezone
from decimal import Decimal

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Set required env vars before importing app modules
os.environ.setdefault("NOTARY_HMAC_KEY", "a" * 64)

from app.services.seal import canonical, seal_hash, verify_chain, output_hash, GENESIS
from app.services.notary import notary_sig, verify_notary_sig
from app.services.merkle import merkle_root, short_root


def _make_record(seq: int, tokens: str = "5.000", completed_at: str = "2026-12-01T10:00:00Z"):
    return {
        "tenant_id": "agentnow",
        "stripe_customer_id": "cus_test",
        "buyer_ref": "acme",
        "seq": seq,
        "job_id": f"job_{seq:04d}",
        "batch_id": None,
        "tokens": tokens,
        "model": "claude-haiku-4-20250514",
        "input_tokens": 2500,
        "output_tokens": 1200,
        "tool_calls": 1,
        "completed_at": completed_at,
        "api_key_id": "key_a91",
        "ip": "203.0.113.24",
        "project": "support-assist",
        "output_hash": output_hash(f"job_{seq:04d}", tokens),
    }


class TestCanonical:
    def test_key_order_is_stable(self):
        r1 = _make_record(1)
        r2 = _make_record(1)
        assert canonical(r1) == canonical(r2)

    def test_decimal_format(self):
        r = _make_record(1, tokens="5")
        c = canonical(r)
        parsed = json.loads(c)
        assert parsed["tokens"] == "5.000"

    def test_utc_format(self):
        r = _make_record(1, completed_at=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc))
        c = canonical(r)
        parsed = json.loads(c)
        assert parsed["completed_at"] == "2026-12-01T10:00:00Z"


class TestChain:
    def test_chain_of_3_verifies(self):
        prev = GENESIS
        seals = []
        for i in range(1, 4):
            r = _make_record(i)
            c = canonical(r)
            h = seal_hash(prev, c)
            seals.append({"seq": i, "seal_id": f"seal_{i}", "seal_hash": h, "prev_hash": prev, "canonical": c})
            prev = h

        result = verify_chain(seals)
        assert result["ok"] is True
        assert result["checked"] == 3

    def test_changing_tokens_breaks_chain(self):
        prev = GENESIS
        seals = []
        for i in range(1, 4):
            r = _make_record(i)
            c = canonical(r)
            h = seal_hash(prev, c)
            seals.append({"seq": i, "seal_id": f"seal_{i}", "seal_hash": h, "prev_hash": prev, "canonical": c})
            prev = h

        # Tamper with seal #2: change canonical but keep old hash
        r2_tampered = _make_record(2, tokens="50.000")
        seals[1]["canonical"] = canonical(r2_tampered)
        # Don't update hash — this simulates tamper

        result = verify_chain(seals)
        assert result["ok"] is False
        assert result["first_break"]["seq"] == 2


class TestNotary:
    def test_notary_sig_verifies(self):
        sig = notary_sig("agentnow", "seal_001", "abc123", "2026-12-01T10:00:00Z")
        assert verify_notary_sig("agentnow", "seal_001", "abc123", "2026-12-01T10:00:00Z", sig)

    def test_wrong_seal_fails(self):
        sig = notary_sig("agentnow", "seal_001", "abc123", "2026-12-01T10:00:00Z")
        assert not verify_notary_sig("voicenow", "seal_002", "abc123", "2026-12-01T10:00:00Z", sig)


class TestMerkle:
    def test_single_hash(self):
        root = merkle_root(["abc123"])
        assert root == "abc123"

    def test_two_hashes(self):
        root = merkle_root(["a", "b"])
        import hashlib
        expected = hashlib.sha256("ab".encode()).hexdigest()
        assert root == expected

    def test_short_root(self):
        h = "9f3a1234567890abcdef1234567890abcdef1234567890abcdef1234567c21"
        assert short_root(h) == "9f3a…c21"
