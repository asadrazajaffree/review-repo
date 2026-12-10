import enum

from sqlalchemy import CheckConstraint, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin
from app.core.types import enum_type


class SupplierStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    BLOCKED = "blocked"


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("supplier_code", name="uq_suppliers_code"),
        CheckConstraint(
            "supplier_code GLOB 'SUP-[0-9][0-9][0-9][0-9]'",
            name="ck_suppliers_code",
        ),
        CheckConstraint("length(name) > 0", name="ck_suppliers_name_present"),
        CheckConstraint("status in ('active', 'inactive', 'blocked')", name="ck_suppliers_status"),
        CheckConstraint("payment_terms_days >= 0", name="ck_suppliers_payment_terms"),
        CheckConstraint("currency GLOB '[A-Z][A-Z][A-Z]'", name="ck_suppliers_currency"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_code: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(String(500))
    tax_id: Mapped[str | None] = mapped_column(String(50))
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[SupplierStatus] = mapped_column(
        enum_type(SupplierStatus),
        nullable=False,
        default=SupplierStatus.ACTIVE,
    )
