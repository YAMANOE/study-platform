# Auth API contract (S01 identity)

Status: built. Each endpoint below was exercised with HTTP calls or an automated test on 2026-12-29.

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

These require `Idempotency-Key: <UUID>`: `POST /api/v1/students/`, `POST /api/v1/users/`, and every `POST` below under `/students/me/` and `/recovery/`, except `/recovery/requests/open`, which changes nothing.
The other modifying routes, all inherited from the base, do not have it yet.
Create the UUID once per user action (`crypto.randomUUID()`), and send the SAME value when retrying that action.

- Same id + same body: the stored first response comes back, with the header `Idempotency-Replayed: true`. Nothing is done twice.
- Same id + different body: `409` with code `operation_id_conflict`.
- A request that was refused (4xx) stores nothing. Fix the input and send it with a new id.

## Errors

`{"detail": "<English sentence>", "code": "<stable code>", "support_id": "<8 chars>"}`

Errors meant for the student also carry `message`, in Arabic, to be shown as it is: `study_on_another_device`, `study_device_changed`, `device_not_registered`, `study_confirmation_required`, `another_account`.

`code` is present on the errors listed below by code. Errors from the base framework have `detail` and sometimes `support_id`, without `code`; use the HTTP status there.
Do not show `detail` to students: map `code` or the status to an Arabic text.

Every response carries `X-Trace-Id`, the id to quote when reporting a problem.

## Whose page is asking (header `X-Student-Id`)

Two siblings can use one browser. The cookies are shared by all its tabs, so a tab left open by one would read and write in the account of the other. A page therefore sends the `id` it got from `GET /students/me` in `X-Student-Id` on every call.

- Another student is signed in: `409 another_account`. Nothing is read or written.
- The header is optional. Without it nothing is compared.

Signing in ends the session the browser held before, whoever it belonged to, so the account before is locked at once (D157). There is no "shared device" switch: the rule holds on every device. The web hides the locked account, keeps its unsaved writing in the tab's memory, and saves it only when its owner signs in again in that tab.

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

Signing in from an unregistered device is allowed: it opens the account, and studying is what needs a registered one.

### The active study device (D160)
A student studies on one registered device at a time.

`GET /api/v1/students/me/study-device` gives `200` and takes no place:
```json
{"active_device": {"id": "uuid", "name": "هاتفي", "last_activity_at": "...", "since": "..."}, "here": false, "registered": true, "version": 3, "password_needed": false, "password_reason": null}
```
`password_reason` is `running_exam` or `unusual_moves` when `password_needed` is true.

**How a device becomes the active one.** The first request that studies takes the place when it is free, and registers the device by itself if there is room among the three (named from the browser, for example «هاتف، Chrome Mobile»). Signing in never takes it. The place does not expire, and signing out does not free it. Removing the active device does.

**Moving study here:** `POST /api/v1/students/me/study-device` with `{"version": 3}`, the version the student saw when confirming. It answers the same shape. The other device is refused from its next request on. A save that was already being stored finishes first.

- `409 study_device_changed` (with `study`, the state now): another device was faster. Of two moves at once one succeeds.
- `409 device_not_registered`: three devices are registered and this is not one.
- `403 study_confirmation_required`: send `password` too. Asked after 6 moves in 24 hours, counted since the last one with a password, and at every move while the student has an exam under way: an account left open on another device must not be enough to stop it. It blocks nobody: the active device goes on, and the right password moves study.
- `403 password_incorrect`, `429` (the password budget; a move without a password does not use it), `403 sign_in_again`, the operation id errors.
- On the device that is active already it changes nothing, and with `password` it marks the place as confirmed.

**What the other device sees.** `409 study_on_another_device`, with `message` and `study`.

| Refused | Allowed |
|---|---|
| `GET /library/books/{book}/pages/{page}`, `GET /library/explanation`, every `PUT` and `POST` under `/practice` | signing in, the account, devices, sessions, plan, consent, the lists of books, lessons and pages, and reading one's own saved work (every other `GET` under `/practice`) |

D160 says study and changes stop on the first device, so opening a page is refused and not only writing. Saved work can be read, because the student has to know what is saved before moving. **`GET …/pages/{page}/image` is not guarded yet.**

**Unsaved work.** The server refuses it before S08 sees it, so it stays on the first device's screen. When study comes back, that save meets the rule of `docs/api-practice.md`: `sheet_conflict` keeps both copies.

**For another module**, from `s01_identity/study/access.py`:

```python
from ..s01_identity.study.access import StudyDevice, StudyUse, require_study_device

@router.put("/sheet", dependencies=[require_study_device()])                 # writes
@router.get("/page", dependencies=[require_study_device(StudyUse.READ)])     # opens study content
```

- For a write, the place is held until the request's transaction ends. Store the work with the same `db`, and commit nothing before it.
- To use the answer: `study: Annotated[StudyDevice, require_study_device()]` gives `device_id`, `since`, `confirmed`, `version`.
- `is_study_device(db, caller)` only looks. `check_study_device(db, caller, use)` is the same as the dependency, from inside a route.
- `StudyUse.PAPER_PHOTO` is never refused (D110). No route uses it: there is no photo feature.
- `require_confirmed(study)` raises `403 study_confirmation_required` unless the password was typed when study came to this device. D160 asks for that when an exam under way changes device, and `POST /exams/attempts/{id}/move` does (`docs/api-exams.md`, section 6).
- `confirm_moves_when(question)` in `study/confirmation.py` adds a reason to ask for the password at a move. `wiring/app.py` names S09's `has_running_exam`, because S01 cannot import a module that stands on it.

