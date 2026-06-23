.PHONY: help api worker voice web demo demo-voice lint test scrape ingest seed install install-voice migrate lock

help:
	@echo "Purawasi — make targets:"
	@echo "  install        Install backend deps (uv)"
	@echo "  install-voice  Install voice extras"
	@echo "  api            Run FastAPI (http://localhost:8000)"
	@echo "  worker         Run Arq background worker (needs Redis)"
	@echo "  voice          Run LiveKit voice worker"
	@echo "  web            Run React web UI (http://localhost:5173)"
	@echo "  demo           api + web"
	@echo "  scrape         Scrape government KB sources"
	@echo "  ingest         Ingest scraped docs into Qdrant"
	@echo "  seed           Seed services/offices/districts"
	@echo "  lint / test    Ruff / pytest"

install:
	uv pip install -r requirements.txt

install-voice:
	uv pip install -e ".[voice]"

api:
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

worker:
	arq src.workers.main.WorkerSettings

voice:
	python -m src.voice.agent

web:
	cd ui && npm run dev

demo:
	$(MAKE) -j2 api web

scrape:
	python -m scripts.scrape_gov_kb

ingest:
	python -m scripts.ingest_to_qdrant

seed:
	python -m scripts.seed_services

lint:
	ruff check src scripts

test:
	pytest -q

migrate:
	alembic upgrade head

# Regenerate the pinned requirements.txt from pyproject.toml (single source of
# truth) so the two can't drift. Run after changing dependencies.
lock:
	uv pip compile pyproject.toml -o requirements.txt
