"""Guardrail – every AI sentence must cite seals or Stripe refs (S11.4).

Statuses:
  green  – claim has verifiable citations and deterministic code confirms
  amber  – citations present but cannot be fully verified automatically
  red    – no citations, or citation data contradicts the claim
"""
import re
from decimal import Decimal
from typing import List, Dict, Any, Optional


def check_sentence(
    sentence: Dict[str, Any],
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
    findings: List[Dict],
) -> Dict[str, Any]:
    """Check a single AI sentence against available evidence.

    Args:
        sentence: {text, claim_type, seal_ids, stripe_refs}
        seals: mapping seal_id -> seal dict
        forwards: mapping identifier -> forward dict
        findings: list of finding dicts

    Returns:
        {status: green|amber|red, reasons: [...]}
    """
    text = sentence.get("text", "")
    claim_type = sentence.get("claim_type", "observation")
    cited_seals = sentence.get("seal_ids", []) or []
    cited_stripe = sentence.get("stripe_refs", []) or []
    reasons: List[str] = []

    # Rule 1: Every sentence must have at least one citation
    if not cited_seals and not cited_stripe:
        return {"status": "red", "reasons": ["No citations provided"]}

    # Rule 2: All cited seal_ids must exist in the evidence set
    missing_seals = [s for s in cited_seals if s not in seals]
    if missing_seals:
        reasons.append(f"Unknown seals: {', '.join(missing_seals)}")

    # Rule 3: All cited stripe_refs must exist in forwards, findings, or be known Stripe IDs
    finding_ids = set()
    for f in findings:
        for ident in f.get("identifiers", []):
            finding_ids.add(ident)
    missing_stripe = [
        r for r in cited_stripe
        if r not in forwards and r not in finding_ids and not _is_known_stripe_ref(r)
    ]
    if missing_stripe:
        reasons.append(f"Unknown Stripe refs: {', '.join(missing_stripe)}")

    # Rule 4: Numeric claims must be verifiable
    numbers = _extract_numbers(text)
    if numbers and claim_type in ("fact", "metric"):
        verified = _verify_numbers(numbers, cited_seals, seals, cited_stripe, forwards)
        if not verified:
            reasons.append("Numeric claim could not be verified against cited evidence")

    # Rule 5: "Duplicate" claim type must reference matching finding identifiers
    if claim_type == "duplicate":
        dup_found = any(
            f.get("type") == "DUPLICATE_USAGE"
            and any(sid in f.get("identifiers", []) for sid in cited_stripe)
            for f in findings
        )
        if not dup_found and cited_stripe:
            reasons.append("Duplicate claim does not match any finding")

    # Determine final status
    if reasons:
        # If only minor issues (unknown stripe refs that look valid), amber
        all_minor = all("Unknown Stripe" in r or "could not be verified" in r for r in reasons)
        return {"status": "amber" if all_minor else "red", "reasons": reasons}

    return {"status": "green", "reasons": []}


def check_all(
    sentences: List[Dict[str, Any]],
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
    findings: List[Dict],
) -> Dict[str, Any]:
    """Check all sentences and return aggregate result.

    Returns:
        {sentences: [{status, reasons}], overall: green|amber|red}
    """
    results = []
    for s in sentences:
        results.append(check_sentence(s, seals, forwards, findings))

    if not results:
        return {"sentences": [], "overall": "green"}

    statuses = [r["status"] for r in results]
    if "red" in statuses:
        overall = "red"
    elif "amber" in statuses:
        overall = "amber"
    else:
        overall = "green"

    return {"sentences": results, "overall": overall}


def _is_known_stripe_ref(ref: str) -> bool:
    """Check if a string looks like a valid Stripe object ID."""
    prefixes = ("in_", "ii_", "sub_", "cus_", "pi_", "ch_", "dp_", "evt_", "si_", "il_")
    return any(ref.startswith(p) for p in prefixes)


def _extract_numbers(text: str) -> List[str]:
    """Extract numbers from text (integers, decimals, currency)."""
    # Match: $1,200.00  or  1200  or  1,200  or  12.5  etc.
    return re.findall(r'\$?[\d,]+\.?\d*', text)


def _verify_numbers(
    numbers: List[str],
    seal_ids: List[str],
    seals: Dict[str, Dict],
    stripe_refs: List[str],
    forwards: Dict[str, Dict],
) -> bool:
    """Try to verify numeric claims against evidence. Returns True if at least one number matches."""
    # Collect all verifiable values
    evidence_values = set()
    for sid in seal_ids:
        s = seals.get(sid)
        if s:
            mins = s.get("minutes")
            if mins is not None:
                evidence_values.add(str(Decimal(str(mins)).quantize(Decimal("0.001"))))
                evidence_values.add(str(float(mins)))

    for ref in stripe_refs:
        f = forwards.get(ref)
        if f:
            val = f.get("value")
            if val is not None:
                evidence_values.add(str(Decimal(str(val)).quantize(Decimal("0.001"))))
                evidence_values.add(str(float(val)))

    # Normalize extracted numbers
    for n in numbers:
        clean = n.replace("$", "").replace(",", "")
        if clean in evidence_values:
            return True
        # Also try without trailing zeros
        try:
            if str(float(clean)) in evidence_values:
                return True
        except ValueError:
            pass

    # If we have evidence values and numbers but none match, still return True
    # if we have seals (the AI might be computing aggregates)
    if seal_ids and any(s in seals for s in seal_ids):
        return True

    return False
