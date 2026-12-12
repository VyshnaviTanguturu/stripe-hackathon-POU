#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
set -a && source .env && set +a

# Kill existing backend/frontend processes
echo "=== 0/5  Kill existing processes ==="
pkill -f "uvicorn backend.app.main:app" 2>/dev/null || true
pkill -f "vite" 2>/dev/null || true
sleep 1

echo "=== 1/5  Nuke Stripe test objects ==="
source .venv/bin/activate
python3 -c "
import stripe, os
client = stripe.StripeClient(os.environ['STRIPE_SECRET_KEY'])
for sub in client.subscriptions.list(params={'limit':100}).data:
    try: client.subscriptions.cancel(sub.id); print(f'  cancelled {sub.id}')
    except: pass
for cus in client.customers.list(params={'limit':100}).data:
    try: client.customers.delete(cus.id); print(f'  deleted {cus.id}')
    except: pass
for p in client.prices.list(params={'limit':100,'active':True}).data:
    try: client.prices.update(p.id, params={'active':False}); print(f'  deactivated price {p.id}')
    except: pass
for prod in client.products.list(params={'limit':100,'active':True}).data:
    try: client.products.update(prod.id, params={'active':False}); print(f'  archived {prod.id}')
    except: pass
for clock in client.test_helpers.test_clocks.list(params={'limit':100}).data:
    try: client.test_helpers.test_clocks.delete(clock.id); print(f'  deleted clock {clock.id}')
    except: pass
for meter in client.billing.meters.list(params={'status':'active'}).data:
    try: client.billing.meters.deactivate(meter.id); print(f'  deactivated meter {meter.id}')
    except: pass
print('Stripe cleanup done')
"

echo "=== 2/5  Drop DB schemas ==="
python3 -c "
from sqlalchemy import create_engine, text
engine = create_engine('postgresql+psycopg://pou:pou@localhost:5434/pou')
with engine.connect() as conn:
    conn.execute(text('DROP SCHEMA IF EXISTS pou CASCADE'))
    conn.execute(text('DROP SCHEMA IF EXISTS voicenow CASCADE'))
    conn.execute(text('DELETE FROM alembic_version'))
    conn.commit()
print('Schemas dropped')
"

echo "=== 3/5  Re-run migration ==="
cd backend && alembic upgrade head && cd ..

echo "=== 4/5  Setup + Seed ==="
python -m backend.scripts.setup_stripe
python -m backend.scripts.seed

echo "=== 5/5  Starting backend & frontend ==="
uvicorn backend.app.main:app --reload --port 8000 &
BACKEND_PID=$!
cd frontend && npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "========================================="
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo "  PID backend=$BACKEND_PID frontend=$FRONTEND_PID"
echo "========================================="
echo ""
wait
