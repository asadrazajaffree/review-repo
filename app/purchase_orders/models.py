import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin
from app.core.types import Money, Quantity, UtcDateTime, enum_type
from app.employees.models import Employee
from app.suppliers.models import Supplier


class PurchaseOrderStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class PurchaseOrder(TimestampMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("po_number", name="uq_purchase_orders_number"),
        CheckConstraint(
            "po_number GLOB 'PO-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]'",
            name="ck_purchase_orders_number",
        ),
        CheckConstraint(
            "status in ('draft', 'pending_approval', 'approved', 'rejected', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
        CheckConstraint("currency GLOB '[A-Z][A-Z][A-Z]'", name="ck_purchase_orders_currency"),
        CheckConstraint("CAST(subtotal AS NUMERIC) >= 0", name="ck_purchase_orders_subtotal"),
        CheckConstraint("CAST(tax_total AS NUMERIC) >= 0", name="ck_purchase_orders_tax_total"),
        CheckConstraint("CAST(grand_total AS NUMERIC) >= 0", name="ck_purchase_orders_grand_total"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    po_number: Mapped[str] = mapped_column(String(12), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    buyer_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[PurchaseOrderStatus] = mapped_column(
        enum_type(PurchaseOrderStatus),
        nullable=False,
        default=PurchaseOrderStatus.DRAFT,
        index=True,
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(2000))
    subtotal: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=Decimal("0.00"))
    tax_total: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=Decimal("0.00"))
    grand_total: Mapped[Decimal] = mapped_column(Money(), nullable=False, default=Decimal("0.00"))
    submitted_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    supplier: Mapped[Supplier] = relationship()
    buyer: Mapped[Employee] = relationship()
    lines: Mapped[list["PurchaseOrderLine"]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="PurchaseOrderLine.line_number",
        lazy="selectin",
    )


class PurchaseOrderLine(TimestampMixin, Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "line_number", name="uq_po_line_number"),
        CheckConstraint("line_number >= 1", name="ck_po_lines_number"),
        CheckConstraint("length(item_code) > 0", name="ck_po_lines_item_code"),
        CheckConstraint("length(description) > 0", name="ck_po_lines_description"),
        CheckConstraint("CAST(quantity AS NUMERIC) > 0", name="ck_po_lines_quantity"),
        CheckConstraint("CAST(unit_price AS NUMERIC) >= 0", name="ck_po_lines_unit_price"),
        CheckConstraint(
            "CAST(tax_rate AS NUMERIC) >= 0 AND CAST(tax_rate AS NUMERIC) <= 100",
            name="ck_po_lines_tax_rate",
        ),
        CheckConstraint("CAST(line_subtotal AS NUMERIC) >= 0", name="ck_po_lines_subtotal"),
        CheckConstraint("CAST(line_tax AS NUMERIC) >= 0", name="ck_po_lines_tax"),
        CheckConstraint("CAST(line_total AS NUMERIC) >= 0", name="ck_po_lines_total"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    item_code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Quantity(), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    line_subtotal: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    line_tax: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Money(), nullable=False)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
