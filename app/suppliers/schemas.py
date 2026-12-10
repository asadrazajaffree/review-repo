from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.core.schemas import APIModel, ReadModel, blank_to_none, strip_lower, strip_required, strip_upper
from app.suppliers.models import SupplierStatus


class SupplierCreate(APIModel):
    supplier_code: str = Field(pattern=r"^SUP-\d{4}$")
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    phone: str | None = Field(None, max_length=30)
    address: str | None = Field(None, max_length=500)
    tax_id: str | None = Field(None, max_length=50)
    payment_terms_days: int = Field(ge=0, le=3650)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")

    @field_validator("supplier_code", "currency", mode="before")
    @classmethod
    def normalize_upper(cls, value: object) -> object:
        return strip_upper(value)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return strip_required(value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return strip_lower(value)

    @field_validator("phone", "address", "tax_id", mode="before")
    @classmethod
    def normalize_optional(cls, value: object) -> object:
        return blank_to_none(value)


class SupplierUpdate(APIModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=30)
    address: str | None = Field(None, max_length=500)
    tax_id: str | None = Field(None, max_length=50)
    payment_terms_days: int | None = Field(None, ge=0, le=3650)
    currency: str | None = Field(None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if value is None:
            return None
        return strip_upper(value)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if value is None:
            return None
        return strip_required(value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if value is None:
            return None
        return strip_lower(value)

    @field_validator("phone", "address", "tax_id", mode="before")
    @classmethod
    def normalize_optional(cls, value: object) -> object:
        return blank_to_none(value)


class SupplierRead(ReadModel):
    id: int
    supplier_code: str
    name: str
    email: EmailStr
    phone: str | None
    address: str | None
    tax_id: str | None
    payment_terms_days: int
    currency: str
    status: SupplierStatus
    created_at: datetime
    updated_at: datetime
