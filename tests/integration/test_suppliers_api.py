from decimal import Decimal

from helpers import API, assert_error, auth, create_employee, create_purchase_order, create_supplier


async def test_supplier_crud_search_and_pagination(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    first = await create_supplier(client, admin_id, supplier_code="sup-0101", name="Harbor Components")
    assert first["supplier_code"] == "SUP-0101"
    assert first["status"] == "active"
    await create_supplier(client, admin_id, supplier_code="SUP-0102", name="Inland Parts", email="inland@example.com")
    await create_supplier(client, admin_id, supplier_code="SUP-0103", name="Harbor Fasteners", email="fasteners@example.com")

    duplicate = await client.post(
        f"{API}/suppliers",
        json={
            "supplier_code": "SUP-0101",
            "name": "Copy",
            "email": "copy@example.com",
            "payment_terms_days": 5,
            "currency": "USD",
        },
        headers=auth(admin_id),
    )
    assert_error(duplicate, 409, "DUPLICATE_SUPPLIER_CODE")

    invalid_code = await client.post(
        f"{API}/suppliers",
        json={
            "supplier_code": "ACME",
            "name": "Acme",
            "email": "acme@example.com",
            "payment_terms_days": 5,
            "currency": "USD",
        },
        headers=auth(admin_id),
    )
    assert_error(invalid_code, 422, "VALIDATION_ERROR")

    fetched = await client.get(f"{API}/suppliers/{first['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Harbor Components"

    found = await client.get(f"{API}/suppliers", params={"q": "harbor"})
    assert found.status_code == 200
    assert found.json()["total"] == 2

    page = await client.get(f"{API}/suppliers", params={"limit": 2, "offset": 0})
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 2

    patched = await client.patch(
        f"{API}/suppliers/{first['id']}",
        json={"phone": None, "currency": "eur"},
        headers=auth(admin_id),
    )
    assert patched.status_code == 200
    assert patched.json()["phone"] is None
    assert patched.json()["currency"] == "EUR"

    deactivated = await client.post(f"{API}/suppliers/{first['id']}/deactivate", headers=auth(admin_id))
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "inactive"
    activated = await client.post(f"{API}/suppliers/{first['id']}/activate", headers=auth(admin_id))
    assert activated.json()["status"] == "active"


async def test_open_purchase_order_prevents_deactivation(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    buyer = await create_employee(client, admin_id, employee_code="BUY-3001", email="buyer3001@example.com")
    approver = await create_employee(
        client,
        admin_id,
        employee_code="APR-3001",
        email="approver3001@example.com",
        role="approver",
    )
    supplier = await create_supplier(client, admin_id, supplier_code="SUP-3001", email="supplier3001@example.com")
    order = await create_purchase_order(client, buyer["id"], supplier["id"], price="25.00")
    submitted = await client.post(f"{API}/purchase-orders/{order['id']}/submit", headers=auth(buyer["id"]))
    assert submitted.status_code == 200, submitted.text

    blocked = await client.post(f"{API}/suppliers/{supplier['id']}/deactivate", headers=auth(admin_id))
    assert_error(blocked, 409, "SUPPLIER_HAS_OPEN_ORDERS")

    steps = await client.get(f"{API}/purchase-orders/{order['id']}/approvals")
    step_id = steps.json()["items"][0]["id"]
    rejected = await client.post(
        f"{API}/purchase-orders/{order['id']}/approvals/{step_id}/reject",
        json={"comment": "Stop this order"},
        headers=auth(approver["id"]),
    )
    assert rejected.status_code == 200, rejected.text
    deactivated = await client.post(f"{API}/suppliers/{supplier['id']}/deactivate", headers=auth(admin_id))
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "inactive"
    assert Decimal(submitted.json()["grand_total"]) == Decimal("25.00")
