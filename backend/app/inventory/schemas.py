from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class PurchaseReceiptItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3, allow_inf_nan=False)
    unit_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)


class PurchaseReceiptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: int | None = Field(default=None, gt=0)
    supplier_invoice_number: str | None = Field(default=None, max_length=100)
    purchased_at: datetime | None = None
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)
    notes: str | None = None
    items: list[PurchaseReceiptItem] = Field(min_length=1, max_length=100)

    @field_validator("supplier_invoice_number", "notes")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def reject_duplicate_products(self) -> "PurchaseReceiptCreate":
        product_ids = [item.product_id for item in self.items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Each product can appear only once on a purchase receipt. Combine its quantities into one line.")
        return self


class StockAdjustmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    quantity_change: Decimal = Field(max_digits=12, decimal_places=3, allow_inf_nan=False)
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def trim_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A reason is required for every stock adjustment.")
        return value

    @field_validator("quantity_change")
    @classmethod
    def reject_zero_change(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("Stock adjustment quantity must not be zero.")
        return value


class StockProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    sku: str | None
    barcode: str | None
    category: str | None
    unit: str
    current_stock: Decimal
    reorder_level: Decimal | None
    is_active: bool


class LowStockProductRead(StockProductRead):
    pass


class InventoryMovementRead(BaseModel):
    id: int
    product_id: int
    product_name: str
    movement_type: str
    quantity_change: Decimal
    occurred_at: datetime
    reason: str | None
    user_id: int | None
    user_name: str | None
    purchase_item_id: int | None
    transaction_item_id: int | None


class PurchaseReceiptItemRead(BaseModel):
    id: int
    product_id: int
    product_name: str
    unit: str
    quantity: Decimal
    unit_cost: Decimal
    line_total: Decimal


class PurchaseReceiptRead(BaseModel):
    id: int
    supplier_id: int | None
    supplier_invoice_number: str | None
    status: str
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    purchased_at: datetime
    received_at: datetime | None
    items: list[PurchaseReceiptItemRead]


class StockAdjustmentRead(BaseModel):
    movement_id: int
    product_id: int
    product_name: str
    quantity_change: Decimal
    current_stock: Decimal
    reason: str
    user_id: int
    occurred_at: datetime
