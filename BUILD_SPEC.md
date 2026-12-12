# ProofOfUse: Build Specification

Version 1.0 · 11 December 2026 · Companion to *ProofOfUse Pitch, Demo Playbook and Implementation Blueprint v2.0*.

This file is written for a coding agent (Claude Code) and for the team. It is the single source of truth for **what to build**. Build it in the order given in S16, and do not move to the next step until that step's check passes. Where this file and the pitch document differ on build details, **this file wins**.

Conventions used below:

- Money is stored as **integer cents** (`amount_cents`). Minutes are `NUMERIC(12,3)`. Never use floats for money.
- Every timestamp is `TIMESTAMPTZ` in UTC. The UI shows the user's local time.
- "Hat A" means ProofOfUse billing its own customers (merchants such as VoiceNow). "Hat B" means VoiceNow billing its own customers (buyers such as Acme). Both hats live in **one Stripe sandbox**.
- "Buyer" means one of VoiceNow's customers (Acme, Globex, Initech). "Merchant" or "tenant" means one of ProofOfUse's customers (VoiceNow, LinguaAPI, ScribeAI).
- All API paths start with `/api`. All JSON keys use `snake_case`.

## S1. What to build: five pieces

| # | Piece | What it is | Where it lives |
|---|---|---|---|
| 1 | **Fake VoiceNow app** | A small "speech-to-text API company" with its own look. You pick which buyer you are acting as, upload an audio file (or type minutes), run a single job or a batch. There is **no real speech-to-text**: a job "processes" for 1–2 seconds and completes with the file's duration as minutes. It has an admin drawer with **Retry bug**, **Tamper** and **Undo tamper** buttons. VoiceNow keeps its own local copy of every seal in its own database schema. | React route `/voicenow`; backend router `/api/voicenow/*`; Postgres schema `voicenow` |
| 2 | **ProofOfUse SDK** | A small Python package VoiceNow's backend calls when a job completes. It builds the seal (hash chain), stores VoiceNow's local copy, sends the seal to the ProofOfUse notary, and forwards usage to Stripe through ProofOfUse (so ProofOfUse sees every meter-event identifier). | `sdk/proofofuse_sdk/` (imported by the VoiceNow router) |
| 3 | **ProofOfUse backend** | FastAPI service: notary, ledger, meter forwarder, reconciliation, AI, guardrail, receipts, disputes, webhooks, ProofOfUse's own billing, demo controls. | `backend/app/` |
| 4 | **ProofOfUse dashboard** | React app used by the merchant (VoiceNow's finance/billing team): Customers home, merchant switcher, customer detail (Usage, Reconcile, Receipts, Disputes), Billing, Activity, Stripe setup. | `frontend/src/` routes under `/` |
| 5 | **Public receipt page** | The page Acme (the buyer) opens from its Stripe invoice: itemised usage, AI summary with citations, "Verify" button, "Ask about this bill" box. | React route `/r/:receiptId`; backend `/api/public/*` |

Plus a hidden **demo control panel** (`/demo`) and setup/seed/reset scripts.

## S2. Fixed tech stack

Do not substitute any of these.

| Layer | Choice | Notes |
|---|---|---|
| Backend language | Python 3.12 | |
| Web framework | FastAPI + Uvicorn | Async endpoints are fine; Stripe and Anthropic SDK calls may run in a thread pool (`run_in_threadpool`). |
| ORM / migrations | SQLAlchemy 2.x (typed ORM) + Alembic | One initial migration creates everything in S5. |
| DB driver | `psycopg[binary]` 3.x | |
| Database | PostgreSQL 16 | Run with Docker Compose. Two schemas: `pou` and `voicenow`. |
| Validation | Pydantic v2 | Request/response models in `app/schemas.py`. |
| Stripe | `stripe` Python SDK (latest), using `stripe.StripeClient` | Plus the Stripe CLI for webhook forwarding. |
| AI | `anthropic` Python SDK (latest), model `claude-opus-5-5` | Structured outputs (JSON schema). See S11. |
| PDF | `reportlab` | Evidence pack and receipt PDFs. |
| Background work | FastAPI `BackgroundTasks` + a small asyncio poller | No Celery/Redis. |
| Tests | `pytest` | Guardrail, seal, reconcile, risk have unit tests. |
| Frontend | React 18 + TypeScript + Vite | A plain single-page app; no server-side rendering framework. |
| Routing | `react-router-dom` v6 | |
| Data fetching | `@tanstack/react-query` v5 | Live screens poll every 2 seconds (`refetchInterval: 2000`). |
| Styling | Tailwind CSS v3 | Plus `lucide-react` icons. No other component library required. |
| Formatting | `Intl.NumberFormat` | `$1,200.00`, `10,000 min`. |

## S3. Repository layout

```
proofofuse/
  docker-compose.yml          # postgres:16 on 5432, volume pgdata
  Makefile                    # make db, make migrate, make setup, make seed, make reset, make dev, make test
  .env.example
  README.md                   # how to run (copy of S16 step 1)
  backend/
    pyproject.toml            # fastapi uvicorn sqlalchemy alembic psycopg[binary] pydantic stripe anthropic reportlab python-dotenv pytest httpx
    alembic.ini
    alembic/versions/0001_initial.py
    app/
      main.py                 # FastAPI app, CORS for http://localhost:5173, routers, startup poller
      config.py               # Settings (pydantic-settings) from env
      db.py                   # engine, SessionLocal, get_db dependency
      models.py               # SQLAlchemy models for every table in S5
      schemas.py              # Pydantic request/response models in S7
      routers/
        sdk.py                # /api/sdk/*          (called by the SDK only)
        voicenow.py           # /api/voicenow/*     (the fake VoiceNow app's backend)
        merchants.py          # /api/merchants/*
        buyers.py             # /api/buyers/*       (usage, verify)
        reconcile.py          # /api/buyers/{id}/reconcile, /api/findings/*
        receipts.py           # /api/receipts/*
        disputes.py           # /api/disputes/*, /api/evidence-items/*
        billing.py            # /api/billing/*      (Hat A: ProofOfUse bills merchants)
        activity.py           # /api/activity
        public.py             # /api/public/*       (receipt page; no auth)
        setup.py              # /api/setup/status
        demo.py               # /api/demo/*
        webhooks.py           # /api/webhooks/stripe
      services/
        stripe_client.py      # the ONLY module that imports stripe; stripe_for(hat) helper
        seal.py               # canonical JSON, sha256 chain, verify
        merkle.py             # merkle root of seal hashes
        notary.py             # HMAC signature
        forwarder.py          # guard/observe logic, meter events, platform usage
        periods.py            # buyer "now" (test clock aware) and billing period lookup
        reconcile.py          # the S9 algorithm
        risk.py               # S12 score
        receipts.py           # invoice stamping, receipt build
        evidence.py           # dispute -> seals -> evidence items
        pdf.py                # reportlab builders
        ai.py                 # anthropic calls, schemas, cache
        guardrail.py          # S11 deterministic checks
        activity.py           # log_activity()
      prompts/                # one .md system prompt per AI role (S11)
    scripts/
      setup_stripe.py         # S8, idempotent
      seed.py                 # S8 seed data
      reset.py                # truncate pou/voicenow tables (except settings) and re-seed
    tests/
      test_seal.py test_guardrail.py test_reconcile.py test_risk.py
  sdk/
    proofofuse_sdk/__init__.py
    proofofuse_sdk/client.py  # ProofOfUseClient (S6)
    proofofuse_sdk/seal.py    # shared canonical/sha256 helpers (same algorithm as backend)
  frontend/
    package.json vite.config.ts tailwind.config.js index.html
    src/
      main.tsx App.tsx
      api/client.ts           # fetch wrapper, base URL from VITE_API_URL
      api/types.ts            # TS types mirroring S7 responses
      lib/format.ts           # money, minutes, dates, hashes (9f3a…c21)
      components/             # AppShell, MerchantSwitcher, StatusPill, BigNumber, RiskGauge,
                              # CitationChip, SealDrawer, ActivityDrawer, DataTable, EmptyState,
                              # ErrorBanner, Skeleton, ConfirmDialog, StripeLink, ClockChip
      pages/
        CustomersHome.tsx
        CustomerDetail.tsx    # header + tabs
        tabs/UsageTab.tsx ReconcileTab.tsx ReceiptsTab.tsx DisputesTab.tsx
        DisputeCase.tsx
        Billing.tsx
        Activity.tsx
        SetupStatus.tsx
        VoiceNowApp.tsx
        PublicReceipt.tsx
        DemoPanel.tsx
```

## S4. Environment variables

`.env` at repo root (never committed; `.env.example` lists the names).

| Name | Example | Used by | Notes |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://pou:pou@localhost:5432/pou` | backend | |
| `STRIPE_SECRET_KEY` | `sk_test_...` | backend, scripts | Server only. |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` | backend | From `stripe listen` output. |
| `STRIPE_API_VERSION` | *(blank = SDK default)* | backend | Set only if pre-check 10 shows Smart Disputes fields need a preview version; then use it **only** for dispute retrieve/update calls. |
| `STRIPE_DASHBOARD_BASE` | `https://dashboard.stripe.com/test` | frontend via `/api/setup/status` | For "Open in Stripe" links. Sandboxes may use an account-specific path; paste what your browser shows. |
| `ANTHROPIC_API_KEY` | `sk-ant-...` | backend | Server only. |
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | backend | |
| `AI_TIMEOUT_SECONDS` | `8` | backend | After this, use cached output if one exists (S11). |
| `NOTARY_HMAC_KEY` | 64 hex chars | backend | `python -c "import secrets;print(secrets.token_hex(32))"` |
| `POU_SDK_KEY` | `pou_sdk_voicenow_...` | backend + SDK | Stored hashed in `pou.tenants.sdk_key_hash`. |
| `PUBLIC_BASE_URL` | `http://localhost:5173` | backend | Used in receipt links printed on Stripe invoices. |
| `TEAM_PREFIX` | `TEAMNAME_` | scripts | Prefix for every Stripe object name (shared sandbox). |
| `VITE_API_URL` | `http://localhost:8000` | frontend | |

## S5. Database schema (PostgreSQL)

Create with one Alembic migration. `pou` holds ProofOfUse data; `voicenow` holds the fake VoiceNow app's own data (so "tampering with VoiceNow's records" really edits a different store than the notary).

```sql
CREATE SCHEMA IF NOT EXISTS pou;
CREATE SCHEMA IF NOT EXISTS voicenow;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Key/value store for Stripe object IDs written by setup_stripe.py and demo state
CREATE TABLE pou.settings (
  key   TEXT PRIMARY KEY,           -- e.g. 'meter_vn', 'price_vn_standard', 'clock_acme', 'ai_cache_mode'
  value JSONB NOT NULL
);

-- ProofOfUse's customers (merchants). Hat A.
CREATE TABLE pou.tenants (
  id                    TEXT PRIMARY KEY,           -- 'voicenow', 'linguaapi', 'scribeai'
  name                  TEXT NOT NULL,              -- 'VoiceNow'
  tagline               TEXT,                       -- 'Speech-to-text API · San Francisco'
  data_source           TEXT NOT NULL CHECK (data_source IN ('live','sample')),  -- live = real Hat B data
  stripe_customer_id    TEXT UNIQUE,                -- Hat A customer
  stripe_subscription_id TEXT,
  stripe_schedule_id    TEXT,
  credit_grant_id       TEXT,
  sdk_key_hash          TEXT,                       -- sha256 of POU_SDK_KEY (live tenant only)
  mode                  TEXT NOT NULL DEFAULT 'observe' CHECK (mode IN ('observe','guard')),
  sample_stats          JSONB,                      -- sample tenants only: {events_sealed, packs_used}
  created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A merchant's customers (buyers). Hat B for live tenants; sample rows for sample tenants.
CREATE TABLE pou.buyers (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id              TEXT NOT NULL REFERENCES pou.tenants(id),
  external_ref           TEXT NOT NULL,             -- 'acme', 'globex', 'initech'
  name                   TEXT NOT NULL,             -- 'Acme Corp'
  country                TEXT NOT NULL,             -- 'US'
  email                  TEXT,                      -- synthetic, e.g. 'billing@acme.example'
  stripe_customer_id     TEXT,                      -- Hat B customer (live only)
  stripe_subscription_id TEXT,
  stripe_price_id        TEXT,
  price_label            TEXT NOT NULL,             -- '$0.10 / min' (cached from Stripe price)
  unit_amount_cents      NUMERIC(12,4) NOT NULL,    -- 10 or 8 (cached from Stripe price)
  test_clock_id          TEXT,                      -- Acme only
  is_sample              BOOLEAN NOT NULL DEFAULT false,
  sample_row             JSONB,                     -- sample tenants only: precomputed table values
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, external_ref),
  UNIQUE (tenant_id, stripe_customer_id)
);

-- The notary copy of every seal. One hash chain per (tenant, buyer).
CREATE TABLE pou.seals (
  seal_id            TEXT PRIMARY KEY,              -- 'seal_acme_000417'  (seal_<buyer_ref>_<seq 6 digits>)
  tenant_id          TEXT NOT NULL REFERENCES pou.tenants(id),
  buyer_id           UUID NOT NULL REFERENCES pou.buyers(id),
  stripe_customer_id TEXT NOT NULL,                 -- same ID sent in the meter event payload
  seq                INTEGER NOT NULL,              -- 1,2,3... per (tenant, buyer)
  job_id             TEXT NOT NULL,
  batch_id           TEXT,                          -- 'b_0417' or NULL for single jobs
  minutes            NUMERIC(12,3) NOT NULL,
  completed_at       TIMESTAMPTZ NOT NULL,          -- simulated time for test-clock buyers
  api_key_id         TEXT NOT NULL,                 -- 'key_…a91'
  ip                 INET NOT NULL,
  project            TEXT NOT NULL,                 -- 'support-assist' | 'sales-calls' | 'qa'
  output_hash        TEXT NOT NULL,                 -- sha256 of the (fake) transcript
  canonical_json     JSONB NOT NULL,                -- exactly what was hashed
  prev_hash          TEXT NOT NULL,                 -- 64 zeros for seq=1
  seal_hash          TEXT NOT NULL,
  notary_sig         TEXT NOT NULL,                 -- HMAC (S6)
  notary_received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, buyer_id, seq),
  UNIQUE (tenant_id, job_id)
);
CREATE INDEX seals_by_customer_time ON pou.seals (tenant_id, stripe_customer_id, completed_at);

-- Every usage report ProofOfUse forwarded (or blocked) to Stripe.
CREATE TABLE pou.meter_forwards (
  identifier         TEXT PRIMARY KEY,              -- Stripe meter event identifier: seal_id (single job) or 'fwd_<batch_id>' / 'fwd_<batch_id>_retry'
  tenant_id          TEXT NOT NULL REFERENCES pou.tenants(id),
  buyer_id           UUID NOT NULL REFERENCES pou.buyers(id),
  stripe_customer_id TEXT NOT NULL,
  event_name         TEXT NOT NULL,                 -- 'vn_transcription_minutes'
  value              NUMERIC(12,3) NOT NULL,        -- minutes
  seal_ids           TEXT[] NOT NULL,
  event_timestamp    TIMESTAMPTZ NOT NULL,          -- timestamp sent to Stripe
  source             TEXT NOT NULL CHECK (source IN ('sdk','seed','retry_bug')),
  status             TEXT NOT NULL CHECK (status IN ('pending','sent','failed','blocked')),
  blocked_reason     TEXT,
  stripe_error       TEXT,
  adjustment_status  TEXT NOT NULL DEFAULT 'none' CHECK (adjustment_status IN ('none','pending','cancelled','negated','failed')),
  sent_at            TIMESTAMPTZ,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX forwards_by_buyer ON pou.meter_forwards (tenant_id, buyer_id, event_timestamp);
CREATE INDEX forwards_seal_ids ON pou.meter_forwards USING GIN (seal_ids);

CREATE TABLE pou.recon_runs (
  id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id              TEXT NOT NULL,
  buyer_id               UUID NOT NULL REFERENCES pou.buyers(id),
  period_start           TIMESTAMPTZ NOT NULL,
  period_end             TIMESTAMPTZ NOT NULL,
  ledger_minutes         NUMERIC(12,3) NOT NULL,   -- L
  forwarded_minutes      NUMERIC(12,3) NOT NULL,   -- F (sent, not cancelled)
  stripe_minutes         NUMERIC(12,3),            -- S (NULL if Stripe call failed)
  preview_usage_cents    INTEGER,                  -- usage line(s) in Stripe invoice preview
  preview_total_cents    INTEGER,
  expected_cents         INTEGER NOT NULL,         -- L x unit price
  status                 TEXT NOT NULL CHECK (status IN ('matched','mismatch','pending_aggregation','no_usage','error')),
  risk_score             INTEGER NOT NULL,
  risk_features          JSONB NOT NULL,
  risk_ai                JSONB,                    -- AI reasons (S11 role 2)
  error                  TEXT,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.findings (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id           UUID NOT NULL REFERENCES pou.recon_runs(id),
  tenant_id        TEXT NOT NULL,
  buyer_id         UUID NOT NULL REFERENCES pou.buyers(id),
  type             TEXT NOT NULL CHECK (type IN ('DUPLICATE_USAGE','ORPHAN_USAGE','MISSING_USAGE','STRIPE_MISMATCH','PRICE_MISMATCH')),
  delta_minutes    NUMERIC(12,3) NOT NULL,         -- positive = overbilled
  delta_cents      INTEGER NOT NULL,
  identifiers      TEXT[] NOT NULL,                -- forwards to act on
  seal_ids         TEXT[] NOT NULL,                -- evidence for the finding
  facts            JSONB NOT NULL,                 -- deterministic facts given to the AI (S9)
  ai_output        JSONB,                          -- S11 role 1 result
  guardrail        JSONB,                          -- per-sentence verdicts
  proposed_action  TEXT NOT NULL CHECK (proposed_action IN ('cancel_meter_events','negative_meter_event','credit_note','investigate')),
  status           TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','approved','rejected','applied','failed')),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.approvals (
  id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  target_type    TEXT NOT NULL CHECK (target_type IN ('finding','dispute')),
  target_id      TEXT NOT NULL,
  action         TEXT NOT NULL,                    -- 'cancel_meter_events' | 'reject' | 'stage_evidence' | 'submit_evidence'
  payload        JSONB NOT NULL,                   -- exact request(s) to Stripe
  payload_hash   TEXT NOT NULL,                    -- sha256 of canonical payload
  approver       TEXT NOT NULL,                    -- name typed in the UI, e.g. 'Priya (Finance)'
  reason         TEXT,
  stripe_response JSONB,
  decided_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.receipts (
  id                 TEXT PRIMARY KEY,             -- 'ACME-2026-12' (buyer ref upper + period end year-month)
  tenant_id          TEXT NOT NULL,
  buyer_id           UUID NOT NULL REFERENCES pou.buyers(id),
  stripe_invoice_id  TEXT UNIQUE NOT NULL,
  hosted_invoice_url TEXT,
  payment_intent_id  TEXT,                         -- filled on invoice.paid
  charge_id          TEXT,
  period_start       TIMESTAMPTZ NOT NULL,
  period_end         TIMESTAMPTZ NOT NULL,
  minutes            NUMERIC(12,3) NOT NULL,
  amount_cents       INTEGER NOT NULL,
  seal_count         INTEGER NOT NULL,
  period_root        TEXT NOT NULL,                -- Merkle root (S10)
  breakdown          JSONB NOT NULL,               -- [{project, minutes, jobs, amount_cents}]
  summary            JSONB,                        -- S11 role 3 output
  guardrail          JSONB,
  stamped            BOOLEAN NOT NULL DEFAULT false,
  status             TEXT NOT NULL CHECK (status IN ('draft','open','paid','uncollectible','void')),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.receipt_views (
  id          TEXT PRIMARY KEY,                    -- 'rv_' + 12 random chars
  receipt_id  TEXT NOT NULL REFERENCES pou.receipts(id),
  viewed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),  -- simulated time for test-clock buyers
  ip          INET,
  user_agent  TEXT
);

CREATE TABLE pou.receipt_questions (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  receipt_id  TEXT NOT NULL REFERENCES pou.receipts(id),
  question    TEXT NOT NULL,
  answer      JSONB NOT NULL,                      -- S11 role 6 output + guardrail
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Merchant policy documents that evidence may cite (seeded).
CREATE TABLE pou.documents (
  id         TEXT PRIMARY KEY,                     -- 'doc_voicenow_terms', 'doc_voicenow_refund'
  tenant_id  TEXT NOT NULL,
  kind       TEXT NOT NULL CHECK (kind IN ('terms','refund_policy','cancellation_policy','product_description')),
  title      TEXT NOT NULL,
  body       TEXT NOT NULL
);

CREATE TABLE pou.disputes (
  id                   TEXT PRIMARY KEY,           -- Stripe dispute id 'dp_...'
  tenant_id            TEXT NOT NULL,
  buyer_id             UUID REFERENCES pou.buyers(id),
  receipt_id           TEXT REFERENCES pou.receipts(id),
  charge_id            TEXT NOT NULL,
  payment_intent_id    TEXT,
  invoice_id           TEXT,
  amount_cents         INTEGER NOT NULL,
  currency             TEXT NOT NULL,
  reason               TEXT NOT NULL,              -- Stripe reason code
  stripe_status        TEXT NOT NULL,              -- needs_response, under_review, won, lost, warning_needs_response, ...
  due_by               TIMESTAMPTZ,
  smart_status         TEXT,                       -- available | requires_evidence | unavailable | NULL
  smart_recommended    JSONB,                      -- recommended_evidence array as returned
  plan                 JSONB,                      -- S11 role 4 output (fields -> items)
  pack_file_id         TEXT,                       -- Stripe file id of evidence PDF
  receipt_file_id      TEXT,
  staged_at            TIMESTAMPTZ,
  submitted_at         TIMESTAMPTZ,
  outcome              TEXT,                       -- won | lost | NULL
  pack_billed          BOOLEAN NOT NULL DEFAULT false,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.evidence_items (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  dispute_id        TEXT NOT NULL REFERENCES pou.disputes(id),
  stripe_field      TEXT NOT NULL,                 -- 'access_activity_log', 'service_date', 'product_description', 'uncategorized_text', ...
  position          INTEGER NOT NULL,              -- order within the field
  text              TEXT NOT NULL,
  claim_type        TEXT NOT NULL CHECK (claim_type IN ('usage','delivery','timing','access','billing','communication','policy')),
  citations         JSONB NOT NULL,                -- {"seal_ids":[],"stripe_refs":[],"record_ids":[]}
  source            TEXT NOT NULL CHECK (source IN ('ai','human','system')),
  guardrail_status  TEXT NOT NULL CHECK (guardrail_status IN ('green','amber','red')),
  guardrail_reasons JSONB NOT NULL,                -- list of strings
  included          BOOLEAN NOT NULL DEFAULT true, -- red items are forced false
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pou.webhook_events (
  id            TEXT PRIMARY KEY,                  -- Stripe event id 'evt_...'
  type          TEXT NOT NULL,
  hat           TEXT CHECK (hat IN ('A','B')),
  object_id     TEXT,
  payload       JSONB NOT NULL,
  received_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at  TIMESTAMPTZ,
  status        TEXT NOT NULL DEFAULT 'received' CHECK (status IN ('received','processed','ignored','error')),
  error         TEXT,
  summary       TEXT                               -- one line for the UI
);

-- ProofOfUse's own usage reported to Stripe (Hat A).
CREATE TABLE pou.platform_usage (
  identifier  TEXT PRIMARY KEY,                    -- 'pse_<forward identifier>' or 'pack_<dispute id>'
  tenant_id   TEXT NOT NULL REFERENCES pou.tenants(id),
  meter       TEXT NOT NULL CHECK (meter IN ('pou_sealed_events','pou_evidence_packs')),
  value       NUMERIC(12,3) NOT NULL,
  status      TEXT NOT NULL CHECK (status IN ('sent','failed')),
  stripe_error TEXT,
  sent_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One line per thing that happened; drives the Activity drawer and page.
CREATE TABLE pou.activity (
  id          BIGSERIAL PRIMARY KEY,
  tenant_id   TEXT,
  buyer_id    UUID,
  kind        TEXT NOT NULL,     -- 'webhook','seal','forward','blocked','reconcile','approval','adjustment','receipt','dispute','evidence','ai','billing','demo','error'
  level       TEXT NOT NULL DEFAULT 'info' CHECK (level IN ('info','success','warning','error')),
  message     TEXT NOT NULL,     -- 'invoice.created → seal stamped on in_123'
  ref         TEXT,              -- object id to link to
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX activity_recent ON pou.activity (created_at DESC);

CREATE TABLE pou.ai_cache (
  cache_key   TEXT PRIMARY KEY,  -- sha256(role + canonical input)
  role        TEXT NOT NULL,
  output      JSONB NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ===== VoiceNow's own data (the fake merchant app) =====
CREATE TABLE voicenow.jobs (
  id                 TEXT PRIMARY KEY,             -- 'job_acme_000417'
  buyer_ref          TEXT NOT NULL,
  stripe_customer_id TEXT NOT NULL,
  filename           TEXT NOT NULL,
  minutes            NUMERIC(12,3) NOT NULL,
  project            TEXT NOT NULL,
  batch_id           TEXT,
  status             TEXT NOT NULL CHECK (status IN ('queued','processing','completed','failed')),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  completed_at       TIMESTAMPTZ
);

CREATE TABLE voicenow.local_seals (
  seal_id            TEXT PRIMARY KEY,
  buyer_ref          TEXT NOT NULL,
  seq                INTEGER NOT NULL,
  canonical_json     JSONB NOT NULL,               -- Tamper edits minutes here
  prev_hash          TEXT NOT NULL,
  seal_hash          TEXT NOT NULL,
  notary_sig         TEXT NOT NULL,
  notary_received_at TIMESTAMPTZ NOT NULL,
  tampered_original  JSONB,                        -- set by Tamper so Undo can restore
  UNIQUE (buyer_ref, seq)
);
```

**Multi-customer separation (why one buyer's dispute never touches another's data):** every seal row carries `tenant_id`, `buyer_id` and `stripe_customer_id` (the same Stripe customer ID sent in the meter event payload). Each buyer has its own chain (`seq` restarts at 1 per buyer). Every query in reconcile, receipts and evidence filters on `(tenant_id, stripe_customer_id, completed_at range)` using `seals_by_customer_time`. Evidence for Acme is built only from Acme's rows; the guardrail rejects any citation whose seal belongs to another buyer (S11).

## S6. Seal, notary and SDK

### Canonical JSON and hashing (identical in `sdk/proofofuse_sdk/seal.py` and `backend/app/services/seal.py`)

```python
CANON_FIELDS = ["tenant_id","stripe_customer_id","buyer_ref","seq","job_id","batch_id",
                "minutes","completed_at","api_key_id","ip","project","output_hash"]

def canonical(record: dict) -> str:
    d = {k: record[k] for k in CANON_FIELDS}
    d["minutes"] = f"{Decimal(str(d['minutes'])):.3f}"          # '5.000'
    d["completed_at"] = to_utc_iso(d["completed_at"])            # '2026-12-03T02:14:00Z'
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

GENESIS = "0" * 64
def seal_hash(prev_hash: str, canonical_str: str) -> str:
    return hashlib.sha256((prev_hash + canonical_str).encode("utf-8")).hexdigest()

def notary_sig(key_hex: str, tenant_id, seal_id, seal_hash, received_at_iso) -> str:
    msg = f"{tenant_id}|{seal_id}|{seal_hash}|{received_at_iso}".encode()
    return hmac.new(bytes.fromhex(key_hex), msg, hashlib.sha256).hexdigest()
```

`output_hash` = sha256 of the fake transcript text `f"transcript:{job_id}:{minutes}"`.

### Merkle root (`services/merkle.py`)

Leaves = `seal_hash` values ordered by `(seq)`. Pairwise `sha256(left + right)` on hex strings; if a level has an odd count, duplicate the last. Root of zero leaves = sha256(""). Display as `9f3a…c21` (first 4, last 3).

### SDK (`ProofOfUseClient`)

```python
client = ProofOfUseClient(base_url, sdk_key, tenant_id="voicenow", local_store=VoiceNowLocalStore(db))

client.seal_job(buyer_ref, stripe_customer_id, job) -> SealResult       # one job
client.seal_jobs(buyer_ref, stripe_customer_id, jobs) -> list[SealResult] # many jobs, one HTTP call
client.report_usage(identifier, stripe_customer_id, buyer_ref, value, seal_ids, timestamp, source="sdk") -> ForwardResult
```

`seal_job` steps: read last local seal for the buyer (seq, seal_hash) or genesis → build record with `seq = last+1` → canonical → hash → `POST /api/sdk/seals` → on success write `voicenow.local_seals` with the notary signature. On HTTP failure: retry 3 times with backoff (0.5s, 1s, 2s), then raise; the job is marked `failed`.

`report_usage` calls `POST /api/sdk/meter-events`. The SDK never holds a Stripe key.

## S7. Backend API

Errors always return `{"error": {"code": "SNAKE_CASE", "message": "Human readable", "details": {...}}}` with a 4xx/5xx status. Lists return `{"items": [...]}`. Times are ISO 8601 strings.

### 7.1 SDK endpoints (header `X-POU-Key: <POU_SDK_KEY>`; 401 if missing/wrong)

**`POST /api/sdk/seals`** — notarise one or more seals for one buyer.

Request:
```json
{ "tenant_id": "voicenow", "buyer_ref": "acme", "stripe_customer_id": "cus_A",
  "seals": [ { "seal_id": "seal_acme_002000", "seq": 2000, "job_id": "job_acme_002000",
               "batch_id": null, "minutes": "5.000", "completed_at": "2026-12-20T10:00:00Z",
               "api_key_id": "key_…a91", "ip": "203.0.113.24", "project": "support-assist",
               "output_hash": "…64 hex…", "prev_hash": "…", "seal_hash": "…", "canonical": "{…}" } ] }
```
Server checks, in order, for each seal: buyer exists for tenant and `stripe_customer_id` matches; `seq` = notary's last seq for this buyer + 1 (else `409 SEQ_GAP`); `prev_hash` = notary's last `seal_hash` (else `409 CHAIN_MISMATCH`); recompute canonical from fields and `seal_hash` (else `422 HASH_INVALID`). Insert rows, sign each, log activity `seal`. Response `201`:
```json
{ "items": [ { "seal_id": "seal_acme_002000", "notary_sig": "…", "notary_received_at": "…" } ] }
```

**`POST /api/sdk/meter-events`** — forward usage to Stripe through ProofOfUse.

Request:
```json
{ "tenant_id": "voicenow", "buyer_ref": "acme", "stripe_customer_id": "cus_A",
  "identifier": "fwd_b_0417", "value": "2000.000", "seal_ids": ["seal_acme_001601", "…"],
  "timestamp": "2026-12-20T10:00:00Z", "source": "sdk" }
```
Logic (`services/forwarder.py`):
1. If `identifier` already exists → return the existing row (idempotent), `200`.
2. Compute `claimed` = seal IDs in this request already present in another forward with `status='sent'` and `adjustment_status NOT IN ('cancelled','negated')`.
3. If tenant `mode='guard'` and `claimed` non-empty → insert row `status='blocked'`, `blocked_reason='seals already billed by <identifier>'`, activity `blocked` (level warning), return `409 DOUBLE_CLAIM` with `details.claimed_by`.
4. Else insert `status='pending'`, call Stripe (Hat B) `POST /v1/billing/meter_events` with `event_name=settings.meter_vn_event_name`, `payload[stripe_customer_id]`, `payload[value]`, `identifier`, `timestamp` (unix), header `Idempotency-Key: <identifier>`. On success `status='sent'`, `sent_at=now()`; on error `status='failed'`, `stripe_error`.
5. Report platform usage (Hat A): meter event `pou_sealed_events`, customer = tenant's `stripe_customer_id`, value = `len(seal_ids)`, identifier `pse_<identifier>`; insert `pou.platform_usage`.
6. Activity `forward`. Response `201`:
```json
{ "identifier": "fwd_b_0417", "status": "sent", "claimed_seal_ids": [], "mode": "observe" }
```

### 7.2 Fake VoiceNow app endpoints (no auth; demo only)

| Method + path | Request | Response | Behaviour |
|---|---|---|---|
| `GET /api/voicenow/buyers` | – | `{items:[{ref,name,stripe_customer_id,price_label,clock_time}]}` | From `pou.buyers` where tenant = voicenow. `clock_time` = buyer "now" (S8.4). |
| `POST /api/voicenow/jobs` | `{buyer_ref, filename, minutes, project}` | `201 {job}` | Insert job `queued`; background: sleep 1.5s, set `processing`→`completed` with `completed_at` = buyer now; SDK `seal_job`; SDK `report_usage(identifier=seal_id, value=minutes, seal_ids=[seal_id])`. |
| `POST /api/voicenow/batches` | `{buyer_ref, count, minutes_each, project, batch_id?}` | `201 {batch_id, job_ids}` | Create `count` jobs, complete them, `seal_jobs` in one call, then **one** `report_usage(identifier='fwd_'+batch_id, value=count*minutes_each, seal_ids=all)`. `batch_id` default `b_` + 4 digits. |
| `GET /api/voicenow/jobs?buyer_ref=&limit=50` | – | `{items:[job]}` newest first | |
| `GET /api/voicenow/batches?buyer_ref=` | – | `{items:[{batch_id, jobs, minutes, forwarded_identifiers}]}` | For the Retry bug picker. |
| `POST /api/voicenow/admin/retry-bug` | `{buyer_ref, batch_id}` | `{identifier, status}` or 409 | Re-sends the batch's seal IDs and value with identifier `fwd_<batch_id>_retry` and `source='retry_bug'` (a **new** identifier, so Stripe's own dedupe can't catch it). In guard mode this returns the 409 from 7.1. |
| `POST /api/voicenow/admin/tamper` | `{seal_id, minutes}` | `{seal_id, before, after}` | Save original to `tampered_original`; set `canonical_json.minutes` (as `"50.000"`). Does **not** touch `pou.seals`. |
| `POST /api/voicenow/admin/untamper` | `{seal_id?}` | `{restored:[seal_id]}` | Restore all (or one) tampered local seals. |
| `GET /api/voicenow/admin/state` | – | `{mode, tampered:[seal_id], last_batch}` | |

### 7.3 Dashboard endpoints

| Method + path | Request | Response (shape) | Data sources |
|---|---|---|---|
| `GET /api/merchants` | – | `{items:[Merchant]}` | `pou.tenants`; Hat A Stripe: subscription (plan name, amount, status, current period), schedule phases, credit balance summary; DB: events sealed (count of seals; sample → `sample_stats`), packs used (sum `platform_usage` where meter=packs). |
| `GET /api/merchants/{tenant_id}/buyers` | – | `{tenant, kpis, items:[BuyerRow]}` | See BuyerRow below. |
| `POST /api/tenants/{tenant_id}/mode` | `{mode:'observe'\|'guard'}` | `{mode}` | Activity `demo`. |
| `GET /api/buyers/{buyer_id}` | – | `BuyerHeader` | DB + Stripe subscription + clock. |
| `GET /api/buyers/{buyer_id}/usage?period=current\|previous\|all&cursor=&limit=100` | – | `{totals, by_project, chain:{length, notarised, last_verified}, seals:[SealRow], forwards:[ForwardRow], next_cursor}` | DB only. |
| `GET /api/seals/{seal_id}` | – | `SealDetail` | DB: notary row + VoiceNow local row + forwards that include it. |
| `POST /api/buyers/{buyer_id}/verify-chain` | – | `VerifyResult` | Recompute VoiceNow local chain; compare each `seal_hash` with notary; first mismatch wins. |
| `POST /api/buyers/{buyer_id}/reconcile` | – | `ReconcileView` | Runs S9 synchronously (AI part may arrive later; poll). |
| `GET /api/buyers/{buyer_id}/reconcile/latest` | – | `ReconcileView` or `{run:null}` | DB. |
| `POST /api/findings/{finding_id}/approve` | `{approver}` | `{finding, approval}` | S9.4. |
| `POST /api/findings/{finding_id}/reject` | `{approver, reason}` | `{finding, approval}` | |
| `GET /api/buyers/{buyer_id}/receipts` | – | `{items:[ReceiptRow]}` | DB. |
| `GET /api/receipts/{receipt_id}` | – | `ReceiptDetail` (+ views, questions) | DB. |
| `GET /api/buyers/{buyer_id}/disputes` | – | `{items:[DisputeRow]}` | DB. |
| `GET /api/disputes/{dispute_id}` | – | `DisputeCase` | DB (+ refresh from Stripe if older than 10 s). |
| `POST /api/disputes/{dispute_id}/sentences` | `{stripe_field, text, claim_type?, citations?}` | `EvidenceItem` | Human-added sentence; guardrail runs immediately. |
| `PATCH /api/evidence-items/{id}` | `{included?, text?}` | `EvidenceItem` | Re-runs guardrail if text changes; red items cannot be included (`422 BLOCKED_BY_GUARDRAIL`). |
| `POST /api/disputes/{dispute_id}/regenerate` | – | `DisputeCase` | Re-run S11 role 4. |
| `POST /api/disputes/{dispute_id}/stage` | `{approver}` | `DisputeCase` | Build PDF → Files API → dispute update `submit=false`. |
| `POST /api/disputes/{dispute_id}/submit` | `{approver}` | `DisputeCase` | Dispute update `submit=true` (S10.3). |
| `GET /api/billing/{tenant_id}` | – | `BillingView` | Hat A Stripe: subscription/schedule, invoice preview, credit grants + balance, invoices list; DB platform usage. |
| `POST /api/billing/{tenant_id}/checkout` | – | `{url}` | Creates Checkout Session (S8.2) for tenants without a subscription. |
| `GET /api/activity?tenant_id=&buyer_id=&since_id=&limit=50` | – | `{items:[Activity], last_id}` | DB. |
| `GET /api/setup/status` | – | `{stripe:{…ids, ok}, webhooks:{last_event_at}, ai:{ok}, dashboard_base}` | settings + quick checks. |

**Key response shapes** (mirror them in `frontend/src/api/types.ts`):

```ts
type Merchant = { id: string; name: string; tagline: string; data_source: 'live'|'sample';
  plan: { name: string; amount_cents: number; interval: 'month'; status: string; next_change?: string };  // next_change from schedule e.g. 'Pilot ends Jan 11 → $49/mo'
  events_sealed: number; packs_used: number; credit_left_cents: number; mode: 'observe'|'guard'; buyers: number };

type BuyerRow = { id: string; name: string; country: string; is_sample: boolean;
  price_rule: string;                 // from Stripe price: '$0.10 / min' or '$0.08 / min (volume)'
  period: { start: string; end: string; clock: 'test_clock'|'real' };
  sealed_minutes: number;             // ProofOfUse ledger L
  stripe_minutes: number|null;        // Stripe meter summary S
  invoice_preview_cents: number|null; // Stripe invoice preview total
  status: 'matched'|'mismatch'|'pending_aggregation'|'no_usage'|'error'|'not_run';
  risk_score: number|null;            // 0-100
  open_findings: number; open_disputes: number; last_reconciled_at: string|null };

type Kpis = { buyers: number; sealed_minutes: number; at_risk_cents: number; open_findings: number; open_disputes: number };

type ReconcileView = { run: Run|null; findings: Finding[]; ai_pending: boolean };
type Run = { id; period_start; period_end; ledger_minutes; forwarded_minutes; stripe_minutes;
  preview_usage_cents; preview_total_cents; expected_cents; status; risk_score;
  risk_features: Record<string, {value: any; points: number}>; risk_ai?: AiSentences; created_at };
type Finding = { id; type; delta_minutes; delta_cents; identifiers: string[]; seal_ids: string[];
  facts: object; ai_output?: AiSentences; guardrail?: Verdict[]; proposed_action; status;
  forwards: ForwardRow[]; approval?: Approval };
type AiSentences = { sentences: { text: string; claim_type: string; seal_ids: string[]; stripe_refs: string[]; record_ids: string[]; numbers: {value:number; unit:string}[] }[];
  recommended_action?: string; confidence?: number };
type Verdict = { index: number; status: 'green'|'amber'|'red'; reasons: string[] };
type VerifyResult = { ok: boolean; checked: number; first_break?: { seq: number; seal_id: string;
  local_minutes: string; notary_minutes: string; local_hash: string; notary_hash: string } };
```

### 7.4 Public endpoints (no auth; used by `/r/:receiptId`)

| Method + path | Response | Behaviour |
|---|---|---|
| `GET /api/public/receipts/{receipt_id}` | `PublicReceipt` (merchant name, buyer name, period, minutes, amount, breakdown, summary sentences with verdicts, seal count, period root, invoice link, status) | Records a `receipt_views` row (IP from request, `viewed_at` = buyer now) unless `?preview=1`. |
| `GET /api/public/receipts/{receipt_id}/lines?cursor=&limit=100` | `{items:[{seal_id, completed_at, project, minutes, amount_cents}], next_cursor}` | Seals in the receipt period for that buyer only. |
| `POST /api/public/receipts/{receipt_id}/verify` | `{ok, seal_count, recomputed_root, stamped_root, notary_signatures_valid, stripe_invoice_field_matches}` | Recompute Merkle root from notary seals; check each `notary_sig`; fetch Stripe invoice and compare its custom field. |
| `POST /api/public/receipts/{receipt_id}/ask` | `{question}` → `{sentences, verdicts}` | S11 role 6. Max 300 chars; 5 questions per receipt per minute. |

### 7.5 Demo endpoints (`/api/demo/*`, no auth; hide the page link)

| Path | Body | Does |
|---|---|---|
| `GET /status` | – | `{acme_clock_time, month_index, mode, ai_cache_mode, last_webhook, seeded:{month1, globex, initech}, tampered}` |
| `POST /reset` | – | Truncate all `pou`/`voicenow` tables except `settings`, `tenants`, `buyers`, `documents`; reset tenant mode to `observe`; **does not** delete Stripe objects. Then run seed (S8.5). |
| `POST /seed-month1` | – | Acme 1,997 jobs (S8.5). Refuses if already seeded (409). |
| `POST /live-jobs` | `{count:3}` | Three single 5-minute Acme jobs (the on-stage "Run job" fallback). |
| `POST /retry-bug` | `{batch_id:'b_0417'}` | Same as VoiceNow admin retry-bug. |
| `POST /advance-clock` | `{months:1, plus_hours:2}` | Advance Acme's test clock to (current frozen time + months, then + hours); poll until `status=ready` (also received as webhook). Returns new time. |
| `POST /use-dispute-card` | – | Attach `pm_card_createDisputeProductNotReceived` to Acme and set it as `invoice_settings.default_payment_method` (S10.3). |
| `POST /replay-last-webhook` | `{type?}` | Re-run the handler for the latest stored event (optionally of a type) by re-fetching its object from Stripe. |
| `POST /ai-cache` | `{mode:'auto'\|'force_cache'\|'force_live'}` | Sets `settings.ai_cache_mode`. |
| `POST /mode` | `{mode}` | Guard/observe for voicenow. |

### 7.6 Webhook endpoint

`POST /api/webhooks/stripe` — read the **raw body**; verify with `stripe.Webhook.construct_event(raw, sig_header, STRIPE_WEBHOOK_SECRET)` (400 on failure). Insert into `pou.webhook_events` (`ON CONFLICT DO NOTHING`; if it already existed and is processed, return 200 immediately). Determine `hat`: object's customer is a `pou.tenants.stripe_customer_id` → A; a `pou.buyers.stripe_customer_id` → B; else ignore. Return `200` at once and process in a background task. Handlers are in S10.

## S8. Stripe setup, test customers and seed data

### 8.1 Objects (created by `scripts/setup_stripe.py`; idempotent; IDs saved to `pou.settings`)

Find-or-create by `lookup_key` (prices), `metadata.pou_key` (products, customers) or `event_name` (meters). Prefix every display name with `TEAM_PREFIX`.

| Hat | Object | Details | Settings key |
|---|---|---|---|
| B | Product | `VN Transcription` | `product_vn` |
| B | Meter | `event_name=vn_transcription_minutes`, `default_aggregation.formula=sum`, `customer_mapping{event_payload_key: stripe_customer_id, type: by_id}`, `value_settings.event_payload_key=value` | `meter_vn` |
| B | Price | `$0.10/min`: `unit_amount=10`, `currency=usd`, `recurring{interval: month, usage_type: metered, meter: meter_vn}`, `lookup_key=vn_standard`, `nickname='Standard $0.10/min'` | `price_vn_standard` |
| B | Price | `$0.08/min`: `unit_amount=8`, same recurring, `lookup_key=vn_volume`, `nickname='Volume $0.08/min'` | `price_vn_volume` |
| B | Test clock | `frozen_time` = now (rounded down to the hour), `name=VN_demo` | `clock_acme` |
| B | Customer Acme | `name='Acme Corp'`, `email=billing@acme.example`, `test_clock=clock_acme`, `metadata{pou_hat:B, pou_tenant:voicenow, pou_buyer_ref:acme}`; attach `pm_card_visa`, set as `invoice_settings.default_payment_method` | buyer row |
| B | Customer Globex | `Globex Ltd` (GB), no clock, `pm_card_visa` | buyer row |
| B | Customer Initech | `Initech Inc` (US), no clock, `pm_card_visa` | buyer row |
| B | Subscriptions | Acme → `price_vn_standard`; Globex → `price_vn_standard`; Initech → `price_vn_volume` | buyer rows |
| B | Billing alert | `title='Acme usage spike'`, `alert_type=usage_threshold`, `usage_threshold{gte: 11000, meter: meter_vn, recurrence: one_time, filters:[{type: customer, customer: Acme}]}` | `alert_acme` |
| A | Product | `ProofOfUse` | `product_pou` |
| A | Meters | `pou_sealed_events` (sum), `pou_evidence_packs` (sum); same mapping keys | `meter_pou_seals`, `meter_pou_packs` |
| A | Prices | `pou_platform_monthly` $49 flat (`unit_amount=4900`, licensed); `pou_platform_pilot` $0 flat; `pou_sealed_event` metered `unit_amount_decimal=0.005` on `meter_pou_seals`; `pou_evidence_pack` metered `unit_amount=2500` on `meter_pou_packs` | `price_pou_*` |
| A | Customer VoiceNow | `VoiceNow Inc` (US), `metadata{pou_hat:A, pou_tenant:voicenow}`. **No subscription yet**: it signs up through Checkout (8.2). | tenant row |
| A | Customer LinguaAPI | Attach `pm_card_visa`; **Subscription Schedule**: phase 1 = 1 month of `pou_platform_pilot` + `pou_sealed_event` + `pou_evidence_pack`; phase 2 = `pou_platform_monthly` + the same metered prices; `end_behavior=release` | tenant row |
| A | Customer ScribeAI | Attach `pm_card_visa`; subscription to `pou_platform_monthly` + both metered prices | tenant row |
| A | Credit grants | For LinguaAPI and ScribeAI immediately; for VoiceNow from the webhook (8.2). `category=promotional`, `amount{type: monetary, monetary{currency: usd, value: 7500}}`, `applicability_config.scope.prices=[{id: price_pou_evidence_pack}]`, `name='3 free evidence packs'` | tenant `credit_grant_id` |

Also print the `stripe listen` command and the Checkout URL at the end.

### 8.2 VoiceNow signs up through Checkout

`POST /api/billing/voicenow/checkout` creates a Checkout Session (Hat A): `mode=subscription`, `customer=<VoiceNow>`, `line_items=[{price: pou_platform_monthly, quantity: 1}, {price: pou_sealed_event}, {price: pou_evidence_pack}]`, `success_url=PUBLIC_BASE_URL/m/voicenow/billing?checkout=success`, `cancel_url=…?checkout=cancel`. Pay with card 4242 4242 4242 4242. The `checkout.session.completed` webhook stores the subscription ID and creates the $75 credit grant (S10.1).

### 8.3 Tenants and buyers in the DB (`seed.py` → idempotent upsert)

| Tenant | data_source | Buyers |
|---|---|---|
| `voicenow` "VoiceNow" · "Speech-to-text API · San Francisco" | live | Acme Corp (US, $0.10, test clock), Globex Ltd (GB, $0.10), Initech Inc (US, $0.08 volume) |
| `linguaapi` "LinguaAPI" · "Translation API · Berlin" | sample | Umbrella GmbH, Hooli BV, Vandelay Ltd (`sample_row` JSON with all BuyerRow fields) |
| `scribeai` "ScribeAI" · "Meeting notes API · Toronto" | sample | Stark Media, Wayne Health, Cyberdyne Labs |

Sample tenants: `sample_stats = {events_sealed: 1_240_310 / 640_002, packs_used: 2 / 5}`. Their plan and credit left still come from Stripe (Hat A). Sample buyer rows show a "Sample data" badge and cannot be opened.

Documents for voicenow (`pou.documents`): `doc_voicenow_terms` ("Usage is billed per audio minute processed; usage is measured when a job completes."), `doc_voicenow_refund` ("Billing errors are corrected before invoicing or by credit note."), `doc_voicenow_product` ("Speech-to-text API. Customers upload audio; VoiceNow returns a transcript. Billed per audio minute.").

### 8.4 Buyer "now" (`services/periods.py`)

- If the buyer has `test_clock_id`: now = clock `frozen_time` (cache 5 s) + seconds elapsed since the last advance, capped at 50 minutes, so new seals stay inside the current simulated period. Meter events for Acme use this timestamp.
- Else: real `now()` in UTC.
- Current period = the subscription item's `current_period_start` / `current_period_end` (in current API versions these live on `subscription.items.data[0]`; fall back to `subscription.current_period_*` if present).

### 8.5 Seed data (`seed.py`; run by `make seed` and `/api/demo/reset`)

All usage is synthetic and labelled as such in the UI ("Simulated usage" chip).

| Buyer | Jobs | Batches (one meter event each) | Minutes | Projects |
|---|---|---|---|---|
| Acme | 1,997 × 5 min | `b_0413`=400, `b_0414`=400, `b_0415`=400, `b_0416`=397, `b_0417`=400 | 9,985 | support-assist 72%, sales-calls 21%, qa 7% (assign deterministically by job index) |
| Globex | 600 × 5 min | `b_0501`=300, `b_0502`=300 | 3,000 | support-assist |
| Initech | 1,000 × 5 min | `b_0601`..`b_0603` = 334/333/333 | 5,000 | qa |

Each job: `api_key_id` per buyer (`key_…a91` Acme, `key_…c07` Globex, `key_…f3e` Initech), `ip` from 203.0.113.0/24 (documentation range), `completed_at` spread over the period so far. The **live** step adds 3 Acme jobs of 5 minutes on stage → 10,000. The **retry bug** re-sends `b_0417` → Stripe shows 12,000.

Seed must run **on demo day**: meter events can only be cancelled within 24 hours of being sent.

## S9. Reconciliation (`services/reconcile.py`)

### 9.1 Inputs for buyer B in its current period [P0, P1)

- **L** = Σ `minutes` of `pou.seals` for (tenant, B.stripe_customer_id) with `completed_at` in [P0, P1).
- **F** = Σ `value` of `meter_forwards` for B with `status='sent'`, `adjustment_status NOT IN ('cancelled','negated')`, `event_timestamp` in [P0, P1).
- **S** = Σ `aggregated_value` from Stripe `GET /v1/billing/meters/{meter_vn}/event_summaries?customer=…&start_time=…&end_time=…` with start floored and end ceiled to the minute (if Stripe rejects alignment, use hour alignment with `value_grouping_window=hour`).
- **Preview** = Stripe `POST /v1/invoices/create_preview` (`customer`, `subscription`). `preview_usage_cents` = Σ `amount` of lines whose price is B's metered price; `preview_total_cents` = `total`.
- **Expected** = round(L × `unit_amount_cents`).

### 9.2 Findings (deterministic)

1. **DUPLICATE_USAGE**: for every seal ID claimed by ≥ 2 active sent forwards, keep the earliest forward as legitimate; all later forwards that claim it are duplicates. Group by later forward. `delta_minutes` = Σ values of those forwards; `identifiers` = those forwards; `seal_ids` = overlapping seals; `facts` = `{batch_id, original_identifier, duplicate_identifier, original_sent_at, duplicate_sent_at, seconds_apart, jobs, minutes, same_job_ids: true}`; `proposed_action` = `cancel_meter_events` if every duplicate was sent < 24 h ago, else `negative_meter_event` (if the invoice isn't finalised) or `credit_note`.
2. **ORPHAN_USAGE**: active forwards whose seal IDs are not all in the ledger.
3. **MISSING_USAGE**: seals in the period not covered by any active sent forward (or covered only by `failed` forwards).
4. **STRIPE_MISMATCH**: S ≠ F after settling (below).
5. **PRICE_MISMATCH**: S = L but `preview_usage_cents` ≠ Expected (± 1 cent).

**Settling:** if S ≠ F and the newest sent forward or adjustment is < 120 s old, set status `pending_aggregation`, create no STRIPE_MISMATCH, and let the UI poll; a background poller re-runs reconcile every 5 s for up to 120 s.

**Run status:** `no_usage` if L = 0 and F = 0; `matched` if no findings and S = L and preview matches; `pending_aggregation` as above; `error` if a Stripe call failed (store message); otherwise `mismatch`.

### 9.3 After the deterministic part

Compute the risk score (S12) → store. Then (background) call AI role 1 for each finding and role 2 for the run, run the guardrail on each, and store. The endpoint returns immediately with `ai_pending=true`.

### 9.4 Approving a finding

`POST /api/findings/{id}/approve {approver}`:
1. Require `status='open'` (409 otherwise).
2. Build the exact Stripe payloads: for `cancel_meter_events`, one `POST /v1/billing/meter_event_adjustments` per identifier with `type=cancel`, `event_name`, `cancel[identifier]`. For `negative_meter_event`, one meter event with `value = -delta_minutes`, identifier `adj_<finding_id>`. For `credit_note`, return `422 USE_CREDIT_NOTE` with instructions (out of scope for the live demo; documented).
3. Insert `approvals` with payload and `payload_hash`; set finding `approved`; mark forwards `adjustment_status='pending'`.
4. Send to Stripe (Hat B). On success: finding `applied`; on error: finding `failed`, store response.
5. Background: poll summaries every 3 s (max 90 s) until S = L; then set forwards `cancelled` (or `negated`) and re-run reconcile. Activity `adjustment`.

## S10. Webhook handlers and Stripe write flows

Subscribe the endpoint (and `stripe listen --events …`) to all events below.

### 10.1 Hat A (ProofOfUse bills merchants)

| Event | Handler |
|---|---|
| `checkout.session.completed` | Find tenant by `customer`; store `subscription`; if `credit_grant_id` is empty create the $75 grant (8.1); activity `billing` "VoiceNow subscribed · 3 free evidence packs added". |
| `customer.subscription.created` / `updated` / `deleted` | Refresh cached plan info for the tenant; activity. |
| `invoice.created` / `invoice.finalized` / `invoice.paid` (Hat A customer) | Activity only. |
| `billing.credit_grant.created` | Activity only (if delivered). |

### 10.2 Hat B (VoiceNow bills buyers)

| Event | Handler |
|---|---|
| `invoice.created` | If `status=draft` and `subscription` belongs to a buyer: (1) period = the usage line's `period.start/end`; (2) run reconcile for that period (no AI wait); (3) collect the buyer's seals in the period → Merkle root, breakdown by project, minutes, seal count; (4) upsert `receipts` (`id = UPPER(buyer_ref)-YYYY-MM` of period end); (5) `POST /v1/invoices/{id}` with `custom_fields[0][name]='Usage proof'`, `custom_fields[0][value]=f"Seal root {root[:4]}…{root[-3:]} · verify {PUBLIC_BASE_URL}/r/{id}"` (must be ≤ 140 chars; shorten the URL path if needed), `footer=f"{minutes:,} minutes sealed and reconciled by ProofOfUse before invoicing."`; set `stamped=true`; (6) background: AI role 3 summary + guardrail; (7) activity `receipt` "invoice.created → seal stamped on in_…". If the invoice is no longer a draft, skip stamping and log a warning. |
| `invoice.finalized` | Receipt `status='open'`, store `hosted_invoice_url`. |
| `invoice.paid` | Receipt `status='paid'`; store `payment_intent_id` / `charge_id`: retrieve the invoice with `expand=['payments']` and read `payments.data[0].payment.payment_intent` (current API), else `invoice.payment_intent` (older API); then retrieve the PaymentIntent's `latest_charge`. |
| `billing.alert.triggered` | Find buyer by the alert's customer filter; run reconcile; activity `reconcile` warning "Usage spike alert for Acme". |
| `charge.dispute.created` | S10.3 steps 1–6. |
| `charge.dispute.updated` | Update `stripe_status`, `smart_status`, `smart_recommended`. |
| `charge.dispute.closed` | Update `stripe_status` and `outcome` (`won`/`lost`); activity success/error. |
| `test_helpers.test_clock.ready` | Activity `demo` "Clock now Dec 1, 2026 10:00". |
| `test_helpers.test_clock.advancing` | Activity only. |
| `v1.billing.meter.error_report_triggered` (thin event; needs a Workbench event destination or `stripe listen --thin-events`) | Fetch the event; for each sample error, mark matching forward `failed` with the error code; next reconcile shows MISSING_USAGE. Optional if thin events aren't available. |

### 10.3 Dispute flow (`services/evidence.py`)

**On `charge.dispute.created`:**

1. Retrieve the dispute (use `STRIPE_API_VERSION` override here if set so `smart_disputes` is returned). Store `reason`, `amount`, `currency`, `status`, `evidence_details.due_by`, `smart_disputes.status`, `smart_disputes.recommended_evidence`, `charge`, `payment_intent`.
2. Map to the buyer: `charge.customer` → `pou.buyers.stripe_customer_id`. Map to the invoice/receipt: `receipts.payment_intent_id = dispute.payment_intent` (or `charge_id`); if not found, `GET /v1/invoice_payments?payment[type]=payment_intent&payment[payment_intent]=…` and match `invoice`.
3. Load evidence context **only for this buyer and receipt period**: seals (by `(tenant, stripe_customer_id, completed_at)` index), forwards, receipt + its `receipt_views`, reconciliation runs/approvals in the period, the tenant's `documents`.
4. Deterministic checks: Σ seal minutes = invoice usage quantity; every active forward identifier in the period maps to sealed jobs; store these in `plan.checks`.
5. Call AI role 4 (evidence selector) with the reason playbook (S11) → items per Stripe field; run the guardrail on every sentence; insert `evidence_items`. System items (not AI): `service_date` = period range text; `product_description` = the product document; `customer_email_address` = buyer email.
6. Record one `pou_evidence_packs` meter event for the tenant (Hat A, identifier `pack_<dispute_id>`), set `pack_billed=true`. Activity `dispute` "charge.dispute.created → case opened for Acme ($1,000, product not received)".

**Stage (`POST /api/disputes/{id}/stage {approver}`):** build the evidence-pack PDF (S13) and receipt PDF; upload both with `POST https://files.stripe.com/v1/files` (`purpose=dispute_evidence`); then `POST /v1/disputes/{id}` with:
- `evidence[access_activity_log]` = green included `access_activity_log` items joined with newlines, plus a compact table of up to 50 seal rows (`seal_id, completed_at UTC, minutes, api_key_id, ip`) and "Full log: see service documentation file."
- `evidence[service_date]`, `evidence[product_description]`, `evidence[customer_email_address]` from system items.
- `evidence[service_documentation]` = pack file ID; `evidence[customer_communication]` = receipt file ID.
- `evidence[uncategorized_text]` = green narrative (role 5). **In test mode only**, append a final line `winning_evidence` (Stripe's test token that simulates a win). Never add it in live mode (`stripe_key.startswith('sk_live')` → skip).
- If `smart_status` is not null: `intended_submission_method=prefer_smart_disputes`, and also fill any `recommended_evidence` fields we have data for.
- `submit=false`. Insert approval `stage_evidence`; `staged_at=now()`.

**Submit (`POST /api/disputes/{id}/submit {approver}`):** require staged; `POST /v1/disputes/{id}` with `submit=true`; approval `submit_evidence`; `submitted_at`. Outcome arrives by `charge.dispute.closed`.

**Fraud variant (Visa CE 3.0):** if `reason='fraudulent'` and the dispute's `evidence_details.enhanced_eligibility.visa_compelling_evidence_3.status` is `requires_action`, fill `evidence[enhanced_evidence][visa_compelling_evidence_3]` with `disputed_transaction` (customer email, IP from seals, `merchandise_or_services=services`, product description) and two `prior_undisputed_transactions` (the buyer's earlier paid charges from `receipts`, same email and IP). In the sandbox, Stripe does not validate the prior charges' dates. Triggered by demo card `pm_card_createCe3EligibleDispute` (Demo panel → "Fraud dispute variant").

### 10.4 Clock and month 3 dispute

Demo panel "Use dispute card" attaches `pm_card_createDisputeProductNotReceived` to Acme and sets it as the default payment method. The next "Advance clock" (+1 month, +2 hours) drafts, finalises and pays the month-3 invoice with it; Stripe then creates the dispute. **Fallback** (pre-check 7 fails and the month-3 invoice is $0): Demo panel "Bill month 3 as one-off" creates an invoice item for the sealed month-3 minutes × $0.10 (description "Transcription usage (simulated)"), creates and finalises an invoice, and pays it with the dispute PaymentMethod.

## S11. AI layer and guardrail

### 11.1 Calling Claude (`services/ai.py`)

- Official `anthropic` Python SDK, `model=ANTHROPIC_MODEL` (`claude-opus-5-5`).
- Structured output: pass the role's JSON schema via `output_config={"format": {"type": "json_schema", "schema": SCHEMA}}` (or `client.messages.parse` with an equivalent Pydantic model). Set `output_config.effort` to `"low"` for roles 3 and 6 and `"medium"` for roles 1, 2, 4, 5. `max_tokens=4000`.
- System prompt = `app/prompts/<role>.md` (below). User message = a JSON document of the role's input (only this buyer's records).
- Cache: key = sha256(role + canonical input JSON). `ai_cache_mode`: `auto` = call live with `AI_TIMEOUT_SECONDS` timeout, on timeout/error use cache if present, else store `{"error": …}` and show the error state; `force_cache` = cache only; `force_live` = never use cache. Every successful live output is written to the cache.
- Never send audio, transcripts, card data or secrets to the model.

### 11.2 The sentence schema (shared by all roles)

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["sentences"],
  "properties": {
    "sentences": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["text", "claim_type", "seal_ids", "stripe_refs", "record_ids", "numbers"],
        "properties": {
          "text":        {"type": "string"},
          "claim_type":  {"type": "string", "enum": ["usage","delivery","timing","access","billing","communication","policy"]},
          "seal_ids":    {"type": "array", "items": {"type": "string"}},
          "stripe_refs": {"type": "array", "items": {"type": "string"}},
          "record_ids":  {"type": "array", "items": {"type": "string"}},
          "numbers":     {"type": "array", "items": {"type": "object", "additionalProperties": false,
                          "required": ["value","unit"], "properties": {"value": {"type": "number"}, "unit": {"type": "string"}}}}
        }
      }
    }
  }
}
```

Role-specific extra top-level properties:
- Role 1 (anomaly): `recommended_action` (enum `cancel_meter_events|negative_meter_event|credit_note|investigate`), `confidence` (0–1).
- Role 2 (risk): `suggested_action` (string ≤ 120 chars).
- Role 4 (evidence selector): instead of `sentences`, `fields`: array of `{stripe_field, sentences:[sentence]}` where `stripe_field` ∈ the playbook list for the reason.
- Roles 3, 5, 6: `sentences` only.

When a citation would be a long list of seals (for example 400 seals of a batch), the model cites up to 5 representative seal IDs **plus** the batch or forward identifier in `stripe_refs`; the guardrail expands a forward identifier to its seal IDs (11.4).

### 11.3 System prompts (store verbatim in `app/prompts/`)

**Common preamble (prepend to every role):**
```
You write for ProofOfUse, a system that keeps tamper-evident records of billable usage.
Use ONLY the records in the user message. Every sentence must list the IDs that support it:
seal IDs in seal_ids, Stripe object or meter-forward identifiers in stripe_refs, and any other
record IDs (receipt views rv_…, documents doc_…, receipts, approvals) in record_ids.
List every number that appears in the sentence in numbers, with its unit.
If the records do not support a statement, do not make it. Do not guess causes you cannot see.
Never promise or predict the outcome of a dispute. No marketing language. Short, plain sentences.
```

**Role 1 · anomaly.md:** "Explain this reconciliation finding to a finance person in 2–4 sentences: what Stripe has versus what was delivered, which identifiers are involved, the most likely cause supported by the facts, and the money impact. Then set recommended_action to the proposed_action given in the facts and give a confidence between 0 and 1."
Input: `{buyer, period, ledger_minutes, stripe_minutes, preview_usage_cents, expected_cents, finding:{type, delta_minutes, delta_cents, facts, forwards:[{identifier, value, sent_at, source, seal_count, sample_seal_ids}]}}`.

**Role 2 · risk.md:** "Given the dispute-risk features and their points, write 1–3 sentences explaining the main reasons for the score, citing the records behind each feature, and one suggested_action."
Input: `{buyer, score, band, features:{name:{value, points, evidence_ids}}}`.

**Role 3 · receipt.md:** "Write a 3–5 sentence summary of this billing period for the buyer's finance team: total minutes and amount, the breakdown by project, and that the usage was sealed and reconciled before invoicing. Cite the receipt and Stripe invoice IDs and representative seal IDs."
Input: `{merchant, buyer, period, minutes, amount_cents, unit_price, breakdown, seal_count, period_root, invoice_id, reconciliation:{status, corrections:[…]}}`.

**Role 4 · evidence.md:** "A card dispute was opened. For the given reason code, use the playbook to choose which Stripe evidence fields to fill and write short factual sentences for each field from the records. Prefer completed-job seals for delivery, receipt views for communication, documents for policy. Fill every field in recommended_evidence that the records support."
Input: `{dispute:{id, reason, amount_cents, due_by, smart_status, recommended_evidence}, buyer, period, invoice:{id, usage_quantity, amount_cents}, checks, seals_summary:{count, minutes, first_at, last_at, api_keys, ips, projects}, sample_seals:[≤20 rows], forwards:[…], receipt:{id, sent_at}, receipt_views:[…], corrections:[…], documents:[…], playbook_fields:[…]}`.

**Role 5 · narrative.md:** "Write a cover note of at most 6 sentences for the card issuer summarising the green evidence items: what the customer bought, how much was delivered and when, how it was measured, what the customer was shown before the charge."
Input: green evidence items.

**Role 6 · ask.md:** "Answer the buyer's question about this receipt in at most 3 sentences, using only the receipt records. If the records don't answer it, say so and suggest contacting the merchant."
Input: receipt detail + question.

### 11.4 Guardrail (`services/guardrail.py`, pure functions, no I/O except a passed-in `RecordIndex`)

`RecordIndex` is built per call from the exact records sent to the AI, scoped to one tenant and one buyer: `seals{seal_id → row}`, `forwards{identifier → row}`, `stripe_ids{invoice, receipt, dispute, charge}`, `records{rv_…, doc_…, approval ids}`, plus the `period` and allowed numbers.

For each sentence, produce `{status, reasons[]}`; start `green`, apply rules in order; red beats amber.

1. **Citation required.** No entries in `seal_ids`, `stripe_refs` or `record_ids` → red "No citation".
2. **Citations exist and are in scope.** Each seal ID must exist in `seals` **and** belong to this buyer **and** have `completed_at` inside the period; each `stripe_ref` must be a known forward identifier or a known Stripe ID for this buyer; each record ID must exist for this buyer/tenant. Any failure → red "Unknown or out-of-scope citation: <id>". Expand forward identifiers into their seal IDs for the next checks.
3. **Numbers match.** Allowed values V = per-seal minutes; count of cited (expanded) seals; Σ minutes of cited seals; L, S, F, delta minutes; every amount in cents and in dollars (cents/100) present in the input; Σ amounts; counts of cited records; seconds between any two cited timestamps (rounded); percentages derived from breakdown (rounded to whole %); day-of-month and year values of cited timestamps; unit price. Every entry in `numbers` must be in V (integers exact; money ± 0.01; percentages ± 1). Also extract numbers from `text` with the regex `(?<![\w.])\$?\d[\d,]*(?:\.\d+)?%?` (strip `$`, `,`, `%`); each extracted number must also be in V. Any miss → red "Number not supported: 2,500".
4. **Claim type has the right source.** `usage`/`delivery` need ≥ 1 seal; `access` needs a seal with `api_key_id` and `ip`; `communication` needs a receipt view `rv_…` or receipt ID; `policy` needs a `doc_…`; `billing` needs an invoice/receipt/forward ID; `timing` needs a seal or forward. Missing → red "Claim type '<t>' needs <source>".
5. **Banned phrasing.** Case-insensitive match for `guarantee`, `will win`, `certainly`, `clearly fraud`, `obviously`, `100%`, `we promise` → amber "Opinion or promise; rewrite".
6. **Human sentences** (`source='human'`) with no citations go straight to red "No sealed record supports this claim".

The UI shows green ✓, amber ! and red ✕ with the reasons. Red sentences can never be included or sent. Unit tests (`tests/test_guardrail.py`) must include: duplicate explanation (green), a sentence citing another buyer's seal (red), a wrong number "2,500 minutes" (red), "Acme's CTO confirmed this usage on a phone call" with no citation (red), "We will certainly win" with citations (amber).

## S12. Dispute-risk score (`services/risk.py`)

Pure function of features; capped at 100. `L`, `S` as in S9. Bands: 0–29 Low, 30–59 Medium, 60–100 High.

| Feature key | Rule | Points | Evidence IDs passed to AI |
|---|---|---|---|
| `unproven_units` | S − L > 0 (Stripe meter has more than ProofOfUse sealed) | +35 | duplicate forward identifiers |
| `unproven_share` | +1 per whole percent of (S − L) / L, max +25 | 0–25 | duplicate forward identifiers |
| `usage_jump` | L ≥ 2 × previous period L (and previous > 0) | +20 | previous receipt ID |
| `invoice_jump` | preview_total ≥ 1.5 × previous invoice amount (and previous > 0) | +15 | previous receipt ID |
| `alert_fired` | a `billing.alert.triggered` for this buyer in the period | +10 | webhook event ID |
| `receipt_unopened` | latest receipt not viewed before its charge, or no receipt yet for the open period | +10 | receipt ID |
| `prior_dispute` | any previous dispute for this buyer | +20 | dispute ID |
| `first_invoice` | no previous receipt for this buyer | +5 | – |

**Expected demo values (these are the numbers the pitch script uses):**

| Buyer · moment | Features that fire | Score |
|---|---|---|
| Acme, month 1, after the retry bug (S 12,000, L 10,000) | unproven_units 35 + unproven_share 20 + alert_fired 10 + receipt_unopened 10 + first_invoice 5 | **80 High** |
| Acme, after the approved correction (S = L) | alert_fired 10 + receipt_unopened 10 + first_invoice 5 | **25 Low** |
| Globex, Initech (clean) | receipt_unopened 10 + first_invoice 5 | **15 Low** |

If the sandbox does not deliver `billing.alert.triggered`, Acme shows 70 → 15; say "70" on stage. Check this during the first full run (S16 step 25).

## S13. PDFs (`services/pdf.py`, reportlab, Letter size)

**Evidence pack** (`evidence_<dispute_id>.pdf`): (1) cover: merchant, buyer, dispute ID, reason, amount, period, generated time, "Prepared by ProofOfUse from sealed records"; (2) green narrative sentences with citation IDs in small grey text; (3) invoice summary and receipt (ID, sent time, viewed times); (4) usage table: first 200 seals (seal ID, completed at, minutes, project, API key, IP) + totals; (5) chain verification result (count, root, notary signatures valid ✓) and the reconciliation history (runs, approvals, corrections); (6) policy documents. Keep under 2 MB.

**Receipt PDF** (`receipt_<id>.pdf`): header, period, totals, breakdown, summary sentences, seal root, verify URL.

## S14. UI specification

### 14.1 Global design

- **Colours:** navy `#14263D` (text, header), blue `#235789` (links, headings), teal `#16A6A1` (ProofOfUse accent, success), green `#1E8E5A` (matched), amber `#B9791A` (warning/pending), red `#B03A2E` (mismatch/blocked), grey `#5C6B7A` (secondary text), background `#F7F9FB`, cards white with 1px `#D5DDE5` border, radius 10px.
- **Typography:** Inter (or system sans), 14px base; big numbers 32px semibold; monospace for IDs and hashes.
- **Status pills** (used everywhere): `matched` green "Matched", `mismatch` red "Mismatch", `pending_aggregation` amber "Waiting for Stripe", `no_usage` grey "No usage", `error` red outline "Error", `not_run` grey outline "Not checked"; dispute statuses `needs_response` red "Needs response", `under_review` amber "Submitted", `won` green "Won", `lost` grey "Lost".
- **Money/minutes:** `$1,200.00`, `10,000 min`; deltas with sign and colour (`+2,000 min` red when overbilled).
- **Hashes:** `9f3a…c21` with copy button; full value in tooltip.
- **CitationChip:** small pill showing an ID (`seal_acme_000417`, `fwd_b_0417_retry`, `rv_…`). Click opens the **SealDrawer** (seal) or **RecordPopover** (other IDs). Chips sit at the end of each AI sentence.
- **AI sentence block:** each sentence on its own line with a left icon: ✓ green (verified), ! amber (needs review), ✕ red (blocked, text struck through, reasons listed below in red). A small "AI · Claude" label and a "Cached" badge if the cache was used.
- **SealDrawer (right side, 480px):** seal ID, seq, buyer, job, minutes, completed at, project, API key, IP, output hash, canonical JSON (pretty), prev hash, seal hash, notary signature + received at, "VoiceNow local copy" status (✓ matches / ✕ differs with the differing field), meter forwards that include this seal (identifier, status, adjustment status, link to Stripe).
- **ActivityDrawer:** bell icon in the top bar with unread count; drawer lists the latest 50 `pou.activity` rows (icon by kind, message, relative time, link). Webhook rows show the event type in monospace (e.g. `invoice.created`). New rows slide in (poll every 2 s).
- **Loading:** skeleton blocks the size of the final content; never a blank page. **Error:** red banner at the top of the affected card with the error message and a "Retry" button; the rest of the page still works. **Empty:** illustration-free empty state with one sentence and one primary action.
- **Stripe links:** every Stripe object ID is a link to `STRIPE_DASHBOARD_BASE/<type>/<id>` opening in a new tab (customers, subscriptions, invoices, disputes, meters, test clocks).
- **Test-mode banner:** thin amber bar at the very top: "Sandbox · test data · no real money moves".

