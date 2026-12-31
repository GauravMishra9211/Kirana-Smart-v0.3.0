from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Category, Supplier
from app.schemas import CategoryCreate, CategoryRead, SupplierCreate, SupplierRead
from app.services.catalog import commit_or_conflict

router = APIRouter(prefix='/api', tags=['Categories and suppliers'])


@router.get('/categories', response_model=list[CategoryRead])
def categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name_en)).all()


@router.post('/categories', response_model=CategoryRead, status_code=201)
def add_category(data: CategoryCreate, db: Session = Depends(get_db)):
    entry = Category(**data.model_dump(), name_key=data.name_en.casefold())
    db.add(entry)
    commit_or_conflict(db)
    db.refresh(entry)
    return entry


@router.get('/suppliers', response_model=list[SupplierRead])
def suppliers(db: Session = Depends(get_db)):
    return db.scalars(select(Supplier).order_by(Supplier.name)).all()


@router.post('/suppliers', response_model=SupplierRead, status_code=201)
def add_supplier(data: SupplierCreate, db: Session = Depends(get_db)):
    entry = Supplier(**data.model_dump())
    db.add(entry)
    commit_or_conflict(db)
    db.refresh(entry)
    return entry


@router.put('/suppliers/{supplier_id}', response_model=SupplierRead)
def edit_supplier(supplier_id: int, data: SupplierCreate, db: Session = Depends(get_db)):
    entry = db.get(Supplier, supplier_id)
    if entry is None:
        raise HTTPException(404, 'Supplier not found')
    for key, value in data.model_dump().items():
        setattr(entry, key, value)
    commit_or_conflict(db)
    db.refresh(entry)
    return entry


@router.put('/categories/{category_id}', response_model=CategoryRead)
def edit_category(category_id: int, data: CategoryCreate, db: Session = Depends(get_db)):
    from app.models import Product
    entry = db.get(Category, category_id)
    if entry is None:
        raise HTTPException(404, 'Category not found')
    old_key = entry.name_key
    new_key = data.name_en.casefold()
    conflict = db.scalar(select(Category.id).where(Category.name_key == new_key, Category.id != category_id))
    if conflict is not None:
        raise HTTPException(409, 'Category already exists')
    # Keep the original category text field compatible with Day 1 databases.
    for product in db.scalars(select(Product)).all():
        if product.category.casefold() == old_key:
            product.category = data.name_en
    entry.name_en = data.name_en
    entry.name_hi = data.name_hi
    entry.name_key = new_key
    commit_or_conflict(db)
    db.refresh(entry)
    return entry
