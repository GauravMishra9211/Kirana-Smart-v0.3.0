"""Shared catalogue rules: one place for validation and filtered queries."""
from fastapi import HTTPException
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from app.models import Product, Batch, Category, Supplier


def get_product(db, product_id):
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, 'Product not found')
    return product


def product_query(q='', category='', status='active'):
    stmt = select(Product)
    if status != 'all':
        stmt = stmt.where(Product.active.is_(status == 'active'))
    if category:
        stmt = stmt.where(Product.category == category)
    if q.strip():
        term = q.strip()
        stmt = stmt.where(or_(*[
            column.icontains(term, autoescape=True)
            for column in (Product.name_en, Product.name_hi, Product.sku, Product.pack_size)
        ]))
    return stmt.order_by(Product.name_en, Product.id)


def canonical_category(db, name):
    entry = db.scalar(select(Category).where(Category.name_key == name.casefold()))
    if entry is None:
        entry = Category(name_en=name, name_key=name.casefold(), name_hi='')
        db.add(entry)
    return entry.name_en


def check_supplier(db, supplier_id):
    if supplier_id is not None and db.get(Supplier, supplier_id) is None:
        raise HTTPException(422, 'Supplier not found')


def commit_or_conflict(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'Duplicate value or database constraint conflict') from exc


def has_batches(db, product_id, positive_only=False):
    stmt = select(Batch.id).where(Batch.product_id == product_id)
    if positive_only:
        stmt = stmt.where(Batch.quantity > 0)
    return db.scalar(stmt.limit(1)) is not None
