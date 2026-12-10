from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRule, ApprovalStep, ApprovalStepStatus
from app.core.database import paginate
from app.purchase_orders.models import PurchaseOrder, PurchaseOrderStatus


class ApprovalRuleRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, rule_id: int) -> ApprovalRule | None:
        return self.session.get(ApprovalRule, rule_id)

    def get_by_name(self, name: str) -> ApprovalRule | None:
        target = name.casefold()
        for rule in self.session.scalars(select(ApprovalRule)).all():
            if rule.name.casefold() == target:
                return rule
        return None

    def list_all(self) -> list[ApprovalRule]:
        rules = list(self.session.scalars(select(ApprovalRule)).all())
        rules.sort(key=lambda rule: (rule.min_amount, rule.id))
        return rules

    def list_active(self) -> list[ApprovalRule]:
        return [rule for rule in self.list_all() if rule.is_active]

    def add(self, rule: ApprovalRule) -> ApprovalRule:
        self.session.add(rule)
        self.session.flush()
        return rule


class ApprovalStepRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, step_id: int) -> ApprovalStep | None:
        return self.session.get(ApprovalStep, step_id)

    def list_for_order(
        self,
        purchase_order_id: int,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[ApprovalStep], int]:
        statement = (
            select(ApprovalStep)
            .where(ApprovalStep.purchase_order_id == purchase_order_id)
            .order_by(ApprovalStep.step_number)
        )
        return paginate(self.session, statement, limit=limit, offset=offset)

    def current_pending(self, purchase_order_id: int) -> ApprovalStep | None:
        return self.session.scalar(
            select(ApprovalStep)
            .where(
                ApprovalStep.purchase_order_id == purchase_order_id,
                ApprovalStep.status == ApprovalStepStatus.PENDING,
            )
            .order_by(ApprovalStep.step_number)
            .limit(1)
        )

    def skip_pending(self, purchase_order_id: int) -> None:
        steps = self.session.scalars(
            select(ApprovalStep).where(
                ApprovalStep.purchase_order_id == purchase_order_id,
                ApprovalStep.status == ApprovalStepStatus.PENDING,
            )
        ).all()
        for step in steps:
            step.status = ApprovalStepStatus.SKIPPED

    def skip_after(self, purchase_order_id: int, step_number: int) -> None:
        steps = self.session.scalars(
            select(ApprovalStep).where(
                ApprovalStep.purchase_order_id == purchase_order_id,
                ApprovalStep.status == ApprovalStepStatus.PENDING,
                ApprovalStep.step_number > step_number,
            )
        ).all()
        for step in steps:
            step.status = ApprovalStepStatus.SKIPPED

    def delete_for_order(self, purchase_order_id: int) -> None:
        steps = self.session.scalars(
            select(ApprovalStep).where(ApprovalStep.purchase_order_id == purchase_order_id)
        ).all()
        for step in steps:
            self.session.delete(step)
        self.session.flush()

    def list_actionable(self, *, actor_id: int, limit: int, offset: int) -> tuple[list[ApprovalStep], int]:
        current = (
            select(
                ApprovalStep.purchase_order_id.label("purchase_order_id"),
                func.min(ApprovalStep.step_number).label("step_number"),
            )
            .where(ApprovalStep.status == ApprovalStepStatus.PENDING)
            .group_by(ApprovalStep.purchase_order_id)
            .subquery()
        )
        statement = (
            select(ApprovalStep)
            .join(
                current,
                and_(
                    ApprovalStep.purchase_order_id == current.c.purchase_order_id,
                    ApprovalStep.step_number == current.c.step_number,
                ),
            )
            .join(PurchaseOrder, PurchaseOrder.id == ApprovalStep.purchase_order_id)
            .where(
                PurchaseOrder.status == PurchaseOrderStatus.PENDING_APPROVAL,
                PurchaseOrder.buyer_id != actor_id,
            )
            .order_by(PurchaseOrder.id, ApprovalStep.step_number)
        )
        total = self.session.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        rows = self.session.scalars(statement.limit(limit).offset(offset)).unique().all()
        return list(rows), int(total or 0)