### 14.2 App shell (all dashboard pages)

```
┌───────────────────────────────────────────────────────────────────────────────┐
│ Sandbox · test data · no real money moves                                     │
├───────────────────────────────────────────────────────────────────────────────┤
│ ◆ ProofOfUse   [VoiceNow ▾]        Acme clock: Dec 1 2026, 10:04   🔔 3   ⚙    │
├──────────────┬────────────────────────────────────────────────────────────────┤
│ Customers    │                                                                │
│ Billing      │   page content                                                 │
│ Activity     │                                                                │
│ Stripe setup │                                                                │
│              │                                                                │
│ Mode: Observe│                                                                │
└──────────────┴────────────────────────────────────────────────────────────────┘
```

| Element | Meaning | Data | Action |
|---|---|---|---|
| Merchant switcher `[VoiceNow ▾]` | Which ProofOfUse customer you're viewing. | `GET /api/merchants` | Dropdown lists VoiceNow, LinguaAPI, ScribeAI with plan and a "Sample" tag for sample merchants. Choosing navigates to `/m/<tenant>`. |
| Clock chip | Simulated time of Acme's test clock; hidden for merchants without a clock. Pulses amber while advancing. | `GET /api/demo/status` (poll 2 s) | Click → Stripe link to the test clock. |
| Bell | Unread activity count. | `GET /api/activity?since_id=` | Opens ActivityDrawer. |
| ⚙ | Settings | – | Goes to Stripe setup. |
| Left nav | Customers (`/m/:tenant`), Billing (`/m/:tenant/billing`), Activity (`/activity`), Stripe setup (`/setup`). | – | – |
| Mode indicator | Observe (records only) or Guard (blocks double-claims) for the current merchant. | Merchant `mode` | Click toggles with a confirm dialog → `POST /api/tenants/:id/mode`. |

