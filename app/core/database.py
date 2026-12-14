from datetime import datetime

from sqlalchemy import Engine, create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.types import UtcDateTime, utcnow


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime(),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    module_name = dbapi_connection.__class__.__module__
    if module_name.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_session_factory(
    url: str,
    *,
    shared_memory: bool = False,
) -> tuple[Engine, sessionmaker[Session]]:
    connect_args: dict[str, object] = {}
    options: dict[str, object] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    if shared_memory:
        options["poolclass"] = StaticPool
    engine = create_engine(url, connect_args=connect_args, **options)
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return engine, factory


def import_models() -> None:
    from app.approvals.models import ApprovalRule, ApprovalStep
    from app.employees.models import Employee
    from app.notifications.models import Notification
    from app.purchase_orders.models import PurchaseOrder, PurchaseOrderLine
    from app.suppliers.models import Supplier

    for model in (
        Employee,
        Supplier,
        PurchaseOrder,
        PurchaseOrderLine,
        ApprovalRule,
        ApprovalStep,
        Notification,
    ):
        if model.__tablename__ not in Base.metadata.tables:
            raise RuntimeError(f"Model {model.__name__} was not registered.")


def init_database(engine: Engine) -> None:
    import_models()
    Base.metadata.create_all(engine)


def paginate(session: Session, statement, *, limit: int, offset: int) -> tuple[list, int]:
    total = session.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    rows = session.scalars(statement.limit(limit).offset(offset)).all()
    return list(rows), int(total or 0)
