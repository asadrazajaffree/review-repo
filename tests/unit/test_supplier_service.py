from datetime import timezone

import pytest
from sqlalchemy import select

from app.approvals.models import ApprovalStep, ApprovalStepStatus
from app.approvals.service import ApprovalService
from app.core.exceptions import ConflictError
from app.employees.models import EmployeeRole
from app.purchase_orders.models import PurchaseOrderStatus
from app.purchase_orders.service import PurchaseOrderService
from app.suppliers.models import SupplierStatus
from app.suppliers.schemas import SupplierCreate
from app.suppliers.service import SupplierService
from factories import make_employee, make_order, make_supplier


def _pending_step_id(db, purchase_order_id: int) -> int:
    step = db.scalar(
        select(ApprovalStep)
        .where(
            ApprovalStep.purchase_order_id == purchase_order_id,
            ApprovalStep.status == ApprovalStepStatus.PENDING,
        )
        .order_by(ApprovalStep.step_number)
    )
    assert step is not None
    return step.id


def test_duplicate_supplier_code_conflicts(db) -> None:
    make_supplier(db, code="SUP-0001")
    with pytest.raises(ConflictError) as caught:
        SupplierService(db).create(
            SupplierCreate(
                supplier_code="sup-0001",
                name="Other",
                email="other@example.com",
                payment_terms_days=15,
                currency="eur",
            )
        )
    assert caught.value.code == "DUPLICATE_SUPPLIER_CODE"


def test_supplier_code_is_normalized(db) -> None:
    supplier = make_supplier(db, code="sup-0002", currency="usd")
    assert supplier.supplier_code == "SUP-0002"
    assert supplier.currency == "USD"
    assert supplier.status == SupplierStatus.ACTIVE
    assert supplier.created_at.tzinfo == timezone.utc


def test_deactivate_activate_and_block(db) -> None:
    service = SupplierService(db)
    supplier = make_supplier(db)
    assert service.block(supplier.id).status == SupplierStatus.BLOCKED
    with pytest.raises(ConflictError) as caught:
        service.activate(supplier.id)
    assert caught.value.code == "INVALID_SUPPLIER_STATUS_TRANSITION"

    inactive = service.deactivate(make_supplier(db, code="SUP-0002").id)
    assert inactive.status == SupplierStatus.INACTIVE
    assert service.activate(inactive.id).status == SupplierStatus.ACTIVE


def test_open_orders_block_supplier_changes(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0001", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0001", role=EmployeeRole.APPROVER)
    service = SupplierService(db)
    orders = PurchaseOrderService(db)
    approvals = ApprovalService(db)

    draft = make_order(db, supplier, buyer, price="10.00")
    service.deactivate(supplier.id)
    service.activate(supplier.id)

    pending = orders.submit(draft.id, buyer)
    db.commit()
    assert pending.status == PurchaseOrderStatus.PENDING_APPROVAL
    with pytest.raises(ConflictError) as caught:
        service.deactivate(supplier.id)
    assert caught.value.code == "SUPPLIER_HAS_OPEN_ORDERS"
    with pytest.raises(ConflictError) as caught:
        service.block(supplier.id)
    assert caught.value.code == "SUPPLIER_HAS_OPEN_ORDERS"

    approvals.approve(pending.id, _pending_step_id(db, pending.id), None, approver)
    db.commit()
    with pytest.raises(ConflictError) as caught:
        service.deactivate(supplier.id)
    assert caught.value.code == "SUPPLIER_HAS_OPEN_ORDERS"


def test_rejected_and_cancelled_orders_do_not_block_supplier_changes(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0002", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0002", role=EmployeeRole.APPROVER)
    orders = PurchaseOrderService(db)
    approvals = ApprovalService(db)
    suppliers = SupplierService(db)

    rejected = orders.submit(make_order(db, supplier, buyer).id, buyer)
    approvals.reject(rejected.id, _pending_step_id(db, rejected.id), "Not required", approver)
    db.commit()
    assert suppliers.deactivate(supplier.id).status == SupplierStatus.INACTIVE

    suppliers.activate(supplier.id)
    cancelled = orders.submit(make_order(db, supplier, buyer, price="20.00").id, buyer)
    orders.cancel(cancelled.id, buyer)
    db.commit()
    assert suppliers.block(supplier.id).status == SupplierStatus.BLOCKED
