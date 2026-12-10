from typing import Annotated

from fastapi import Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.core.exceptions import UnauthorizedError
from app.employees.models import Employee
from app.employees.repository import EmployeeRepository

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def get_db(request: Request):
    """Yield a request-scoped session and commit when the handler succeeds."""
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise RuntimeError("Database is not initialized.")
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_actor(
    x_actor_id: Annotated[
        int | None,
        Header(
            alias="X-Actor-Id",
            description=(
                "Synthetic employee id for this sample application. "
                "It is not production authentication."
            ),
        ),
    ] = None,
    session: Session = Depends(get_db),
) -> Employee:
    """Resolve the acting employee from the X-Actor-Id header.

    X-Actor-Id is a synthetic identifier for local use and tests.
    It is not production authentication: there is no password, token, or proof
    that the caller is the named employee.
    """
    if x_actor_id is None:
        raise UnauthorizedError(
            "ACTOR_REQUIRED",
            "X-Actor-Id is required. This identifier is not production authentication.",
        )
    employee = EmployeeRepository(session).get(x_actor_id)
    if employee is None:
        raise UnauthorizedError(
            "ACTOR_NOT_FOUND",
            "No employee exists for the supplied X-Actor-Id.",
            {"actor_id": x_actor_id},
        )
    if not employee.is_active:
        raise UnauthorizedError(
            "ACTOR_INACTIVE",
            "The supplied X-Actor-Id is not an active employee.",
            {"actor_id": x_actor_id},
        )
    return employee
