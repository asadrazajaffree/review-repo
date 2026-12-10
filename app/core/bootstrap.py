from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRule
from app.employees.models import Employee, EmployeeRole

DEFAULT_ADMIN_CODE = "EMP-0001"
DEFAULT_ADMIN_NAME = "System Admin"
DEFAULT_ADMIN_EMAIL = "admin@example.com"


def seed_reference_data(session: Session) -> None:
    employee_count = session.scalar(select(func.count()).select_from(Employee))
    if not employee_count:
        session.add(
            Employee(
                employee_code=DEFAULT_ADMIN_CODE,
                name=DEFAULT_ADMIN_NAME,
                email=DEFAULT_ADMIN_EMAIL,
                role=EmployeeRole.ADMIN,
                is_active=True,
            )
        )

    rule_count = session.scalar(select(func.count()).select_from(ApprovalRule))
    if not rule_count:
        session.add_all(
            [
                ApprovalRule(
                    name="Standard",
                    min_amount=Decimal("0.00"),
                    max_amount=Decimal("1000.00"),
                    required_steps=1,
                    is_active=True,
                ),
                ApprovalRule(
                    name="Elevated",
                    min_amount=Decimal("1000.00"),
                    max_amount=Decimal("10000.00"),
                    required_steps=2,
                    is_active=True,
                ),
                ApprovalRule(
                    name="High value",
                    min_amount=Decimal("10000.00"),
                    max_amount=None,
                    required_steps=2,
                    is_active=True,
                ),
            ]
        )
    session.flush()
