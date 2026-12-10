import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, TimestampMixin
from app.core.types import Money, UtcDateTime, enum_type, utcnow
from app.employees.models import Employee
from app.purchase_orders.models import PurchaseOrder


class ApprovalStepStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SKIPPED = "skipped"


class ApprovalRule(TimestampMixin, Base):
    __tablename__ = "approval_rules"
    __table_args__ = (
        UniqueConstraint("name", name="uq_approval_rules_name"),
        CheckConstraint("length(name) > 0", name="ck_approval_rules_name"),
        CheckConstraint("CAST(min_amount AS NUMERIC) >= 0", name="ck_approval_rules_min_amount"),
        CheckConstraint(
            "max_amount is null or CAST(max_amount AS NUMERIC) > CAST(min_amount AS NUMERIC)",
            name="ck_approval_rules_band",
        ),
        CheckConstraint("required_steps in (1, 2)", name="ck_approval_rules_steps"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    min_amount: Mapped[Decimal] = mapped_column(Money(), nullable=False)
    max_amount: Mapped[Decimal | None] = mapped_column(Money(), nullable=True)
    required_steps: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class ApprovalStep(Base):
    __tablename__ = "approval_steps"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "step_number", name="uq_approval_steps_order_step"),
        CheckConstraint("step_number >= 1", name="ck_approval_steps_number"),
        CheckConstraint(
            "status in ('pending', 'approved', 'rejected', 'skipped')",
            name="ck_approval_steps_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ApprovalStepStatus] = mapped_column(
        enum_type(ApprovalStepStatus),
        nullable=False,
        default=ApprovalStepStatus.PENDING,
        index=True,
    )
    approver_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", ondelete="RESTRICT"),
        nullable=True,
    )
    comment: Mapped[str | None] = mapped_column(String(1000))
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utcnow)

    purchase_order: Mapped[PurchaseOrder] = relationship()
    approver: Mapped[Employee | None] = relationship()
