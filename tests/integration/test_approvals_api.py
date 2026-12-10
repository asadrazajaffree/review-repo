from decimal import Decimal

from helpers import API, assert_error, auth, create_employee, create_purchase_order, create_supplier


async def _rules(client) -> list[dict]:
    response = await client.get(f"{API}/approval-rules")
    assert response.status_code == 200, response.text
    return response.json()["items"]


async def _deactivate_seed_rules(client, admin_id: int) -> None:
    for rule in await _rules(client):
        response = await client.patch(
            f"{API}/approval-rules/{rule['id']}",
            json={"is_active": False},
            headers=auth(admin_id),
        )
        assert response.status_code == 200, response.text


async def test_two_step_approval_then_reject_and_revise(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    buyer = await create_employee(client, admin_id, employee_code="BUY-5001", email="buyer5001@example.com")
    approver = await create_employee(
        client,
        admin_id,
        employee_code="APR-5001",
        email="approver5001@example.com",
        role="approver",
    )
    second = await create_employee(
        client,
        admin_id,
        employee_code="APR-5002",
        email="approver5002@example.com",
        role="approver",
    )
    supplier = await create_supplier(client, admin_id, supplier_code="SUP-5001", email="supplier5001@example.com")
    denied = await client.post(
        f"{API}/approval-rules",
        json={"name": "Buyer rule", "min_amount": "0.00", "max_amount": "1.00", "required_steps": 1},
        headers=auth(buyer["id"]),
    )
    assert_error(denied, 403, "ADMIN_REQUIRED")

    order = await create_purchase_order(client, buyer["id"], supplier["id"], price="1000.00")
    submitted = await client.post(f"{API}/purchase-orders/{order['id']}/submit", headers=auth(buyer["id"]))
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending_approval"
    steps = (await client.get(f"{API}/purchase-orders/{order['id']}/approvals")).json()["items"]
    assert [step["step_number"] for step in steps] == [1, 2]

    inbox = await client.get(f"{API}/approvals/pending", headers=auth(approver["id"]))
    assert inbox.status_code == 200
    assert inbox.json()["total"] == 1
    assert inbox.json()["items"][0]["step_number"] == 1
    assert Decimal(inbox.json()["items"][0]["grand_total"]) == Decimal("1000.00")
    buyer_inbox = await client.get(f"{API}/approvals/pending", headers=auth(buyer["id"]))
    assert buyer_inbox.json()["total"] == 0

    early = await client.post(
        f"{API}/purchase-orders/{order['id']}/approvals/{steps[1]['id']}/approve",
        json={},
        headers=auth(approver["id"]),
    )
    assert_error(early, 409, "APPROVAL_STEP_OUT_OF_ORDER")

    first = await client.post(
        f"{API}/purchase-orders/{order['id']}/approvals/{steps[0]['id']}/approve",
        json={"comment": "Within policy"},
        headers=auth(approver["id"]),
    )
    assert first.status_code == 200, first.text
    still_pending = await client.get(f"{API}/purchase-orders/{order['id']}")
    assert still_pending.json()["status"] == "pending_approval"

    final = await client.post(
        f"{API}/purchase-orders/{order['id']}/approvals/{steps[1]['id']}/approve",
        json={},
        headers=auth(second["id"]),
    )
    assert final.status_code == 200, final.text
    approved = await client.get(f"{API}/purchase-orders/{order['id']}")
    assert approved.json()["status"] == "approved"
    assert approved.json()["approved_at"] is not None

    rejected_order = await create_purchase_order(client, buyer["id"], supplier["id"], price="1000.00")
    await client.post(f"{API}/purchase-orders/{rejected_order['id']}/submit", headers=auth(buyer["id"]))
    rejected_steps = (await client.get(f"{API}/purchase-orders/{rejected_order['id']}/approvals")).json()["items"]
    rejected = await client.post(
        f"{API}/purchase-orders/{rejected_order['id']}/approvals/{rejected_steps[0]['id']}/reject",
        json={"comment": "  "},
        headers=auth(approver["id"]),
    )
    assert_error(rejected, 422, "VALIDATION_ERROR")
    rejected = await client.post(
        f"{API}/purchase-orders/{rejected_order['id']}/approvals/{rejected_steps[0]['id']}/reject",
        json={"comment": "Price changed"},
        headers=auth(approver["id"]),
    )
    assert rejected.status_code == 200, rejected.text
    assert (await client.get(f"{API}/purchase-orders/{rejected_order['id']}")).json()["status"] == "rejected"
    revised = await client.post(f"{API}/purchase-orders/{rejected_order['id']}/revise", headers=auth(buyer["id"]))
    assert revised.status_code == 200, revised.text
    assert revised.json()["status"] == "draft"
    assert (await client.get(f"{API}/purchase-orders/{rejected_order['id']}/approvals")).json()["total"] == 0
    resubmitted = await client.post(
        f"{API}/purchase-orders/{rejected_order['id']}/submit",
        headers=auth(buyer["id"]),
    )
    assert resubmitted.json()["status"] == "pending_approval"
    assert (await client.get(f"{API}/purchase-orders/{rejected_order['id']}/approvals")).json()["total"] == 2


async def test_configurable_approval_band(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    await _deactivate_seed_rules(client, admin_id)
    created = await client.post(
        f"{API}/approval-rules",
        json={"name": "Single threshold", "min_amount": "0.00", "max_amount": None, "required_steps": 1},
        headers=auth(admin_id),
    )
    assert created.status_code == 201, created.text
    overlap = await client.post(
        f"{API}/approval-rules",
        json={"name": "Also everything", "min_amount": "10.00", "max_amount": None, "required_steps": 2},
        headers=auth(admin_id),
    )
    assert_error(overlap, 409, "APPROVAL_BAND_OVERLAP")

    buyer = await create_employee(client, admin_id, employee_code="BUY-5003", email="buyer5003@example.com")
    approver = await create_employee(
        client,
        admin_id,
        employee_code="APR-5003",
        email="approver5003@example.com",
        role="approver",
    )
    supplier = await create_supplier(client, admin_id, supplier_code="SUP-5003", email="supplier5003@example.com")
    order = await create_purchase_order(client, buyer["id"], supplier["id"], price="25000.00")
    submitted = await client.post(f"{API}/purchase-orders/{order['id']}/submit", headers=auth(buyer["id"]))
    assert submitted.status_code == 200, submitted.text
    steps = (await client.get(f"{API}/purchase-orders/{order['id']}/approvals")).json()
    assert steps["total"] == 1
    approved = await client.post(
        f"{API}/purchase-orders/{order['id']}/approvals/{steps['items'][0]['id']}/approve",
        json={},
        headers=auth(approver["id"]),
    )
    assert approved.status_code == 200, approved.text
    assert (await client.get(f"{API}/purchase-orders/{order['id']}")).json()["status"] == "approved"


async def test_cancel_pending_order(client, admin_actor) -> None:
    admin_id = admin_actor["id"]
    buyer = await create_employee(client, admin_id, employee_code="BUY-5004", email="buyer5004@example.com")
    supplier = await create_supplier(client, admin_id, supplier_code="SUP-5004", email="supplier5004@example.com")
    order = await create_purchase_order(client, buyer["id"], supplier["id"], price="1500.00")
    await client.post(f"{API}/purchase-orders/{order['id']}/submit", headers=auth(buyer["id"]))
    cancelled = await client.post(f"{API}/purchase-orders/{order['id']}/cancel", headers=auth(buyer["id"]))
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    statuses = [
        step["status"]
        for step in (await client.get(f"{API}/purchase-orders/{order['id']}/approvals")).json()["items"]
    ]
    assert statuses == ["skipped", "skipped"]
