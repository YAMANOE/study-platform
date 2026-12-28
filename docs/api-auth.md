# Auth API contract (S01 identity)

Status: built. Each endpoint and each error `code` below was exercised with curl or an automated test on 2026-12-29 against local PostgreSQL and Redis.

Base URL in development: `http://localhost:8000`. All API paths start with `/api/v1`.
Same-origin is assumed in the browser (the web server proxies `/api` to the API). Send cookies on every call (`credentials: "include"`).

## Cookies and CSRF

`POST /api/v1/auth/login` sets two cookies:

| Cookie | HttpOnly | Use |
|---|---|---|
| `session_id` | yes | the session. JavaScript never sees it. |
| `csrf_token` | no | same value as `csrf_token` in the login response body |

Every `POST`, `PATCH`, `PUT`, `DELETE` made while signed in must send the header `X-CSRF-Token: <csrf_token>`.
Login and register do not need it. Cookies are `Secure` unless `SESSION_SECURE_COOKIES=false` (needed for plain http in development).

## Operation id (header `Idempotency-Key`)

`POST /api/v1/students/` and `POST /api/v1/students/me/devices` require `Idempotency-Key: <UUID>`.
Create the UUID once per user action (`crypto.randomUUID()`), and send the SAME value when retrying that action.

- Same id + same body: the stored first response comes back, with the header `Idempotency-Replayed: true`. Nothing is done twice.
- Same id + different body: `409` with code `operation_id_conflict`.
- A request that was refused (4xx) stores nothing. Fix the input and send it with a new id.

## Errors

`{"detail": "<English sentence>", "code": "<stable code>", "support_id": "<8 chars>"}`

`code` is present on the errors listed below by code. Errors from the base framework have `detail` and sometimes `support_id`, without `code`; use the HTTP status there.
Do not show `detail` to students: map `code` or the status to an Arabic text.

Every response carries `X-Trace-Id`, the id to quote when reporting a problem.

## Endpoints

### Register: `POST /api/v1/students/`
Headers: `Content-Type: application/json`, `Idempotency-Key`.

```json
{"username": "ahmad_11", "password": "Passw0rd!x", "family_phone": "+962790000000"}
```
- `username`: 2 to 32 characters, only `a-z`, `0-9`, `_`. Lower-case the input before sending.
- `password`: at least 8 characters with an upper-case letter, a lower-case letter, a digit and a symbol (the base's default, set by `PASSWORD_*` variables).
- `family_phone`: optional, may be left out or null. `+` optional, then 8 to 15 digits. Never unique: a number already used by a sibling gives the same answer as a new one.
- Unknown fields are refused with 422.

`201`
```json
{"id": "0b8e6a0e-....", "username": "ahmad_11", "family_phone": "+962790000000", "created_at": "2026-12-28T20:00:00Z"}
```
`id` is the student's stable internal id (UUID). Register does not sign in: call login next.

Errors: `400 operation_id_required`, `400 operation_id_invalid`, `409 username_taken`, `409 operation_id_conflict`, `422` (invalid input), `429` (too many requests).

### Login: `POST /api/v1/auth/login` (unchanged from the base)
Body is a FORM, not JSON: `Content-Type: application/x-www-form-urlencoded`, fields `username`, `password`, optional `remember_me=true`.

`200`, plus the two cookies
```json
{"id": 12, "username": "ahmad_11", "csrf_token": "...."}
```
`id` here is the internal number of the login row, not the student id. Do not use it; read the UUID from `GET /students/me`.

Errors: `401` wrong username or password (one message for both), `403` cross-site request, `422` missing field, `429` too many attempts (`Retry-After` header).

### Logout: `POST /api/v1/auth/logout` (unchanged from the base)
Header `X-CSRF-Token`. No body. `200 {"message": "Logged out successfully"}`, cookies cleared. `401` not signed in, `403` CSRF header missing or wrong.

### Who am I (student): `GET /api/v1/students/me`
`200` same body as register. `401` not signed in. `404 student_not_found` when the account signed in is a staff account.

### Is anyone signed in: `GET /api/v1/auth/check-auth` (base)
Always `200`. `{"authenticated": false, "message": "Not authenticated"}` or `{"authenticated": true, "user": {...}, "session": {...}}`.

### New CSRF token: `POST /api/v1/auth/csrf/refresh` (base)
For a page that lost its token. Works without the CSRF header. `200 {"csrf_token": "...."}`.

### Devices
`GET /api/v1/students/me/devices` gives `200`
```json
{"limit": 3, "devices": [{"id": "uuid", "name": "Phone", "created_at": "..."}]}
```

`POST /api/v1/students/me/devices` with headers `X-CSRF-Token`, `Idempotency-Key` and body `{"name": "Phone"}` (1 to 60 characters) gives `201 {"id": "uuid", "name": "Phone", "created_at": "..."}`.
Keep the returned `id` in the browser: it says which registered device this is.

Errors: `409 device_limit_reached` (three are already registered), `400` and `409` operation id errors as above, `401`, `403` CSRF, `404 student_not_found`, `422`.

Device `name` is free text the student sees; the server does not identify hardware, so a browser that lost its `id` counts as a new device.

Not built yet: removing a device (a student with three registered cannot free a place yet), one active study device, tying a login to a device.

## Health
`GET /health` gives `200 {"status": "healthy"}`. `GET /ready` gives `200 {"status": "ready"}` or `503 {"status": "not ready"}` (database, schema version, Redis).
