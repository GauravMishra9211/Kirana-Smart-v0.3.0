from typing import Literal
import logging

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Product
from app.schemas import ProductCreate, ProductRead, ProductPatch
from app.services.catalog import (
    product_query, get_product, canonical_category, check_supplier,
    commit_or_conflict, has_batches,
)
from app.services.photos import PhotoStore
from app.services.inventory import lock_product, write_transaction

router = APIRouter(prefix='/api/products', tags=['Products'])
logger = logging.getLogger(__name__)


def validated_values(data, db):
    values = data.model_dump()
    values['sku'] = values['sku'].upper()
    if len(values['sku']) > 64:
        raise HTTPException(422, 'SKU is too long after normalization')
    check_supplier(db, values['supplier_id'])
    values['category'] = canonical_category(db, values['category'])
    return values


@router.post('', response_model=ProductRead, status_code=201)
def create_product(data: ProductCreate, db: Session = Depends(get_db)):
    product = Product(**validated_values(data, db))
    db.add(product)
    commit_or_conflict(db)
    db.refresh(product)
    return product


@router.get('', response_model=list[ProductRead])
def list_products(q: str = '', category: str = '',
                  status: Literal['active', 'archived', 'all'] = 'active',
                  db: Session = Depends(get_db)):
    return db.scalars(product_query(q, category, status)).all()


@router.get('/{product_id}', response_model=ProductRead)
def read_product(product_id: int, db: Session = Depends(get_db)):
    return get_product(db, product_id)


@router.patch('/{product_id}', response_model=ProductRead)
def update_product(product_id: int, data: ProductPatch, db: Session = Depends(get_db)):
    with write_transaction(db):
        product = lock_product(db, product_id)
        updates = data.model_dump(exclude_unset=True)
        if any(value is None and key != 'supplier_id' for key, value in updates.items()):
            raise HTTPException(422, 'Only supplier may be cleared with null')
        merged = ProductCreate.model_validate(product, from_attributes=True).model_dump()
        merged.update(updates)
        try:
            validated = ProductCreate.model_validate(merged)
        except ValidationError as exc:
            raise HTTPException(422, 'Invalid product data or stock thresholds') from exc
        if validated.unit != product.unit and has_batches(db, product_id):
            raise HTTPException(409, 'Cannot change unit after a batch exists')
        for key, value in validated_values(validated, db).items():
            setattr(product, key, value)
    db.refresh(product)
    return product


@router.delete('/{product_id}', status_code=204)
def archive_product(product_id: int, db: Session = Depends(get_db)):
    with write_transaction(db):
        product = lock_product(db, product_id)
        if has_batches(db, product_id, positive_only=True):
            raise HTTPException(409, 'Cannot archive a product with remaining stock')
        product.active = False
    return Response(status_code=204)


@router.post('/{product_id}/restore', response_model=ProductRead)
def restore_product(product_id: int, db: Session = Depends(get_db)):
    with write_transaction(db):
        product = lock_product(db, product_id)
        product.active = True
    db.refresh(product)
    return product


@router.post('/{product_id}/photo', response_model=ProductRead)
def upload_photo(product_id: int, request: Request, photo: UploadFile = File(...),
                 db: Session = Depends(get_db)):
    store: PhotoStore = request.app.state.photo_store
    new_path = store.save(photo)
    try:
        with write_transaction(db):
            product = lock_product(db, product_id)
            old_path = product.photo_path
            product.photo_path = new_path
    except Exception:
        try:
            store.delete(new_path)
        except Exception:
            logger.exception("Could not clean up an unreferenced uploaded photo")
        raise
    if old_path:
        try:
            store.delete(old_path)
        except Exception:
            logger.exception("Could not remove the replaced product photo")
    db.refresh(product)
    return product


@router.delete('/{product_id}/photo', status_code=204)
def delete_photo(product_id: int, request: Request, db: Session = Depends(get_db)):
    store: PhotoStore = request.app.state.photo_store
    with write_transaction(db):
        product = lock_product(db, product_id)
        old_path = product.photo_path
        product.photo_path = None
    if old_path:
        try:
            store.delete(old_path)
        except Exception:
            logger.exception("Could not remove the deleted product photo")
    return Response(status_code=204)
