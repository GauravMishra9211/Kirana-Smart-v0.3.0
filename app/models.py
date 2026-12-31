from sqlalchemy import String, Integer, Boolean, CheckConstraint, ForeignKey, Date, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from datetime import date, datetime
from app.database import Base

class Category(Base):
    __tablename__ = 'categories'
    id: Mapped[int] = mapped_column(primary_key=True)
    name_en: Mapped[str] = mapped_column(String(80))
    name_hi: Mapped[str] = mapped_column(String(80), default='')
    name_key: Mapped[str] = mapped_column(String(160), unique=True)


class Supplier(Base):
    __tablename__ = 'suppliers'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(40), default='')
    notes: Mapped[str] = mapped_column(String(300), default='')


class Product(Base):
    __tablename__ = 'products'
    __table_args__ = (
        CheckConstraint("unit IN ('piece','g','ml')"),
        CheckConstraint('minimum_stock >= 0 AND target_stock >= minimum_stock'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name_en: Mapped[str] = mapped_column(String(150))
    name_hi: Mapped[str] = mapped_column(String(150), default='')
    category: Mapped[str] = mapped_column(String(80))
    pack_size: Mapped[str] = mapped_column(String(50))
    unit: Mapped[str] = mapped_column(String(10))
    minimum_stock: Mapped[int] = mapped_column(Integer, default=0)
    target_stock: Mapped[int] = mapped_column(Integer, default=0)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey('suppliers.id'), nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(255))
    current_sell_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

class Batch(Base):
    __tablename__ = 'batches'
    __table_args__ = (
        CheckConstraint('quantity >= 0'),
        CheckConstraint('cost_paise >= 0 AND sell_paise >= 0'),
        CheckConstraint('mrp_paise IS NULL OR (mrp_paise >= 0 AND sell_paise <= mrp_paise)'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey('products.id'), index=True)
    batch_number: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    cost_paise: Mapped[int] = mapped_column(Integer)
    sell_paise: Mapped[int] = mapped_column(Integer)
    mrp_paise: Mapped[int | None] = mapped_column(Integer)
    expiry_date: Mapped[date | None] = mapped_column(Date)

class StockMovement(Base):
    __tablename__ = 'stock_movements'
    __table_args__ = (CheckConstraint('delta != 0'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey('batches.id'), index=True)
    delta: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())

    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("stock_transactions.id"), index=True)
    balance_after: Mapped[int | None] = mapped_column(Integer)
    cost_paise: Mapped[int | None] = mapped_column(Integer)
    sell_paise: Mapped[int | None] = mapped_column(Integer)
    cost_total_paise: Mapped[int | None] = mapped_column(Integer)
    sales_total_paise: Mapped[int | None] = mapped_column(Integer)

class StockTransaction(Base):
    __tablename__ = "stock_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    kind: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(100))
    response_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())

class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    old_sell_paise: Mapped[int | None] = mapped_column(Integer)
    new_sell_paise: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.current_timestamp())
