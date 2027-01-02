# Auth API contract (S01 identity)

Status: built. Each endpoint below was exercised with HTTP calls or an automated test on 2026-12-29, and sign-up on 2026-12-30.
**Changed on 2026-12-30:** `POST /api/v1/students/` is gone. Sign-up is the steps under `/api/v1/signups/`. **No real WhatsApp message or email is sent yet:** in development the code is in the API's log.

Base URL in development: `http://localhost:8000`. All API paths start with `/api/v1`.
Same-origin is assumed in the browser (the web server proxies `/api` to the API). Send cookies on every call (`credentials: "include"`).

## Cookies and CSRF

`POST /api/v1/auth/login` sets three cookies:

| Cookie | HttpOnly | Use |
|---|---|---|
| `session_id` | yes | the session. JavaScript never sees it. |
| `csrf_token` | no | same value as `csrf_token` in the login response body |
| `browser_id` | yes | a random value kept 400 days, so the server recognises this browser as the same device next time. It signs nobody in, and logout leaves it. |
| `known_here` | yes | marks of the accounts that signed in on this browser, kept 400 days. Only the server can make them, and they name nobody. Logout leaves it. |

Every `POST`, `PATCH`, `PUT`, `DELETE` made while signed in must send the header `X-CSRF-Token: <csrf_token>`.
Login, and everything under `/signups/`, do not need it. Cookies are `Secure` unless `SESSION_SECURE_COOKIES=false` (needed for plain http in development).

**Staff have a door of their own**, `POST /admin/session` (`docs/api-admin.md`). Signed in here, an owner or a member of staff holds no permission.

## Operation id (header `Idempotency-Key`)

These require `Idempotency-Key: <UUID>`: `POST /api/v1/users/`, and every `POST` below under `/signups/`, `/students/me/` and `/recovery/`, except `/signups/username`, `/signups/open` and `/recovery/requests/open`, which change nothing.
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

### Sign-up: `/api/v1/signups/`

Four steps, as on the approved screens. **There is no account until step 3 ends.** Until then nobody can sign in with the name: the answer is the same `401` as for a name nobody has. All bodies are JSON, and unknown fields are refused with 422.

| Step | Screen | Call |
|---|---|---|
| 1 | username, password, family phone, email | `POST /signups/` creates the sign-up and sends the first code |
| 2 | the code | `POST /signups/confirm`, and `/code` (send again) or `/contact` (change the number) |
| 3 | name, grade, 18 or older | `POST /signups/finish` creates the account |
| 4 | the recovery code | `POST /auth/login`, then `POST /students/me/recovery-code` with the password (both unchanged) |

Step 4 needs the password from step 1: keep it in the page's memory only. A page that was reloaded has lost it, and the student signs in on the login page first.

**`signup_token`** comes from step 1, and every later step sends it. It is good for one hour from step 1. Whoever has it can finish the sign-up and read the phone and email back: keep it in memory or `sessionStorage`, never in an address.

#### Is the name free: `POST /signups/username`
`{"username": "ahmad_11"}` gives `200 {"available": true}`. No operation id. It holds nothing: step 1 can still answer `username_taken`. 300 an hour from one internet address: wait for a pause in the typing before asking.

#### Step 1: `POST /signups/`
```json
{"username": "ahmad_11", "password": "sunflower", "family_phone": "079 123 4567", "email": "ahmad@example.com", "channel": "whatsapp"}
```
- `username`: 2 to 32 characters, only `a-z`, `0-9`, `_`. Lower-case the input before sending.
- `password`: at least 8 characters of any kind, and not the username (upper or lower case makes no difference). The `PASSWORD_*` variables can ask for more. The same rule holds for changing and resetting a password.
- `family_phone`: **required**. A Jordanian mobile number (077, 078, 079) in any usual writing: `0791234567`, `79 123 4567`, `+962 79-123-4567`, `00962...`, Arabic digits. Stored and answered as `+962791234567`. Brothers and sisters may share one.
- `email`: **required**. Stored and answered in lower case.
- `channel`: optional, `whatsapp` (default) or `email`: where the first code goes.

