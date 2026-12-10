from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import Limit, Offset, get_actor, get_db
from app.core.schemas import Page
from app.employees.models import EmployeeRole
from app.employees.schemas import EmployeeCreate, EmployeeRead, EmployeeUpdate
from app.employees.service import EmployeeService

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.post("", response_model=EmployeeRead, status_code=201, dependencies=[Depends(get_actor)])
def create_employee(payload: EmployeeCreate, session: Session = Depends(get_db)) -> EmployeeRead:
    employee = EmployeeService(session).create(payload)
    return EmployeeRead.model_validate(employee)


@router.get("", response_model=Page[EmployeeRead])
def list_employees(
    role: EmployeeRole | None = None,
    is_active: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
    session: Session = Depends(get_db),
) -> Page[EmployeeRead]:
    items, total = EmployeeService(session).list(
        role=role,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[EmployeeRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{employee_id}", response_model=EmployeeRead)
def get_employee(employee_id: int, session: Session = Depends(get_db)) -> EmployeeRead:
    employee = EmployeeService(session).get(employee_id)
    return EmployeeRead.model_validate(employee)


@router.patch("/{employee_id}", response_model=EmployeeRead, dependencies=[Depends(get_actor)])
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    session: Session = Depends(get_db),
) -> EmployeeRead:
    employee = EmployeeService(session).update(employee_id, payload)
    return EmployeeRead.model_validate(employee)
