> Historical Day 1–2 documentation. For Day 3, use README.md and DAY3_DEVELOPER_GUIDE.md.

# Developer walkthrough: Days 1 + 2

Read in this order, then implement the exercises yourself in VS Code.

## Architecture

Browser → HTML pages and JavaScript → FastAPI routers → Pydantic schemas → business services → SQLAlchemy session → SQLite. HTML pages use Jinja2 to render database rows; form JavaScript submits JSON to the same REST endpoints as Swagger. Photo upload uses multipart/form-data rather than JSON.

## File responsibilities

| File | Responsibility and concept to understand |
|---|---|
| app/__init__.py and subpackage __init__.py | Empty files that mark Python packages. |
| app/config.py (Day 1) | Pathlib locates the project root. Pydantic Settings reads SHOP_NAME and DATABASE_URL. |
| app/database.py (Day 1) | SQLAlchemy engine talks to SQLite; SessionLocal creates units of work. get_db yields a session and closes it. Foreign keys are enabled for SQLite. |
| app/models.py (Days 1–2) | SQLAlchemy Product, Batch, StockMovement, Category and Supplier. Primary keys identify rows; foreign keys associate supplier, product, batch and movement. Check constraints reject negative quantities and invalid price limits. |
| app/migrations.py (Day 2) | Creates tables and performs the single additive SQLite upgrade from Day 1; existing category labels are registered. It is idempotent for this release, not a substitute for Alembic. |
| app/schemas.py (Days 1–2) | ProductCreate validates a complete request. ProductPatch accepts explicitly supplied changes. ProductRead serializes a database object with its ID and photo. Category and Supplier schemas validate their endpoints. |
| app/services/catalog.py (Day 2) | Composes product filters, verifies supplier IDs, canonicalizes categories, checks batch presence and handles transaction conflicts. |
| app/services/photos.py (Day 2) | Reads a bounded upload, checks actual format and dimensions using Pillow, corrects EXIF orientation, strips metadata by re-encoding as JPEG and resizes to 1000 pixels. UUID names prevent unsafe paths and collisions. |
| app/routers/products.py (Days 1–2) | API routes for creating/listing/getting/editing products, soft archiving/restoring, uploads and removal. |
| app/routers/catalog.py (Day 2) | Category and supplier create/list/edit APIs. Category rename updates linked product labels in the same transaction. |
| app/main.py (Days 1–2) | Application factory and lifespan; configures routers, static files and server-rendered HTML routes. Factory allows isolated tests. |
| app/translation.py + app/locales/*.json (Day 2) | Translation dictionaries are read at startup; HTML receives the selected dictionary. The language cookie survives navigation. User-entered Hindi names are separate from UI translations. |
| app/templates/base.html | Shared layout, navigation, language controls and accessible status message. |
| app/templates/dashboard.html | Search/filter form, current product counters, product photo/list, archive/restore buttons. Counts refer to product records, not pieces of stock. |
| app/templates/product_form.html | Add and edit product details; add/upload/delete photo forms. |
| app/templates/manage.html | Category and supplier forms and expandable edit sections. |
| app/static/style.css | Responsive mobile-first layout, readable typography, touch targets and focus styling. |
| app/static/app.js | Fetch requests, JSON and multipart payloads, form validation/submit feedback, navigation and language selection. |
| tests/test_products.py | Isolated integration tests using a temporary SQLite file, TestClient and real image bytes. |
| requirements.txt | Runtime and test dependencies. |
| .gitignore / .env.example | Protect shop data and secrets; share safe configuration examples. |

## Key design patterns

### 1. Catalog identity vs future stock

One SKU represents one distinct product/variant. A 1 kg salt packet and a 500 g packet are different SKUs. A product describes identity and reorder thresholds; multiple batches can hold different printed MRPs, purchase prices, expiry dates and quantities. StockMovement stores signed changes and reasons. Day 3 will implement the transaction that updates balance and inserts a movement together.

Stock quantities use integer pieces, grams or millilitres. Packaged prices use integer paise. Before implementing loose-goods sales, introduce explicit price basis (e.g. rupees/kg) to avoid rounding to whole paise per gram.

### 2. Create request flow

POST /api/products validates ProductCreate, calls validated_values to check supplier and register or reuse the category, creates Product, and commits. Duplicate SKUs map to 409. The saved SQLAlchemy object is refreshed and serialized by ProductRead. Day 2 preserves the existing Day 1 API shape; supplier_id is an additional optional field.

### 3. PATCH

Only explicitly supplied fields are considered (model_dump(exclude_unset=True)). The endpoint merges them with the current object, then validates the entire resulting product, including min/target stock rules. Null clears the supplier only. Unit cannot change after any batch exists because that would reinterpret past quantity records.

### 4. Archive, do not delete

DELETE sets active=False. GET defaults to active products only. If stock remains in any batch, archiving is refused with 409. Restore sets active=True. SKU stays reserved, so records and references remain intact.

### 5. Images

The browser sends multipart/form-data under the field name photo. The backend accepts JPEG/PNG/WebP by inspecting decoded image format, not trusting a filename. Images larger than 5 MB or 20 MP are rejected. A new unique JPEG is saved, its URL committed and the previous image removed only after successful commit. If saving the new database reference fails, the newly written image is removed. File-system changes and database writes are not a distributed transaction: unexpected crashes can leave an orphan image. Do not deploy this local unauthenticated uploader publicly.

### 6. Categories and suppliers

Category is a master list, but Product.category remains a text label deliberately to preserve Day 1 compatibility. Category rename updates all matching labels. Supplier is a nullable foreign key (one preferred supplier per SKU). Future versions can introduce many-to-many supplier pricing and a category foreign key through a proper migration.

### 7. Why no React or external CSS library?

This version uses Jinja2, vanilla JavaScript and custom CSS so you can study both the Python and frontend request flow with minimal tooling. A REST API is still available for a mobile app or a future ADK integration.

## REST API reference

| Method | Path | Purpose |
|---|---|---|
| GET | /api/health | Server running |
| GET | /api/products?q=salt&category=Grocery&status=active | List/filter products |
| POST | /api/products | Create product |
| GET | /api/products/{id} | Read single product |
| PATCH | /api/products/{id} | Edit fields |
| DELETE | /api/products/{id} | Archive, not hard delete |
| POST | /api/products/{id}/restore | Restore archived product |
| POST | /api/products/{id}/photo | Upload or replace photo (multipart field photo) |
| DELETE | /api/products/{id}/photo | Remove photo |
| GET / POST | /api/categories | List / add categories |
| PUT | /api/categories/{id} | Edit category |
| GET / POST | /api/suppliers | List / add suppliers |
| PUT | /api/suppliers/{id} | Edit supplier |

Status filter: active, archived or all. HTTP 201 create, 200 read/update, 204 archive/photo removal, 404 unknown record, 409 conflict, 413 oversized image, 422 invalid input.

## PowerShell practicals

With Uvicorn running on port 8000, run these from the project root. The JSON sample is UTF-8.

```powershell
curl.exe -i http://127.0.0.1:8000/api/health
curl.exe -i -X POST http://127.0.0.1:8000/api/products -H "Content-Type: application/json" --data-binary "@examples/product.json"
curl.exe -i "http://127.0.0.1:8000/api/products?q=salt&status=active"
```

Use the returned ID rather than assuming 1. For example, set the ID and edit a field:

```powershell
$id = 1 # replace with the actual returned ID
$body = @{ minimum_stock = 8; target_stock = 30 } | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/products/$id" -Method Patch -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($body))
curl.exe -i -X POST "http://127.0.0.1:8000/api/products/$id/photo" -F "photo=@C:/path/to/your-photo.jpg"
curl.exe -i -X DELETE "http://127.0.0.1:8000/api/products/$id"
curl.exe -i -X POST "http://127.0.0.1:8000/api/products/$id/restore"
```

The image path is an example; replace it with a real image on your machine. In Postman or EchoAPI use JSON body for create/edit, form-data with a File field named photo for upload. No authorization header is needed in this local development build.

## Your exercises

1. Trace a POST request from app.js to products.py to catalog.py and the database session. Explain where a 422 is produced and where a 409 is produced.
2. Add an endpoint that returns the total number of active product records with SQL COUNT. Test it.
3. Add a second category and supplier and test filtering. Rename a category; assert existing products now use the new name.
4. Write another test that rejects a duplicate SKU when updating a second product.
5. Explain to an interviewer why product stock quantity must be managed using transactions and not edited as a text field.

## Limitations and next development

This build has no login or authorization, no full production migrations, no point-of-sale functionality and no stock movement write API. It is for local use and practice records. Do not bind to 0.0.0.0, forward ports or use a public cloud until the security and backup work is completed. Category/supplier deletion is intentionally absent; editing and product archiving are supported. Image size checks happen after parsing the upload; a public deployment needs upstream request-size limits and additional upload controls.

Next: Day 3 batch/stock-in/stock-out/adjustments and stock ledger; Day 4 prices and alerts; Day 5 richer mobile stock interface; Day 6 auth and backups; Day 7 pilot.
