# MetroBike Data Platform (Phase 1)

End-to-end Python + PostgreSQL ingestion pipeline for live NYC Citi Bike GBFS urban mobility feeds.

## Features
- Modular package (`config`, `logging_config`, `client`, `models`, `storage`, `extract`, `load_postgres`)
- Resilient HTTP Session pooling + `tenacity` jittered exponential backoff
- Pydantic v2 schema validation, DLQ circuit breaker & JSONL quarantine for broken clocks (`86400`)
- Atomic `.tmp -> replace` JSON/Parquet/CSV exports + idempotent Docker PostgreSQL `IS DISTINCT FROM` upserts
- Parameterized `pytest` + offline `responses` HTTP mocking + `ruff` lint/format + strict `mypy`

## Quickstart
1. `cp .env.example .env`
2. Start PostgreSQL in Docker (`--env-file .env`) and run `sql/01_raw_tables.sql`
3. `uv run ruff check . && uv run mypy metrobike/ && uv run pytest -v && uv run python -m metrobike.load_postgres`