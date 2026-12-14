import enum

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin
from app.core.types import enum_type


class NotificationKind(str, enum.Enum):
    WELCOME_EMAIL = "welcome_email"


class NotificationStatus(str, enum.Enum):
    QUEUED = "queued"


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("employee_id", "kind", name="uq_notifications_employee_kind"),
        CheckConstraint("kind in ('welcome_email')", name="ck_notifications_kind"),
        CheckConstraint("status in ('queued')", name="ck_notifications_status"),
        CheckConstraint("length(recipient_email) > 0", name="ck_notifications_recipient_present"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[NotificationKind] = mapped_column(enum_type(NotificationKind), nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(254), nullable=False)
    status: Mapped[NotificationStatus] = mapped_column(
        enum_type(NotificationStatus),
        nullable=False,
        default=NotificationStatus.QUEUED,
    )
