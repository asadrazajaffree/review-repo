from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.bootstrap import seed_reference_data
from app.core.database import create_session_factory, init_database
from app.employees.models import Employee
from app.main import create_app


@pytest.fixture
def db() -> Session:
    engine, factory = create_session_factory("sqlite:///:memory:", shared_memory=True)
    init_database(engine)
    session = factory()
    seed_reference_data(session)
    session.commit()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def admin(db: Session) -> Employee:
    employee = db.scalar(select(Employee).where(Employee.employee_code == "EMP-0001"))
    assert employee is not None
    return employee


@pytest.fixture
async def client(tmp_path) -> AsyncIterator[AsyncClient]:
    database_path = tmp_path / "erp.db"
    application = create_app(f"sqlite:///{database_path.as_posix()}")
    async with application.router.lifespan_context(application):
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url="http://test") as async_client:
            yield async_client


@pytest.fixture
async def admin_actor(client: AsyncClient) -> dict:
    response = await client.get("/api/v1/employees")
    assert response.status_code == 200, response.text
    for item in response.json()["items"]:
        if item["employee_code"] == "EMP-0001":
            return item
    raise AssertionError("Seeded admin employee was not found.")