`201`
```json
{
  "signup_token": "hQ3v....",
  "expires_at": "2026-12-30T13:00:00Z",
  "code": {"channel": "whatsapp", "expires_at": "2026-12-30T12:10:00Z", "resend_at": "2026-12-30T12:00:30Z", "codes_left": 4}
}
```
- `code.expires_at`: 10 minutes. `code.resend_at`: 30 seconds, the screen's countdown. `code.codes_left`: how many more may be asked for within the hour.
- The answer never says whether the message arrived, nor whether another account has this phone or email.

Errors: `409 username_taken`, `422 phone_invalid`, `422 email_invalid`, `422` without `code` (username, password or an unknown field), `429 too_many_codes`, `503 channel_unavailable`, the operation id errors.

#### Step 2: `POST /signups/confirm`
`{"signup_token": "...", "code": "048213"}`: six digits, Arabic or Western. `200`
```json
{"family_phone_verified": true, "email_verified": false, "ready_to_finish": true, "expires_at": "2026-12-30T13:00:00Z"}
```
**Go on when `ready_to_finish` is true.** When it is false, another address has to be confirmed too: send its code with `/code`. **A code confirms only the address it went to**: one sent by email leaves `family_phone_verified` false.

| Error | Meaning | On the screen |
|---|---|---|
| `403 code_wrong` | with `attempts_left`, 4 down to 0 | «الرمز غير صحيح. تأكد منه واكتبه من جديد.» |
| `409 code_expired` | too old, or sent to an address that was changed | «انتهت مدة الرمز. اطلب رمزًا جديدًا.» |
| `409 code_attempts_used` | five guesses were made. Only a new code helps | no text drawn. The one above fits |
| `409 code_used` | confirmed before by another request. Read `/open` | none |
| `409 phone_limit_reached` | the code is right, and the number has 5 accounts | no text drawn. Offer «غيّر الرقم» |
| `409 email_in_use` | the code is right, and another account confirmed this email | no text drawn. Offer another email |
| `409 username_taken` | someone else got further with the same name | back to step 1 |
| `404 signup_not_found` | the hour is over, or it was finished | back to step 1 |

Only the last code sent works. A code that is not six digits is `422` and costs no guess.

#### Send again: `POST /signups/code`
`{"signup_token": "...", "channel": "whatsapp"}` gives `200` with the same object as `code` in step 1. `channel` is required, and may be the other one.

Errors: `429 resend_too_soon` (less than 30 seconds since the last code to this address), `429 too_many_codes`, `409 contact_already_confirmed`, `503 channel_unavailable`, `404 signup_not_found`. Both `429`s carry `retry_after` in seconds, in the body and in the `Retry-After` header.

#### Change the number: `POST /signups/contact`
`{"signup_token": "...", "family_phone": "0781234567"}`, or `email`, or both, and `channel` if the code should go elsewhere. Without `channel` it goes to the number when that is sent, else to the email. `200` with the same object as `code` in step 1. The code before stops working.

A number or email that was confirmed cannot be changed here: `409 contact_already_confirmed`. When no code can be sent, nothing changes. Other errors: `phone_invalid`, `email_invalid`, and those of `/code`. The username and password are not changed here: go back to step 1 with a new operation id.

#### Step 3: `POST /signups/finish`
```json
{"signup_token": "...", "name": "أحمد", "grade": 11, "adult": false}
```
- `name`: 2 to 30 characters after spaces around it are dropped. What the student sees; not unique.
- `grade`: the number `11` or `12`.
- `adult`: `true` or `false`, required. What the box «عمري 18 سنة أو أكثر» says. **It gives no consent.** See below.
- `track`: the `key` of the student's field («الحقل»), from `GET /study-fields` below. **Grade 12 must send it and grade 11 must not**: anything else is `422`, and so is a key that is not in the list.

`201`, the student:
```json
{
  "id": "0b8e6a0e-....", "username": "ahmad_11", "name": "أحمد", "grade": 11, "track": null,
  "family_phone": "+962791234567", "family_phone_verified": true,
  "email": "ahmad@example.com", "email_verified": false,
  "adult": false, "watermark_code": "ط-4821375", "created_at": "2026-12-30T12:05:00Z"
}
```
`id` is the student's stable internal id (UUID). Nobody is signed in: call login next.

Errors: `409 contact_not_confirmed`, `404 signup_not_found`, `409 username_taken`, `409 phone_limit_reached` and `409 email_in_use` (another account was faster), `422`, the operation id errors.