### 14.3 Customers home (`/` redirects to `/m/voicenow`; route `/m/:tenant`)

Purpose: the first screen judges see. In 5 seconds it shows that ProofOfUse serves several merchants, each with several buyers, and which buyer has a problem.

```
┌ Merchants ─────────────────────────────────────────────────────────────────────┐
│ ┌ VoiceNow ●selected ─┐ ┌ LinguaAPI  Sample ──┐ ┌ ScribeAI  Sample ───┐         │
│ │ Speech-to-text API  │ │ Translation API     │ │ Meeting notes API   │         │
│ │ Plan  $49/mo Active │ │ Pilot → $49 Jan 11  │ │ $49/mo Active       │         │
│ │ Sealed   2,000 jobs │ │ Sealed 1,240,310    │ │ Sealed   640,002    │         │
│ │ Packs used   0 / 3  │ │ Packs used  2       │ │ Packs used  5       │         │
│ │ Credit left  $75.00 │ │ Credit left $25.00  │ │ Credit left $0.00   │         │
│ └─────────────────────┘ └─────────────────────┘ └─────────────────────┘         │
└────────────────────────────────────────────────────────────────────────────────┘
 VoiceNow's customers                                         [Reconcile all]
 ┌ Buyers 3 ┐┌ Sealed this period 18,000 min ┐┌ At risk $200.00 ┐┌ Findings 1 ┐┌ Disputes 0 ┐
 ┌─────────────┬──────────────┬────────────┬──────────┬──────────┬──────────┬───────────┬──────┐
 │ Customer    │ Price rule   │ Period     │ Sealed   │ Stripe   │ Invoice  │ Status    │ Risk │
 │             │ (Stripe)     │            │ (POU)    │ meter    │ preview  │           │      │
 ├─────────────┼──────────────┼────────────┼──────────┼──────────┼──────────┼───────────┼──────┤
 │ Acme Corp US│ $0.10 / min  │ Dec 1–31 ⏱ │ 10,000   │ 12,000   │ $1,200.00│ ● Mismatch│ 80 ▲ │
 │ Globex GB   │ $0.10 / min  │ Dec 11–Jan │  3,000   │  3,000   │   $300.00│ ● Matched │ 15   │
 │ Initech US  │ $0.08 / min  │ Dec 11–Jan │  5,000   │  5,000   │   $400.00│ ● Matched │ 15   │
 └─────────────┴──────────────┴────────────┴──────────┴──────────┴──────────┴───────────┴──────┘
   Prices, subscriptions, meter totals and previews from Stripe · seals and risk from ProofOfUse
```

