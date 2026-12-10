from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, field_validator

from app.core.schemas import APIModel, ReadModel, blank_to_none, strip_required
from app.purchase_orders.models import PurchaseOrderStatus


class PurchaseOrderLineCreate(APIModel):
    item_code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("item_code", "description", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return strip_required(value)


class PurchaseOrderLineUpdate(APIModel):
    item_code: str | None = Field(None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    description: str | None = Field(None, min_length=1, max_length=500)
    quantity: Decimal | None = Field(None, gt=0, max_digits=12, decimal_places=3)
    unit_price: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    tax_rate: Decimal | None = Field(None, ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("item_code", "description", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        if value is None:
            return None
        return strip_required(value)


class PurchaseOrderCreate(APIModel):
    supplier_id: int = Field(ge=1)
    order_date: date
    expected_delivery_date: date | None = None
    notes: str | None = Field(None, max_length=2000)
    lines: list[PurchaseOrderLineCreate] = Field(default_factory=list, max_length=100)

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, value: object) -> object:
        return blank_to_none(value)


class PurchaseOrderUpdate(APIModel):
    supplier_id: int | None = Field(None, ge=1)
    order_date: date | None = None
    expected_delivery_date: date | None = None
    notes: str | None = Field(None, max_length=2000)

    @field_validator("notes", mode="before")
    @classmethod
    def normalize_notes(cls, value: object) -> object:
        return blank_to_none(value)


class PurchaseOrderLineRead(ReadModel):
    id: int
    purchase_order_id: int
    line_number: int
    item_code: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    line_subtotal: Decimal
    line_tax: Decimal
    line_total: Decimal
    created_at: datetime
    updated_at: datetime


class PurchaseOrderRead(ReadModel):
    id: int
    po_number: str
    supplier_id: int
    buyer_id: int
    status: PurchaseOrderStatus
    order_date: date
    expected_delivery_date: date | None
    currency: str
    notes: str | None
    subtotal: Decimal
    tax_total: Decimal
    grand_total: Decimal
    submitted_at: datetime | None
    approved_at: datetime | None
    rejected_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PurchaseOrderDetail(PurchaseOrderRead):
    lines: list[PurchaseOrderLineRead]
