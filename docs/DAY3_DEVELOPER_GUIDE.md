# Day 3 developer walkthrough

## Structure

| File | Responsibility |
|---|---|
| app/main.py | Application factory, route registration, Jinja templates and startup migration |
| app/config.py, database.py | Local SQLite or production PostgreSQL settings, SQLAlchemy sessions and SQLite foreign keys |
| app/models.py | Product, category, supplier, batch, movement, transaction and price history ORM models |
| app/schemas.py | Pydantic catalogue/stock/price validation, strict positive quantities and integer paise |
| app/migrations.py | Detect and upgrade fresh/legacy SQLite schema; serialize PostgreSQL migrations with an advisory lock |
| alembic.ini, migrations/env.py | Alembic configuration and connection management |
| migrations/legacy_schema.py | Frozen Day 2 schema, independent of live models |
| migrations/versions/0002_catalogue.py | Initial legacy schema baseline |
| migrations/versions/0003_inventory.py | Add product default price, transaction ledger, financial snapshots and price history |
| app/services/inventory.py | SQLite writer / PostgreSQL row-lock write boundary, idempotency hash, validation, FEFO/FIFO, financial calculations |
| app/routers/stock.py | Receipt, sale, non-sale removal, adjustment, history, totals |
| app/routers/prices.py | Batch details, current price changes, price history |
| app/routers/inventory.py | Physical/sellable quantities and alerts |
| app/routers/products.py | Existing CRUD/photo endpoints with stock-sensitive write locks |
| app/routers/catalog.py, services/catalog.py, services/photos.py | Existing category/supplier/catalogue/photo behavior |
| app/templates/, static/, locales/ | Original browser catalogue and translations |
| tests/test_products.py | Original regression suite |
| tests/test_inventory.py | New inventory, pricing, legacy migration and concurrency tests |

## Endpoints

All paths relative to http://127.0.0.1:8000. Use JSON request bodies and application/json content type.

| Method | Path | Behavior |
|---|---|---|
| POST | /api/stock/in | Create a batch and positive movement (201) |
| POST | /api/stock/out | Sale FEFO/FIFO or explicit non-sale batch removal (201) |
| POST | /api/stock/adjust | Signed adjustment to an existing batch (201) |
| GET | /api/stock/history | Movement ledger newest first; optional product_id, limit (1–500), offset |
| GET | /api/stock/summary | All-time tracked purchase/revenue/COGS/gross profit totals and quantities by unit |
| GET | /api/inventory | Active product physical, sellable and expired stock, cost and reorder suggestion |
| GET | /api/inventory/low-stock | Positive sellable stock at/below threshold |
| GET | /api/inventory/out-of-stock | Zero sellable stock |
| GET | /api/products/{id}/batches | Batch balances, expiry, receipt cost/price/MRP |
| PATCH | /api/products/{id}/price | Set default sell_paise (200) |
| GET | /api/products/{id}/price-history | Most recent changes first |

All pre-existing endpoints are retained. Product JSON responses now include nullable current_sell_paise; update prices through the dedicated price route.

## Transaction flow

Router receives validated payload -> begin a SQLite immediate transaction or PostgreSQL transaction and lock the product row -> look up idempotency key and compare SHA-256 of normalized JSON + operation -> validate candidates -> allocate batches -> insert transaction and signed movements with financial snapshot -> store exact JSON response -> commit. Errors roll back everything, including the idempotency key reservation. Duplicate requests return the original response, not the latest inventory balance.

Stock Out reasons: sale (automatic allocation; no batch_id), damage, expiry, supplier_return, other (each requires batch_id). Expiry removal only accepts already-expired batches. Adjustment example:
```json
{"product_id":1,"batch_id":1,"delta":-2,"reason":"Physical count correction","idempotency_key":"adj-001"}
```
Missing product/batch returns 404, schema errors 422, conflicting stock/MRP/idempotency 409. Busy writer can return 503. Keep identical key on a retry; generate a UUID for each new action.

## Financial model

Stock movements record purchase-cost rate and rounded cost amount. Sale movements also record actual selling rate and revenue; these are stored as immutable snapshots, not recalculated from today's price. Non-sale movements have zero sales. Gross profit is revenue minus cost of sold goods. Adjustment increases are not treated as purchases; legacy movement amounts are unknown. Inventory valuation uses recorded batch cost for physical goods including expired stock. The stock summary is not an accounting ledger; expenses, tax and discounts are not included.

For piece quantities, a cost of 2300 paise means ₹23 each. For g/ml, a rate of 4000 paise means ₹40/kg or litre; 250 g costs 1000 paise. Use the explicit integer unit to avoid binary floating point. Receipt price does not override an already-set current selling price. Use the price endpoint for that.

## Safety / next sprint

Local development remains unauthenticated and must stay on localhost. Production mode requires PostgreSQL and private Azure Blob Storage, and expects App Service Authentication to require Microsoft Entra sign-in; the app rejects requests without App Service's principal header outside health endpoints. Complete the operational/security checklist in [AZURE_DEPLOYMENT.md](./AZURE_DEPLOYMENT.md) before exposing it. The new endpoints are API-first; dedicated inventory screens, multi-user roles and OCR remain out of scope.
