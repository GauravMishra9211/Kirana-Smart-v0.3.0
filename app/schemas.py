from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class ProductCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    sku: str = Field(min_length=1, max_length=64)
    name_en: str = Field(min_length=1, max_length=150)
    name_hi: str = Field(default='', max_length=150)
    category: str = Field(min_length=1, max_length=80)
    pack_size: str = Field(min_length=1, max_length=50)
    supplier_id: int | None = Field(default=None, gt=0)
    unit: Literal['piece','g','ml'] = 'piece'
    minimum_stock: int = Field(default=0, ge=0, le=1000000000)
    target_stock: int = Field(default=0, ge=0, le=1000000000)

    @model_validator(mode='after')
    def check_target(self):
        if self.target_stock < self.minimum_stock:
            raise ValueError('Target stock must be at least minimum stock')
        return self

class ProductRead(ProductCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool
    photo_path: str | None
    current_sell_paise: int | None = None


class ProductPatch(BaseModel):
    """Only explicitly supplied fields are changed. Null is allowed for supplier."""
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    sku: str | None = Field(default=None, min_length=1, max_length=64)
    name_en: str | None = Field(default=None, min_length=1, max_length=150)
    name_hi: str | None = Field(default=None, max_length=150)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    pack_size: str | None = Field(default=None, min_length=1, max_length=50)
    unit: Literal['piece','g','ml'] | None = None
    minimum_stock: int | None = Field(default=None, ge=0, le=1000000000)
    target_stock: int | None = Field(default=None, ge=0, le=1000000000)
    supplier_id: int | None = Field(default=None, gt=0)


class CategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    name_en: str = Field(min_length=1, max_length=80)
    name_hi: str = Field(default='', max_length=80)


class CategoryRead(CategoryCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class SupplierCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    name: str = Field(min_length=1, max_length=150)
    phone: str = Field(default='', max_length=40)
    notes: str = Field(default='', max_length=300)


class SupplierRead(SupplierCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int

from datetime import date
from typing import Annotated
PositiveQuantity = Annotated[int, Field(strict=True, gt=0, le=1_000_000_000)]
Paise = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]

class StockRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product_id: int = Field(strict=True, gt=0)
    idempotency_key: str = Field(min_length=1, max_length=100)

class StockIn(StockRequest):
    batch_number: str = Field(min_length=1, max_length=80)
    quantity: PositiveQuantity
    cost_paise: Paise
    sell_paise: Paise
    mrp_paise: Paise | None = None
    expiry_date: date | None = None
    reason: str = Field(default="purchase", min_length=1, max_length=100)

    @model_validator(mode="after")
    def price_limit(self):
        if self.mrp_paise is not None and self.sell_paise > self.mrp_paise:
            raise ValueError("Selling price exceeds MRP")
        return self

class StockOut(StockRequest):
    quantity: PositiveQuantity
    reason: Literal["sale", "damage", "expiry", "supplier_return", "other"] = "sale"
    batch_id: int | None = Field(default=None, strict=True, gt=0)

    @model_validator(mode="after")
    def require_batch(self):
        if self.reason != "sale" and self.batch_id is None:
            raise ValueError("Non-sale removal requires a batch_id")
        return self

class StockAdjust(StockRequest):
    batch_id: int = Field(strict=True, gt=0)
    delta: int = Field(strict=True, ge=-1_000_000_000, le=1_000_000_000)
    reason: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def nonzero(self):
        if self.delta == 0:
            raise ValueError("Adjustment cannot be zero")
        return self

class PricePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sell_paise: Paise
