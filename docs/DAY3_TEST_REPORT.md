# Day 3 test report

Updated after adding production guards and Azure storage support. Executed locally with Python 3.13.16, SQLite, FastAPI 0.170.8, SQLAlchemy 2.0.59, Alembic 1.20.1, pytest 9.2.0.
Command: `.\.venv\Scripts\python.exe -m pytest -q --rootdir=.`

**43 passed, 1 skipped; 0 failed.** The skipped test is the PostgreSQL integration test; the GitHub Actions workflow is configured to run it against an ephemeral PostgreSQL service after the source is pushed. The original catalogue, stock, migration and concurrency coverage remains in the suite.

Coverage includes catalogue regression, page HTTP rendering, photos, Day 1 migration, Day 2 upgrade and restart with retained legacy IDs/stock/history/photos, receipt, sale, FEFO/FIFO, expired batch exclusion, insufficient stock, signed adjustment, invalid inputs, duplicate keys, concurrent sales and duplicate receipts, simulated ledger failure rollback, price history, MRP checks, gram-based pricing, archived products and financial totals.

The test environment emitted one non-blocking dependency warning: Starlette TestClient deprecates httpx integration. Local smoke checks returned HTTP 200 for health, readiness, dashboard, Swagger, static assets, products, inventory and stock summary. `pip check` reported no broken requirements. Browser interactivity, actual Azure PostgreSQL/Blob connectivity, Entra tenant configuration, Azure provisioning, production load, OCR and real-data import were not tested. Do not expose a production instance until the operator checklist in `AZURE_DEPLOYMENT.md` passes.
