# ERP

Small ERP API for employees, suppliers, purchase orders, and purchase-order approvals.

## Actor header

Writes, and the pending-approval inbox, require the `X-Actor-Id` header. Its value is the numeric id of an active employee.

**`X-Actor-Id` is a synthetic actor identifier for local use and tests. It is not production authentication.** There is no password, token, session, or proof that the caller is that employee. Anyone who can reach the API can read records and can act as any active employee by sending that employee's id. Do not expose this service as an authenticated production system.

A fresh database seeds an active admin employee:

- code: `EMP-0001`
- name: System Admin
- email: `admin@example.com`
- role: `admin`

`GET /api/v1/employees` returns the id to send as `X-Actor-Id`.

Startup also seeds three active approval bands. Amounts are inclusive of the minimum and exclusive of the maximum. A missing maximum means no upper bound.

| Name | Band | Steps |
| --- | --- | --- |
| Standard | 0.00–1000.00 | 1 |
| Elevated | 1000.00–10000.00 | 2 |
| High value | 10000.00 and above | 2 |

Admins can change these rules through `/api/v1/approval-rules`.

## Run

Python 3.12 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

The SQLite file `erp.db` is created in the working directory. Override it with `ERP_DATABASE_URL`.

Interactive docs are at `http://127.0.0.1:8000/docs`. `GET /health` returns `{"status": "ok"}`.

## Tests

```powershell
pytest
```

## API

All routes below are under `/api/v1` except `/health`. List routes accept `limit` (1–100, default 20) and `offset`.

Errors use one JSON shape:

```json
{"error": {"code": "PURCHASE_ORDER_NOT_EDITABLE", "message": "Only draft purchase orders can be changed.", "details": {}}}
```

| Method | Path |
| --- | --- |
| POST, GET | `/employees`, `/employees/{id}` |
| PATCH | `/employees/{id}` |
| POST, GET | `/suppliers`, `/suppliers/{id}` |
| PATCH | `/suppliers/{id}` |
| POST | `/suppliers/{id}/activate`, `/deactivate`, `/block` |
| GET, POST | `/approval-rules` |
| PATCH | `/approval-rules/{id}` |
| POST, GET | `/purchase-orders`, `/purchase-orders/{id}` |
| PATCH | `/purchase-orders/{id}` |
| POST, PATCH, DELETE | `/purchase-orders/{id}/lines` and `/lines/{line_id}` |
| POST | `/purchase-orders/{id}/submit`, `/cancel`, `/revise` |
| GET | `/purchase-orders/{id}/approvals` |
| POST | `/purchase-orders/{id}/approvals/{step_id}/approve`, `/reject` |
| GET | `/approvals/pending` |

Purchase orders move `draft` → `pending_approval` → `approved`. A rejection returns the order to a revisable `rejected` state. `draft` and `pending_approval` can be cancelled. Only drafts can be edited. Money is calculated with `Decimal` and stored without binary-float rounding. Timestamps are UTC.
