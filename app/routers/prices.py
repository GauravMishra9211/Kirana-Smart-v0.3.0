from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Batch, PriceHistory
from app.schemas import PricePatch
from app.services.catalog import get_product
from app.services.inventory import change_price, product_for_write, write_transaction

router = APIRouter(prefix="/api/products", tags=["Batches and prices"])

@router.get("/{product_id}/batches")
def batches(product_id: int, db: Session = Depends(get_db)):
    get_product(db, product_id)
    return jsonable_encoder(db.scalars(select(Batch).where(Batch.product_id == product_id).order_by(Batch.id)).all())

@router.patch("/{product_id}/price")
def set_price(product_id: int, data: PricePatch, db: Session = Depends(get_db)):
    with write_transaction(db):
        p = product_for_write(db, product_id)
        change_price(db, p, data.sell_paise)
        return {"product_id":p.id, "current_sell_paise":p.current_sell_paise}

@router.get("/{product_id}/price-history")
def price_history(product_id: int, db: Session = Depends(get_db)):
    get_product(db, product_id)
    return jsonable_encoder(db.scalars(select(PriceHistory).where(PriceHistory.product_id == product_id)
                                       .order_by(PriceHistory.id.desc())).all())