| Element | Meaning | Data source |
|---|---|---|
| Merchant card | One ProofOfUse customer. Selected card has a teal border. "Sample" tag for sample merchants. | `GET /api/merchants` |
| Plan | Their ProofOfUse plan and status; for LinguaAPI the schedule's next phase ("Pilot → $49 on Jan 11"). | Stripe Hat A subscription / subscription schedule |
| Sealed | Number of seals for the merchant (sample: `sample_stats`). | ProofOfUse DB |
| Packs used | Evidence packs billed (`x / 3 free` while credit remains). | `pou.platform_usage` |
| Credit left | Remaining promotional credit for packs. | Stripe credit balance summary (`GET /v1/billing/credit_balance_summary?customer=…&filter[type]=credit_grant&filter[credit_grant]=…`); fallback `7500 − 2500 × packs_used` floored at 0 |
| KPI tiles | Buyers count; Σ sealed minutes this period; **At risk** = Σ positive `delta_cents` of open findings; open findings; open disputes. | `GET /api/merchants/:id/buyers` → `kpis` |
| Customer | Buyer name, country flag code; "Simulated usage" chip; ⏱ icon if on a test clock. | DB |
| Price rule | Human-readable Stripe price for the buyer's subscription. | Stripe Price (cached in `buyers.price_label`) |
| Period | Current billing period. | Stripe subscription item |
| Sealed (POU) | L for the period. | DB |
| Stripe meter | S for the period; amber "…" while pending. | Stripe meter event summaries |
| Invoice preview | Upcoming invoice total. | Stripe invoice preview |
| Status | Latest reconcile run status pill; "Not checked" if never run. | `pou.recon_runs` |
| Risk | Score with band colour; ▲ if higher than last run. | `pou.recon_runs.risk_score` |

