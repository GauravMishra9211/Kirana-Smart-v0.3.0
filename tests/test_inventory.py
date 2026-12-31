from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from sqlalchemy import select, func, event, create_engine, inspect
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
import pytest
from app.main import create_app
from app.models import Batch, Product, StockMovement, StockTransaction
from app.services.inventory import today
from migrations.legacy_schema import Base as LegacyBase
from migrations import legacy_schema as old
from test_products import setup, client, create

def receipt(client, product_id, key="in-1", **overrides):
    return client.post("/api/stock/in", json={"product_id":product_id,"idempotency_key":key,
        "quantity":10,"batch_number":key,"cost_paise":2000,"sell_paise":2500,"mrp_paise":3000,**overrides})

def sell(client, product_id, key="out-1", quantity=1, **overrides):
    return client.post("/api/stock/out",json={"product_id":product_id,"idempotency_key":key,
        "quantity":quantity,**overrides})

def row(client):
    return client.get("/api/inventory").json()[0]

def test_stock_receipt_and_sale(client):
    p = create(client)
    r = receipt(client,p["id"])
    assert r.status_code == 201, r.text
    assert r.json()["purchase_total_paise"] == 20000
    assert row(client)["quantity"] == 10
    s = sell(client,p["id"],quantity=6).json()
    assert s["current_quantity"] == 4 and s["sales_total_paise"] == 15000
    assert s["gross_profit_paise"] == 3000
    assert row(client)["inventory_cost_paise"] == 8000
    assert client.get("/api/inventory/low-stock").json()[0]["quantity"] == 4
    assert len(client.get("/api/stock/history").json()) == 2
    assert client.get(f"/api/products/{p['id']}/batches").json()[0]["quantity"] == 4
    assert sell(client,p["id"],"out-2",4).status_code == 201
    assert client.get("/api/inventory/out-of-stock").json()[0]["quantity"] == 0

def test_idempotency_and_conflict(client):
    pid = create(client)["id"]
    a = receipt(client,pid)
    b = receipt(client,pid)
    assert a.json() == b.json()
    assert receipt(client,pid,quantity=11).status_code == 409
    assert sell(client,pid,key="in-1").status_code == 409
    assert row(client)["quantity"] == 10
    assert len(client.get("/api/stock/history").json()) == 1

def test_fefo_fifo(client):
    pid = create(client)["id"]
    ids = []
    for i, expiry in enumerate([None,today()+timedelta(days=9),today()+timedelta(days=2),None]):
        r = receipt(client,pid,str(i), quantity=3,expiry_date=expiry.isoformat() if expiry else None)
        assert r.status_code == 201, r.text
        ids.append(r.json()["movements"][0]["batch_id"])
    s = sell(client,pid,quantity=10).json()
    assert [m["batch_id"] for m in s["movements"]] == [ids[2],ids[1],ids[0],ids[3]]
    assert [m["delta"] for m in s["movements"]] == [-3,-3,-3,-1]
    assert s["current_quantity"] == 2

def test_expired_stock(setup):
    client,engine,_ = setup
    pid = create(client)["id"]
    assert receipt(client,pid,expiry_date=(today()-timedelta(days=1)).isoformat()).status_code == 422
    with Session(engine) as db:
        b=Batch(product_id=pid,batch_number="old",quantity=5,cost_paise=100,sell_paise=150,
                expiry_date=today()-timedelta(days=1))
        db.add(b); db.commit(); bid=b.id
    assert row(client)["quantity"] == 5 and row(client)["sellable_quantity"] == 0
    assert sell(client,pid).status_code == 409
    s=sell(client,pid,key="expired",quantity=5,reason="expiry",batch_id=bid)
    assert s.status_code == 201 and s.json()["sales_total_paise"] == 0

def test_insufficient_atomic(client):
    pid = create(client)["id"]
    receipt(client,pid,quantity=3)
    receipt(client,pid,"in-2",quantity=4)
    assert sell(client,pid,quantity=8).status_code == 409
    assert row(client)["quantity"] == 7
    assert len(client.get("/api/stock/history").json()) == 2

def test_adjustment(client):
    pid = create(client)["id"]
    bid = receipt(client,pid).json()["movements"][0]["batch_id"]
    payload={"product_id":pid,"batch_id":bid,"delta":-3,"reason":"count correction","idempotency_key":"adj"}
    a=client.post("/api/stock/adjust",json=payload)
    assert a.status_code == 201 and a.json()["current_quantity"] == 7
    assert client.post("/api/stock/adjust",json=payload).json() == a.json()
    assert client.post("/api/stock/adjust",json={**payload,"delta":-8,"idempotency_key":"bad"}).status_code == 409
    assert client.post("/api/stock/adjust",json={**payload,"delta":2,"idempotency_key":"positive"}).json()["current_quantity"] == 9
    assert client.post("/api/stock/adjust",json={**payload,"delta":0,"idempotency_key":"zero"}).status_code == 422

