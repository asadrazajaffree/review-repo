from sqlalchemy.orm import Session

from app.approvals.bands import band_contains, bands_overlap
from app.approvals.models import ApprovalRule, ApprovalStep, ApprovalStepStatus
from app.approvals.repository import ApprovalRuleRepository, ApprovalStepRepository
from app.approvals.schemas import ApprovalRuleCreate, ApprovalRuleUpdate, PendingApprovalRead
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
    reject_cleared_fields,
)
from app.core.types import utcnow
from app.employees.models import Employee, EmployeeRole
from app.purchase_orders.models import PurchaseOrder, PurchaseOrderStatus
from app.purchase_orders.repository import PurchaseOrderRepository


def _clean_comment(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class ApprovalService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.rules = ApprovalRuleRepository(session)
        self.steps = ApprovalStepRepository(session)
        self.orders = PurchaseOrderRepository(session)

    def list_rules(self, *, limit: int, offset: int) -> tuple[list[ApprovalRule], int]:
        rules = self.rules.list_all()
        return rules[offset : offset + limit], len(rules)

    def create_rule(self, data: ApprovalRuleCreate, actor: Employee) -> ApprovalRule:
        self._require_admin(actor)
        self._validate_band(data.min_amount, data.max_amount)
        self._ensure_unique_name(data.name)
        self._ensure_no_overlap(
            rule_id=None,
            min_amount=data.min_amount,
            max_amount=data.max_amount,
            is_active=True,
        )
        rule = ApprovalRule(
            name=data.name,
            min_amount=data.min_amount,
            max_amount=data.max_amount,
            required_steps=data.required_steps,
            is_active=True,
        )
        return self.rules.add(rule)

    def update_rule(self, rule_id: int, data: ApprovalRuleUpdate, actor: Employee) -> ApprovalRule:
        self._require_admin(actor)
        rule = self._get_rule(rule_id)
        changes = data.model_dump(exclude_unset=True)
        reject_cleared_fields(
            changes,
            ("name", "min_amount", "required_steps", "is_active"),
            "INVALID_APPROVAL_RULE",
        )
        name = changes.get("name", rule.name)
        min_amount = changes.get("min_amount", rule.min_amount)
        max_amount = changes["max_amount"] if "max_amount" in changes else rule.max_amount
        required_steps = changes.get("required_steps", rule.required_steps)
        is_active = changes.get("is_active", rule.is_active)
        self._validate_band(min_amount, max_amount)
        self._ensure_unique_name(name, exclude_id=rule.id)
        self._ensure_no_overlap(
            rule_id=rule.id,
            min_amount=min_amount,
            max_amount=max_amount,
            is_active=is_active,
        )
        rule.name = name
        rule.min_amount = min_amount
        rule.max_amount = max_amount
        rule.required_steps = required_steps
        rule.is_active = is_active
        self.session.flush()
        return rule

    def list_steps(
        self,
        purchase_order_id: int,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[ApprovalStep], int]:
        self._get_order(purchase_order_id)
        return self.steps.list_for_order(purchase_order_id, limit=limit, offset=offset)

    def list_pending(self, actor: Employee, *, limit: int, offset: int) -> tuple[list[PendingApprovalRead], int]:
        if actor.role not in (EmployeeRole.APPROVER, EmployeeRole.ADMIN):
            return [], 0
        steps, total = self.steps.list_actionable(actor_id=actor.id, limit=limit, offset=offset)
        return [self._pending_read(step) for step in steps], total

    def approve(
        self,
        purchase_order_id: int,
        step_id: int,
        comment: str | None,
        actor: Employee,
    ) -> ApprovalStep:
        purchase_order = self._pending_order(purchase_order_id)
        self._require_approver(actor)
        if actor.id == purchase_order.buyer_id:
            raise ConflictError(
                "SELF_APPROVAL_NOT_ALLOWED",
                "The buyer who created the purchase order cannot approve it.",
            )
        step = self._current_step(purchase_order, step_id)
        step.status = ApprovalStepStatus.APPROVED
        step.approver_id = actor.id
        step.comment = _clean_comment(comment)
        step.decided_at = utcnow()
        self.session.flush()
        if self.steps.current_pending(purchase_order.id) is None:
            purchase_order.status = PurchaseOrderStatus.APPROVED
            purchase_order.approved_at = utcnow()
            self.session.flush()
        return step

    def reject(
        self,
        purchase_order_id: int,
        step_id: int,
        comment: str,
        actor: Employee,
    ) -> ApprovalStep:
        purchase_order = self._pending_order(purchase_order_id)
        self._require_approver(actor)
        if actor.id == purchase_order.buyer_id:
            raise ConflictError(
                "SELF_APPROVAL_NOT_ALLOWED",
                "The buyer who created the purchase order cannot reject it.",
            )
        cleaned = _clean_comment(comment)
        if cleaned is None:
            raise UnprocessableError("REJECTION_COMMENT_REQUIRED", "A rejection comment is required.")
        step = self._current_step(purchase_order, step_id)
        step.status = ApprovalStepStatus.REJECTED
        step.approver_id = actor.id
        step.comment = cleaned
        step.decided_at = utcnow()
        self.steps.skip_after(purchase_order.id, step.step_number)
        purchase_order.status = PurchaseOrderStatus.REJECTED
        purchase_order.rejected_at = utcnow()
        self.session.flush()
        return step

    def open_steps(self, purchase_order: PurchaseOrder) -> list[ApprovalStep]:
        matches = [
            rule
            for rule in self.rules.list_active()
            if band_contains(rule.min_amount, rule.max_amount, purchase_order.grand_total)
        ]
        if not matches:
            raise ConflictError(
                "NO_MATCHING_APPROVAL_RULE",
                "No active approval rule covers this purchase order total.",
                {"grand_total": format(purchase_order.grand_total, "f")},
            )
        if len(matches) > 1:
            raise ConflictError(
                "AMBIGUOUS_APPROVAL_RULE",
                "More than one active approval rule covers this purchase order total.",
                {"rule_ids": [rule.id for rule in matches]},
            )
        rule = matches[0]
        created: list[ApprovalStep] = []
        for number in range(1, rule.required_steps + 1):
            step = ApprovalStep(
                purchase_order_id=purchase_order.id,
                step_number=number,
                status=ApprovalStepStatus.PENDING,
                created_at=utcnow(),
            )
            self.session.add(step)
            created.append(step)
        self.session.flush()
        return created

    def skip_pending(self, purchase_order_id: int) -> None:
        self.steps.skip_pending(purchase_order_id)
        self.session.flush()

    def delete_steps(self, purchase_order_id: int) -> None:
        self.steps.delete_for_order(purchase_order_id)

    def _pending_read(self, step: ApprovalStep) -> PendingApprovalRead:
        order = step.purchase_order
        return PendingApprovalRead(
            id=step.id,
            purchase_order_id=step.purchase_order_id,
            step_number=step.step_number,
            status=step.status,
            approver_id=step.approver_id,
            comment=step.comment,
            decided_at=step.decided_at,
            created_at=step.created_at,
            po_number=order.po_number,
            supplier_id=order.supplier_id,
            grand_total=order.grand_total,
        )

    def _validate_band(self, min_amount, max_amount) -> None:
        if max_amount is not None and max_amount <= min_amount:
            raise UnprocessableError(
                "INVALID_APPROVAL_BAND",
                "max_amount must be greater than min_amount.",
            )

    def _ensure_unique_name(self, name: str, exclude_id: int | None = None) -> None:
        existing = self.rules.get_by_name(name)
        if existing is not None and existing.id != exclude_id:
            raise ConflictError(
                "DUPLICATE_APPROVAL_RULE_NAME",
                "An approval rule with this name already exists.",
                {"name": name},
            )

    def _ensure_no_overlap(self, *, rule_id: int | None, min_amount, max_amount, is_active: bool) -> None:
        if not is_active:
            return
        for other in self.rules.list_active():
            if rule_id is not None and other.id == rule_id:
                continue
            if bands_overlap(min_amount, max_amount, other.min_amount, other.max_amount):
                raise ConflictError(
                    "APPROVAL_BAND_OVERLAP",
                    "Approval amount bands must not overlap.",
                    {"other_rule_id": other.id, "other_rule_name": other.name},
                )

    def _require_admin(self, actor: Employee) -> None:
        if actor.role != EmployeeRole.ADMIN:
            raise ForbiddenError("ADMIN_REQUIRED", "Only an admin can manage approval rules.")

    def _require_approver(self, actor: Employee) -> None:
        if actor.role not in (EmployeeRole.APPROVER, EmployeeRole.ADMIN):
            raise ForbiddenError(
                "APPROVER_ROLE_REQUIRED",
                "Only an approver or an admin can decide an approval step.",
            )

    def _get_rule(self, rule_id: int) -> ApprovalRule:
        rule = self.rules.get(rule_id)
        if rule is None:
            raise NotFoundError("APPROVAL_RULE_NOT_FOUND", "Approval rule was not found.", {"id": rule_id})
        return rule

    def _get_order(self, purchase_order_id: int) -> PurchaseOrder:
        purchase_order = self.orders.get(purchase_order_id)
        if purchase_order is None:
            raise NotFoundError(
                "PURCHASE_ORDER_NOT_FOUND",
                "Purchase order was not found.",
                {"id": purchase_order_id},
            )
        return purchase_order

    def _pending_order(self, purchase_order_id: int) -> PurchaseOrder:
        purchase_order = self._get_order(purchase_order_id)
        if purchase_order.status != PurchaseOrderStatus.PENDING_APPROVAL:
            raise ConflictError(
                "INVALID_PURCHASE_ORDER_TRANSITION",
                "Only a purchase order pending approval can be decided.",
                {"status": purchase_order.status.value},
            )
        return purchase_order

    def _current_step(self, purchase_order: PurchaseOrder, step_id: int) -> ApprovalStep:
        step = self.steps.get(step_id)
        if step is None or step.purchase_order_id != purchase_order.id:
            raise NotFoundError(
                "APPROVAL_STEP_NOT_FOUND",
                "Approval step was not found.",
                {"id": step_id},
            )
        if step.status != ApprovalStepStatus.PENDING:
            raise ConflictError(
                "APPROVAL_STEP_NOT_PENDING",
                "This approval step is already decided.",
                {"status": step.status.value},
            )
        current = self.steps.current_pending(purchase_order.id)
        if current is None or current.id != step.id:
            raise ConflictError(
                "APPROVAL_STEP_OUT_OF_ORDER",
                "Only the current pending approval step can be decided.",
                {"step_id": step_id},
            )
        return step
