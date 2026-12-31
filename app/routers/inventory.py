from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.inventory import inventory_rows

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

@router.get("")
def list_inventory(db: Session = Depends(get_db)):
    return inventory_rows(db)

@router.get("/low-stock")
def low_stock(db: Session = Depends(get_db)):
    return [r for r in inventory_rows(db) if r["status"] == "low_stock"]

@router.get("/out-of-stock")
def out_of_stock(db: Session = Depends(get_db)):
    return [r for r in inventory_rows(db) if r["status"] == "out_of_stock"]
