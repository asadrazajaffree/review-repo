from decimal import Decimal

import pytest
from sqlalchemy import select

from app.approvals.bands import band_contains, bands_overlap
from app.approvals.models import ApprovalRule, ApprovalStepStatus
from app.approvals.schemas import ApprovalRuleCreate, ApprovalRuleUpdate
from app.approvals.service import ApprovalService
from app.core.exceptions import ConflictError, ForbiddenError
from app.employees.models import EmployeeRole
from app.employees.service import EmployeeService
from app.employees.schemas import EmployeeUpdate
from app.purchase_orders.models import PurchaseOrderStatus
from app.purchase_orders.service import PurchaseOrderService
from factories import make_employee, make_order, make_supplier


def test_band_edges() -> None:
    assert bands_overlap(Decimal("0"), Decimal("1000"), Decimal("1000"), Decimal("10000")) is False
    assert bands_overlap(Decimal("0"), Decimal("1000"), Decimal("500"), Decimal("1500")) is True
    assert bands_overlap(Decimal("10000"), None, Decimal("0"), None) is True
    assert band_contains(Decimal("0"), Decimal("1000"), Decimal("999.99")) is True
    assert band_contains(Decimal("0"), Decimal("1000"), Decimal("1000")) is False
    assert band_contains(Decimal("1000"), Decimal("10000"), Decimal("1000")) is True
    assert band_contains(Decimal("10000"), None, Decimal("10000")) is True


def test_overlap_and_adjacent_rules(db, admin) -> None:
    service = ApprovalService(db)
    with pytest.raises(ConflictError) as caught:
        service.create_rule(
            ApprovalRuleCreate(
                name="Overlap",
                min_amount=Decimal("500.00"),
                max_amount=Decimal("1500.00"),
                required_steps=1,
            ),
            admin,
        )
    assert caught.value.code == "APPROVAL_BAND_OVERLAP"

    for rule in db.scalars(select(ApprovalRule)).all():
        rule.is_active = False
    db.flush()
    first = service.create_rule(
        ApprovalRuleCreate(name="Low", min_amount=Decimal("0.00"), max_amount=Decimal("100.00"), required_steps=1),
        admin,
    )
    second = service.create_rule(
        ApprovalRuleCreate(
            name="Next",
            min_amount=Decimal("100.00"),
            max_amount=Decimal("200.00"),
            required_steps=2,
        ),
        admin,
    )
    assert first.required_steps == 1
    assert second.required_steps == 2
    with pytest.raises(ForbiddenError) as forbidden:
        buyer = make_employee(db, code="BUY-0099", role=EmployeeRole.BUYER)
        service.create_rule(
            ApprovalRuleCreate(name="Denied", min_amount=Decimal("200.00"), max_amount=None, required_steps=1),
            buyer,
        )
    assert forbidden.value.code == "ADMIN_REQUIRED"


