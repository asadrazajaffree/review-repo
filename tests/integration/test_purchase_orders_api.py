from decimal import Decimal

from helpers import API, assert_error, auth, create_employee, create_purchase_order, create_supplier


async def test_purchase_order_edits_and_validation(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    buyer = await create_employee(client, admin_id, employee_code="BUY-4001", email="buyer4001@example.com")
    other = await create_employee(
        client,
        admin_id,
        employee_code="BUY-4002",
        email="buyer4002@example.com",
        role="buyer",
    )
    approver = await create_employee(
        client,
        admin_id,
        employee_code="APR-4001",
        email="approver4001@example.com",
        role="approver",
    )
    euro = await create_supplier(
        client,
        admin_id,
        supplier_code="SUP-4001",
        email="euro@example.com",
        currency="EUR",
    )
    usd = await create_supplier(
        client,
        admin_id,
        supplier_code="SUP-4002",
        email="usd@example.com",
        currency="USD",
        name="Dollar Supply",
    )

    denied = await client.post(
        f"{API}/purchase-orders",
        json={"supplier_id": euro["id"], "order_date": "2026-12-08", "lines": []},
        headers=auth(approver["id"]),
    )
    assert_error(denied, 403, "BUYER_ROLE_REQUIRED")

    bad_quantity = await client.post(
        f"{API}/purchase-orders",
        json={
            "supplier_id": euro["id"],
            "order_date": "2026-12-08",
            "lines": [
                {
                    "item_code": "ITEM-1",
                    "description": "Bad",
                    "quantity": "0",
                    "unit_price": "10.00",
                    "tax_rate": "0",
                }
            ],
        },
        headers=auth(buyer["id"]),
    )
    assert_error(bad_quantity, 422, "VALIDATION_ERROR")

    bad_date = await client.post(
        f"{API}/purchase-orders",
        json={
            "supplier_id": euro["id"],
            "order_date": "2026-12-08",
            "expected_delivery_date": "2026-12-01",
            "lines": [],
        },
        headers=auth(buyer["id"]),
    )
    assert_error(bad_date, 422, "INVALID_DELIVERY_DATE")

    missing = await client.get(f"{API}/purchase-orders/999999")
    assert_error(missing, 404, "PURCHASE_ORDER_NOT_FOUND")

    order = await create_purchase_order(client, buyer["id"], euro["id"], price="0.10")
    assert order["currency"] == "EUR"
    assert order["po_number"] == "PO-2026-0001"
    assert Decimal(order["grand_total"]) == Decimal("0.10")
    assert order["lines"][0]["line_number"] == 1

    foreign = await client.patch(
        f"{API}/purchase-orders/{order['id']}",
        json={"notes": "not mine"},
        headers=auth(other["id"]),
    )
    assert_error(foreign, 403, "PURCHASE_ORDER_OWNER_REQUIRED")

    moved = await client.patch(
        f"{API}/purchase-orders/{order['id']}",
        json={"supplier_id": usd["id"], "notes": "switch currency"},
        headers=auth(buyer["id"]),
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["currency"] == "USD"
    assert moved.json()["po_number"] == order["po_number"]

    added = await client.post(
        f"{API}/purchase-orders/{order['id']}/lines",
        json={
            "item_code": "ITEM-2",
            "description": "Second line",
            "quantity": "2",
            "unit_price": "5.00",
            "tax_rate": "0",
        },
        headers=auth(buyer["id"]),
    )
    assert added.status_code == 200, added.text
    assert Decimal(added.json()["grand_total"]) == Decimal("10.10")
    second_line = added.json()["lines"][1]
    changed = await client.patch(
        f"{API}/purchase-orders/{order['id']}/lines/{second_line['id']}",
        json={"quantity": "1"},
        headers=auth(buyer["id"]),
    )
    assert Decimal(changed.json()["grand_total"]) == Decimal("5.10")
    removed = await client.delete(
        f"{API}/purchase-orders/{order['id']}/lines/{second_line['id']}",
        headers=auth(buyer["id"]),
    )
    assert removed.status_code == 200, removed.text
    assert Decimal(removed.json()["grand_total"]) == Decimal("0.10")
    assert [line["line_number"] for line in removed.json()["lines"]] == [1]

    listed = await client.get(f"{API}/purchase-orders", params={"supplier_id": usd["id"]})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    empty = await client.post(
        f"{API}/purchase-orders",
        json={"supplier_id": usd["id"], "order_date": "2026-12-08", "lines": []},
        headers=auth(buyer["id"]),
    )
    assert empty.status_code == 201, empty.text
    empty_submit = await client.post(f"{API}/purchase-orders/{empty.json()['id']}/submit", headers=auth(buyer["id"]))
    assert_error(empty_submit, 409, "PURCHASE_ORDER_EMPTY")

    cancelled = await client.post(f"{API}/purchase-orders/{order['id']}/cancel", headers=auth(buyer["id"]))
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
