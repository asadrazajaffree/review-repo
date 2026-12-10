API = "/api/v1"


def auth(actor_id: int) -> dict[str, str]:
    return {"X-Actor-Id": str(actor_id)}


def assert_error(response, status_code: int, code: str) -> dict:
    assert response.status_code == status_code, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert isinstance(body["error"]["details"], dict)
    return body


async def create_employee(client, actor_id: int, **overrides) -> dict:
    payload = {
        "employee_code": "EMP-1001",
        "name": "Test Employee",
        "email": "test.employee@example.com",
        "role": "buyer",
    }
    payload.update(overrides)
    response = await client.post(f"{API}/employees", json=payload, headers=auth(actor_id))
    assert response.status_code == 201, response.text
    return response.json()


async def create_supplier(client, actor_id: int, **overrides) -> dict:
    payload = {
        "supplier_code": "SUP-0001",
        "name": "Northwind Supply",
        "email": "northwind@example.com",
        "phone": "555-0100",
        "address": "1 Harbor Road",
        "tax_id": "TAX-1",
        "payment_terms_days": 30,
        "currency": "USD",
    }
    payload.update(overrides)
    response = await client.post(f"{API}/suppliers", json=payload, headers=auth(actor_id))
    assert response.status_code == 201, response.text
    return response.json()


async def create_purchase_order(
    client,
    actor_id: int,
    supplier_id: int,
    *,
    price: str = "10.00",
    quantity: str = "1",
    tax_rate: str = "0",
    lines: list | None = None,
) -> dict:
    payload = {
        "supplier_id": supplier_id,
        "order_date": "2026-12-08",
        "lines": lines
        if lines is not None
        else [
            {
                "item_code": "ITEM-1",
                "description": "Standard item",
                "quantity": quantity,
                "unit_price": price,
                "tax_rate": tax_rate,
            }
        ],
    }
    response = await client.post(f"{API}/purchase-orders", json=payload, headers=auth(actor_id))
    assert response.status_code == 201, response.text
    return response.json()
