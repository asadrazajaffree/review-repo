from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import Limit, Offset, get_actor, get_db
from app.core.schemas import Page
from app.suppliers.models import SupplierStatus
from app.suppliers.schemas import SupplierCreate, SupplierRead, SupplierUpdate
from app.suppliers.service import SupplierService

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.post("", response_model=SupplierRead, status_code=201, dependencies=[Depends(get_actor)])
def create_supplier(payload: SupplierCreate, session: Session = Depends(get_db)) -> SupplierRead:
    supplier = SupplierService(session).create(payload)
    return SupplierRead.model_validate(supplier)


@router.get("", response_model=Page[SupplierRead])
def list_suppliers(
    status: SupplierStatus | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: Limit = 20,
    offset: Offset = 0,
    session: Session = Depends(get_db),
) -> Page[SupplierRead]:
    items, total = SupplierService(session).list(status=status, q=q, limit=limit, offset=offset)
    return Page(
        items=[SupplierRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{supplier_id}", response_model=SupplierRead)
def get_supplier(supplier_id: int, session: Session = Depends(get_db)) -> SupplierRead:
    supplier = SupplierService(session).get(supplier_id)
    return SupplierRead.model_validate(supplier)


@router.patch("/{supplier_id}", response_model=SupplierRead, dependencies=[Depends(get_actor)])
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    session: Session = Depends(get_db),
) -> SupplierRead:
    supplier = SupplierService(session).update(supplier_id, payload)
    return SupplierRead.model_validate(supplier)


@router.post("/{supplier_id}/activate", response_model=SupplierRead, dependencies=[Depends(get_actor)])
def activate_supplier(supplier_id: int, session: Session = Depends(get_db)) -> SupplierRead:
    supplier = SupplierService(session).activate(supplier_id)
    return SupplierRead.model_validate(supplier)


@router.post("/{supplier_id}/deactivate", response_model=SupplierRead, dependencies=[Depends(get_actor)])
def deactivate_supplier(supplier_id: int, session: Session = Depends(get_db)) -> SupplierRead:
    supplier = SupplierService(session).deactivate(supplier_id)
    return SupplierRead.model_validate(supplier)


@router.post("/{supplier_id}/block", response_model=SupplierRead, dependencies=[Depends(get_actor)])
def block_supplier(supplier_id: int, session: Session = Depends(get_db)) -> SupplierRead:
    supplier = SupplierService(session).block(supplier_id)
    return SupplierRead.model_validate(supplier)