Actions:
- **Row click** → `/m/:tenant/c/:buyerId/usage`. Sample rows are not clickable; tooltip "Sample merchant · not connected to Stripe in this demo".
- **Reconcile all** → `POST /api/buyers/:id/reconcile` for each live buyer (sequential); button shows a spinner; rows update as results arrive.
- Column headers sortable (client-side).

States: **loading** — 3 skeleton cards + 3 skeleton rows; **empty** (no buyers) — "No customers yet. Run `make seed` or open Stripe setup." with a button to `/setup`; **Stripe error** — table still renders DB columns, Stripe columns show "—" and a red banner "Couldn't reach Stripe: <message> [Retry]".

The buyers endpoint caches Stripe calls for 10 seconds per buyer and returns DB values even if Stripe fails.

### 14.4 Customer detail shell (`/m/:tenant/c/:buyerId/:tab`)

```
← VoiceNow customers
Acme Corp  US · cus_A ↗ · sub_A ↗ · $0.10 / min · Period Dec 1–31, 2026 ⏱ Acme clock     ● Mismatch   Risk 80
[ Usage ] [ Reconcile ● ] [ Receipts ] [ Disputes 1 ]
```

Header data: `GET /api/buyers/:id`. Tabs show a red dot when they need attention (open finding; dispute needing response). Tab state is in the URL.

