from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import paginate
from app.employees.models import Employee, EmployeeRole


class EmployeeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, employee_id: int) -> Employee | None:
        return self.session.get(Employee, employee_id)

    def get_by_code(self, employee_code: str) -> Employee | None:
        return self.session.scalar(select(Employee).where(Employee.employee_code == employee_code))

    def get_by_email(self, email: str) -> Employee | None:
        return self.session.scalar(select(Employee).where(Employee.email == email))

    def list(
        self,
        *,
        role: EmployeeRole | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Employee], int]:
        statement = select(Employee)
        if role is not None:
            statement = statement.where(Employee.role == role)
        if is_active is not None:
            statement = statement.where(Employee.is_active == is_active)
        statement = statement.order_by(Employee.id.desc())
        return paginate(self.session, statement, limit=limit, offset=offset)

    def add(self, employee: Employee) -> Employee:
        self.session.add(employee)
        self.session.flush()
        return employee
