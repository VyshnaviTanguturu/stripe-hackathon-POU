"""SQLAlchemy models for every table in S5."""

from sqlalchemy import (
    Column, Text, Integer, BigInteger, Boolean, Numeric, DateTime, Index,
    ForeignKey, CheckConstraint, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, INET, ARRAY
from sqlalchemy.sql import func
from app.db import Base


# ===== pou schema =====

class Setting(Base):
    __tablename__ = "settings"
    __table_args__ = {"schema": "pou"}

    key = Column(Text, primary_key=True)
    value = Column(JSONB, nullable=False)


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    name = Column(Text, nullable=False)
    tagline = Column(Text)
    data_source = Column(Text, nullable=False)
    stripe_customer_id = Column(Text, unique=True)
    stripe_subscription_id = Column(Text)
    stripe_schedule_id = Column(Text)
    credit_grant_id = Column(Text)
    sdk_key_hash = Column(Text)
    mode = Column(Text, nullable=False, server_default="observe")
    sample_stats = Column(JSONB)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Buyer(Base):
    __tablename__ = "buyers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "external_ref"),
        UniqueConstraint("tenant_id", "stripe_customer_id"),
        {"schema": "pou"},
    )

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    tenant_id = Column(Text, ForeignKey("pou.tenants.id"), nullable=False)
    external_ref = Column(Text, nullable=False)
    name = Column(Text, nullable=False)
    country = Column(Text, nullable=False)
    email = Column(Text)
    stripe_customer_id = Column(Text)
    stripe_subscription_id = Column(Text)
    stripe_price_id = Column(Text)
    price_label = Column(Text, nullable=False)
    unit_amount_cents = Column(Numeric(12, 4), nullable=False)
    test_clock_id = Column(Text)
    is_sample = Column(Boolean, nullable=False, server_default="false")
    sample_row = Column(JSONB)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Seal(Base):
    __tablename__ = "seals"
    __table_args__ = (
        UniqueConstraint("tenant_id", "buyer_id", "seq"),
        UniqueConstraint("tenant_id", "job_id"),
        Index("seals_by_customer_time", "tenant_id", "stripe_customer_id", "completed_at"),
        {"schema": "pou"},
    )

    seal_id = Column(Text, primary_key=True)
    tenant_id = Column(Text, ForeignKey("pou.tenants.id"), nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"), nullable=False)
    stripe_customer_id = Column(Text, nullable=False)
    seq = Column(Integer, nullable=False)
    job_id = Column(Text, nullable=False)
    batch_id = Column(Text)
    tokens = Column(Numeric(12, 3), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=False)
    api_key_id = Column(Text, nullable=False)
    ip = Column(INET, nullable=False)
    project = Column(Text, nullable=False)
    output_hash = Column(Text, nullable=False)
    canonical_json = Column(JSONB, nullable=False)
    prev_hash = Column(Text, nullable=False)
    seal_hash = Column(Text, nullable=False)
    notary_sig = Column(Text, nullable=False)
    notary_received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class MeterForward(Base):
    __tablename__ = "meter_forwards"
    __table_args__ = (
        Index("forwards_by_buyer", "tenant_id", "buyer_id", "event_timestamp"),
        Index("forwards_seal_ids", "seal_ids", postgresql_using="gin"),
        {"schema": "pou"},
    )

    identifier = Column(Text, primary_key=True)
    tenant_id = Column(Text, ForeignKey("pou.tenants.id"), nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"), nullable=False)
    stripe_customer_id = Column(Text, nullable=False)
    event_name = Column(Text, nullable=False)
    value = Column(Numeric(12, 3), nullable=False)
    seal_ids = Column(ARRAY(Text), nullable=False)
    event_timestamp = Column(DateTime(timezone=True), nullable=False)
    source = Column(Text, nullable=False)
    status = Column(Text, nullable=False)
    blocked_reason = Column(Text)
    stripe_error = Column(Text)
    adjustment_status = Column(Text, nullable=False, server_default="none")
    sent_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ReconRun(Base):
    __tablename__ = "recon_runs"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    tenant_id = Column(Text, nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"), nullable=False)
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)
    ledger_tokens = Column(Numeric(12, 3), nullable=False)
    forwarded_tokens = Column(Numeric(12, 3), nullable=False)
    stripe_tokens = Column(Numeric(12, 3))
    preview_usage_cents = Column(Integer)
    preview_total_cents = Column(Integer)
    expected_cents = Column(Integer, nullable=False)
    status = Column(Text, nullable=False)
    risk_score = Column(Integer, nullable=False)
    risk_features = Column(JSONB, nullable=False)
    risk_ai = Column(JSONB)
    error = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    run_id = Column(Text, ForeignKey("pou.recon_runs.id"), nullable=False)
    tenant_id = Column(Text, nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"), nullable=False)
    type = Column(Text, nullable=False)
    delta_tokens = Column(Numeric(12, 3), nullable=False)
    delta_cents = Column(Integer, nullable=False)
    identifiers = Column(ARRAY(Text), nullable=False)
    seal_ids = Column(ARRAY(Text), nullable=False)
    facts = Column(JSONB, nullable=False)
    ai_output = Column(JSONB)
    guardrail = Column(JSONB)
    proposed_action = Column(Text, nullable=False)
    status = Column(Text, nullable=False, server_default="open")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    target_type = Column(Text, nullable=False)
    target_id = Column(Text, nullable=False)
    action = Column(Text, nullable=False)
    payload = Column(JSONB, nullable=False)
    payload_hash = Column(Text, nullable=False)
    approver = Column(Text, nullable=False)
    reason = Column(Text)
    stripe_response = Column(JSONB)
    decided_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    tenant_id = Column(Text, nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"), nullable=False)
    stripe_invoice_id = Column(Text, unique=True, nullable=False)
    hosted_invoice_url = Column(Text)
    payment_intent_id = Column(Text)
    charge_id = Column(Text)
    period_start = Column(DateTime(timezone=True), nullable=False)
    period_end = Column(DateTime(timezone=True), nullable=False)
    tokens = Column(Numeric(12, 3), nullable=False)
    amount_cents = Column(Integer, nullable=False)
    seal_count = Column(Integer, nullable=False)
    period_root = Column(Text, nullable=False)
    breakdown = Column(JSONB, nullable=False)
    summary = Column(JSONB)
    guardrail = Column(JSONB)
    stamped = Column(Boolean, nullable=False, server_default="false")
    status = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ReceiptView(Base):
    __tablename__ = "receipt_views"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    receipt_id = Column(Text, ForeignKey("pou.receipts.id"), nullable=False)
    viewed_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    ip = Column(INET)
    user_agent = Column(Text)


class ReceiptQuestion(Base):
    __tablename__ = "receipt_questions"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    receipt_id = Column(Text, ForeignKey("pou.receipts.id"), nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    tenant_id = Column(Text, nullable=False)
    kind = Column(Text, nullable=False)
    title = Column(Text, nullable=False)
    body = Column(Text, nullable=False)


class Dispute(Base):
    __tablename__ = "disputes"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    tenant_id = Column(Text, nullable=False)
    buyer_id = Column(Text, ForeignKey("pou.buyers.id"))
    receipt_id = Column(Text, ForeignKey("pou.receipts.id"))
    charge_id = Column(Text, nullable=False)
    payment_intent_id = Column(Text)
    invoice_id = Column(Text)
    amount_cents = Column(Integer, nullable=False)
    currency = Column(Text, nullable=False)
    reason = Column(Text, nullable=False)
    stripe_status = Column(Text, nullable=False)
    due_by = Column(DateTime(timezone=True))
    smart_status = Column(Text)
    smart_recommended = Column(JSONB)
    plan = Column(JSONB)
    pack_file_id = Column(Text)
    receipt_file_id = Column(Text)
    staged_at = Column(DateTime(timezone=True))
    submitted_at = Column(DateTime(timezone=True))
    outcome = Column(Text)
    pack_billed = Column(Boolean, nullable=False, server_default="false")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True, server_default=text("gen_random_uuid()::text"))
    dispute_id = Column(Text, ForeignKey("pou.disputes.id"), nullable=False)
    stripe_field = Column(Text, nullable=False)
    position = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    claim_type = Column(Text, nullable=False)
    citations = Column(JSONB, nullable=False)
    source = Column(Text, nullable=False)
    guardrail_status = Column(Text, nullable=False)
    guardrail_reasons = Column(JSONB, nullable=False)
    included = Column(Boolean, nullable=False, server_default="true")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = {"schema": "pou"}

    id = Column(Text, primary_key=True)
    type = Column(Text, nullable=False)
    hat = Column(Text)
    object_id = Column(Text)
    payload = Column(JSONB, nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    processed_at = Column(DateTime(timezone=True))
    status = Column(Text, nullable=False, server_default="received")
    error = Column(Text)
    summary = Column(Text)


class PlatformUsage(Base):
    __tablename__ = "platform_usage"
    __table_args__ = {"schema": "pou"}

    identifier = Column(Text, primary_key=True)
    tenant_id = Column(Text, ForeignKey("pou.tenants.id"), nullable=False)
    meter = Column(Text, nullable=False)
    value = Column(Numeric(12, 3), nullable=False)
    status = Column(Text, nullable=False)
    stripe_error = Column(Text)
    sent_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ActivityLog(Base):
    __tablename__ = "activity"
    __table_args__ = (
        Index("activity_recent", "created_at", postgresql_ops={"created_at": "DESC"}),
        {"schema": "pou"},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id = Column(Text)
    buyer_id = Column(Text)
    kind = Column(Text, nullable=False)
    level = Column(Text, nullable=False, server_default="info")
    message = Column(Text, nullable=False)
    ref = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AiCache(Base):
    __tablename__ = "ai_cache"
    __table_args__ = {"schema": "pou"}

    cache_key = Column(Text, primary_key=True)
    role = Column(Text, nullable=False)
    output = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


# ===== agentnow schema =====

class AgentNowRun(Base):
    __tablename__ = "runs"
    __table_args__ = {"schema": "agentnow"}

    id = Column(Text, primary_key=True)
    buyer_ref = Column(Text, nullable=False)
    stripe_customer_id = Column(Text, nullable=False)
    task = Column(Text, nullable=False)
    model = Column(Text, nullable=False)
    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    tool_calls = Column(Integer, nullable=False, server_default="0")
    cost_cents = Column(Numeric(12, 4), nullable=False)
    tokens = Column(Numeric(12, 3), nullable=False)
    project = Column(Text, nullable=False)
    batch_id = Column(Text)
    status = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at = Column(DateTime(timezone=True))


class AgentNowLocalSeal(Base):
    __tablename__ = "local_seals"
    __table_args__ = (
        UniqueConstraint("buyer_ref", "seq"),
        {"schema": "agentnow"},
    )

    seal_id = Column(Text, primary_key=True)
    buyer_ref = Column(Text, nullable=False)
    seq = Column(Integer, nullable=False)
    canonical_json = Column(JSONB, nullable=False)
    prev_hash = Column(Text, nullable=False)
    seal_hash = Column(Text, nullable=False)
    notary_sig = Column(Text, nullable=False)
    notary_received_at = Column(DateTime(timezone=True), nullable=False)
    tampered_original = Column(JSONB)
