"""Replace VoiceNow with AgentNow, rename minutes -> tokens.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""
from typing import Sequence, Union
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create agentnow schema
    op.execute("CREATE SCHEMA IF NOT EXISTS agentnow")

    # 2. Rename pou columns: minutes -> tokens
    op.execute("ALTER TABLE pou.seals RENAME COLUMN minutes TO tokens")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN ledger_minutes TO ledger_tokens")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN forwarded_minutes TO forwarded_tokens")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN stripe_minutes TO stripe_tokens")
    op.execute("ALTER TABLE pou.findings RENAME COLUMN delta_minutes TO delta_tokens")
    op.execute("ALTER TABLE pou.receipts RENAME COLUMN minutes TO tokens")

    # 3. Create agentnow.runs table
    op.execute("""
    CREATE TABLE agentnow.runs (
      id                 TEXT PRIMARY KEY,
      buyer_ref          TEXT NOT NULL,
      stripe_customer_id TEXT NOT NULL,
      task               TEXT NOT NULL,
      model              TEXT NOT NULL,
      input_tokens       INTEGER NOT NULL,
      output_tokens      INTEGER NOT NULL,
      tool_calls         INTEGER NOT NULL DEFAULT 0,
      cost_cents         NUMERIC(12,4) NOT NULL,
      tokens             NUMERIC(12,3) NOT NULL,
      project            TEXT NOT NULL,
      batch_id           TEXT,
      status             TEXT NOT NULL CHECK (status IN ('queued','processing','completed','failed')),
      created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
      completed_at       TIMESTAMPTZ
    )
    """)

    # 4. Create agentnow.local_seals table
    op.execute("""
    CREATE TABLE agentnow.local_seals (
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

    # 5. Drop old voicenow schema
    op.execute("DROP SCHEMA IF EXISTS voicenow CASCADE")


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS agentnow CASCADE")
    op.execute("ALTER TABLE pou.seals RENAME COLUMN tokens TO minutes")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN ledger_tokens TO ledger_minutes")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN forwarded_tokens TO forwarded_minutes")
    op.execute("ALTER TABLE pou.recon_runs RENAME COLUMN stripe_tokens TO stripe_minutes")
    op.execute("ALTER TABLE pou.findings RENAME COLUMN delta_tokens TO delta_minutes")
    op.execute("ALTER TABLE pou.receipts RENAME COLUMN tokens TO minutes")
