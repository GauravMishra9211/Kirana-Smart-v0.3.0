import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.main import create_app


POSTGRES_URL = os.getenv("KIRANA_TEST_POSTGRES_URL")


def test_postgres_migrations_and_serialized_stock_writes(tmp_path):
    if not POSTGRES_URL:
        pytest.skip("Set KIRANA_TEST_POSTGRES_URL to a disposable PostgreSQL database")
    engine = create_engine(POSTGRES_URL)
    sku = f"PG-{uuid4().hex[:12].upper()}"
    with TestClient(create_app(engine, tmp_path / "uploads")) as client:
        product = client.post(
            "/api/products",
            json={
                "sku": sku,
                "name_en": "PostgreSQL test item",
                "category": "Test",
                "pack_size": "1 piece",
                "minimum_stock": 0,
                "target_stock": 10,
            },
        )
        assert product.status_code == 201, product.text
        product_id = product.json()["id"]
        receipt = client.post(
            "/api/stock/in",
            json={
                "product_id": product_id,
                "batch_number": sku,
                "quantity": 10,
                "cost_paise": 100,
                "sell_paise": 150,
                "mrp_paise": 200,
                "idempotency_key": f"{sku}-receipt",
            },
        )
        assert receipt.status_code == 201, receipt.text

        def sell(index):
            return client.post(
                "/api/stock/out",
                json={
                    "product_id": product_id,
                    "quantity": 7,
                    "reason": "sale",
                    "idempotency_key": f"{sku}-sale-{index}",
                },
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(sell, range(2)))
        assert sorted(response.status_code for response in responses) == [201, 409]
        assert client.get("/api/inventory").json()[0]["quantity"] == 3
    engine.dispose()