### 14.5 Usage tab

```
┌ Sealed this period ┐┌ Jobs ┐┌ Chain ──────────────────┐┌ Notary ───────────────────┐
│ 10,000 min         ││ 2,000││ 2,000 seals · intact ✓  ││ 2,000 / 2,000 notarised ✓ │
└────────────────────┘└──────┘└─────────────────────────┘└───────────────────────────┘
 By project:  support-assist 7,200 min ▇▇▇▇▇▇▇  sales-calls 2,100 ▇▇  qa 700 ▇
 [Verify chain]   Filter: [project ▾] [search seal/job ID]                Live ●
 ┌───────────────────┬──────────────────┬───────┬──────────────┬──────────┬─────────┬──────────────┐
 │ Seal              │ Completed        │ Min   │ Project      │ Hash     │ Notary  │ Sent to Stripe│
 │ seal_acme_002000  │ Dec 20 10:00:03  │ 5.000 │ support-…    │ 9f3a…c21 │ ✓ 10:00 │ seal_acme_0…✓ │
 │ …                                                                                      │
 └──────────────────────────────────────────────────────────────────────────────────────────┘
 Meter forwards (what ProofOfUse sent to Stripe)
 ┌──────────────────────┬────────┬──────┬────────────┬────────┬──────────────┐
 │ Identifier           │ Value  │ Seals│ Sent       │ Status │ Adjustment   │
 │ fwd_b_0417_retry     │ 2,000  │ 400  │ Dec 20 …   │ Sent   │ —            │  ← red row if double-claim
 └──────────────────────┴────────┴──────┴────────────┴────────┴──────────────┘
```

