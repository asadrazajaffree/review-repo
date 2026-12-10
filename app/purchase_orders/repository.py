from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import paginate
from app.purchase_orders.models import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus


class PurchaseOrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, purchase_order_id: int) -> PurchaseOrder | None:
        return self.session.get(PurchaseOrder, purchase_order_id)

    def list(
        self,
        *,
        status: PurchaseOrderStatus | None,
        supplier_id: int | None,
        from_date: date | None,
        to_date: date | None,
        limit: int,
        offset: int,
    ) -> tuple[list[PurchaseOrder], int]:
        statement = select(PurchaseOrder)
        if status is not None:
            statement = statement.where(PurchaseOrder.status == status)
        if supplier_id is not None:
            statement = statement.where(PurchaseOrder.supplier_id == supplier_id)
        if from_date is not None:
            statement = statement.where(PurchaseOrder.order_date >= from_date)
        if to_date is not None:
            statement = statement.where(PurchaseOrder.order_date <= to_date)
        statement = statement.order_by(PurchaseOrder.id.desc())
        return paginate(self.session, statement, limit=limit, offset=offset)

    def next_po_number(self, year: int) -> str:
        prefix = f"PO-{year}-"
        numbers = self.session.scalars(
            select(PurchaseOrder.po_number).where(PurchaseOrder.po_number.like(f"{prefix}%"))
        ).all()
        sequence = 0
        for number in numbers:
            suffix = number[len(prefix) :]
            if suffix.isdigit():
                sequence = max(sequence, int(suffix))
        return f"{prefix}{sequence + 1:04d}"

    def has_open_for_supplier(self, supplier_id: int) -> bool:
        count = self.session.scalar(
            select(func.count())
            .select_from(PurchaseOrder)
            .where(
                PurchaseOrder.supplier_id == supplier_id,
                PurchaseOrder.status.in_(
                    (PurchaseOrderStatus.PENDING_APPROVAL, PurchaseOrderStatus.APPROVED)
                ),
            )
        )
        return bool(count)

    def add(self, purchase_order: PurchaseOrder) -> PurchaseOrder:
        self.session.add(purchase_order)
        self.session.flush()
        return purchase_order


class PurchaseOrderLineRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, line_id: int) -> PurchaseOrderLine | None:
        return self.session.get(PurchaseOrderLine, line_id)

    def list_for_order(self, purchase_order_id: int) -> list[PurchaseOrderLine]:
        return list(
            self.session.scalars(
                select(PurchaseOrderLine)
                .where(PurchaseOrderLine.purchase_order_id == purchase_order_id)
                .order_by(PurchaseOrderLine.line_number)
            ).all()
        )

    def next_number(self, purchase_order_id: int) -> int:
        current = self.session.scalar(
            select(func.max(PurchaseOrderLine.line_number)).where(
                PurchaseOrderLine.purchase_order_id == purchase_order_id
            )
        )
        return int(current or 0) + 1

    def renumber(self, purchase_order_id: int) -> None:
        lines = self.list_for_order(purchase_order_id)
        if not lines:
            return
        base = max(line.line_number for line in lines) + len(lines) + 1
        for offset, line in enumerate(lines):
            line.line_number = base + offset
        self.session.flush()
        for number, line in enumerate(lines, start=1):
            line.line_number = number
        self.session.flush()
