"""AI service – Azure OpenAI integration with 6 roles, caching, guardrail (S14).

Roles:
  1. anomaly_explainer – explains reconcile findings
  2. risk_predictor – predicts dispute risk from features
  3. receipt_summariser – summarises a receipt for the buyer
  4. evidence_selector – picks best evidence items for disputes
  5. case_narrative – writes dispute case narrative
  6. ask_bill – answers buyer questions about their bill
"""
import hashlib
import json
import logging
from typing import Dict, Any, List, Optional

from openai import AzureOpenAI
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AiCache
from app.services.guardrail import check_all

log = logging.getLogger(__name__)

# Lazy client
_client: Optional[AzureOpenAI] = None


def _get_client() -> AzureOpenAI:
    global _client
    if _client is None:
        _client = AzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
        )
    return _client


def _cache_key(role: str, input_data: str) -> str:
    return hashlib.sha256(f"{role}:{input_data}".encode()).hexdigest()


def _get_cached(db: Session, key: str) -> Optional[Dict]:
    row = db.query(AiCache).filter(AiCache.cache_key == key).first()
    if row:
        return row.output
    return None


def _set_cache(db: Session, key: str, role: str, output: Dict):
    existing = db.query(AiCache).filter(AiCache.cache_key == key).first()
    if existing:
        existing.output = output
    else:
        db.add(AiCache(cache_key=key, role=role, output=output))
    db.commit()


# ========== SYSTEM PROMPTS ==========

ANOMALY_EXPLAINER_PROMPT = """You are an anomaly explainer for ProofOfUse, a usage-billing verification platform.
Given reconciliation findings (mismatches between sealed usage and Stripe meters), explain what happened.

Rules:
- Every sentence MUST cite specific seal IDs or Stripe reference IDs.
- Use claim_type: "fact" for verifiable statements, "observation" for analysis.
- For duplicate usage, use claim_type: "duplicate".
- Be concise. Max 4 sentences per finding.
- Include the specific seal_ids and stripe_refs arrays for each sentence.

Return JSON: {"sentences": [{"text": "...", "claim_type": "fact|observation|duplicate", "seal_ids": [...], "stripe_refs": [...]}]}"""

RISK_PREDICTOR_PROMPT = """You are a dispute-risk predictor for ProofOfUse.
Given risk features and their scores, provide a brief risk assessment.

Rules:
- Every sentence must reference specific features or data points.
- Cite relevant seal IDs or Stripe refs when available.
- Max 3 sentences.
- Be factual and avoid speculation.

Return JSON: {"sentences": [{"text": "...", "claim_type": "observation", "seal_ids": [...], "stripe_refs": [...]}]}"""

RECEIPT_SUMMARISER_PROMPT = """You are a receipt summariser for ProofOfUse.
Given a receipt with breakdown data, write a buyer-friendly summary.

Rules:
- Every sentence must cite specific data from the receipt.
- Include project names, minute counts, and amounts.
- Max 5 sentences.
- Use plain language suitable for a non-technical buyer.

Return JSON: {"sentences": [{"text": "...", "claim_type": "fact", "seal_ids": [...], "stripe_refs": [...]}]}"""

EVIDENCE_SELECTOR_PROMPT = """You are an evidence selector for ProofOfUse dispute defense.
Given a dispute and available evidence (seals, receipts, forwards, buyer info), select the strongest items to defend the merchant.

CRITICAL RULES:
- Every sentence MUST assert a fact that SUPPORTS the merchant. Never use phrases like "not established", "does not prove", "however", "although", "unable to confirm", or any language that concedes, hedges, or weakens the defense.
- If a piece of evidence does not clearly help the merchant's case, OMIT it entirely.
- Every sentence MUST cite specific seal IDs or Stripe refs.
- Max 6 items. One item per stripe_field — do not repeat a stripe_field.

STRIPE FIELD ASSIGNMENT — every item MUST use one of these stripe_field values:
  customer_name, customer_email_address, product_description, service_documentation,
  service_date, shipping_documentation, access_activity_log,
  duplicate_charge_documentation, duplicate_charge_explanation, refund_refusal_explanation.
  NEVER use "uncategorized_text".

REASON-SPECIFIC STRATEGY:

If dispute_reason is "fraudulent":
  - Link usage to the cardholder: cite the customer ID, API key used, IP address from seals, account creation date.
  - Cite prior paid invoices for the same customer that had no disputes.
  - Preferred fields: customer_name, customer_email_address, access_activity_log, service_documentation.

If dispute_reason is "product_not_received":
  - Prove delivery: cite seal timestamps (completed_at), output hashes, notary signatures as proof the service was delivered.
  - Show the customer accessed and received the service output.
  - Preferred fields: service_documentation, shipping_documentation, service_date, access_activity_log.

If dispute_reason is "duplicate" or "credit_not_processed":
  - Focus on invoice and line-item reconciliation: show each charge maps to a distinct billing period with distinct seals.
  - Preferred fields: duplicate_charge_documentation, duplicate_charge_explanation, refund_refusal_explanation.

For any other reason:
  - Focus on service_documentation, product_description, and access_activity_log.

Return JSON: {"items": [{"stripe_field": "...", "text": "...", "claim_type": "fact", "seal_ids": [...], "stripe_refs": [...]}]}"""

