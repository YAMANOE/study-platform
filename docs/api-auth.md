# Auth API contract (S01 identity)

Status: built. Each endpoint and each error `code` below was exercised with curl or an automated test on 2026-12-29 against local PostgreSQL and Redis.

Base URL in development: `http://localhost:8000`. All API paths start with `/api/v1`.
Same-origin is assumed in the browser (the web server proxies `/api` to the API). Send cookies on every call (`credentials: "include"`).

## Cookies and CSRF

`POST /api/v1/auth/login` sets three cookies:

| Cookie | HttpOnly | Use |
|---|---|---|
| `session_id` | yes | the session. JavaScript never sees it. |
| `csrf_token` | no | same value as `csrf_token` in the login response body |
| `browser_id` | yes | a random value kept 400 days, so the server recognises this browser as the same device next time. It signs nobody in, and logout leaves it. |

Every `POST`, `PATCH`, `PUT`, `DELETE` made while signed in must send the header `X-CSRF-Token: <csrf_token>`.
Login and register do not need it. Cookies are `Secure` unless `SESSION_SECURE_COOKIES=false` (needed for plain http in development).

## Operation id (header `Idempotency-Key`)

These require `Idempotency-Key: <UUID>`: `POST /api/v1/students/`, `POST /api/v1/students/me/devices`, `POST /api/v1/students/me/devices/{id}/remove` and `POST /api/v1/users/`.
The other modifying routes, all inherited from the base, do not have it yet.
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
{"username": "ahmad_11", "password": "sunflower", "name": "أحمد", "grade": 11, "family_phone": "+962790000000"}
```
- `username`: 2 to 32 characters, only `a-z`, `0-9`, `_`. Lower-case the input before sending.
- `password`: at least 8 characters of any kind, and not the username (upper or lower case makes no difference). The `PASSWORD_*` variables can ask for more. The same rule holds for changing and resetting a password.
- `name`: 2 to 30 characters after spaces around it are dropped. What the student sees; not unique.
- `grade`: the number `11` or `12`.
- `track`: optional free text, 1 to 60 characters. The plan documents do not list the tracks, so nothing checks the value and the web form does not ask for it.
- `family_phone`: optional, may be left out or null. `+` optional, then 8 to 15 digits. Never unique: a number already used by a sibling gives the same answer as a new one.
- Unknown fields are refused with 422.

`201`
```json
{"id": "0b8e6a0e-....", "username": "ahmad_11", "name": "أحمد", "grade": 11, "track": null, "family_phone": "+962790000000", "created_at": "2026-12-28T20:00:00Z"}
```
`id` is the student's stable internal id (UUID). Register does not sign in: call login next.

Errors: `400 operation_id_required`, `400 operation_id_invalid`, `409 username_taken`, `409 operation_id_conflict`, `422` (invalid input), `429` (too many requests).

### Login: `POST /api/v1/auth/login` (the base's, plus the `browser_id` cookie)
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

Both register and this call also return `watermark_code` (for example `ط-4821375`): a random code per account, drawn faintly over book pages (D123). See `docs/api-library.md`.

### Is anyone signed in: `GET /api/v1/auth/check-auth` (base)
Always `200`. `{"authenticated": false, "message": "Not authenticated"}` or `{"authenticated": true, "user": {...}, "session": {...}}`.

### New CSRF token: `POST /api/v1/auth/csrf/refresh` (base)
For a page that lost its token. Works without the CSRF header. `200 {"csrf_token": "...."}`.

### Devices (D160)
A registered device is one browser, recognised by its `browser_id` cookie. A browser that lost the cookie counts as a new device. Two siblings on one tablet each register it for themselves.

`GET /api/v1/students/me/devices` gives `200`
```json
{"limit": 3, "devices": [{"id": "uuid", "name": "Phone", "created_at": "...", "last_activity_at": "...", "current": true}]}
```
`current` marks the device making the request. When none is `current`, this browser is not registered. `last_activity_at` can be up to one minute behind, and counts requests to `/students/me...` routes.

**Add this device:** `POST /api/v1/students/me/devices` with headers `X-CSRF-Token`, `Idempotency-Key` and body `{"name": "Phone"}` (1 to 60 characters) gives `201` with one device as above.

Errors: `409 device_limit_reached`, `409 device_already_registered`, `403 sign_in_again` (the session does not say which browser it is in), `400` and `409` operation id errors as above, `401`, `403` CSRF (no `code`), `404 student_not_found`, `422`.

On `device_limit_reached`: show the list, let the student pick an old device, remove it, then send the registration again with a new operation id.

**Remove a device:** `POST /api/v1/students/me/devices/{id}/remove` with the same two headers and body `{"password": "<typed again>"}` gives `200`
```json
{"id": "uuid", "sessions_ended": 1, "current": false}
```
Every session open on that device ends at once. `current: true` means it was the device in use: the caller is signed out and the session cookies are cleared.

Errors: `403 password_incorrect`, `404 device_not_found`, `429` (5 attempts an hour, right or wrong, shared with changing the password), the operation id errors, `401`, `403` CSRF, `422`.

Not built: refusing sign-in from an unregistered device (the limit covers registration only), one active study device and moving study between devices, ending a session while keeping its device, a message about a new device, detecting unusual switching.

### Staff accounts: `POST /api/v1/users/`
Not for students, and no longer open. Needs a signed-in account with the `user.create` permission (superusers have it), `X-CSRF-Token` and `Idempotency-Key`.
Body: `{"name", "username", "email", "password"}`. `201` with the account, which has no role and no permission.
Errors: `401` not signed in, `403` without the permission, `409` email or username taken, the operation id errors, `422`.

### Consent and plans
A guardian's consent, a student's own from 18 (D246), and what each plan opens are in `docs/api-entitlements.md`. No study endpoint asks for them yet.

## Health
`GET /health` gives `200 {"status": "healthy"}`. `GET /ready` gives `200 {"status": "ready"}` or `503 {"status": "not ready"}` (database, schema version, Redis).
