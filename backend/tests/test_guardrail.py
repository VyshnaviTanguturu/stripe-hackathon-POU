"""Tests for the guardrail service (S11.4)."""
from app.services.guardrail import check_sentence, check_all


SAMPLE_SEALS = {
    "seal_acme_001": {"seal_id": "seal_acme_001", "minutes": 5.000, "job_id": "job_001"},
    "seal_acme_002": {"seal_id": "seal_acme_002", "minutes": 10.000, "job_id": "job_002"},
}

SAMPLE_FORWARDS = {
    "fwd_001": {"identifier": "fwd_001", "value": 15.000, "status": "sent"},
}

SAMPLE_FINDINGS = [
    {"type": "DUPLICATE_USAGE", "identifiers": ["fwd_dup_001"], "delta_minutes": 5},
]


def test_green_with_valid_seal_citation():
    """Sentence citing a known seal should be green."""
    result = check_sentence(
        {"text": "Job sealed with 5 minutes.", "claim_type": "fact", "seal_ids": ["seal_acme_001"], "stripe_refs": []},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "green"
    assert result["reasons"] == []


def test_red_no_citations():
    """Sentence with no citations should be red."""
    result = check_sentence(
        {"text": "Usage is correct.", "claim_type": "observation", "seal_ids": [], "stripe_refs": []},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "red"
    assert "No citations" in result["reasons"][0]


def test_red_unknown_seal():
    """Citing a non-existent seal should produce a reason."""
    result = check_sentence(
        {"text": "Sealed 5 min.", "claim_type": "fact", "seal_ids": ["seal_nonexistent"], "stripe_refs": []},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "red"
    assert any("Unknown seals" in r for r in result["reasons"])


def test_green_stripe_ref():
    """Citing a known forward identifier should be green."""
    result = check_sentence(
        {"text": "Forward sent 15 min.", "claim_type": "fact", "seal_ids": [], "stripe_refs": ["fwd_001"]},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "green"


def test_green_stripe_id_prefix():
    """A valid Stripe-prefixed ID not in forwards should still be green (trusted Stripe ref)."""
    result = check_sentence(
        {"text": "Invoice in_123 matches.", "claim_type": "observation", "seal_ids": [], "stripe_refs": ["in_123"]},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "green"


def test_amber_unknown_ref_no_prefix():
    """An unknown ref without Stripe prefix is amber (minor issue, not fatal)."""
    result = check_sentence(
        {"text": "Reference xyz_unknown.", "claim_type": "observation", "seal_ids": [], "stripe_refs": ["xyz_unknown"]},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "amber"
    assert any("Unknown Stripe" in r for r in result["reasons"])


def test_duplicate_claim_type_matches_finding():
    """Duplicate claim citing a finding identifier should be green."""
    result = check_sentence(
        {"text": "Duplicate forward detected.", "claim_type": "duplicate", "seal_ids": [], "stripe_refs": ["fwd_dup_001"]},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert result["status"] == "green"


def test_duplicate_claim_no_match():
    """Duplicate claim that doesn't match any finding should produce a reason."""
    result = check_sentence(
        {"text": "Duplicate forward detected.", "claim_type": "duplicate", "seal_ids": [], "stripe_refs": ["fwd_no_match"]},
        SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS,
    )
    assert any("does not match" in r for r in result["reasons"])


def test_check_all_overall_status():
    """check_all should return the worst status as overall."""
    sentences = [
        {"text": "Good sentence.", "claim_type": "fact", "seal_ids": ["seal_acme_001"], "stripe_refs": []},
        {"text": "Bad sentence.", "claim_type": "fact", "seal_ids": [], "stripe_refs": []},
    ]
    result = check_all(sentences, SAMPLE_SEALS, SAMPLE_FORWARDS, SAMPLE_FINDINGS)
    assert result["overall"] == "red"
    assert len(result["sentences"]) == 2
    assert result["sentences"][0]["status"] == "green"
    assert result["sentences"][1]["status"] == "red"


def test_check_all_empty():
    """Empty sentence list should return green overall."""
    result = check_all([], {}, {}, [])
    assert result["overall"] == "green"
    assert result["sentences"] == []
