from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.approvals.router import router as approvals_router
from app.core.bootstrap import seed_reference_data
from app.core.config import get_settings
from app.core.database import create_session_factory, init_database
from app.core.error_handlers import register_exception_handlers
from app.employees.router import router as employees_router
from app.purchase_orders.router import router as purchase_orders_router
from app.suppliers.router import router as suppliers_router

DESCRIPTION = (
    "Sample ERP API for employees, suppliers, purchase orders, and amount-band approvals. "
    "Send the X-Actor-Id header with the numeric id of an active employee on every write. "
    "X-Actor-Id is a synthetic actor identifier for local use and tests. "
    "It is not production authentication."
)


def create_app(database_url: str | None = None) -> FastAPI:
    settings = get_settings()
    url = settings.database_url if database_url is None else database_url

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine, session_factory = create_session_factory(url)
        init_database(engine)
        app.state.engine = engine
        app.state.session_factory = session_factory
        session = session_factory()
        try:
            seed_reference_data(session)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="ERP", summary="Suppliers, purchase orders, and approvals.", description=DESCRIPTION, lifespan=lifespan)
    register_exception_handlers(app)
    prefix = settings.api_prefix
    app.include_router(employees_router, prefix=prefix)
    app.include_router(suppliers_router, prefix=prefix)
    app.include_router(purchase_orders_router, prefix=prefix)
    app.include_router(approvals_router, prefix=prefix)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
