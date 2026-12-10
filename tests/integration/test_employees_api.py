from datetime import datetime, timedelta

from helpers import API, assert_error, auth, create_employee


async def test_health(client) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_actor_header_and_employee_crud(client, admin_actor) -> None:
    missing = await client.post(
        f"{API}/employees",
        json={
            "employee_code": "EMP-2001",
            "name": "No Actor",
            "email": "no.actor@example.com",
            "role": "buyer",
        },
    )
    assert_error(missing, 401, "ACTOR_REQUIRED")

    unknown = await client.post(
        f"{API}/suppliers",
        json={
            "supplier_code": "SUP-2001",
            "name": "Missing",
            "email": "missing@example.com",
            "payment_terms_days": 10,
            "currency": "USD",
        },
        headers=auth(999999),
    )
    assert_error(unknown, 401, "ACTOR_NOT_FOUND")

    malformed = await client.get(f"{API}/approvals/pending", headers={"X-Actor-Id": "abc"})
    assert_error(malformed, 422, "VALIDATION_ERROR")

    created = await create_employee(
        client,
        admin_actor["id"],
        employee_code="emp-2002",
        email="Buyer.Two@example.com",
    )
    assert created["employee_code"] == "EMP-2002"
    assert created["email"] == "buyer.two@example.com"
    created_at = datetime.fromisoformat(created["created_at"])
    assert created_at.utcoffset() == timedelta(0)

    duplicate = await client.post(
        f"{API}/employees",
        json={
            "employee_code": "EMP-2002",
            "name": "Duplicate",
            "email": "other.person@example.com",
            "role": "approver",
        },
        headers=auth(admin_actor["id"]),
    )
    assert_error(duplicate, 409, "DUPLICATE_EMPLOYEE_CODE")

    missing_employee = await client.get(f"{API}/employees/999999")
    assert_error(missing_employee, 404, "EMPLOYEE_NOT_FOUND")

    renamed = await client.patch(
        f"{API}/employees/{created['id']}",
        json={"name": "Buyer Two"},
        headers=auth(admin_actor["id"]),
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Buyer Two"
    assert renamed.json()["employee_code"] == "EMP-2002"

    inactive = await client.patch(
        f"{API}/employees/{created['id']}",
        json={"is_active": False},
        headers=auth(admin_actor["id"]),
    )
    assert inactive.status_code == 200
    denied = await client.post(
        f"{API}/employees",
        json={
            "employee_code": "EMP-2003",
            "name": "Blocked",
            "email": "blocked@example.com",
            "role": "buyer",
        },
        headers=auth(created["id"]),
    )
    assert_error(denied, 401, "ACTOR_INACTIVE")

    invalid = await client.post(
        f"{API}/employees",
        json={"employee_code": "EMP-2004", "name": "Bad", "email": "not-an-email", "role": "buyer"},
        headers=auth(admin_actor["id"]),
    )
    assert_error(invalid, 422, "VALIDATION_ERROR")
