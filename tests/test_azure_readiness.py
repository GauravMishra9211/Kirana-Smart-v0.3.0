from io import BytesIO

from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine
from pydantic import ValidationError

from app.config import Settings, settings
from app.main import create_app
from app.services.photos import PhotoStore


def production_settings():
    return Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+psycopg://localhost/kirana",
        photo_storage="azure",
        azure_storage_account_url="https://kirana.blob.core.windows.net",
        azure_storage_container="product-photos",
    )


def test_production_settings_reject_local_storage():
    with pytest.raises(ValidationError, match="Production requires a PostgreSQL"):
        Settings(_env_file=None, app_env="production")


def test_postgres_url_uses_psycopg_driver():
    engine = create_engine(production_settings().database_url)
    assert engine.dialect.name == "postgresql"
    assert engine.dialect.driver == "psycopg"
    engine.dispose()


def test_production_app_requires_app_service_identity(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "app_env", "production")
    engine = create_engine(f"sqlite:///{(tmp_path / 'auth.db').as_posix()}")
    app = create_app(engine, tmp_path / "uploads")
    with TestClient(app) as client:
        assert client.get("/").status_code == 401
        assert client.get("/docs").status_code == 401
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/ready").status_code == 200
        assert client.get("/", headers={"x-ms-client-principal": "platform-validated"}).status_code == 200
    engine.dispose()


def test_azure_photo_store_round_trip(tmp_path):
    class FakeDownloader:
        def __init__(self, value):
            self.value = value

        def readall(self):
            return self.value

    class FakeContainer:
        def __init__(self):
            self.blobs = {}

        def upload_blob(self, *, name, data, overwrite, content_settings):
            assert overwrite is False
            assert content_settings.content_type == "image/jpeg"
            self.blobs[name] = data

        def download_blob(self, name):
            return FakeDownloader(self.blobs[name])

        def delete_blob(self, name, delete_snapshots):
            assert delete_snapshots == "include"
            del self.blobs[name]

    image_bytes = BytesIO()
    Image.new("RGB", (20, 10), "green").save(image_bytes, format="PNG")
    container = FakeContainer()
    store = PhotoStore(tmp_path, production_settings(), blob_container=container)

    path = store.save(UploadFile(filename="product.png", file=BytesIO(image_bytes.getvalue())))
    filename = path.rsplit("/", 1)[1]
    saved = store.read(filename)
    assert saved.startswith(b"\xff\xd8")
    assert list(tmp_path.iterdir()) == []

    store.delete(path)
    assert container.blobs == {}


def test_azure_photo_store_rejects_invalid_paths(tmp_path):
    store = PhotoStore(tmp_path, production_settings(), blob_container=object())
    with pytest.raises(HTTPException) as exc_info:
        store.read("../outside.jpg")
    assert exc_info.value.status_code == 404
