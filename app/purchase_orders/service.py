from datetime import date

from sqlalchemy.orm import Session

from app.approvals.service import ApprovalService
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
    reject_cleared_fields,
)
from app.core.types import utcnow
from app.employees.models import Employee, EmployeeRole
from app.purchase_orders.calculations import line_amounts, quantize_money, quantize_quantity, sum_money
from app.purchase_orders.models import PurchaseOrder, PurchaseOrderLine, PurchaseOrderStatus
from app.purchase_orders.repository import PurchaseOrderLineRepository, PurchaseOrderRepository
from app.purchase_orders.schemas import (
    PurchaseOrderCreate,
    PurchaseOrderLineCreate,
    PurchaseOrderLineUpdate,
    PurchaseOrderUpdate,
)
from app.suppliers.models import SupplierStatus
from app.suppliers.repository import SupplierRepository


class PurchaseOrderService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.orders = PurchaseOrderRepository(session)
        self.lines = PurchaseOrderLineRepository(session)
        self.suppliers = SupplierRepository(session)
        self.approvals = ApprovalService(session)

    def create(self, data: PurchaseOrderCreate, actor: Employee) -> PurchaseOrder:
        self._require_buyer_or_admin(actor)
        supplier = self._get_supplier(data.supplier_id)
        self._require_active_supplier(supplier)
        self._validate_dates(data.order_date, data.expected_delivery_date)
        purchase_order = PurchaseOrder(
            po_number=self.orders.next_po_number(data.order_date.year),
            supplier_id=supplier.id,
            buyer_id=actor.id,
            status=PurchaseOrderStatus.DRAFT,
            order_date=data.order_date,
            expected_delivery_date=data.expected_delivery_date,
            currency=supplier.currency,
            notes=data.notes,
        )
        self.orders.add(purchase_order)
        for number, line in enumerate(data.lines, start=1):
            self.session.add(self._build_line(purchase_order.id, number, line))
        self.session.flush()
        self._recalculate(purchase_order)
        return self._reload(purchase_order)

    def get(self, purchase_order_id: int) -> PurchaseOrder:
        return self._get(purchase_order_id)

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
        if from_date is not None and to_date is not None and from_date > to_date:
            raise UnprocessableError(
                "INVALID_DATE_RANGE",
                "from_date must be on or before to_date.",
            )
        return self.orders.list(
            status=status,
            supplier_id=supplier_id,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset,
        )

    def update(self, purchase_order_id: int, data: PurchaseOrderUpdate, actor: Employee) -> PurchaseOrder:
        purchase_order = self._editable(purchase_order_id, actor)
        changes = data.model_dump(exclude_unset=True)
        reject_cleared_fields(changes, ("supplier_id", "order_date"), "INVALID_PURCHASE_ORDER")
        if "supplier_id" in changes:
            supplier = self._get_supplier(changes["supplier_id"])
            self._require_active_supplier(supplier)
            purchase_order.supplier_id = supplier.id
            purchase_order.currency = supplier.currency
        if "order_date" in changes:
            purchase_order.order_date = changes["order_date"]
        if "expected_delivery_date" in changes:
            purchase_order.expected_delivery_date = changes["expected_delivery_date"]
        if "notes" in changes:
            purchase_order.notes = changes["notes"]
        self._validate_dates(purchase_order.order_date, purchase_order.expected_delivery_date)
        return self._reload(purchase_order)

    def add_line(
        self,
        purchase_order_id: int,
        data: PurchaseOrderLineCreate,
        actor: Employee,
    ) -> PurchaseOrder:
        purchase_order = self._editable(purchase_order_id, actor)
        number = self.lines.next_number(purchase_order.id)
        self.session.add(self._build_line(purchase_order.id, number, data))
        self.session.flush()
        self._recalculate(purchase_order)
        return self._reload(purchase_order)

    def update_line(
        self,
        purchase_order_id: int,
        line_id: int,
        data: PurchaseOrderLineUpdate,
        actor: Employee,
    ) -> PurchaseOrder:
        purchase_order = self._editable(purchase_order_id, actor)
        line = self._get_line(purchase_order.id, line_id)
        changes = data.model_dump(exclude_unset=True)
        reject_cleared_fields(
            changes,
            ("item_code", "description", "quantity", "unit_price", "tax_rate"),
            "INVALID_PURCHASE_ORDER_LINE",
        )
        for field, value in changes.items():
            setattr(line, field, value)
        subtotal, tax, total = line_amounts(line.quantity, line.unit_price, line.tax_rate)
        line.line_subtotal = subtotal
        line.line_tax = tax
        line.line_total = total
        self._recalculate(purchase_order)
        return self._reload(purchase_order)

    def delete_line(self, purchase_order_id: int, line_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._editable(purchase_order_id, actor)
        line = self._get_line(purchase_order.id, line_id)
        self.session.delete(line)
        self.session.flush()
        self.lines.renumber(purchase_order.id)
        self._recalculate(purchase_order)
        return self._reload(purchase_order)

    def submit(self, purchase_order_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._owned(purchase_order_id, actor)
        if purchase_order.status != PurchaseOrderStatus.DRAFT:
            raise ConflictError(
                "INVALID_PURCHASE_ORDER_TRANSITION",
                "Only a draft purchase order can be submitted.",
                {"status": purchase_order.status.value},
            )
        if not self.lines.list_for_order(purchase_order.id):
            raise ConflictError(
                "PURCHASE_ORDER_EMPTY",
                "A purchase order must have at least one line before it can be submitted.",
            )
        supplier = self._get_supplier(purchase_order.supplier_id)
        self._require_active_supplier(supplier)
        self._recalculate(purchase_order)
        self.session.flush()
        self.approvals.open_steps(purchase_order)
        purchase_order.status = PurchaseOrderStatus.PENDING_APPROVAL
        purchase_order.submitted_at = utcnow()
        return self._reload(purchase_order)

    def cancel(self, purchase_order_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._owned(purchase_order_id, actor)
        if purchase_order.status not in (
            PurchaseOrderStatus.DRAFT,
            PurchaseOrderStatus.PENDING_APPROVAL,
        ):
            raise ConflictError(
                "INVALID_PURCHASE_ORDER_TRANSITION",
                "Only a draft or pending purchase order can be cancelled.",
                {"status": purchase_order.status.value},
            )
        if purchase_order.status == PurchaseOrderStatus.PENDING_APPROVAL:
            self.approvals.skip_pending(purchase_order.id)
        purchase_order.status = PurchaseOrderStatus.CANCELLED
        purchase_order.cancelled_at = utcnow()
        return self._reload(purchase_order)

    def revise(self, purchase_order_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._owned(purchase_order_id, actor)
        if purchase_order.status != PurchaseOrderStatus.REJECTED:
            raise ConflictError(
                "INVALID_PURCHASE_ORDER_TRANSITION",
                "Only a rejected purchase order can be revised.",
                {"status": purchase_order.status.value},
            )
        self.approvals.delete_steps(purchase_order.id)
        purchase_order.status = PurchaseOrderStatus.DRAFT
        purchase_order.submitted_at = None
        purchase_order.approved_at = None
        purchase_order.rejected_at = None
        purchase_order.cancelled_at = None
        return self._reload(purchase_order)

    def _build_line(
        self,
        purchase_order_id: int,
        number: int,
        data: PurchaseOrderLineCreate,
    ) -> PurchaseOrderLine:
        subtotal, tax, total = line_amounts(data.quantity, data.unit_price, data.tax_rate)
        return PurchaseOrderLine(
            purchase_order_id=purchase_order_id,
            line_number=number,
            item_code=data.item_code,
            description=data.description,
            quantity=quantize_quantity(data.quantity),
            unit_price=quantize_money(data.unit_price),
            tax_rate=quantize_money(data.tax_rate),
            line_subtotal=subtotal,
            line_tax=tax,
            line_total=total,
        )

    def _recalculate(self, purchase_order: PurchaseOrder) -> None:
        lines = self.lines.list_for_order(purchase_order.id)
        purchase_order.subtotal = sum_money(line.line_subtotal for line in lines)
        purchase_order.tax_total = sum_money(line.line_tax for line in lines)
        purchase_order.grand_total = sum_money((purchase_order.subtotal, purchase_order.tax_total))

    def _reload(self, purchase_order: PurchaseOrder) -> PurchaseOrder:
        purchase_order_id = purchase_order.id
        self.session.flush()
        self.session.expire_all()
        return self._get(purchase_order_id)

    def _get(self, purchase_order_id: int) -> PurchaseOrder:
        purchase_order = self.orders.get(purchase_order_id)
        if purchase_order is None:
            raise NotFoundError(
                "PURCHASE_ORDER_NOT_FOUND",
                "Purchase order was not found.",
                {"id": purchase_order_id},
            )
        return purchase_order

    def _get_line(self, purchase_order_id: int, line_id: int) -> PurchaseOrderLine:
        line = self.lines.get(line_id)
        if line is None or line.purchase_order_id != purchase_order_id:
            raise NotFoundError(
                "PURCHASE_ORDER_LINE_NOT_FOUND",
                "Purchase order line was not found.",
                {"id": line_id},
            )
        return line

    def _get_supplier(self, supplier_id: int):
        supplier = self.suppliers.get(supplier_id)
        if supplier is None:
            raise NotFoundError("SUPPLIER_NOT_FOUND", "Supplier was not found.", {"id": supplier_id})
        return supplier

    def _require_active_supplier(self, supplier) -> None:
        if supplier.status != SupplierStatus.ACTIVE:
            raise ConflictError(
                "SUPPLIER_NOT_ACTIVE",
                "Purchase orders can only use an active supplier.",
                {"supplier_id": supplier.id, "status": supplier.status.value},
            )

    def _validate_dates(self, order_date, expected_delivery_date) -> None:
        if expected_delivery_date is not None and expected_delivery_date < order_date:
            raise UnprocessableError(
                "INVALID_DELIVERY_DATE",
                "Expected delivery date must be on or after the order date.",
            )

    def _require_buyer_or_admin(self, actor: Employee) -> None:
        if actor.role not in (EmployeeRole.BUYER, EmployeeRole.ADMIN):
            raise ForbiddenError(
                "BUYER_ROLE_REQUIRED",
                "Only a buyer or an admin can manage purchase orders.",
            )

    def _require_owner(self, purchase_order: PurchaseOrder, actor: Employee) -> None:
        self._require_buyer_or_admin(actor)
        if actor.role != EmployeeRole.ADMIN and purchase_order.buyer_id != actor.id:
            raise ForbiddenError(
                "PURCHASE_ORDER_OWNER_REQUIRED",
                "Only the buyer who created the purchase order, or an admin, can change it.",
            )

    def _editable(self, purchase_order_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._get(purchase_order_id)
        self._require_owner(purchase_order, actor)
        if purchase_order.status != PurchaseOrderStatus.DRAFT:
            raise ConflictError(
                "PURCHASE_ORDER_NOT_EDITABLE",
                "Only draft purchase orders can be changed.",
                {"status": purchase_order.status.value},
            )
        return purchase_order

    def _owned(self, purchase_order_id: int, actor: Employee) -> PurchaseOrder:
        purchase_order = self._get(purchase_order_id)
        self._require_owner(purchase_order, actor)
        return purchase_order