def test_approval_decisions_and_inbox(db, admin) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0101", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0101", role=EmployeeRole.APPROVER)
    second_approver = make_employee(db, code="APR-0102", role=EmployeeRole.APPROVER)
    orders = PurchaseOrderService(db)
    approvals = ApprovalService(db)

    owned = orders.submit(make_order(db, supplier, admin, price="2500.00").id, admin)
    first_step = _current(approvals, owned.id)
    with pytest.raises(ConflictError) as self_approval:
        approvals.approve(owned.id, first_step.id, None, admin)
    assert self_approval.value.code == "SELF_APPROVAL_NOT_ALLOWED"

    order = orders.submit(make_order(db, supplier, buyer, price="2500.00").id, buyer)
    steps = _all_steps(db, order.id)
    with pytest.raises(ForbiddenError) as buyer_decision:
        approvals.approve(order.id, steps[0].id, None, buyer)
    assert buyer_decision.value.code == "APPROVER_ROLE_REQUIRED"
    with pytest.raises(ConflictError) as out_of_order:
        approvals.approve(order.id, steps[1].id, None, approver)
    assert out_of_order.value.code == "APPROVAL_STEP_OUT_OF_ORDER"

    pending, total = approvals.list_pending(approver, limit=20, offset=0)
    assert total >= 1
    matching = [item for item in pending if item.purchase_order_id == order.id]
    assert len(matching) == 1
    assert matching[0].step_number == 1
    assert matching[0].po_number == order.po_number
    buyer_pending, buyer_total = approvals.list_pending(buyer, limit=20, offset=0)
    assert buyer_pending == []
    assert buyer_total == 0

    approvals.approve(order.id, steps[0].id, "Step one", approver)
    db.commit()
    assert orders.get(order.id).status == PurchaseOrderStatus.PENDING_APPROVAL
    next_pending, _ = approvals.list_pending(second_approver, limit=20, offset=0)
    assert any(item.step_number == 2 and item.purchase_order_id == order.id for item in next_pending)
    approvals.approve(order.id, steps[1].id, None, second_approver)
    db.commit()
    assert orders.get(order.id).status == PurchaseOrderStatus.APPROVED

    changed = orders.submit(make_order(db, supplier, buyer, price="50.00").id, buyer)
    EmployeeService(db).update(buyer.id, EmployeeUpdate(role=EmployeeRole.APPROVER))
    db.refresh(buyer)
    with pytest.raises(ConflictError) as still_buyer:
        approvals.approve(changed.id, _current(approvals, changed.id).id, None, buyer)
    assert still_buyer.value.code == "SELF_APPROVAL_NOT_ALLOWED"


def test_missing_and_ambiguous_rules(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0103", role=EmployeeRole.BUYER)
    orders = PurchaseOrderService(db)
    for rule in db.scalars(select(ApprovalRule)).all():
        rule.is_active = False
    db.commit()
    order = make_order(db, supplier, buyer, price="80.00")
    with pytest.raises(ConflictError) as missing:
        orders.submit(order.id, buyer)
    assert missing.value.code == "NO_MATCHING_APPROVAL_RULE"

    db.add_all(
        [
            ApprovalRule(
                name="Left",
                min_amount=Decimal("0.00"),
                max_amount=None,
                required_steps=1,
                is_active=True,
            ),
            ApprovalRule(
                name="Right",
                min_amount=Decimal("0.00"),
                max_amount=None,
                required_steps=2,
                is_active=True,
            ),
        ]
    )
    db.commit()
    with pytest.raises(ConflictError) as ambiguous:
        orders.submit(order.id, buyer)
    assert ambiguous.value.code == "AMBIGUOUS_APPROVAL_RULE"


def test_reject_skips_later_steps(db) -> None:
    supplier = make_supplier(db)
    buyer = make_employee(db, code="BUY-0104", role=EmployeeRole.BUYER)
    approver = make_employee(db, code="APR-0104", role=EmployeeRole.APPROVER)
    orders = PurchaseOrderService(db)
    approvals = ApprovalService(db)
    order = orders.submit(make_order(db, supplier, buyer, price="4000.00").id, buyer)
    first = _current(approvals, order.id)
    rejected = approvals.reject(order.id, first.id, "Budget closed", approver)
    db.commit()
    stored = _all_steps(db, order.id)
    assert rejected.status == ApprovalStepStatus.REJECTED
    assert stored[1].status == ApprovalStepStatus.SKIPPED
    assert orders.get(order.id).status == PurchaseOrderStatus.REJECTED


def test_update_rule_can_deactivate_without_overlap(db, admin) -> None:
    service = ApprovalService(db)
    rule = service.list_rules(limit=20, offset=0)[0][0]
    updated = service.update_rule(rule.id, ApprovalRuleUpdate(is_active=False), admin)
    assert updated.is_active is False


def _current(approvals: ApprovalService, purchase_order_id: int):
    step = approvals.steps.current_pending(purchase_order_id)
    assert step is not None
    return step


def _all_steps(db, purchase_order_id: int):
    from app.approvals.models import ApprovalStep

    return list(
        db.scalars(
            select(ApprovalStep)
            .where(ApprovalStep.purchase_order_id == purchase_order_id)
            .order_by(ApprovalStep.step_number)
        ).all()
    )