### Sessions (D160)
`GET /api/v1/students/me/sessions` gives `{"sessions": [{"id", "device_id", "device_name", "signed_in_at", "last_activity_at", "current", "studying"}]}`, the last used first. `device_id` is null on a browser that is not registered. `id` signs nobody in.

| | Body | Answer |
|---|---|---|
| `POST /students/me/sessions/{id}/end` | `{"password"}` | `{"sessions_ended", "current"}` |
| `POST /students/me/sessions/end-others` | `{"password"}` | the same |

They end sign-ins; the devices stay registered. Errors: `403 password_incorrect`, `404 session_not_found`, `429`, the operation id errors.

The base's `POST /auth/logout-all` and `DELETE /auth/sessions/{id}` ask for no password, so a student account gets `403 password_required` there. Staff accounts use them as before.

Length: a session ends after 30 minutes without a request (`SESSION_TIMEOUT_MINUTES`), with no limit on its whole length (`SESSION_ABSOLUTE_TIMEOUT_HOURS`). The plan documents give no number. Five sessions at most: a sixth sign-in ends the one used longest ago, but never the newest session of the active study device.

### Account recovery (D157, D158, D159, D165)
**The recovery code**, one per student, 16 characters, shown once and stored only as a digest:

| | Body | Answer |
|---|---|---|
| `GET /students/me/recovery-code` | | `{"issued_at"}`, null without one |
| `POST /students/me/recovery-code` | `{"password"}` | 201 `{"recovery_code", "issued_at"}`. The one before stops working |
| `POST /recovery/code` (no session) | `{"username", "recovery_code", "new_password"}` | 200 `{"username", "recovery_code"}`, the next code |

The web takes the first code right after sign-up. `POST /recovery/code` answers `403 recovery_refused` alike for an unknown name, an account without a code and a wrong code. 30 attempts an hour from one address.

**A request that a person checks**, when the code is lost too or the username forgotten:

| | Who | Body | Answer |
|---|---|---|---|
| `POST /recovery/requests` | anyone | `{"username"?, "statement"}` | 201 `{"reference", "link"}` |
| `POST /recovery/requests/open` | the link | `{"token"}` | `{"reference", "state", "asked_at", "approved_until", "usable"}` |
| `POST /recovery/requests/complete` | the link | `{"token", "new_password"}` | `{"username", "recovery_code"}` |
| `GET /recovery/requests?state=open` | `recovery.read` | | `{"requests": [...]}` with their decisions |
| `POST /recovery/requests/{id}/decide` | `recovery.read` and `recovery.decide` | `{"decision", "username", "basis", "evidence", "reason"}` | the request |

- States: `open`, `referred`, `approved`, `refused`, `completed`. An approval lasts 24 hours and works once. Silence closes nothing. The account does not change before `complete`.
- `decision`: `approve`, `refuse`, or `refer` when the information conflicts. After that only a superuser decides (`403 owner_only`).
- `basis` and the evidence each needs: `personal_subscription` (`payment_reference` and `linked_proof`), `school_subscription` (`school_activation` and `school_confirmation`), `free_account` (`linked_proof`). Less is `422 evidence_missing` with `missing`.
- **`family_phone` can be recorded as evidence and never counts.** No route takes a code from a phone.
- Two approved requests for one account at once: `409 recovery_conflict`. Decided before: `409 recovery_decided`. Not approved, used or too late: `409 recovery_not_approved`.
- Each decision is a row that is only added: who, when, on what evidence and why.

**Every recovery** sets the password, ends all sessions of that account alone, voids the code that was there, issues the next one, and signs nobody in. Plan, work, devices and the siblings' accounts stay as they are. A login lockout from earlier wrong passwords is not lifted.

**By email:** the base's password reset serves an account with a verified address. No student can verify one until sending works. When it is used it voids the recovery code.

### Events
`DeviceRegistered`, `DeviceRemoved`, `StudyStarted`, `StudyMoved`, `UnusualSwitchingDetected`, `SessionsEnded`, `RecoveryCodeIssued`, `RecoveryCodeVoided`, `RecoveryRequested`, `RecoveryDecided`, `AccountRecovered`. **Nobody receives them yet, and nothing is sent to anyone**: they are the hook for S14.

### Staff accounts: `POST /api/v1/users/`
Not for students, and no longer open. Needs a signed-in account with the `user.create` permission (superusers have it), `X-CSRF-Token` and `Idempotency-Key`.
Body: `{"name", "username", "email", "password"}`. `201` with the account, which has no role and no permission.
Errors: `401` not signed in, `403` without the permission, `409` email or username taken, the operation id errors, `422`.

### Changing and closing an account: `PATCH` and `DELETE /api/v1/users/{username}`
Inherited from the base. **A student account types its current password again**, as for a device or a session: the account may be open on the family's tablet (D159, D160).

- `PATCH` with `{"name"?, "username"?, "profile_image_url"?, "password"}`. `DELETE` with a JSON body `{"password"}`. A proxy that drops the body of a `DELETE` leads to a refusal, never to a closed account.
- Both need `X-CSRF-Token` and `Idempotency-Key`, and answer `200 {"message"}`. `DELETE` deactivates: nothing is erased, and nobody can sign in.
- Errors: `403 password_required` (not sent), `403 password_incorrect`, `429` (the shared budget of 5 an hour), the operation id errors, `409` username taken, `422`.
- Events: `AccountChanged`, `AccountClosed`.
- Staff accounts use both as before, without a password. The web has no screen for either.

### Consent and plans
A guardian's consent, a student's own from 18 (D246), and what each plan opens are in `docs/api-entitlements.md`.

## Health
`GET /health` gives `200 {"status": "healthy"}`. `GET /ready` gives `200 {"status": "ready"}` or `503 {"status": "not ready"}` (database, schema version, Redis).
