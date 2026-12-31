"""SQLite transaction boundary, FEFO allocation and immutable financial snapshots."""
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo
from hashlib import sha256
import json
from fastapi import HTTPException
from sqlalchemy import select, func, text, case
from sqlalchemy.exc import IntegrityError, OperationalError
from app.models import Product, Batch, StockMovement, StockTransaction, PriceHistory

def today():
    # Store business day (India); works on Windows with tzdata installed.
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()

@contextmanager
def write_transaction(db):
    """Serialize writes using SQLite's writer lock or a PostgreSQL product row lock."""
    dialect = db.get_bind().dialect.name
    try:
        if dialect == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
        else:
            db.begin()
        yield
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Database constraint conflict") from exc
    except OperationalError as exc:
        db.rollback()
        if dialect == "sqlite" and ("locked" in str(exc).lower() or "busy" in str(exc).lower()):
            raise HTTPException(503, "Database busy; retry with the same idempotency key") from exc
        raise
    except BaseException:
        db.rollback()
        raise

def lock_product(db, product_id):
    p = db.scalar(select(Product).where(Product.id == product_id).with_for_update())
    if p is None:
        raise HTTPException(404, "Product not found")
    return p

def product_for_write(db, product_id):
    p = lock_product(db, product_id)
    if not p.active:
        raise HTTPException(409, "Product is archived")
    return p

def total_stock(db, product_id):
    return db.scalar(select(func.coalesce(func.sum(Batch.quantity), 0)).where(Batch.product_id == product_id))

