from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.approvals.schemas import (
    ApprovalDecision,
    ApprovalRejection,
    ApprovalRuleCreate,
    ApprovalRuleRead,
    ApprovalRuleUpdate,
    ApprovalStepRead,
    PendingApprovalRead,
)
from app.approvals.service import ApprovalService
from app.core.dependencies import Limit, Offset, get_actor, get_db
from app.core.schemas import Page
from app.employees.models import Employee

router = APIRouter(tags=["Approvals"])


@router.get("/approval-rules", response_model=Page[ApprovalRuleRead])
def list_approval_rules(
    limit: Limit = 20,
    offset: Offset = 0,
    session: Session = Depends(get_db),
) -> Page[ApprovalRuleRead]:
    items, total = ApprovalService(session).list_rules(limit=limit, offset=offset)
    return Page(
        items=[ApprovalRuleRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/approval-rules", response_model=ApprovalRuleRead, status_code=201)
def create_approval_rule(
    payload: ApprovalRuleCreate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> ApprovalRuleRead:
    rule = ApprovalService(session).create_rule(payload, actor)
    return ApprovalRuleRead.model_validate(rule)


@router.patch("/approval-rules/{rule_id}", response_model=ApprovalRuleRead)
def update_approval_rule(
    rule_id: int,
    payload: ApprovalRuleUpdate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> ApprovalRuleRead:
    rule = ApprovalService(session).update_rule(rule_id, payload, actor)
    return ApprovalRuleRead.model_validate(rule)


@router.get("/purchase-orders/{purchase_order_id}/approvals", response_model=Page[ApprovalStepRead])
def list_purchase_order_approvals(
    purchase_order_id: int,
    limit: Limit = 20,
    offset: Offset = 0,
    session: Session = Depends(get_db),
) -> Page[ApprovalStepRead]:
    items, total = ApprovalService(session).list_steps(purchase_order_id, limit=limit, offset=offset)
    return Page(
        items=[ApprovalStepRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/purchase-orders/{purchase_order_id}/approvals/{step_id}/approve",
    response_model=ApprovalStepRead,
)
def approve_purchase_order(
    purchase_order_id: int,
    step_id: int,
    payload: ApprovalDecision | None = None,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> ApprovalStepRead:
    comment = None if payload is None else payload.comment
    step = ApprovalService(session).approve(purchase_order_id, step_id, comment, actor)
    return ApprovalStepRead.model_validate(step)


@router.post(
    "/purchase-orders/{purchase_order_id}/approvals/{step_id}/reject",
    response_model=ApprovalStepRead,
)
def reject_purchase_order(
    purchase_order_id: int,
    step_id: int,
    payload: ApprovalRejection,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> ApprovalStepRead:
    step = ApprovalService(session).reject(purchase_order_id, step_id, payload.comment, actor)
    return ApprovalStepRead.model_validate(step)


@router.get("/approvals/pending", response_model=Page[PendingApprovalRead])
def list_pending_approvals(
    limit: Limit = 20,
    offset: Offset = 0,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> Page[PendingApprovalRead]:
    items, total = ApprovalService(session).list_pending(actor, limit=limit, offset=offset)
    return Page(items=items, total=total, limit=limit, offset=offset)
