from datetime import date, timezone
from decimal import Decimal

import pytest

from app.approvals.models import ApprovalStep, ApprovalStepStatus
from app.approvals.service import ApprovalService
from app.core.exceptions import ConflictError, ForbiddenError, UnprocessableError
from app.employees.models import EmployeeRole
from app.purchase_orders.models import PurchaseOrderStatus
from app.purchase_orders.schemas import (
    PurchaseOrderCreate,
    PurchaseOrderLineCreate,
    PurchaseOrderLineUpdate,
    PurchaseOrderUpdate,
)
from app.purchase_orders.service import PurchaseOrderService
from app.suppliers.models import SupplierStatus
from factories import make_employee, make_order, make_supplier
from sqlalchemy import select


def _steps(db, purchase_order_id: int) -> list[ApprovalStep]:
    return list(
        db.scalars(
            select(ApprovalStep)
            .where(ApprovalStep.purchase_order_id == purchase_order_id)
            .order_by(ApprovalStep.step_number)
        ).all()
    )


def test_money_round_trip_and_po_number(db) -> None:
    supplier = make_supplier(db, currency="EUR")
    buyer = make_employee(db, code="BUY-0001", role=EmployeeRole.BUYER)
    service = PurchaseOrderService(db)
    order = service.create(
        PurchaseOrderCreate(
            supplier_id=supplier.id,
            order_date=date(2026, 12, 8),
            lines=[
                PurchaseOrderLineCreate(
                    item_code="BOLT",
                    description="Bolt",
                    quantity=Decimal("1"),
                    unit_price=Decimal("0.10"),
                    tax_rate=Decimal("0"),
                )
            ],
        ),
        buyer,
    )
    assert order.currency == "EUR"
    assert order.po_number == "PO-2026-0001"
    assert order.lines[0].line_subtotal == Decimal("0.10")
    assert order.grand_total == Decimal("0.10")
    assert order.created_at.tzinfo == timezone.utc
    db.commit()
    db.expire_all()
    reloaded = service.get(order.id)
    assert reloaded.grand_total == Decimal("0.10")

    second = make_order(db, supplier, buyer, price="5.00")
    assert second.po_number == "PO-2026-0002"


