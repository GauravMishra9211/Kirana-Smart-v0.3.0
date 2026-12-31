# Azure production deployment

The application supports a production deployment shape; creating Azure resources and deploying it still requires an Azure subscription and operator configuration. The production container fails closed unless it has PostgreSQL, private Blob Storage, and `APP_ENV=production`.

## Architecture

- Azure App Service for Linux, running the repository's Dockerfile.
- Azure Database for PostgreSQL Flexible Server for application data.
- Private Azure Blob Storage container for product photos.
- App Service Authentication with Microsoft Entra ID; require sign-in for every path except the health endpoints.
- Managed identity for Blob Storage access. Keep the PostgreSQL password in Key Vault and reference it from App Service settings.
- GitHub Actions tests the SQLite suite and an ephemeral PostgreSQL integration test, then builds the container. It does not provision Azure resources or auto-deploy.

Do not use the local SQLite database or `data/` directory for production. Existing SQLite data is not automatically migrated to PostgreSQL; plan and verify a separate data import before using real shop data.

## 1. Publish and verify the source

Push the source to a GitHub repository. The `CI` workflow must pass, including the PostgreSQL migration/stock-write test and Docker image build. The current workspace has no GitHub remote and no commits; this task leaves publishing to you.

## 2. Create and configure Azure resources

Create these resources in the same region where possible:

1. A PostgreSQL Flexible Server and an empty application database. Require TLS and restrict network access to App Service (prefer private networking). The server must accept the App Service's connections.
2. A Storage account and a private blob container named `product-photos`. Do not enable anonymous/public blob access.
3. An Azure Container Registry and an App Service Linux Web App for Containers. Enable a system-assigned or user-assigned managed identity on the Web App and grant it `AcrPull` on the registry.
4. Grant that Web App identity `Storage Blob Data Contributor` on the photo container (or storage account if container-scoped assignment is not available).
5. Configure App Service Authentication with Microsoft Entra ID. Require authentication, return 401 for unauthenticated requests, and allow only the intended tenant/users. Exclude `/api/health` and `/api/ready` from platform authentication so health probes work. Do not treat the application header check as a replacement for this platform policy.

For multi-user shops or role separation, add application-level authorization before granting access to additional users. Current production gating authenticates through App Service and allows all authenticated users the same application permissions.

## 3. Set App Service configuration

Set these application settings (never commit database credentials or secrets):

| Setting | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | `postgresql+psycopg://<user>:<URL-encoded-password>@<server>.postgres.database.azure.com:5432/<database>?sslmode=require` |
| `PHOTO_STORAGE` | `azure` |
| `AZURE_STORAGE_ACCOUNT_URL` | `https://<storage-account>.blob.core.windows.net` |
| `AZURE_STORAGE_CONTAINER` | `product-photos` |
| `AZURE_MANAGED_IDENTITY_CLIENT_ID` | Set only when using a user-assigned managed identity; otherwise omit |
| `PORT` | `8000` |
| `WEBSITES_PORT` | `8000` |

Store the PostgreSQL password in Key Vault and use an App Service Key Vault reference for the secret-bearing `DATABASE_URL` setting. Use the container from this repository; it runs Alembic migrations under a PostgreSQL advisory lock before starting Gunicorn. Keep App Service to a single deployment slot during the first migration and verify backups before schema changes.

Set the App Service health check path to `/api/ready`. This endpoint checks database connectivity. `/api/health` is a liveness check only.

## 4. Build and deploy

Build and push the image to ACR after the resources and settings are ready:

```powershell
az login
az account set --subscription '<subscription-id>'
az acr login --name '<registry-name>'
docker build -t '<registry-name>.azurecr.io/kirana-smart:release' .
docker push '<registry-name>.azurecr.io/kirana-smart:release'
```

In the App Service container configuration, select that ACR image and enable managed-identity registry pulls. Restart the Web App and verify:

- `/api/ready` returns `{"status":"ready"}`.
- An unauthenticated browser/API request is redirected to Entra sign-in or receives 401.
- A signed-in user can load the catalogue and upload/read/delete a product photo.
- `/docs` and every write endpoint require sign-in.
- A test stock receipt and sale are reflected in PostgreSQL.

The Azure CLI must be logged into a subscription before resource provisioning or deployment. Do not expose a production instance until the Entra policy, PostgreSQL firewall/private networking, managed-identity permissions, backups, and health check have all been verified.

## Operational checklist

- [x] SQLite application tests pass locally and the production-mode auth/config checks are covered.
- [x] GitHub Actions workflow is present for tests, PostgreSQL integration, and Docker image build.
- [ ] GitHub CI has passed on the release commit (the project has not been pushed to GitHub yet).
- [ ] PostgreSQL integration test has passed in CI (not run locally; no disposable PostgreSQL service is available here).
- [ ] Docker image has been built and run (Docker is not installed in the current environment).
- [ ] Azure resources, Entra ID settings, identity roles, and the production health check have been configured and verified (no Azure subscription is currently logged in).
- [ ] App Service Authentication is enabled and restricted to the intended Entra tenant/users.
- [ ] PostgreSQL accepts TLS and only the Web App can connect.
- [ ] PostgreSQL credentials are stored in Key Vault, not source or workflow YAML.
- [ ] Storage container is private; only the Web App managed identity can access it.
- [ ] PostgreSQL backups and Blob soft-delete/versioning are configured and a restore is tested.
- [ ] Production environment settings validate; no local SQLite path or local uploads are configured.
- [ ] `/api/ready` succeeds and unauthenticated requests cannot access app pages or APIs.
- [ ] No real shop data is imported until the migration/import procedure has been rehearsed on a backup.

