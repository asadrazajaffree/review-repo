from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.employees.models import Employee, EmployeeRole
from app.employees.schemas import EmployeeCreate
from app.employees.service import EmployeeService
from app.purchase_orders.schemas import PurchaseOrderCreate, PurchaseOrderLineCreate
from app.purchase_orders.service import PurchaseOrderService
from app.suppliers.models import Supplier, SupplierStatus
from app.suppliers.schemas import SupplierCreate
from app.suppliers.service import SupplierService


def make_employee(
    db: Session,
    *,
    code: str,
    role: EmployeeRole,
    name: str | None = None,
    email: str | None = None,
) -> Employee:
    employee = EmployeeService(db).create(
        EmployeeCreate(
            employee_code=code,
            name=name or code,
            email=email or f"{code.lower()}@example.com",
            role=role,
        )
    )
    db.commit()
    return employee


def make_supplier(
    db: Session,
    *,
    code: str = "SUP-0001",
    name: str = "Northwind Supply",
    currency: str = "USD",
    status: SupplierStatus = SupplierStatus.ACTIVE,
) -> Supplier:
    service = SupplierService(db)
    supplier = service.create(
        SupplierCreate(
            supplier_code=code,
            name=name,
            email=f"{code.lower()}@example.com",
            payment_terms_days=30,
            currency=currency,
        )
    )
    if status == SupplierStatus.INACTIVE:
        supplier = service.deactivate(supplier.id)
    elif status == SupplierStatus.BLOCKED:
        supplier = service.block(supplier.id)
    db.commit()
    return supplier


def make_order(
    db: Session,
    supplier: Supplier,
    buyer: Employee,
    *,
    price: str = "10.00",
    quantity: str = "1",
    tax_rate: str = "0",
    order_date: date | None = None,
):
    order = PurchaseOrderService(db).create(
        PurchaseOrderCreate(
            supplier_id=supplier.id,
            order_date=order_date or date(2026, 12, 8),
            lines=[
                PurchaseOrderLineCreate(
                    item_code="ITEM-1",
                    description="Standard item",
                    quantity=Decimal(quantity),
                    unit_price=Decimal(price),
                    tax_rate=Decimal(tax_rate),
                )
            ],
        ),
        buyer,
    )
    db.commit()
    return order