@pytest.mark.parametrize("overrides", [{"quantity":0},{"quantity":-1},{"quantity":1.5},{"cost_paise":-1},{"sell_paise":4000},{"mrp_paise":-1},{"idempotency_key":""}])
def test_bad_receipt(client,overrides):
    pid=create(client)["id"]
    assert receipt(client,pid,**overrides).status_code == 422
    assert row(client)["quantity"] == 0

def test_price_history_and_mrp(client):
    pid=create(client)["id"]
    receipt(client,pid)
    uri=f"/api/products/{pid}/price"
    assert client.patch(uri,json={"sell_paise":3100}).status_code == 409
    assert client.patch(uri,json={"sell_paise":2800}).status_code == 200
    assert client.patch(uri,json={"sell_paise":2800}).status_code == 200
    hist=client.get(uri+"-history").json()
    assert len(hist)==2 and hist[0]["old_sell_paise"] == 2500 and hist[0]["new_sell_paise"] == 2800
    assert sell(client,pid).json()["sales_total_paise"] == 2800
    assert receipt(client,pid,"low-mrp",mrp_paise=2600).status_code == 409
    b=client.get(f"/api/products/{pid}/batches").json()[0]
    assert b["sell_paise"]==2500

def test_weight_pricing(client):
    pid=create(client, unit="g")["id"]
    r=receipt(client,pid,quantity=1500,cost_paise=4000,sell_paise=5000,mrp_paise=None)
    assert r.json()["purchase_total_paise"] == 6000
    s=sell(client,pid,quantity=250).json()
    assert s["sales_total_paise"] == 1250 and s["gross_profit_paise"] == 250

def test_concurrent_sales(client):
    pid=create(client)["id"]
    receipt(client,pid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda i:sell(client,pid,f"sell-{i}",7),range(2)))
    assert sorted(r.status_code for r in responses)==[201,409]
    assert row(client)["quantity"]==3

def test_concurrent_duplicates(client):
    pid=create(client)["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:receipt(client,pid),range(2)))
    assert [r.status_code for r in responses]==[201,201]
    assert responses[0].json()==responses[1].json()
    assert row(client)["quantity"]==10

def test_rollback_on_ledger_failure(setup):
    client,engine,_=setup
    pid=create(client)["id"]
    receipt(client,pid)
    def fail(conn,cursor,statement,parameters,context,executemany):
        if statement.startswith("INSERT INTO stock_movements"):
            raise RuntimeError("simulated ledger error")
    event.listen(engine,"before_cursor_execute",fail)
    try:
        with pytest.raises(RuntimeError, match="simulated"):
            sell(client,pid,quantity=3)
    finally:
        event.remove(engine,"before_cursor_execute",fail)
    assert row(client)["quantity"]==10
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(StockTransaction))==1
    assert sell(client,pid,quantity=3).status_code==201

def test_archived_and_wrong_batch(client):
    pid=create(client)["id"]
    assert client.delete(f"/api/products/{pid}").status_code==204
    assert receipt(client,pid).status_code==409
    pid2=create(client,sku="OTHER")["id"]
    assert sell(client,pid2,reason="damage",batch_id=999).status_code==404

def test_day2_upgrade_preserves_data(tmp_path):
    engine=create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    LegacyBase.metadata.create_all(engine)
    with Session(engine) as db:
        p=old.Product(sku="LEG",name_en="Legacy",name_hi="",category="Test",pack_size="1 kg",
                      unit="piece",minimum_stock=2,target_stock=8,photo_path="/uploads/legacy.jpg")
        db.add(p); db.flush()
        b=old.Batch(product_id=p.id,batch_number="initial",quantity=7,cost_paise=200,sell_paise=300)
        db.add(b); db.flush()
        db.add(old.StockMovement(batch_id=b.id,delta=7,reason="opening")); db.commit()
    photos=tmp_path/"photos"; photos.mkdir(); (photos/"legacy.jpg").write_bytes(b"legacy-photo")
    for _ in range(2):
        with TestClient(create_app(engine,photos)) as c:
            assert c.get("/api/products").json()[0]["sku"]=="LEG"
            assert row(c)["quantity"]==7
            assert c.get("/api/stock/history").json()[0]["transaction_id"] is None
            assert c.get("/uploads/legacy.jpg").content==b"legacy-photo"
    with engine.connect() as conn:
        from sqlalchemy import text
        assert conn.execute(text("select version_num from alembic_version")).scalar()=="0003_inventory"
    engine.dispose()

def test_financial_summary(client):
    pid=create(client)["id"]
    receipt(client,pid)
    sell(client,pid,quantity=4)
    s=client.get("/api/stock/summary").json()
    assert s["purchase_total_paise"]==20000 and s["sales_total_paise"]==10000
    assert s["cost_of_goods_sold_paise"]==8000 and s["gross_profit_paise"]==2000
    assert s["incoming_by_unit"]=={"piece":10} and s["outgoing_by_unit"]=={"piece":4}
