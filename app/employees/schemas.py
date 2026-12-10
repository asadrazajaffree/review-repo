from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.core.schemas import APIModel, ReadModel, strip_lower, strip_required, strip_upper
from app.employees.models import EmployeeRole


class EmployeeCreate(APIModel):
    employee_code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Z0-9][A-Z0-9_-]*$")
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    role: EmployeeRole

    @field_validator("employee_code", mode="before")
    @classmethod
    def normalize_code(cls, value: object) -> object:
        return strip_upper(value)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return strip_required(value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return strip_lower(value)


class EmployeeUpdate(APIModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    email: EmailStr | None = None
    role: EmployeeRole | None = None
    is_active: bool | None = None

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


class EmployeeRead(ReadModel):
    id: int
    employee_code: str
    name: str
    email: EmailStr
    role: EmployeeRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