**After step 4.** `adult: false` goes to the guardian's link (`POST /students/me/consent/link`), `adult: true` to the student's own consent (`POST /students/me/consent`), which **asks for a birth date** and the text agreed to. Both are in `docs/api-entitlements.md`. Until one is given, only the trial lesson opens.

#### Where it stands: `POST /signups/open`
`{"signup_token": "..."}` gives `200` with the four fields of `/confirm` and `username`, `family_phone`, `email`. For a page that was reloaded. No operation id. `404 signup_not_found`.

#### Confirming the other one later
For a student signed in whose `email_verified` or `family_phone_verified` is false. Headers `X-CSRF-Token` and `Idempotency-Key`.

| | Body | Answer |
|---|---|---|
| `POST /students/me/contact/code` | `{"channel": "email"}` | `200` with the same object as `code` in step 1 |
| `POST /students/me/contact/confirm` | `{"code": "048213"}` | `200 {"family_phone_verified", "email_verified"}` |

The errors are those of steps 1 and 2. **There is no confirmation link**, although the screen of step 2 says one was sent: the email takes a code too. Until it is confirmed, the email recovers nothing, signs nobody in, and keeps nobody else from using it.

A mistyped email is changed after sign-up with the base's `POST /auth/email/change-request`, which asks for the password and sends a link.

#### Limits and settings

| | Default | Where |
|---|---|---|
| What must be confirmed before step 3 | `either` (also `phone`, `both`) | `SIGNUP_CONFIRMATION` |
| Accounts that may confirm one number | 5 | `SIGNUP_ACCOUNTS_PER_PHONE` |
| Life of a code | 10 minutes | `SIGNUP_CODE_LIFETIME_SECONDS` |
| Wait before another to the same address | 30 seconds | `SIGNUP_RESEND_SECONDS` |
| Guesses at one code | 5 | in the code |
| Codes for one sign-up or student, both channels | 5 an hour | in the code |
| Codes to one number or email, whoever asks | 8 an hour, 12 a day | in the code |
| Codes asked for from one internet address | 60 an hour | in the code |
| Guesses from one internet address | 200 an hour | in the code |

The limits of an internet address answer `429` without `code`, with `Retry-After`. A username is held from the first confirmed code until the hour is over, not before.

**In development** (`ENVIRONMENT` `development` or `local`) nothing is sent: the code is in the log and in the table `s01_identity.development_message`. No route shows it. In staging and production that sender refuses to work, and `SIGNUP_WHATSAPP_SENDER` and `SIGNUP_EMAIL_SENDER` need a real provider, which is not chosen: until then sign-up answers `503 channel_unavailable`.

### Login: `POST /api/v1/auth/login` (the base's, plus the `browser_id` cookie)
Body is a FORM, not JSON: `Content-Type: application/x-www-form-urlencoded`, fields `username`, `password`, optional `remember_me=true`.

`200`, plus the two cookies
```json
{"id": 12, "username": "ahmad_11", "csrf_token": "...."}
```
`id` here is the internal number of the login row, not the student id. Do not use it; read the UUID from `GET /students/me`.

Errors: `401` wrong username or password (one message for both), `403` cross-site request, `422` missing field, `429` too many attempts (`Retry-After` header).

Three wrong passwords lock the device that typed them (D282), for 5 minutes and then longer each time, up to an hour; the fourth try answers `429` even when it is right. After the wait the three tries start again. A browser that signed in to the account before carries the `known_here` cookie and has three tries of its own, so nobody can lock a student out of their own device. Devices that are not known share wider limits too: 30 tries for an account in 15 minutes, and then a wait of 15; and 200 places for an address. A sign-in takes a place until its password proves right, and a wrong one keeps it until the 15 minutes end. With no place left the answer is `429` with `Retry-After: 5` when the address is only crowded, such as a school at the bell, and with the rest of the 15 minutes when 200 passwords were wrong. Such a try counts against nobody. The number has to be measured again on the real server. A new password makes every browser unknown until it signs in again, except the one it was set on, by a change, a recovery or the emailed link. An unknown device has three tries with the username and three with the email: counted together, a lock under one name would tell a stranger which email belongs to it. `scripts/unlock_account.py <username-or-email> --by <owner's username>` frees an account at once, its own devices too, and leaves `account.unlock` in the staff record. When the limiter's Redis does not answer, every sign-in is refused with `429`. When too many requests wait for the database, any route answers `503` with `code` `busy` and `Retry-After: 10`.

