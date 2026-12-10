import enum

from sqlalchemy import Boolean, CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin
from app.core.types import enum_type


class EmployeeRole(str, enum.Enum):
    BUYER = "buyer"
    APPROVER = "approver"
    ADMIN = "admin"


class Employee(TimestampMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("employee_code", name="uq_employees_code"),
        UniqueConstraint("email", name="uq_employees_email"),
        CheckConstraint("length(employee_code) > 0", name="ck_employees_code_present"),
        CheckConstraint("length(name) > 0", name="ck_employees_name_present"),
        CheckConstraint("role in ('buyer', 'approver', 'admin')", name="ck_employees_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    role: Mapped[EmployeeRole] = mapped_column(enum_type(EmployeeRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
