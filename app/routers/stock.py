from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Batch, StockMovement
from app.schemas import StockIn, StockOut, StockAdjust
from app.services.inventory import execute

router = APIRouter(prefix="/api/stock", tags=["Stock"])

@router.post("/in", status_code=201)
def stock_in(data: StockIn, db: Session = Depends(get_db)):
    return execute(db, "in", data)

@router.post("/out", status_code=201)
def stock_out(data: StockOut, db: Session = Depends(get_db)):
    return execute(db, "out", data)

@router.post("/adjust", status_code=201)
def stock_adjust(data: StockAdjust, db: Session = Depends(get_db)):
    return execute(db, "adjust", data)

@router.get("/history")
def history(product_id: int | None = Query(default=None, gt=0),
            limit: int = Query(default=100, ge=1, le=500),
            offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)):
    stmt = select(StockMovement, Batch.product_id).join(Batch, StockMovement.batch_id == Batch.id)
    if product_id is not None:
        stmt = stmt.where(Batch.product_id == product_id)
    rows = db.execute(stmt.order_by(StockMovement.id.desc()).offset(offset).limit(limit))
    return [{**jsonable_encoder(m), "product_id":pid} for m,pid in rows]

@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    """All-time totals for Day 3 tracked transactions; legacy financial data is unknown."""
    import json
    from app.models import StockTransaction, Product
    from sqlalchemy import func
    totals = {"purchase_total_paise":0,"sales_total_paise":0,"cost_of_goods_sold_paise":0,
              "gross_profit_paise":0,"non_sale_removal_cost_paise":0,
              "incoming_by_unit":{},"outgoing_by_unit":{},"transaction_count":0}
    rows = db.execute(select(StockTransaction, Product.unit).join(Product, StockTransaction.product_id == Product.id))
    for txn, unit in rows:
        data = json.loads(txn.response_json)
        totals["transaction_count"] += 1
        totals["purchase_total_paise"] += data["purchase_total_paise"]
        totals["sales_total_paise"] += data["sales_total_paise"]
        if data["gross_profit_paise"] is not None:
            totals["cost_of_goods_sold_paise"] += data["stock_cost_paise"]
            totals["gross_profit_paise"] += data["gross_profit_paise"]
        elif txn.kind == "out":
            totals["non_sale_removal_cost_paise"] += data["stock_cost_paise"]
        for m in data["movements"]:
            key = "incoming_by_unit" if m["delta"] > 0 else "outgoing_by_unit"
            totals[key][unit] = totals[key].get(unit,0) + abs(m["delta"])
    totals["legacy_movement_count_excluded"] = db.scalar(select(func.count()).select_from(StockMovement)
                                                        .where(StockMovement.transaction_id.is_(None)))
    return totals