| Element | Meaning | Data |
|---|---|---|
| Sealed this period / Jobs | L and seal count in the period. | `GET /api/buyers/:id/usage` |
| Chain | Seal count and last verification result ("intact ✓" / "broken at #4,212 ✕" / "not verified yet"). | usage `chain` + last verify |
| Notary | Seals with a valid notary signature. | DB |
| By project | Minutes per project (horizontal bars). | `by_project` |
| Seal table | Newest first; new rows highlight teal for 2 s ("Live ●" when polling). | `seals` (cursor pagination, 100/page) |
| Sent to Stripe | Which forward identifier(s) include this seal; red "2×" badge if claimed twice. | `forwards` |
| Forwards table | Every meter event ProofOfUse sent or blocked, with status and adjustment status; duplicate rows highlighted red; blocked rows amber with the reason. | `forwards` |

Actions:
- **Verify chain** → `POST /api/buyers/:id/verify-chain`. Result banner: green "All 2,000 seals match the notary copy" or red "Chain broken at seal #4,212 (seal_acme_004212): VoiceNow's copy says 50.000 min, notary copy says 5.000 min" with buttons "Open seal" (SealDrawer, diff highlighted) and the row scrolled into view and outlined red.
- Row click → SealDrawer.

States: loading skeleton; empty "No usage yet this period. Run a job in the VoiceNow app." with link `/voicenow`; error banner.

### 14.6 Reconcile tab

```
 Period Dec 1–31 · last run 10:04 · ● Mismatch                               [Run reconcile]
┌ Sealed by ProofOfUse ┐   ┌ Stripe meter ──────┐   ┌ Stripe invoice preview ┐
│ 10,000 min           │ ≠ │ 12,000 min         │ → │ $1,200.00              │
│ expected $1,000.00   │   │ +2,000 min         │   │ +$200.00 vs expected   │
└──────────────────────┘   └────────────────────┘   └────────────────────────┘
┌ Finding · DUPLICATE_USAGE · +2,000 min · +$200.00 ─────────────────────────────────┐
│ AI · Claude                                                                        │
│ ✓ Stripe has 2,000 more minutes than ProofOfUse sealed for Acme in this period.    │
│   [fwd_b_0417_retry]                                                               │
│ ✓ Batch b_0417 (400 jobs, 2,000 minutes) was sent twice, 4 seconds apart, under a  │
│   new identifier, so Stripe's duplicate protection could not catch it.             │
│   [fwd_b_0417] [fwd_b_0417_retry] [seal_acme_001601] …                             │
│ ✓ Cancelling the second meter event brings the preview from $1,200 to $1,000.      │
│ Proposed fix: cancel meter event fwd_b_0417_retry (sent 2 h ago · within 24 h ✓)   │
│ Approver name [Priya (Finance)      ]   [Reject…]  [Approve correction]           │
└────────────────────────────────────────────────────────────────────────────────────┘
┌ Dispute risk ───────────────────────────────┐  ┌ Guard mode ─────────────────────┐
│  (gauge) 80 High                             │  │ Observe ○──● Guard              │
│  + 35 Billed more than sealed  + 20 by 20%   │  │ Guard blocks any meter event    │
│  + 10 Alert  + 10 Receipt unopened  + 5 First│  │ whose seals are already billed. │
│  AI: "High because Acme is billed 2,000 …"   │  └─────────────────────────────────┘
└──────────────────────────────────────────────┘
 History: runs (time, status, L, S, preview, risk) and approvals (who, what, when, Stripe result)
```

| Element | Meaning | Data |
|---|---|---|
| Three number cards | L (with expected amount), S (with delta), preview total (with delta vs expected). `≠` turns `=` and all three go green when matched. | `GET /api/buyers/:id/reconcile/latest` |
| Finding card | One per open/applied finding: type, deltas, AI sentences with verdicts and citation chips, proposed fix (exact identifiers, sent time, 24-hour eligibility). | `findings` |
| Approver name | Free text, required for Approve/Reject; remembered in localStorage. | – |
| Dispute risk | Gauge 0–100 with band colour, feature list with points, AI reasons with verdicts. | `run.risk_*` |
| Guard mode | Same toggle as the shell, explained. | Merchant `mode` |
| History | Previous runs and approvals. | DB |

Actions:
- **Run reconcile** → `POST /api/buyers/:id/reconcile`. While `ai_pending`, AI blocks show "Claude is explaining…" skeleton lines; poll every 2 s.
- **Approve correction** → confirm dialog showing the exact Stripe request(s) (method, path, params) and the money effect → `POST /api/findings/:id/approve`. Card status walks: "Sending to Stripe…" → "Adjustment sent · waiting for Stripe to update" (amber) → "Confirmed · preview now $1,000.00" (green); the number cards update.
- **Reject…** → dialog with required reason → `POST /api/findings/:id/reject`.
- Citation chip → SealDrawer/RecordPopover.

States: **never run** — "Not checked yet. Run reconcile to compare ProofOfUse's sealed usage with Stripe." + [Run reconcile]; **no usage** — grey cards with zeros and "Nothing billed yet"; **pending_aggregation** — amber "Waiting for Stripe to finish counting (asynchronous). Rechecking automatically…" with a timer; **matched** — three green cards and "Ledger, meter and invoice agree."; **error** — banner with Stripe error and Retry; **AI failed** — finding still shows deterministic facts (table) and "AI explanation unavailable" (the money path does not depend on AI).

### 14.7 Receipts tab

```
 ┌──────────────┬─────────────┬────────┬──────────┬───────────┬─────────┬──────────────┬─────────┐
 │ Receipt      │ Period      │ Minutes│ Amount   │ Seal root │ Stamped │ Buyer viewed │ Status  │
 │ ACME-2026-12 │ Dec 1–31    │ 10,000 │ $1,000.00│ 9f3a…c21  │ ✓ in_…  │ Dec 31 09:12 │ Paid    │
 └──────────────┴─────────────┴────────┴──────────┴───────────┴─────────┴──────────────┴─────────┘
 Selected receipt: AI summary (sentences + verdicts) · breakdown · questions asked by the buyer
 [Open public receipt ↗] [Open Stripe invoice ↗] [Download PDF]
```

| Element | Meaning | Data |
|---|---|---|
| Stamped | Whether the seal root and link were written onto the Stripe draft invoice (with invoice ID link). | `receipts.stamped` |
| Buyer viewed | First view time of the public receipt (or "Not yet"). | `receipt_views` |
| Questions | Buyer questions from the public page with the AI answers and verdicts. | `receipt_questions` |

States: empty "No receipts yet. A receipt is created when Stripe drafts the invoice (`invoice.created`). Advance the test clock to the end of the period." with a link to `/demo`; loading; error.

### 14.8 Disputes tab and Dispute case (`/m/:tenant/c/:buyerId/disputes/:disputeId`)

List: dispute ID, created, amount, reason (plain English + code), due by (countdown; red < 48 h), Smart Disputes status, our status, outcome. Empty: "No disputes. When Stripe sends `charge.dispute.created`, the case opens here automatically."

Case view:
```
 Dispute dp_123 ↗ · $1,000.00 · Product not received (product_not_received) · Due Jan 21 (19 days)
 Stripe status: Needs response   Smart Disputes: requires_evidence   Receipt: ACME-2027-02 ↗   Invoice ↗
 Checks: ✓ 10,000 sealed min = invoice quantity 10,000   ✓ All meter events map to sealed jobs
 ┌ Evidence (what will be sent to Stripe) ────────────────────────────────────────────┐
 │ access_activity_log            ✓ 3 sentences  + 50-row seal table   [▾]             │
 │ service_date                   ✓ Jan 1 – Jan 31, 2027                               │
 │ service_documentation (file)   ✓ evidence_dp_123.pdf (built on Stage)               │
 │ customer_communication (file)  ✓ receipt sent Jan 31, viewed Jan 31 09:12          │
 │ product_description            ✓ Speech-to-text API, billed per audio minute       │
 │ uncategorized_text (cover note)✓ 4 sentences                                        │
 │ Smart Disputes recommended:    customer_email_address ✓ filled                     │
 └────────────────────────────────────────────────────────────────────────────────────┘
 Add a sentence  [field ▾ access_activity_log] [Acme's CTO confirmed this usage…   ] [Check]
   ✕ Acme's CTO confirmed this usage on a phone call.  BLOCKED: No sealed record supports this claim
 Approver [Priya (Finance)]   [Stage evidence (submit=false)]   [Submit to Stripe]
 Timeline: created → case opened → pack billed ($25, covered by credit) → staged → submitted → won
```

| Element | Meaning | Data |
|---|---|---|
| Header | Dispute facts from Stripe; due countdown. | `GET /api/disputes/:id` |
| Smart Disputes | Status and recommended fields (hidden if null). | dispute `smart_*` |
| Checks | Deterministic checks from 10.3 step 4. | `plan.checks` |
| Evidence list | One row per Stripe field; expand to see sentences with verdicts, citation chips and an include checkbox (disabled for red). Files show name and "built on Stage". | `evidence_items` |
| Add a sentence | Lets a human add a claim; runs the guardrail instantly. | `POST /api/disputes/:id/sentences` |
| Timeline | Activity rows for this dispute. | `GET /api/activity?ref=` |

Actions: **Check** (add sentence); include toggle (`PATCH /api/evidence-items/:id`); **Regenerate** (role 4 again; confirm); **Stage evidence** → confirm dialog listing the exact fields and files → `/stage`; **Submit to Stripe** (enabled after Stage) → confirm → `/submit`. After submit, status pill "Submitted"; when `charge.dispute.closed` arrives, a green banner "Won · Stripe test mode simulates the issuer's decision".

States: AI pending ("Claude is selecting evidence…" skeleton); AI failed (system items still shown; "Add a sentence" still works; Regenerate button); Stripe error on stage/submit (red banner with Stripe message; nothing marked staged).

### 14.9 Billing (`/m/:tenant/billing`) — ProofOfUse bills the merchant (Hat A)