### Logout: `POST /api/v1/auth/logout` (unchanged from the base)
Header `X-CSRF-Token`. No body. `200 {"message": "Logged out successfully"}`, cookies cleared. `401` not signed in, `403` CSRF header missing or wrong.

### Who am I (student): `GET /api/v1/students/me`
`200` same body as step 3 of sign-up. `401` not signed in. `404 student_not_found` when the account signed in is a staff account.

`track` is null in grade 11, and on an account of grade 12 from before 2027-01-01 that was never asked: send that student to choose with the call below.

`watermark_code` is a random code per account, drawn faintly over book pages (D123). See `docs/api-library.md`. `adult` is null, and `email` may be, on an account from before 2026-12-30.

### The fields of grade 12 (D248)
`GET /api/v1/study-fields` needs no session. `200`
```json
{"curriculum_version": "2026/2027", "grade": 12, "fields": [
  {"key": "health", "name": "الصحي", "subjects": null},
  {"key": "stem", "name": "العلوم والتكنولوجيا والهندسة", "subjects": null},
  {"key": "human", "name": "العلوم الإنسانية والاجتماعية", "subjects": null},
  {"key": "business", "name": "الأعمال", "subjects": null}
]}
```
Show `name` as it is, in this order, and send `key`. `subjects` is null while one subject of the field is not confirmed from an official source: say nothing of the field's subjects then. Once confirmed it is a list of `{"name": "الكيمياء", "exam": "required"}`, where `exam` is `required` (everyone in the field sits it), `choice` (the student sits one of these) or `none` (studied at school, no ministry exam).

**Choose or change my field:** `POST /api/v1/students/me/field` with headers `X-CSRF-Token`, `Idempotency-Key` and body `{"track": "health"}` gives `200 {"track": "health"}`. Nothing the student did is lost or moved. There is no limit on how often or when.

Errors: `409 no_field_in_grade` (the student is in grade 11), `422` (no such field), `401`, `403` CSRF, the operation id errors. Read `/students/me` and `/library/subjects` again afterwards.

**For staff:** `GET /api/v1/study-fields/sources`, with the permission `study_field.read`, gives every subject with its source (name, date, address) and `confirmed`. The list itself is the file `backend/src/modules/s01_identity/study_field/study_plan.toml`.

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
- `decision`: `approve`, `refuse`, or `refer` when the information conflicts. After that only an owner decides, and only an owner ever approves (D282): `403 owner_only`.
- `basis` and the evidence each needs: `personal_subscription` (`payment_reference` and `linked_proof`), `school_subscription` (`school_activation` and `school_confirmation`), `free_account` (`linked_proof`). Less is `422 evidence_missing` with `missing`.
- **`family_phone` can be recorded as evidence and never counts.** No recovery route takes a code from a phone: a code there confirms the number at sign-up, and opens nothing.
- Two approved requests for one account at once: `409 recovery_conflict`. Decided before: `409 recovery_decided`. Not approved, used or too late: `409 recovery_not_approved`.
- Each decision is a row that is only added: who, when, on what evidence and why.

**Every recovery** sets the password, ends all sessions of that account alone, voids the code that was there, issues the next one, and signs nobody in. Plan, work, devices and the siblings' accounts stay as they are. The browser it was done on is known to the account from then on, so earlier wrong passwords do not hold it; a lock on other browsers stays.

**By email:** the base's password reset serves an account with a verified address. A student verifies theirs with a code, at sign-up or later. Sending is not real yet. When it is used it voids the recovery code.

### Events
Sign-up: `SignupStarted`, `ContactCodeIssued`, `SignupContactChanged`, `ContactConfirmed`, `StudentRegistered`. The rest: `StudentFieldChanged`, `DeviceRegistered`, `DeviceRemoved`, `StudyStarted`, `StudyMoved`, `UnusualSwitchingDetected`, `SessionsEnded`, `RecoveryCodeIssued`, `RecoveryCodeVoided`, `RecoveryRequested`, `RecoveryDecided`, `AccountRecovered`. **Nobody receives them yet, and nothing is sent to anyone**: they are the hook for S14.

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
