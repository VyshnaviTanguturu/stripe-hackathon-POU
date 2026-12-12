"""Initial schema (S5)

Revision ID: 0001
Revises:
Create Date: 2026-12-11
"""
from typing import Sequence, Union
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS pou")
    op.execute("CREATE SCHEMA IF NOT EXISTS voicenow")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.execute("""
    CREATE TABLE pou.settings (
      key   TEXT PRIMARY KEY,
      value JSONB NOT NULL
    )
    """)

    op.execute("""
    CREATE TABLE pou.tenants (
      id                    TEXT PRIMARY KEY,
      name                  TEXT NOT NULL,
      tagline               TEXT,
      data_source           TEXT NOT NULL CHECK (data_source IN ('live','sample')),
      stripe_customer_id    TEXT UNIQUE,
      stripe_subscription_id TEXT,
      stripe_schedule_id    TEXT,
      credit_grant_id       TEXT,
      sdk_key_hash          TEXT,
      mode                  TEXT NOT NULL DEFAULT 'observe' CHECK (mode IN ('observe','guard')),
      sample_stats          JSONB,
      created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.buyers (
      id                     TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      tenant_id              TEXT NOT NULL REFERENCES pou.tenants(id),
      external_ref           TEXT NOT NULL,
      name                   TEXT NOT NULL,
      country                TEXT NOT NULL,
      email                  TEXT,
      stripe_customer_id     TEXT,
      stripe_subscription_id TEXT,
      stripe_price_id        TEXT,
      price_label            TEXT NOT NULL,
      unit_amount_cents      NUMERIC(12,4) NOT NULL,
      test_clock_id          TEXT,
      is_sample              BOOLEAN NOT NULL DEFAULT false,
      sample_row             JSONB,
      created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, external_ref),
      UNIQUE (tenant_id, stripe_customer_id)
    )
    """)

    op.execute("""
    CREATE TABLE pou.seals (
      seal_id            TEXT PRIMARY KEY,
      tenant_id          TEXT NOT NULL REFERENCES pou.tenants(id),
      buyer_id           TEXT NOT NULL REFERENCES pou.buyers(id),
      stripe_customer_id TEXT NOT NULL,
      seq                INTEGER NOT NULL,
      job_id             TEXT NOT NULL,
      batch_id           TEXT,
      minutes            NUMERIC(12,3) NOT NULL,
      completed_at       TIMESTAMPTZ NOT NULL,
      api_key_id         TEXT NOT NULL,
      ip                 INET NOT NULL,
      project            TEXT NOT NULL,
      output_hash        TEXT NOT NULL,
      canonical_json     JSONB NOT NULL,
      prev_hash          TEXT NOT NULL,
      seal_hash          TEXT NOT NULL,
      notary_sig         TEXT NOT NULL,
      notary_received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, buyer_id, seq),
      UNIQUE (tenant_id, job_id)
    )
    """)
    op.execute("CREATE INDEX seals_by_customer_time ON pou.seals (tenant_id, stripe_customer_id, completed_at)")

    op.execute("""
    CREATE TABLE pou.meter_forwards (
      identifier         TEXT PRIMARY KEY,
      tenant_id          TEXT NOT NULL REFERENCES pou.tenants(id),
      buyer_id           TEXT NOT NULL REFERENCES pou.buyers(id),
      stripe_customer_id TEXT NOT NULL,
      event_name         TEXT NOT NULL,
      value              NUMERIC(12,3) NOT NULL,
      seal_ids           TEXT[] NOT NULL,
      event_timestamp    TIMESTAMPTZ NOT NULL,
      source             TEXT NOT NULL CHECK (source IN ('sdk','seed','retry_bug')),
      status             TEXT NOT NULL CHECK (status IN ('pending','sent','failed','blocked')),
      blocked_reason     TEXT,
      stripe_error       TEXT,
      adjustment_status  TEXT NOT NULL DEFAULT 'none' CHECK (adjustment_status IN ('none','pending','cancelled','negated','failed')),
      sent_at            TIMESTAMPTZ,
      created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("CREATE INDEX forwards_by_buyer ON pou.meter_forwards (tenant_id, buyer_id, event_timestamp)")
    op.execute("CREATE INDEX forwards_seal_ids ON pou.meter_forwards USING GIN (seal_ids)")

    op.execute("""
    CREATE TABLE pou.recon_runs (
      id                     TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      tenant_id              TEXT NOT NULL,
      buyer_id               TEXT NOT NULL REFERENCES pou.buyers(id),
      period_start           TIMESTAMPTZ NOT NULL,
      period_end             TIMESTAMPTZ NOT NULL,
      ledger_minutes         NUMERIC(12,3) NOT NULL,
      forwarded_minutes      NUMERIC(12,3) NOT NULL,
      stripe_minutes         NUMERIC(12,3),
      preview_usage_cents    INTEGER,
      preview_total_cents    INTEGER,
      expected_cents         INTEGER NOT NULL,
      status                 TEXT NOT NULL CHECK (status IN ('matched','mismatch','pending_aggregation','no_usage','error')),
      risk_score             INTEGER NOT NULL,
      risk_features          JSONB NOT NULL,
      risk_ai                JSONB,
      error                  TEXT,
      created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.findings (
      id               TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      run_id           TEXT NOT NULL REFERENCES pou.recon_runs(id),
      tenant_id        TEXT NOT NULL,
      buyer_id         TEXT NOT NULL REFERENCES pou.buyers(id),
      type             TEXT NOT NULL CHECK (type IN ('DUPLICATE_USAGE','ORPHAN_USAGE','MISSING_USAGE','STRIPE_MISMATCH','PRICE_MISMATCH')),
      delta_minutes    NUMERIC(12,3) NOT NULL,
      delta_cents      INTEGER NOT NULL,
      identifiers      TEXT[] NOT NULL,
      seal_ids         TEXT[] NOT NULL,
      facts            JSONB NOT NULL,
      ai_output        JSONB,
      guardrail        JSONB,
      proposed_action  TEXT NOT NULL CHECK (proposed_action IN ('cancel_meter_events','negative_meter_event','credit_note','investigate')),
      status           TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','approved','rejected','applied','failed')),
      created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.approvals (
      id             TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      target_type    TEXT NOT NULL CHECK (target_type IN ('finding','dispute')),
      target_id      TEXT NOT NULL,
      action         TEXT NOT NULL,
      payload        JSONB NOT NULL,
      payload_hash   TEXT NOT NULL,
      approver       TEXT NOT NULL,
      reason         TEXT,
      stripe_response JSONB,
      decided_at     TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.receipts (
      id                 TEXT PRIMARY KEY,
      tenant_id          TEXT NOT NULL,
      buyer_id           TEXT NOT NULL REFERENCES pou.buyers(id),
      stripe_invoice_id  TEXT UNIQUE NOT NULL,
      hosted_invoice_url TEXT,
      payment_intent_id  TEXT,
      charge_id          TEXT,
      period_start       TIMESTAMPTZ NOT NULL,
      period_end         TIMESTAMPTZ NOT NULL,
      minutes            NUMERIC(12,3) NOT NULL,
      amount_cents       INTEGER NOT NULL,
      seal_count         INTEGER NOT NULL,
      period_root        TEXT NOT NULL,
      breakdown          JSONB NOT NULL,
      summary            JSONB,
      guardrail          JSONB,
      stamped            BOOLEAN NOT NULL DEFAULT false,
      status             TEXT NOT NULL CHECK (status IN ('draft','open','paid','uncollectible','void')),
      created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.receipt_views (
      id          TEXT PRIMARY KEY,
      receipt_id  TEXT NOT NULL REFERENCES pou.receipts(id),
      viewed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
      ip          INET,
      user_agent  TEXT
    )
    """)

    op.execute("""
    CREATE TABLE pou.receipt_questions (
      id          TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      receipt_id  TEXT NOT NULL REFERENCES pou.receipts(id),
      question    TEXT NOT NULL,
      answer      JSONB NOT NULL,
      created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.documents (
      id         TEXT PRIMARY KEY,
      tenant_id  TEXT NOT NULL,
      kind       TEXT NOT NULL CHECK (kind IN ('terms','refund_policy','cancellation_policy','product_description')),
      title      TEXT NOT NULL,
      body       TEXT NOT NULL
    )
    """)

    op.execute("""
    CREATE TABLE pou.disputes (
      id                   TEXT PRIMARY KEY,
      tenant_id            TEXT NOT NULL,
      buyer_id             TEXT REFERENCES pou.buyers(id),
      receipt_id           TEXT REFERENCES pou.receipts(id),
      charge_id            TEXT NOT NULL,
      payment_intent_id    TEXT,
      invoice_id           TEXT,
      amount_cents         INTEGER NOT NULL,
      currency             TEXT NOT NULL,
      reason               TEXT NOT NULL,
      stripe_status        TEXT NOT NULL,
      due_by               TIMESTAMPTZ,
      smart_status         TEXT,
      smart_recommended    JSONB,
      plan                 JSONB,
      pack_file_id         TEXT,
      receipt_file_id      TEXT,
      staged_at            TIMESTAMPTZ,
      submitted_at         TIMESTAMPTZ,
      outcome              TEXT,
      pack_billed          BOOLEAN NOT NULL DEFAULT false,
      created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.evidence_items (
      id                TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
      dispute_id        TEXT NOT NULL REFERENCES pou.disputes(id),
      stripe_field      TEXT NOT NULL,
      position          INTEGER NOT NULL,
      text              TEXT NOT NULL,
      claim_type        TEXT NOT NULL CHECK (claim_type IN ('usage','delivery','timing','access','billing','communication','policy')),
      citations         JSONB NOT NULL,
      source            TEXT NOT NULL CHECK (source IN ('ai','human','system')),
      guardrail_status  TEXT NOT NULL CHECK (guardrail_status IN ('green','amber','red')),
      guardrail_reasons JSONB NOT NULL,
      included          BOOLEAN NOT NULL DEFAULT true,
      created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.webhook_events (
      id            TEXT PRIMARY KEY,
      type          TEXT NOT NULL,
      hat           TEXT CHECK (hat IN ('A','B')),
      object_id     TEXT,
      payload       JSONB NOT NULL,
      received_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
      processed_at  TIMESTAMPTZ,
      status        TEXT NOT NULL DEFAULT 'received' CHECK (status IN ('received','processed','ignored','error')),
      error         TEXT,
      summary       TEXT
    )
    """)

    op.execute("""
    CREATE TABLE pou.platform_usage (
      identifier  TEXT PRIMARY KEY,
      tenant_id   TEXT NOT NULL REFERENCES pou.tenants(id),
      meter       TEXT NOT NULL CHECK (meter IN ('pou_sealed_events','pou_evidence_packs')),
      value       NUMERIC(12,3) NOT NULL,
      status      TEXT NOT NULL CHECK (status IN ('sent','failed')),
      stripe_error TEXT,
      sent_at     TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    op.execute("""
    CREATE TABLE pou.activity (
      id          BIGSERIAL PRIMARY KEY,
      tenant_id   TEXT,
      buyer_id    TEXT,
      kind        TEXT NOT NULL,
      level       TEXT NOT NULL DEFAULT 'info' CHECK (level IN ('info','success','warning','error')),
      message     TEXT NOT NULL,
      ref         TEXT,
      created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)
    op.execute("CREATE INDEX activity_recent ON pou.activity (created_at DESC)")

    op.execute("""
    CREATE TABLE pou.ai_cache (
      cache_key   TEXT PRIMARY KEY,
      role        TEXT NOT NULL,
      output      JSONB NOT NULL,
      created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

    # ===== VoiceNow schema =====

    op.execute("""
    CREATE TABLE voicenow.jobs (
      id                 TEXT PRIMARY KEY,
      buyer_ref          TEXT NOT NULL,
      stripe_customer_id TEXT NOT NULL,
      filename           TEXT NOT NULL,
      minutes            NUMERIC(12,3) NOT NULL,
      project            TEXT NOT NULL,
      batch_id           TEXT,
      status             TEXT NOT NULL CHECK (status IN ('queued','processing','completed','failed')),
      created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
      completed_at       TIMESTAMPTZ
    )
    """)

    op.execute("""
    CREATE TABLE voicenow.local_seals (
      seal_id            TEXT PRIMARY KEY,
      buyer_ref          TEXT NOT NULL,
      seq                INTEGER NOT NULL,
      canonical_json     JSONB NOT NULL,
      prev_hash          TEXT NOT NULL,
      seal_hash          TEXT NOT NULL,
      notary_sig         TEXT NOT NULL,
      notary_received_at TIMESTAMPTZ NOT NULL,
      tampered_original  JSONB,
      UNIQUE (buyer_ref, seq)
    )
    """)


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS voicenow CASCADE")
    op.execute("DROP SCHEMA IF EXISTS pou CASCADE")
