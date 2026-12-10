from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, reject_cleared_fields
from app.purchase_orders.repository import PurchaseOrderRepository
from app.suppliers.models import Supplier, SupplierStatus
from app.suppliers.repository import SupplierRepository
from app.suppliers.schemas import SupplierCreate, SupplierUpdate


class SupplierService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.suppliers = SupplierRepository(session)
        self.orders = PurchaseOrderRepository(session)

    def create(self, data: SupplierCreate) -> Supplier:
        if self.suppliers.get_by_code(data.supplier_code) is not None:
            raise ConflictError(
                "DUPLICATE_SUPPLIER_CODE",
                "A supplier with this code already exists.",
                {"supplier_code": data.supplier_code},
            )
        supplier = Supplier(
            supplier_code=data.supplier_code,
            name=data.name,
            email=str(data.email),
            phone=data.phone,
            address=data.address,
            tax_id=data.tax_id,
            payment_terms_days=data.payment_terms_days,
            currency=data.currency,
            status=SupplierStatus.ACTIVE,
        )
        return self.suppliers.add(supplier)

    def get(self, supplier_id: int) -> Supplier:
        supplier = self.suppliers.get(supplier_id)
        if supplier is None:
            raise NotFoundError("SUPPLIER_NOT_FOUND", "Supplier was not found.", {"id": supplier_id})
        return supplier

    def list(
        self,
        *,
        status: SupplierStatus | None,
        q: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Supplier], int]:
        return self.suppliers.list(status=status, q=q, limit=limit, offset=offset)

    def update(self, supplier_id: int, data: SupplierUpdate) -> Supplier:
        supplier = self.get(supplier_id)
        changes = data.model_dump(exclude_unset=True)
        reject_cleared_fields(
            changes,
            ("name", "email", "payment_terms_days", "currency"),
            "INVALID_SUPPLIER",
        )
        if "email" in changes and changes["email"] is not None:
            changes["email"] = str(changes["email"])
        for field, value in changes.items():
            setattr(supplier, field, value)
        self.session.flush()
        return supplier

    def activate(self, supplier_id: int) -> Supplier:
        supplier = self.get(supplier_id)
        if supplier.status != SupplierStatus.INACTIVE:
            raise ConflictError(
                "INVALID_SUPPLIER_STATUS_TRANSITION",
                "Only an inactive supplier can be activated.",
                {"status": supplier.status.value},
            )
        supplier.status = SupplierStatus.ACTIVE
        self.session.flush()
        return supplier

    def deactivate(self, supplier_id: int) -> Supplier:
        supplier = self.get(supplier_id)
        if supplier.status != SupplierStatus.ACTIVE:
            raise ConflictError(
                "INVALID_SUPPLIER_STATUS_TRANSITION",
                "Only an active supplier can be deactivated.",
                {"status": supplier.status.value},
            )
        self._ensure_no_open_orders(supplier)
        supplier.status = SupplierStatus.INACTIVE
        self.session.flush()
        return supplier

    def block(self, supplier_id: int) -> Supplier:
        supplier = self.get(supplier_id)
        if supplier.status == SupplierStatus.BLOCKED:
            raise ConflictError(
                "INVALID_SUPPLIER_STATUS_TRANSITION",
                "Supplier is already blocked.",
                {"status": supplier.status.value},
            )
        self._ensure_no_open_orders(supplier)
        supplier.status = SupplierStatus.BLOCKED
        self.session.flush()
        return supplier

    def _ensure_no_open_orders(self, supplier: Supplier) -> None:
        if self.orders.has_open_for_supplier(supplier.id):
            raise ConflictError(
                "SUPPLIER_HAS_OPEN_ORDERS",
                "Supplier has purchase orders that are pending approval or approved.",
                {"supplier_id": supplier.id},
            )
