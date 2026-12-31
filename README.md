# Kirana Smart — Day 1 + Day 2 + Day 3 (v0.3.0)

A cumulative FastAPI application for one kirana shop. Local development uses SQLite; a production deployment path uses PostgreSQL, private Azure Blob Storage, and App Service Authentication. Day 3 adds a batch inventory engine, price history, stock and financial APIs, and Alembic upgrades. Existing catalogue pages, product photos, English/Hindi, suppliers, categories, archive/restore and search remain unchanged. New stock workflows are **API-first** (Swagger/Postman); shopkeeper stock screens are scheduled for Day 4.

## Windows / VS Code quick start

Extract the ZIP and open the inner directory containing app/, requirements.txt and alembic.ini. Python 3.11+ (tested with 3.12).

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.migrations
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

No activation is necessary. Alternatively activate with .\.venv\Scripts\Activate.ps1. First installation requires access to Python package repositories.

- Catalogue: http://127.0.0.1:8000/
- API docs (stock and price operations): http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/health
- Inventory: http://127.0.0.1:8000/api/inventory
- All-time business totals: http://127.0.0.1:8000/api/stock/summary

**Local development has no authentication. Bind only to 127.0.0.1; do not use --host 0.0.0.0, expose to LAN, or tunnel. Use practice data.** For production, use the Dockerfile and complete every prerequisite in [docs/AZURE_DEPLOYMENT.md](./docs/AZURE_DEPLOYMENT.md). Production mode requires PostgreSQL, Azure Blob Storage, and App Service Authentication; it is not deployed or Azure-verified by this repository.

## Upgrade existing data safely

1. Stop the Day 1/2 server and all other database writers. Keep your original project unchanged.
2. Back up the complete old project, especially data/shop.db and data/uploads/. For a database with WAL files, use SQLite's consistent backup API rather than copying a live DB.
3. Extract Day 3 to its own folder. Copy the consistent database and uploads to the new data/ folder. If you use a custom DATABASE_URL, point the new .env at a *copy*, not the original database. Preserve shop name settings. No real database or images are bundled in this ZIP.
4. Run the migration command above; fresh installs need no copy. Startup also runs migration automatically. Do not run raw alembic stamp on legacy databases.
5. Open the catalogue and verify existing records, photos, suppliers and categories. Check inventory/history, and keep the backup. A failed upgrade must be investigated on the copy. Downgrade is deliberately disabled; restore the backup instead.
6. For a versioned database, you can check its revision with `python -m alembic current` (using the venv Python). Expected head: 0003_inventory.

Migration automatically recognizes Day 1 and Day 2 layouts, preserves IDs and rows, adds the new columns/tables, and leaves legacy movement financial snapshots null rather than fabricating past revenue.

## First practical (Swagger UI)

1. POST /api/products using examples/product.json or create a product in the catalogue. Note the ID.
2. POST /api/stock/in with the following body (adjust product_id to your ID):
```json
{"product_id":1,"batch_number":"BILL-1-A","quantity":20,"cost_paise":2300,"sell_paise":2800,"mrp_paise":3000,"reason":"purchase","idempotency_key":"receive-001"}
```
3. POST /api/stock/out:
```json
{"product_id":1,"quantity":5,"reason":"sale","idempotency_key":"sale-001"}
```
Expected balance 15 if no opening stock; revenue ₹140, cost of goods sold ₹115, gross profit ₹25.
4. Repeat the identical sale request with the same key: the original transaction response is returned and no stock changes again. Use a new key for a genuinely new operation.
5. PATCH /api/products/1/price with {"sell_paise":2900}; check /api/products/1/price-history.
6. Retrieve /api/inventory, /api/stock/history, /api/stock/summary and product batches. Import examples/Kirana-Smart.postman_collection.json in Postman for repeatable requests.

## Business rules and limits

- Physical stock = sum of batch quantities; sellable stock excludes batches dated before the current India business date. Expiry date itself is treated as the last sellable date; check real product labeling independently.
- Sales allocate earliest expiry first (FEFO), undated batches last in receipt-ID order (FIFO). Non-sale removals specify a batch and a reason. Adjustments specify a batch and signed delta.
- Each receipt creates a distinct batch, even if the printed batch number repeats. Use internal batch ID for removals.
- Prices are integer paise per piece or per kg/litre for g/ml products; quantities are integer piece/g/ml. Totals round half-up per movement (not a tax invoice).
- First receipt sets the product default sale price; later receipts preserve the existing default. For legacy batches without a default, sale uses their recorded selling price. Price changes are prospective and cannot exceed the MRP of any positive batch; if needed lower the price before receipt or positive adjustment. Batch receipt prices stay unchanged.
- Receipt cost and sales values are captured in movement history. Summary includes only Day 3 tracked transactions, separates purchases from sales and non-sale removals, and groups quantities by unit rather than adding grams to pieces.
- The summary is gross profit, not net income or GST accounting. It is all-time; date reports, grouped multi-line purchase bills, OCR extraction, invoice tax/discount reconciliation, manual bill UI and application-level roles are planned later. Current manual entry is via single-line Stock In API.
- SQLite serializes stock writes with BEGIN IMMEDIATE; PostgreSQL serializes them with product-row locks. Database constraint errors produce 409; busy SQLite inventory writes produce 503, and can be retried with the same key.
- Same idempotency key and normalized payload returns original response; differing payload or operation with same key returns 409.
- Do not directly edit stock or ledger rows using SQLite tools.

## More documentation

- docs/DAY3_DEVELOPER_GUIDE.md: module-by-module architecture, endpoints, validation and testing.
- docs/DAY3_TEST_REPORT.md: actual verification.
- docs/AZURE_DEPLOYMENT.md: production architecture and operator checklist.
- docs/DEVELOPER_GUIDE.md and docs/DAY2_CHECKLIST.md: original catalogue documentation.
- examples/Kirana-Smart.postman_collection.json: original requests plus Day 3.