def test_tax_total_is_persisted(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0002", role=EmployeeRole.BUYER)
    order = PurchaseOrderService(db).create(
        PurchaseOrderCreate(
            supplier_id=supplier.id,
            order_date=date(2026, 12, 8),
            lines=[
                PurchaseOrderLineCreate(
                    item_code="WIDGET",
                    description="Widget",
                    quantity=Decimal("3"),
                    unit_price=Decimal("10.10"),
                    tax_rate=Decimal("7.25"),
                )
            ],
        ),
        buyer,
    )
    assert order.subtotal == Decimal("30.30")
    assert order.tax_total == Decimal("2.20")
    assert order.grand_total == Decimal("32.50")


def test_line_changes_renumber_and_recalculate(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0003", role=EmployeeRole.BUYER)
    order = make_order(db, supplier, buyer, price="10.00")
    service = PurchaseOrderService(db)
    order = service.add_line(
        order.id,
        PurchaseOrderLineCreate(
            item_code="ITEM-2",
            description="Second",
            quantity=Decimal("2"),
            unit_price=Decimal("5.00"),
            tax_rate=Decimal("0"),
        ),
        buyer,
    )
    order = service.add_line(
        order.id,
        PurchaseOrderLineCreate(
            item_code="ITEM-3",
            description="Third",
            quantity=Decimal("1"),
            unit_price=Decimal("1.00"),
            tax_rate=Decimal("0"),
        ),
        buyer,
    )
    assert [line.line_number for line in order.lines] == [1, 2, 3]
    removed = order.lines[0]
    order = service.delete_line(order.id, removed.id, buyer)
    assert [line.line_number for line in order.lines] == [1, 2]
    assert order.grand_total == Decimal("11.00")
    updated = service.update_line(
        order.id,
        order.lines[0].id,
        PurchaseOrderLineUpdate(
            unit_price=Decimal("4.00")
        ),
        buyer,
    )
    assert updated.grand_total == Decimal("9.00")


def test_delivery_date_and_inactive_supplier_are_rejected(db) -> None:
    supplier = make_supplier(db, status=SupplierStatus.INACTIVE)
    buyer = make_employee(db, code="BUY-0004", role=EmployeeRole.BUYER)
    service = PurchaseOrderService(db)
    from app.purchase_orders.schemas import PurchaseOrderCreate

    with pytest.raises(ConflictError) as caught:
        service.create(
            PurchaseOrderCreate(supplier_id=supplier.id, order_date=date(2026, 12, 8), lines=[]),
            buyer,
        )
    assert caught.value.code == "SUPPLIER_NOT_ACTIVE"

    active = make_supplier(db, code="SUP-0002")
    with pytest.raises(UnprocessableError) as caught_date:
        service.create(
            PurchaseOrderCreate(
                supplier_id=active.id,
                order_date=date(2026, 12, 8),
                expected_delivery_date=date(2026, 12, 7),
                lines=[],
            ),
            buyer,
        )
    assert caught_date.value.code == "INVALID_DELIVERY_DATE"


def test_submit_boundaries_cancel_and_revise(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0005", role=EmployeeRole.BUYER)
    other = make_employee(db, code="BUY-0006", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0005", role=EmployeeRole.APPROVER)
    admin = make_employee(db, code="ADM-0005", role=EmployeeRole.ADMIN)
    approver_only = make_employee(db, code="APR-0006", role=EmployeeRole.APPROVER)
    service = PurchaseOrderService(db)
    approvals = ApprovalService(db)

    with pytest.raises(ForbiddenError) as forbidden:
        make_order(db, supplier, approver_only)
    assert forbidden.value.code == "BUYER_ROLE_REQUIRED"

    empty = service.create(
        PurchaseOrderCreate(
            supplier_id=supplier.id,
            order_date=date(2026, 12, 8),
            lines=[],
        ),
        buyer,
    )
    with pytest.raises(ConflictError) as empty_error:
        service.submit(empty.id, buyer)
    assert empty_error.value.code == "PURCHASE_ORDER_EMPTY"

    low = make_order(db, supplier, buyer, price="999.99")
    with pytest.raises(ForbiddenError) as owner:
        service.submit(low.id, other)
    assert owner.value.code == "PURCHASE_ORDER_OWNER_REQUIRED"
    submitted = service.submit(low.id, admin)
    assert submitted.status == PurchaseOrderStatus.PENDING_APPROVAL
    assert len(_steps(db, submitted.id)) == 1
    with pytest.raises(ConflictError) as locked:
        service.update(submitted.id, PurchaseOrderUpdate(notes="late"), admin)
    assert locked.value.code == "PURCHASE_ORDER_NOT_EDITABLE"

    middle = service.submit(make_order(db, supplier, buyer, price="1000.00").id, buyer)
    assert len(_steps(db, middle.id)) == 2
    high = service.submit(make_order(db, supplier, buyer, price="10000.00").id, buyer)
    assert len(_steps(db, high.id)) == 2

    cancelled = service.cancel(middle.id, buyer)
    statuses = [step.status for step in _steps(db, cancelled.id)]
    assert cancelled.status == PurchaseOrderStatus.CANCELLED
    assert statuses == [ApprovalStepStatus.SKIPPED, ApprovalStepStatus.SKIPPED]

    rejected = approvals.reject(submitted.id, _steps(db, submitted.id)[0].id, "Too early", approver)
    db.commit()
    order = service.get(submitted.id)
    assert order.status == PurchaseOrderStatus.REJECTED
    assert rejected.status == ApprovalStepStatus.REJECTED
    revised = service.revise(order.id, buyer)
    assert revised.status == PurchaseOrderStatus.DRAFT
    assert _steps(db, revised.id) == []
    with pytest.raises(ConflictError) as revise_error:
        service.revise(revised.id, buyer)
    assert revise_error.value.code == "INVALID_PURCHASE_ORDER_TRANSITION"


def test_partial_approval_cancel_keeps_decided_step(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0007", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0007", role=EmployeeRole.APPROVER)
    service = PurchaseOrderService(db)
    approvals = ApprovalService(db)
    order = service.submit(make_order(db, supplier, buyer, price="1500.00").id, buyer)
    first, second = _steps(db, order.id)
    approvals.approve(order.id, first.id, "Looks fine", approver)
    cancelled = service.cancel(order.id, buyer)
    db.commit()
    stored = _steps(db, cancelled.id)
    assert cancelled.status == PurchaseOrderStatus.CANCELLED
    assert stored[0].status == ApprovalStepStatus.APPROVED
    assert stored[1].status == ApprovalStepStatus.SKIPPED
    assert second.id == stored[1].id


def test_list_filters_order_date_inclusively(db) -> None:
    supplier = make_supplier(db)
    other_supplier = make_supplier(db, code="SUP-0002", name="Other Supply")
    buyer = make_employee(db, code="BUY-0008", role=EmployeeRole.BUYER)
    service = PurchaseOrderService(db)
    early = make_order(db, supplier, buyer, order_date=date(2026, 12, 1))
    middle = make_order(db, supplier, buyer, order_date=date(2026, 12, 8))
    late = make_order(db, supplier, buyer, order_date=date(2026, 12, 15))
    other = make_order(db, other_supplier, buyer, order_date=date(2026, 12, 8))
    service.submit(late.id, buyer)
    db.commit()

    from_only, from_total = service.list(
        status=None,
        supplier_id=None,
        from_date=date(2026, 12, 8),
        to_date=None,
        limit=20,
        offset=0,
    )
    assert from_total == 3
    assert {order.id for order in from_only} == {middle.id, late.id, other.id}

    to_only, to_total = service.list(
        status=None,
        supplier_id=None,
        from_date=None,
        to_date=date(2026, 12, 8),
        limit=20,
        offset=0,
    )
    assert to_total == 3
    assert {order.id for order in to_only} == {early.id, middle.id, other.id}

    bounded, bounded_total = service.list(
        status=None,
        supplier_id=None,
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 8),
        limit=20,
        offset=0,
    )
    assert bounded_total == 3
    assert {order.id for order in bounded} == {early.id, middle.id, other.id}
    assert late.id not in {order.id for order in bounded}

    same_day, same_day_total = service.list(
        status=None,
        supplier_id=None,
        from_date=date(2026, 12, 8),
        to_date=date(2026, 12, 8),
        limit=20,
        offset=0,
    )
    assert same_day_total == 2
    assert {order.id for order in same_day} == {middle.id, other.id}

    drafts, draft_total = service.list(
        status=PurchaseOrderStatus.DRAFT,
        supplier_id=supplier.id,
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 15),
        limit=1,
        offset=0,
    )
    assert draft_total == 2
    assert len(drafts) == 1
    assert drafts[0].supplier_id == supplier.id
    assert drafts[0].status == PurchaseOrderStatus.DRAFT

    unfiltered, unfiltered_total = service.list(
        status=None,
        supplier_id=None,
        from_date=None,
        to_date=None,
        limit=20,
        offset=0,
    )
    assert unfiltered_total == 4
    assert {order.id for order in unfiltered} == {early.id, middle.id, late.id, other.id}

    with pytest.raises(UnprocessableError) as caught:
        service.list(
            status=None,
            supplier_id=None,
            from_date=date(2026, 12, 15),
            to_date=date(2026, 12, 1),
            limit=20,
            offset=0,
        )
    assert caught.value.code == "INVALID_DATE_RANGE"
    assert caught.value.status_code == 422