```
 VoiceNow's ProofOfUse plan          [Sign up with Stripe Checkout]  (only if no subscription)
 ┌ Plan $49 / month · Active ┐ ┌ Free evidence packs ┐ ┌ Next invoice (preview) ─────────────┐
 │ cus_V ↗ sub_V ↗           │ │ $75 credit · $50 left│ │ Platform                    $49.00  │
 │ Schedule: —               │ │ 1 of 3 used          │ │ Sealed events 2,400 × $0.00005 $0.12│
 └───────────────────────────┘ └──────────────────────┘ │ Evidence packs 1 × $25.00    $25.00 │
                                                        │ Credit applied              −$25.00 │
                                                        │ Total                        $49.12 │
                                                        └─────────────────────────────────────┘
 Usage reported to Stripe (pou_sealed_events, pou_evidence_packs)  · Past invoices
```

| Element | Data |
|---|---|
| Plan, schedule phases (LinguaAPI shows "Phase 1 Pilot $0 until Jan 11 → Phase 2 $49/mo") | Stripe subscription / subscription schedule |
| Credit card | Grant amount, available balance, packs used | Stripe credit grant + credit balance summary; DB packs |
| Next invoice preview | `create_preview` for the tenant's subscription; show each line and the credit line (the "how we make money" beat) | Stripe |
| Usage table | `pou.platform_usage` rows | DB |
| Past invoices | `GET /v1/invoices?customer=` | Stripe |

Actions: **Sign up with Stripe Checkout** → `POST /api/billing/:tenant/checkout` → redirect to the Checkout URL; on return `?checkout=success` show a toast "Subscribed. 3 free evidence packs added." once the webhook lands (poll). Empty: "No ProofOfUse plan yet." Error: banner.

### 14.10 Activity (`/activity`)

Full-page version of the drawer with filters (merchant, buyer, kind, level) and a "Webhooks only" toggle; each webhook row expands to show the event ID, type, hat, processing status and error. Empty: "Nothing yet. Start `stripe listen` and run a job." Data: `GET /api/activity`.

### 14.11 Stripe setup (`/setup`)

Checklist of every object from S8.1 with its ID (linked), a ✓/✕, the webhook status ("last event 12 s ago" or "no events yet — is `stripe listen` running?"), the AI check (✓ last call OK), and the pre-check results the team recorded (editable notes saved in `settings.precheck_notes`). Button **Re-run checks** → `GET /api/setup/status`.

### 14.12 Fake VoiceNow app (`/voicenow`)

Its own branding so it is obviously a different company: purple `#5B3FD9` header, wordmark "VoiceNow · Speech-to-text API", no ProofOfUse nav. A small footer badge "Usage sealed by ProofOfUse".

```
┌ VoiceNow ───────────────────────────────────────────── Acting as: [Acme Corp ▾] ⚙ Admin ┐
│ Transcribe audio                                                                       │
│ [ Choose audio file ]  call-recording-17.mp3 · 4:58 → 5.0 min   Project [support-assist▾]│
│ [Run job]        Batch: [400] jobs × [5] min  [Run batch]                              │
│ Recent jobs                                                                            │
│ job_acme_002000  call-recording-17.mp3  5.0 min  ● Completed 10:00:03  🔒 sealed       │
│ job_acme_001999  …                               ◌ Processing…                         │
└────────────────────────────────────────────────────────────────────────────────────────┘
 Admin drawer (⚙): Mode (read-only from ProofOfUse) · Retry bug: batch [b_0417 ▾] [Fire retry bug]
                   Tamper: seal [seal_acme_004212] minutes [50] [Tamper] [Undo tamper]
```

| Element | Meaning | Data / action |
|---|---|---|
| Acting as | Which VoiceNow customer is "calling the API". | `GET /api/voicenow/buyers` |
| Choose audio file | Any audio file; duration read in the browser with an `Audio` element's `loadedmetadata`, rounded to 0.1 min. Non-audio files are rejected ("Please choose an audio file"). A "Type minutes instead" link shows a number field. **No real transcription happens.** | – |
| Run job | `POST /api/voicenow/jobs`. Row appears as Queued → Processing (spinner) → Completed with 🔒 "sealed" once the seal is notarised. | Poll `GET /api/voicenow/jobs` every 1 s while any job is not completed. |
| Run batch | `POST /api/voicenow/batches`; shows a progress bar. | |
| Retry bug | Picks a batch; `POST /api/voicenow/admin/retry-bug`. Toast: observe → "Batch b_0417 re-sent under a new ID (bug simulated)"; guard → red toast "Blocked by ProofOfUse guard mode: seals already billed by fwd_b_0417". | |
| Tamper / Undo | `POST /api/voicenow/admin/tamper` / `untamper`. Toast "Edited VoiceNow's own record of seal_acme_004212 (5 → 50 min). ProofOfUse's notary copy is unchanged." | |

States: loading list skeleton; empty "No jobs yet. Upload an audio file to start."; error toast with message (job row shows Failed).

### 14.13 Public receipt page (`/r/:receiptId`) — what Acme sees

Merchant-branded (VoiceNow purple) with "Verified by ProofOfUse" seal badge. No dashboard chrome.

```
 VoiceNow · Usage receipt ACME-2026-12                         ✓ Verified by ProofOfUse
 Acme Corp · Dec 1–31, 2026 · Paid
 10,000 minutes · $1,000.00 at $0.10 / min            Stripe invoice ↗
 Summary (AI, every sentence checked against sealed records)
   ✓ You used 10,000 minutes of transcription in December across 3 projects.  [ACME-2026-12]
   ✓ 7,200 minutes (72%) came from support-assist …
   ✓ A duplicate of 2,000 minutes was found and removed before this invoice was created. [fwd_b_0417_retry]
 By project  (bars)
 Usage lines (2,000) [table, 100 per page, search by job ID]
 Proof:  2,000 seals · Seal root 9f3a…c21 · printed on your Stripe invoice   [Verify now]
 Have a question about this bill? [ Why did support-assist go up?          ] [Ask]
```

| Element | Data / action |
|---|---|
| Header, totals, breakdown, summary | `GET /api/public/receipts/:id` (records a view) |
| Usage lines | `GET /api/public/receipts/:id/lines` |
| Verify now | `POST /api/public/receipts/:id/verify` → shows a 3-step checklist animating: "Recomputed root from 2,000 seals ✓", "Notary signatures valid ✓", "Matches the root on Stripe invoice in_… ✓" (any ✕ in red with the reason). |
| Ask | `POST /api/public/receipts/:id/ask`; answer appears with verdict icons; red sentences hidden behind "1 sentence removed: not supported by records". |

States: not found "This receipt doesn't exist or has been withdrawn."; loading skeleton; draft receipt shows amber "Draft: your invoice hasn't been finalised yet."

### 14.14 Demo control panel (`/demo`)

Not linked from the nav. Large buttons in script order, each showing the API it calls and its last result; a status strip at top.

```
 Status: Acme clock Dec 1 2026 10:04 · Month 1 · Mode Observe · AI cache Auto · Last webhook invoice.created 12 s ago
 1 [Reset everything]          2 [Seed month 1 (1,997 jobs)]       3 [Run 3 live jobs]
 4 [Fire retry bug b_0417]     5 [Guard mode ON/OFF]                6 [Advance clock +1 month +2 h]
 7 [Use dispute card for Acme] 8 [Bill month 3 as one-off (fallback)] 9 [Fraud dispute variant (CE 3.0)]
 10 [Replay last webhook]      11 AI cache: (Auto) (Force cache) (Force live)
 Open: [VoiceNow app ↗] [Dashboard ↗] [Acme receipt ↗] [Stripe ↗]
```

Each button disables while running and shows ✓/✕ with the message. **Reset** needs a confirm. Data: `GET /api/demo/status` every 2 s.

## S15. Tests

- `test_seal.py`: canonical is stable (key order, decimals, UTC); chain of 3 verifies; changing one minute breaks at that seq; notary signature verifies.
- `test_reconcile.py` (Stripe mocked): duplicate batch → one DUPLICATE_USAGE with the retry identifier and 2,000 min / 20,000 cents; matched case; pending_aggregation when the forward is 10 s old.
- `test_guardrail.py`: the five cases in S11.4.
- `test_risk.py`: feature points and cap.
- Frontend: TypeScript strict mode; `npm run build` passes with no type errors.

## S16. Build order (each step has a pass check)

Do the steps in order. After each, run its check; do not continue until it passes.

| # | Step | Pass check |
|---|---|---|
| 1 | Repo skeleton (S3), `docker-compose.yml`, Makefile, `.env.example`; FastAPI app with `GET /api/health`; Vite React app with Tailwind and the AppShell. | `make db && make dev` → `curl localhost:8000/api/health` returns `{"ok":true}`; `localhost:5173` shows the shell. |
| 2 | Alembic migration for the full S5 schema; SQLAlchemy models. | `make migrate` succeeds; `\dt pou.*` lists every table. |
| 3 | `scripts/setup_stripe.py` (S8.1). | Running it twice creates nothing new the second time; every settings key is present; objects visible in the Stripe Dashboard. |
| 4 | Seal + merkle + notary services and tests (S6). | `pytest tests/test_seal.py` passes. |
| 5 | SDK package + `/api/sdk/seals` (S7.1). | A script seals 3 jobs for Acme; `pou.seals` and `voicenow.local_seals` each have 3 rows with matching hashes. |
| 6 | Forwarder + `/api/sdk/meter-events` + platform usage. | Sending a forward makes a meter event appear for Acme in Stripe (Dashboard → Meters) and a `pou_sealed_events` event for VoiceNow; resending the same identifier returns 200 with no new event. |
| 7 | Webhook endpoint (signature, dedupe, hat detection, activity). | `stripe listen --events invoice.created,invoice.finalized,invoice.paid,checkout.session.completed,customer.subscription.created,charge.dispute.created,charge.dispute.updated,charge.dispute.closed,billing.alert.triggered,test_helpers.test_clock.ready --forward-to localhost:8000/api/webhooks/stripe` + `stripe trigger invoice.created` → a `webhook_events` row with status processed or ignored. |
| 8 | VoiceNow endpoints (S7.2) and seed (S8.3, S8.5). | `make seed` → Acme 9,985 min, Globex 3,000, Initech 5,000 sealed; Stripe meter summaries match within a minute. |
| 9 | Fake VoiceNow app UI (S14.12). | Upload an audio file → job completes → 🔒 sealed; Retry bug and Tamper produce the toasts. |
| 10 | Merchants + buyers endpoints and Customers home (S14.3). | Three merchant cards and three VoiceNow rows with Stripe price rules, meter totals and previews; LinguaAPI shows its schedule. |
| 11 | Usage tab + Verify chain + SealDrawer (S14.5). | After Tamper, Verify shows "broken at seal #… 50.000 vs 5.000"; after Undo, intact. |
| 12 | Reconcile service (S9) + tests + Reconcile tab without AI. | After the retry bug: L 10,000 / S 12,000 / preview $1,200 and one DUPLICATE_USAGE finding; `pytest tests/test_reconcile.py` passes. |
| 13 | Guardrail (S11.4) + tests. | `pytest tests/test_guardrail.py` passes all five cases. |
| 14 | AI service, prompts, cache; roles 1 and 2 wired into reconcile; risk (S12). | Finding shows AI sentences with ✓ and citation chips; risk gauge renders; with `force_cache` the same output appears instantly. |
| 15 | Approve/reject (S9.4) + guard mode. | Approve → meter event adjustment in Stripe → within 90 s S = 10,000, preview $1,000, status Matched; a second retry bug in guard mode is blocked (409 + amber row). |
| 16 | Test clock advance + `invoice.created` stamping + receipts (S10.2) + Receipts tab. | Advance +1 month +2 h → Stripe hosted invoice shows the "Usage proof" custom field and footer; receipt row stamped ✓; status Paid after `invoice.paid`. |
| 17 | Public receipt page + verify + ask (S14.13). | Opening `/r/ACME-…` logs a view; Verify shows three ✓; Ask returns cited sentences. |
| 18 | Billing alert handling. | Exceeding 11,000 min for Acme produces a `billing.alert.triggered` activity and +10 risk (if the sandbox delivers it). |
| 19 | Dispute flow (S10.3): webhook, evidence items, Disputes tab and case view, add-sentence guardrail. | Use dispute card + advance → case opens by itself with evidence rows; typing the CTO sentence shows red BLOCKED. |
| 20 | PDFs + Stage + Submit; Smart Disputes fields if available. | Stage uploads two files and updates the dispute with submit=false (visible in Stripe); Submit → `charge.dispute.closed` → Won. |
| 21 | Hat A: Checkout sign-up, credit grant webhook, pack meter on dispute, Billing page (S14.9). | Checkout with 4242 → credit grant exists; after a dispute the preview shows Evidence pack $25 and −$25 credit. |
| 22 | Activity drawer/page, Stripe setup page, Demo panel (S14.10, 14.11, 14.14). | Every demo button works from a clean reset in script order. |
| 23 | Fallbacks: one-off month-3 bill; CE 3.0 fraud variant; meter error report handler; replay webhook. | Each fallback button produces its expected Stripe object/activity. |
| 24 | Polish: empty/loading/error states for every screen, keyboard focus, 125–150% zoom readability. | Kill the backend: every page shows its error state, not a blank screen. Restart: recovers. |
| 25 | Full run of the demo script (pitch doc Section 7) from Reset, three times. | Three clean runs under 3 minutes each; risk shows 80 → 25 for Acme (or 70 → 15 without the alert; then update the script). |

## S17. Out of scope (deliberately)

Real speech-to-text; real Connect/OAuth onboarding (both hats share one sandbox); user login (the dashboard is single-user for the demo; approver name is typed); live-mode payments; emails (receipt links are shown on screen and on the Stripe invoice).