CASE_NARRATIVE_PROMPT = """You are a case narrative writer for ProofOfUse dispute defense.
Given dispute details, selected evidence items, and buyer/receipt context, write a compelling defense narrative.

CRITICAL RULES:
- Every sentence MUST assert a fact that SUPPORTS the merchant. Never use phrases like "not established", "does not prove", "however", "although", "unable to confirm", or any language that concedes, hedges, or weakens the defense.
- If you cannot make a strong supporting claim, omit the sentence entirely.
- Every sentence MUST cite specific seal IDs or Stripe refs.
- Do NOT repeat information already stated in the evidence_items. Each sentence must add a NEW fact.
- Max 6 sentences. Each sentence MUST include a stripe_field.
- Structure: 1) service description, 2) usage proof, 3) delivery confirmation, 4) conclusion.

STRIPE FIELD ASSIGNMENT — every sentence MUST use one of these stripe_field values:
  customer_name, customer_email_address, product_description, service_documentation,
  service_date, shipping_documentation, access_activity_log,
  duplicate_charge_documentation, duplicate_charge_explanation, refund_refusal_explanation.
  NEVER use "uncategorized_text".

Return JSON: {"sentences": [{"stripe_field": "...", "text": "...", "claim_type": "fact", "seal_ids": [...], "stripe_refs": [...]}]}"""

ASK_BILL_PROMPT = """You are a billing assistant for ProofOfUse.
Answer buyer questions about their bill using sealed usage data.

Rules:
- Every sentence must cite specific data points (seal IDs, amounts, dates).
- Only state facts that are verifiable from the provided data.
- If you cannot answer from the data, say so explicitly.
- Max 5 sentences.

Return JSON: {"sentences": [{"text": "...", "claim_type": "fact", "seal_ids": [...], "stripe_refs": [...]}]}"""

ROLE_PROMPTS = {
    "anomaly_explainer": ANOMALY_EXPLAINER_PROMPT,
    "risk_predictor": RISK_PREDICTOR_PROMPT,
    "receipt_summariser": RECEIPT_SUMMARISER_PROMPT,
    "evidence_selector": EVIDENCE_SELECTOR_PROMPT,
    "case_narrative": CASE_NARRATIVE_PROMPT,
    "ask_bill": ASK_BILL_PROMPT,
}


# ========== CORE CALL ==========

