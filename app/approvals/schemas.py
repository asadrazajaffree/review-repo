from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator, model_validator

from app.approvals.models import ApprovalStepStatus
from app.core.schemas import APIModel, ReadModel, blank_to_none, strip_required


class ApprovalRuleCreate(APIModel):
    name: str = Field(min_length=1, max_length=100)
    min_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    max_amount: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    required_steps: int = Field(ge=1, le=2)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return strip_required(value)

    @model_validator(mode="after")
    def check_band(self) -> "ApprovalRuleCreate":
        if self.max_amount is not None and self.max_amount <= self.min_amount:
            raise ValueError("max_amount must be greater than min_amount")
        return self


class ApprovalRuleUpdate(APIModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    min_amount: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    max_amount: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    required_steps: int | None = Field(None, ge=1, le=2)
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if value is None:
            return None
        return strip_required(value)


class ApprovalRuleRead(ReadModel):
    id: int
    name: str
    min_amount: Decimal
    max_amount: Decimal | None
    required_steps: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ApprovalDecision(APIModel):
    comment: str | None = Field(None, max_length=1000)

    @field_validator("comment", mode="before")
    @classmethod
    def normalize_comment(cls, value: object) -> object:
        return blank_to_none(value)


class ApprovalRejection(APIModel):
    comment: str = Field(min_length=1, max_length=1000)

    @field_validator("comment", mode="before")
    @classmethod
    def normalize_comment(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ApprovalStepRead(ReadModel):
    id: int
    purchase_order_id: int
    step_number: int
    status: ApprovalStepStatus
    approver_id: int | None
    comment: str | None
    decided_at: datetime | None
    created_at: datetime


class PendingApprovalRead(ApprovalStepRead):
    po_number: str
    supplier_id: int
    grand_total: Decimal
