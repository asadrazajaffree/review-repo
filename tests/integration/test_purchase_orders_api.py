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


async def test_purchase_order_order_date_range_filter(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    buyer = await create_employee(client, admin_id, employee_code="BUY-4101", email="buyer4101@example.com")
    supplier = await create_supplier(
        client,
        admin_id,
        supplier_code="SUP-4101",
        email="range@example.com",
        name="Range Supply",
    )
    other = await create_supplier(
        client,
        admin_id,
        supplier_code="SUP-4102",
        email="other-range@example.com",
        name="Other Range Supply",
    )

    async def create_on(supplier_id: int, order_date: str) -> dict:
        response = await client.post(
            f"{API}/purchase-orders",
            json={
                "supplier_id": supplier_id,
                "order_date": order_date,
                "lines": [
                    {
                        "item_code": "ITEM-1",
                        "description": "Dated item",
                        "quantity": "1",
                        "unit_price": "10.00",
                        "tax_rate": "0",
                    }
                ],
            },
            headers=auth(buyer["id"]),
        )
        assert response.status_code == 201, response.text
        return response.json()

    early = await create_on(supplier["id"], "2026-12-01")
    middle = await create_on(supplier["id"], "2026-12-08")
    late = await create_on(other["id"], "2026-12-15")

    invalid = await client.get(f"{API}/purchase-orders", params={"from_date": "12-08-2026"})
    assert_error(invalid, 422, "VALIDATION_ERROR")

    reversed_range = await client.get(
        f"{API}/purchase-orders",
        params={"from_date": "2026-12-15", "to_date": "2026-12-01"},
    )
    assert_error(reversed_range, 422, "INVALID_DATE_RANGE")

    from_only = await client.get(f"{API}/purchase-orders", params={"from_date": "2026-12-08"})
    assert from_only.status_code == 200, from_only.text
    from_body = from_only.json()
    assert from_body["total"] == 2
    assert from_body["limit"] == 20
    assert from_body["offset"] == 0
    assert {item["id"] for item in from_body["items"]} == {middle["id"], late["id"]}
    assert {item["order_date"] for item in from_body["items"]} == {"2026-12-08", "2026-12-15"}

    to_only = await client.get(f"{API}/purchase-orders", params={"to_date": "2026-12-08"})
    assert {item["id"] for item in to_only.json()["items"]} == {early["id"], middle["id"]}

    both = await client.get(
        f"{API}/purchase-orders",
        params={"from_date": "2026-12-01", "to_date": "2026-12-08"},
    )
    assert {item["id"] for item in both.json()["items"]} == {early["id"], middle["id"]}

    same_day = await client.get(
        f"{API}/purchase-orders",
        params={"from_date": "2026-12-08", "to_date": "2026-12-08", "supplier_id": supplier["id"], "limit": 1, "offset": 0},
    )
    same_body = same_day.json()
    assert same_day.status_code == 200
    assert same_body["total"] == 1
    assert same_body["limit"] == 1
    assert same_body["offset"] == 0
    assert [item["id"] for item in same_body["items"]] == [middle["id"]]
    assert same_body["items"][0]["order_date"] == "2026-12-08"
    assert set(same_body) == {"items", "total", "limit", "offset"}

    unfiltered = await client.get(f"{API}/purchase-orders")
    assert unfiltered.json()["total"] == 3
    assert {item["id"] for item in unfiltered.json()["items"]} == {early["id"], middle["id"], late["id"]}
