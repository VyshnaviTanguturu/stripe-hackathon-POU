.PHONY: db db-stop migrate setup seed reset dev dev-backend dev-frontend test

# Source nvm for node/npm commands
NVM_SH := export NVM_DIR="$$HOME/.nvm" && [ -s "$$NVM_DIR/nvm.sh" ] && . "$$NVM_DIR/nvm.sh" 2>/dev/null
VENV := source .venv/bin/activate

db:
	docker compose up -d postgres
	@echo "Waiting for postgres…"
	@until docker compose exec postgres pg_isready -U pou 2>/dev/null; do sleep 1; done
	@echo "Postgres ready on localhost:5434"

db-stop:
	docker compose down

migrate:
	$(VENV) && cd backend && python3 -m alembic upgrade head

setup:
	$(VENV) && cd backend && python3 -m scripts.setup_stripe

seed:
	$(VENV) && cd backend && python3 -m scripts.seed

reset:
	$(VENV) && cd backend && python3 -m scripts.reset

dev-backend:
	$(VENV) && cd backend && python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	$(NVM_SH) && cd frontend && npm run dev

dev:
	@echo "Run 'make dev-backend' and 'make dev-frontend' in separate terminals"

test:
	$(VENV) && cd backend && python3 -m pytest tests/ -v

install-backend:
	$(VENV) && cd backend && pip install -e ".[dev]"

install-frontend:
	$(NVM_SH) && cd frontend && npm install

install: install-backend install-frontend
