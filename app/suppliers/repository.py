from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import paginate
from app.suppliers.models import Supplier, SupplierStatus


def _contains_pattern(value: str) -> str:
    escaped = value.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class SupplierRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, supplier_id: int) -> Supplier | None:
        return self.session.get(Supplier, supplier_id)

    def get_by_code(self, supplier_code: str) -> Supplier | None:
        return self.session.scalar(select(Supplier).where(Supplier.supplier_code == supplier_code))

    def list(
        self,
        *,
        status: SupplierStatus | None,
        q: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Supplier], int]:
        statement = select(Supplier)
        if status is not None:
            statement = statement.where(Supplier.status == status)
        if q is not None and q.strip():
            pattern = _contains_pattern(q)
            statement = statement.where(
                or_(
                    func.lower(Supplier.supplier_code).like(pattern, escape="\\"),
                    func.lower(Supplier.name).like(pattern, escape="\\"),
                )
            )
        statement = statement.order_by(Supplier.id.desc())
        return paginate(self.session, statement, limit=limit, offset=offset)

    def add(self, supplier: Supplier) -> Supplier:
        self.session.add(supplier)
        self.session.flush()
        return supplier