def money(quantity, price, unit):
    """Paise per piece, kg or litre. Round half-up per movement."""
    divisor = 1 if unit == "piece" else 1000
    return (quantity * price + divisor // 2) // divisor

def batch_for_product(db, product, batch_id):
    b = db.get(Batch, batch_id)
    if b is None or b.product_id != product.id:
        raise HTTPException(404, "Batch not found for product")
    return b

def record_movement(db, txn, p, b, delta, balance, sale=False):
    sale_price = (p.current_sell_paise if p.current_sell_paise is not None else b.sell_paise) if sale else None
    if sale_price is not None and b.mrp_paise is not None and sale_price > b.mrp_paise:
        raise HTTPException(409, "Current selling price exceeds batch MRP")
    m = StockMovement(batch_id=b.id, transaction_id=txn.id, delta=delta, reason=txn.reason,
        balance_after=balance, cost_paise=b.cost_paise, sell_paise=sale_price,
        cost_total_paise=money(abs(delta), b.cost_paise, p.unit),
        sales_total_paise=money(abs(delta), sale_price, p.unit) if sale else 0)
    db.add(m)
    db.flush()
    return {"movement_id":m.id, "batch_id":b.id, "delta":delta, "balance_after":balance,
            "batch_quantity":b.quantity, "cost_paise":m.cost_paise, "sell_paise":sale_price,
            "cost_total_paise":m.cost_total_paise, "sales_total_paise":m.sales_total_paise}

def change_price(db, p, price):
    # A single current sale price must fit every batch with remaining goods.
    conflict = db.scalar(select(Batch.id).where(Batch.product_id == p.id,
        Batch.quantity > 0, Batch.mrp_paise.is_not(None), Batch.mrp_paise < price).limit(1))
    if conflict is not None:
        raise HTTPException(409, "Selling price exceeds MRP of remaining batch")
    if p.current_sell_paise != price:
        db.add(PriceHistory(product_id=p.id, old_sell_paise=p.current_sell_paise, new_sell_paise=price))
        p.current_sell_paise = price

def execute(db, kind, data):
    payload = json.dumps({"kind":kind, "data":data.model_dump(mode="json")}, sort_keys=True, separators=(",", ":"))
    fingerprint = sha256(payload.encode()).hexdigest()
    with write_transaction(db):
        existing = db.scalar(select(StockTransaction).where(StockTransaction.idempotency_key == data.idempotency_key))
        if existing:
            if existing.request_hash != fingerprint:
                raise HTTPException(409, "Idempotency key reused with different request")
            return json.loads(existing.response_json)
        p = product_for_write(db, data.product_id)
        before = total_stock(db, p.id)
        balance = before
        txn = StockTransaction(idempotency_key=data.idempotency_key, request_hash=fingerprint,
                               product_id=p.id, kind=kind, reason=data.reason)
        db.add(txn)
        db.flush()
        movements = []
        if kind == "in":
            if data.expiry_date is not None and data.expiry_date < today():
                raise HTTPException(422, "Cannot receive expired batch")
            if data.mrp_paise is not None and p.current_sell_paise is not None and p.current_sell_paise > data.mrp_paise:
                raise HTTPException(409, "Lower the product selling price before receiving this MRP")
            b = Batch(product_id=p.id, batch_number=data.batch_number, quantity=data.quantity,
                      cost_paise=data.cost_paise, sell_paise=data.sell_paise, mrp_paise=data.mrp_paise,
                      expiry_date=data.expiry_date)
            db.add(b)
            db.flush()
            if p.current_sell_paise is None:
                # Legacy products may contain batches with lower MRP; require explicit price choice instead.
                change_price(db, p, data.sell_paise)
            balance += data.quantity
            movements.append(record_movement(db, txn, p, b, data.quantity, balance))
        elif kind == "out":
            if data.reason == "sale":
                stmt = select(Batch).where(Batch.product_id == p.id, Batch.quantity > 0,
                    (Batch.expiry_date.is_(None) | (Batch.expiry_date >= today())))
                if data.batch_id is not None:
                    # Explicit sale batch selection would bypass FEFO.
                    raise HTTPException(422, "Sales use automatic FEFO/FIFO; omit batch_id")
                batches = db.scalars(stmt.order_by(case((Batch.expiry_date.is_(None), 1), else_=0),
                                                   Batch.expiry_date, Batch.id)).all()
            else:
                batches = [batch_for_product(db, p, data.batch_id)]
                if data.reason == "expiry" and (batches[0].expiry_date is None or batches[0].expiry_date >= today()):
                    raise HTTPException(422, "Selected batch is not expired")
            if sum(b.quantity for b in batches) < data.quantity:
                raise HTTPException(409, "Insufficient eligible stock")
            remaining = data.quantity
            for b in batches:
                used = min(remaining, b.quantity)
                if used == 0:
                    continue
                b.quantity -= used
                balance -= used
                movements.append(record_movement(db, txn, p, b, -used, balance, data.reason == "sale"))
                remaining -= used
                if not remaining:
                    break
        else:
            b = batch_for_product(db, p, data.batch_id)
            if b.quantity + data.delta < 0:
                raise HTTPException(409, "Adjustment would make stock negative")
            if b.quantity + data.delta > 1_000_000_000:
                raise HTTPException(422, "Batch quantity exceeds limit")
            if data.delta > 0 and p.current_sell_paise is not None and b.mrp_paise is not None and p.current_sell_paise > b.mrp_paise:
                raise HTTPException(409, "Lower product price before adding stock to this batch")
            b.quantity += data.delta
            balance += data.delta
            movements.append(record_movement(db, txn, p, b, data.delta, balance))
        cost = sum(m["cost_total_paise"] for m in movements)
        sales = sum(m["sales_total_paise"] for m in movements)
        result = {"transaction_id":txn.id, "kind":kind, "reason":txn.reason, "product_id":p.id,
                  "previous_quantity":before, "current_quantity":balance, "movements":movements,
                  "stock_cost_paise":cost, "sales_total_paise":sales,
                  "purchase_total_paise":cost if kind == "in" and data.reason == "purchase" else 0,
                  "gross_profit_paise":sales-cost if kind == "out" and data.reason == "sale" else None}
        txn.response_json = json.dumps(result)
        return result

def inventory_rows(db):
    # One query includes zero-stock products and excludes archived products.
    rows = db.execute(select(Product, Batch).outerjoin(Batch, Product.id == Batch.product_id)
                      .where(Product.active.is_(True)).order_by(Product.id, Batch.id)).all()
    result = {}
    day = today()
    for p, b in rows:
        r = result.setdefault(p.id, {"product_id":p.id,"sku":p.sku,"name_en":p.name_en,"name_hi":p.name_hi,
               "unit":p.unit,"minimum_stock":p.minimum_stock,"target_stock":p.target_stock,
               "current_sell_paise":p.current_sell_paise,"quantity":0,"sellable_quantity":0,
               "expired_quantity":0,"inventory_cost_paise":0})
        if b is not None:
            r["quantity"] += b.quantity
            r["inventory_cost_paise"] += money(b.quantity, b.cost_paise, p.unit)
            r["expired_quantity" if b.expiry_date is not None and b.expiry_date < day else "sellable_quantity"] += b.quantity
    for r in result.values():
        available = r["sellable_quantity"]
        r["status"] = "out_of_stock" if available == 0 else "low_stock" if available <= r["minimum_stock"] else "in_stock"
        r["reorder_quantity"] = max(0, r["target_stock"] - available)
    return list(result.values())
