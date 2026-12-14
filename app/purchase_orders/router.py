from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import Limit, Offset, get_actor, get_db
from app.core.schemas import Page
from app.employees.models import Employee
from app.purchase_orders.models import PurchaseOrderStatus
from app.purchase_orders.schemas import (
    PurchaseOrderCreate,
    PurchaseOrderDetail,
    PurchaseOrderLineCreate,
    PurchaseOrderLineUpdate,
    PurchaseOrderRead,
    PurchaseOrderUpdate,
)
from app.purchase_orders.service import PurchaseOrderService

router = APIRouter(prefix="/purchase-orders", tags=["Purchase Orders"])


def _detail(purchase_order) -> PurchaseOrderDetail:
    return PurchaseOrderDetail.model_validate(purchase_order)


@router.post("", response_model=PurchaseOrderDetail, status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).create(payload, actor))


@router.get("", response_model=Page[PurchaseOrderRead])
def list_purchase_orders(
    status: PurchaseOrderStatus | None = None,
    supplier_id: int | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
    session: Session = Depends(get_db),
) -> Page[PurchaseOrderRead]:
    items, total = PurchaseOrderService(session).list(
        status=status,
        supplier_id=supplier_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[PurchaseOrderRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{purchase_order_id}", response_model=PurchaseOrderDetail)
def get_purchase_order(purchase_order_id: int, session: Session = Depends(get_db)) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).get(purchase_order_id))


@router.patch("/{purchase_order_id}", response_model=PurchaseOrderDetail)
def update_purchase_order(
    purchase_order_id: int,
    payload: PurchaseOrderUpdate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).update(purchase_order_id, payload, actor))


@router.post("/{purchase_order_id}/lines", response_model=PurchaseOrderDetail)
def add_purchase_order_line(
    purchase_order_id: int,
    payload: PurchaseOrderLineCreate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).add_line(purchase_order_id, payload, actor))


@router.patch("/{purchase_order_id}/lines/{line_id}", response_model=PurchaseOrderDetail)
def update_purchase_order_line(
    purchase_order_id: int,
    line_id: int,
    payload: PurchaseOrderLineUpdate,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).update_line(purchase_order_id, line_id, payload, actor))


@router.delete("/{purchase_order_id}/lines/{line_id}", response_model=PurchaseOrderDetail)
def delete_purchase_order_line(
    purchase_order_id: int,
    line_id: int,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).delete_line(purchase_order_id, line_id, actor))


@router.post("/{purchase_order_id}/submit", response_model=PurchaseOrderDetail)
def submit_purchase_order(
    purchase_order_id: int,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).submit(purchase_order_id, actor))


@router.post("/{purchase_order_id}/cancel", response_model=PurchaseOrderDetail)
def cancel_purchase_order(
    purchase_order_id: int,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).cancel(purchase_order_id, actor))


@router.post("/{purchase_order_id}/revise", response_model=PurchaseOrderDetail)
def revise_purchase_order(
    purchase_order_id: int,
    actor: Employee = Depends(get_actor),
    session: Session = Depends(get_db),
) -> PurchaseOrderDetail:
    return _detail(PurchaseOrderService(session).revise(purchase_order_id, actor))