def call_ai(
    db: Session,
    role: str,
    user_content: str,
    seals: Optional[Dict[str, Dict]] = None,
    forwards: Optional[Dict[str, Dict]] = None,
    findings: Optional[List[Dict]] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Call Azure OpenAI with role-specific prompt, cache, and guardrail.

    Returns: {output: {...}, guardrail: {sentences: [...], overall: ...}, cached: bool}
    """
    seals = seals or {}
    forwards = forwards or {}
    findings = findings or []

    # Check cache
    key = _cache_key(role, user_content)
    if use_cache:
        cached = _get_cached(db, key)
        if cached:
            # Re-run guardrail on cached output
            guardrail = _run_guardrail(cached, seals, forwards, findings)
            return {"output": cached, "guardrail": guardrail, "cached": True}

    system_prompt = ROLE_PROMPTS.get(role)
    if not system_prompt:
        raise ValueError(f"Unknown AI role: {role}")

    # Call Azure OpenAI
    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=settings.azure_openai_deployment,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            max_completion_tokens=1000,
            timeout=settings.ai_timeout_seconds,
        )

        raw = response.choices[0].message.content or "{}"
        # Parse JSON from response (handle markdown code blocks)
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        output = json.loads(raw)

    except json.JSONDecodeError as e:
        log.warning("AI returned invalid JSON for role %s: %s", role, e)
        output = _fallback_output(role)
    except Exception as e:
        log.warning("AI call failed for role %s: %s", role, e)
        output = _fallback_output(role)

    # Cache result
    if use_cache:
        try:
            _set_cache(db, key, role, output)
        except Exception:
            pass  # Cache write failure is non-fatal

    # Run guardrail
    guardrail = _run_guardrail(output, seals, forwards, findings)

    return {"output": output, "guardrail": guardrail, "cached": False}


def _run_guardrail(
    output: Dict,
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
    findings: List[Dict],
) -> Dict:
    """Run guardrail checks on AI output."""
    sentences = output.get("sentences") or output.get("items") or []
    if not sentences:
        return {"sentences": [], "overall": "green"}
    return check_all(sentences, seals, forwards, findings)


def _fallback_output(role: str) -> Dict:
    """Return a safe fallback when AI fails."""
    if role == "evidence_selector":
        return {"items": []}
    return {"sentences": []}


# ========== ROLE-SPECIFIC HELPERS ==========

def explain_anomaly(
    db: Session,
    finding: Dict,
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
) -> Dict:
    """Role 1: Explain a reconcile finding."""
    user_content = json.dumps({
        "finding_type": finding.get("type"),
        "delta_minutes": str(finding.get("delta_minutes", 0)),
        "delta_cents": finding.get("delta_cents", 0),
        "identifiers": finding.get("identifiers", []),
        "seal_ids": finding.get("seal_ids", []),
        "facts": finding.get("facts", {}),
    })
    return call_ai(db, "anomaly_explainer", user_content, seals, forwards, [finding])


def predict_risk(
    db: Session,
    risk_features: Dict,
    risk_score: int,
    seals: Dict[str, Dict] = None,
    forwards: Dict[str, Dict] = None,
) -> Dict:
    """Role 2: Predict/explain dispute risk."""
    user_content = json.dumps({
        "risk_score": risk_score,
        "risk_band": "high" if risk_score >= 60 else "medium" if risk_score >= 30 else "low",
        "features": risk_features,
    })
    return call_ai(db, "risk_predictor", user_content, seals or {}, forwards or {})


def summarise_receipt(
    db: Session,
    receipt: Dict,
    seals: Dict[str, Dict],
) -> Dict:
    """Role 3: Summarise a receipt for the buyer."""
    user_content = json.dumps({
        "period_start": receipt.get("period_start"),
        "period_end": receipt.get("period_end"),
        "minutes": str(receipt.get("minutes", 0)),
        "amount_cents": receipt.get("amount_cents", 0),
        "breakdown": receipt.get("breakdown", {}),
        "seal_count": receipt.get("seal_count", 0),
        "available_seals": seals,
    })
    return call_ai(db, "receipt_summariser", user_content, seals)


def select_evidence(
    db: Session,
    dispute: Dict,
    evidence: Dict,
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
    buyer_info: Optional[Dict] = None,
    receipt_data: Optional[Dict] = None,
) -> Dict:
    """Role 4: Select best evidence for a dispute."""
    user_content = json.dumps({
        "dispute_reason": dispute.get("reason"),
        "amount_cents": dispute.get("amount_cents", 0),
        "currency": dispute.get("currency", "usd"),
        "evidence_summary": evidence,
        "buyer_info": buyer_info or {},
        "receipt_data": receipt_data or {},
    })
    return call_ai(db, "evidence_selector", user_content, seals, forwards)


def write_case_narrative(
    db: Session,
    dispute: Dict,
    evidence_items: List[Dict],
    seals: Dict[str, Dict],
    forwards: Dict[str, Dict],
    buyer_info: Optional[Dict] = None,
    receipt_data: Optional[Dict] = None,
) -> Dict:
    """Role 5: Write dispute case narrative."""
    user_content = json.dumps({
        "dispute_reason": dispute.get("reason"),
        "amount_cents": dispute.get("amount_cents", 0),
        "currency": dispute.get("currency", "usd"),
        "evidence_items": evidence_items,
        "buyer_info": buyer_info or {},
        "receipt_data": receipt_data or {},
    })
    return call_ai(db, "case_narrative", user_content, seals, forwards)


def ask_about_bill(
    db: Session,
    question: str,
    receipt: Dict,
    seals: Dict[str, Dict],
) -> Dict:
    """Role 6: Answer a buyer question about their bill."""
    user_content = json.dumps({
        "question": question,
        "receipt": receipt,
        "available_seals": seals,
    })
    return call_ai(db, "ask_bill", user_content, seals, use_cache=False)
