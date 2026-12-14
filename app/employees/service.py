from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, reject_cleared_fields
from app.employees.models import Employee, EmployeeRole
from app.employees.repository import EmployeeRepository
from app.employees.schemas import EmployeeCreate, EmployeeUpdate
from app.notifications.models import Notification, NotificationKind, NotificationStatus
from app.notifications.repository import NotificationRepository


class EmployeeService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.employees = EmployeeRepository(session)
        self.notifications = NotificationRepository(session)

    def create(self, data: EmployeeCreate) -> Employee:
        self._ensure_code_available(data.employee_code)
        self._ensure_email_available(str(data.email))
        employee = Employee(
            employee_code=data.employee_code,
            name=data.name,
            email=str(data.email),
            role=data.role,
            is_active=True,
        )
        employee = self.employees.add(employee)
        self.notifications.add(
            Notification(
                employee_id=employee.id,
                kind=NotificationKind.WELCOME_EMAIL,
                recipient_email=employee.email,
                status=NotificationStatus.QUEUED,
            )
        )
        return employee

    def get(self, employee_id: int) -> Employee:
        employee = self.employees.get(employee_id)
        if employee is None:
            raise NotFoundError("EMPLOYEE_NOT_FOUND", "Employee was not found.", {"id": employee_id})
        return employee

    def list(
        self,
        *,
        role: EmployeeRole | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Employee], int]:
        return self.employees.list(role=role, is_active=is_active, limit=limit, offset=offset)

    def update(self, employee_id: int, data: EmployeeUpdate) -> Employee:
        employee = self.get(employee_id)
        changes = data.model_dump(exclude_unset=True)
        reject_cleared_fields(changes, ("name", "email", "role", "is_active"), "INVALID_EMPLOYEE")
        if "email" in changes:
            changes["email"] = str(changes["email"])
            self._ensure_email_available(changes["email"], exclude_id=employee.id)
        for field, value in changes.items():
            setattr(employee, field, value)
        self.session.flush()
        return employee

    def _ensure_code_available(self, employee_code: str) -> None:
        if self.employees.get_by_code(employee_code) is not None:
            raise ConflictError(
                "DUPLICATE_EMPLOYEE_CODE",
                "An employee with this code already exists.",
                {"employee_code": employee_code},
            )

    def _ensure_email_available(self, email: str, exclude_id: int | None = None) -> None:
        existing = self.employees.get_by_email(email)
        if existing is not None and existing.id != exclude_id:
            raise ConflictError(
                "DUPLICATE_EMPLOYEE_EMAIL",
                "An employee with this email already exists.",
                {"email": email},
            )
