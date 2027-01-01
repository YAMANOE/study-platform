# Administration contract (S16, S03, S01)

Status: built, 2027-01-01, backend only: no page uses it yet. Automated tests cover every answer below.

Source: D150, D157, D160, D161 (who sees what), D164, D165, D208 (the record), D247 and D196 (codes).

Paths start with `/api/v1`. Writes need `Idempotency-Key` and `X-CSRF-Token`, as in `docs/api-auth.md`. Lists take `limit` (25, at most 100) and `before`, which is `next_before` of the page read last; it is null on the last page. No list says how many there are in all.

## 1. Signing in: `POST /admin/session`

Form fields `username` and `password`. No operation id. The administration has its own door: **an owner or a member of staff who signs in at `/auth/login` has no permission there at all.**

`200 {"second_step": false, "csrf_token": "...", "ends_at": "..."}`

- The session ends at `ends_at` whatever happens (`ADMIN_SESSION_MINUTES`, 240), and after 30 minutes without use. Past `ends_at`, staff routes answer 403: send the person back to sign in.
- 401 wrong name or password. 403 `not_staff`, with an Arabic `message`, when the password is right and the account holds no permission: no session is opened. 429 after too many tries, counted together with `/auth/login`.
- Sign out with `POST /auth/logout`.

**The second step is not built.** With `ADMIN_SECOND_STEP=true` the right password answers `{"second_step": true, "csrf_token": null, "ends_at": null}`, leaves a signed note in an HttpOnly cookie for five minutes, and opens no session. The step is to read the note with `account_waiting`, check its code, and call `open_admin_session` (`infrastructure/auth/admin_door.py`). Until it exists the setting keeps everyone out.

## 2. Who I am: `GET /admin/me`

`{"name", "username", "owner", "permissions": [...]}`. Draw only what the permissions open; the server checks each one again. 403 `not_staff` otherwise.

## 3. Students (`student.read`)

`GET /admin/students?username=&grade=&plan=&before=&limit=`: the newest sign-ups first. `username` is how the name starts. `plan` is `basic`, `plus`, `pro` (in force now) or `none`. Each line: `id, username, name, grade, track, created_at, plan, plan_ends_at, consent, device_count, last_activity_at`.

`GET /admin/students/{id}`: the account, its devices and every plan period. The phone shows its last four digits and the email its first letter and its end.

**Who a student is, only the two owners see (D277)**, whatever permissions a role holds. For everyone else:
- `username`, `name`, `family_phone`, `email` and the devices' names are null here, in the codes and in the record. So are the texts people type names in: the record's `reason`, and the `username`, `statement` and `reason` of recovery requests. The student is their `id`.
- `?username=` answers 403, and searching the codes for a username finds nothing.
- `GET /users/` lists staff accounts only, and `GET /users/{a student}` answers 404.

When roles are designed and the owners want to put this in one, `s01_identity/student/identity.py` is the one place to change.

Left out on purpose:
- No search by phone: brothers and sisters share one (D157).
- No way to remove a device or end a session: only the student may (D160).
- No conversation, attempt or answer (D150), and not the code drawn on the student's pages (D161).

To give or end a plan, use `docs/api-entitlements.md`, section 3.

## 4. Activation codes (D247)

| | Permission | Body |
|---|---|---|
| `POST /activation-codes` | `activation_code.issue` | `{"username", "plan", "months"?, "transfer_ref"}` |
| `GET /activation-codes?search=&state=&batch=&before=&limit=` | `activation_code.read` | |
| `POST /activation-codes/{id}/revoke` | `activation_code.revoke` | `{"reason"}` |
| `POST /activation-codes/use` | the signed-in student | `{"code"}` |

- **The whole code is in the answer to issuing it, as `code`, and nowhere else.** The same operation id gives it again. Everywhere else there is `tail`, its last four signs.
- One code for one transfer: 409 `transfer_used` with `code_id`. After the code is revoked, the transfer may have another.
- `state`: `unused`, `used`, `revoked`, `expired`. A code waits `ACTIVATION_CODE_DAYS`. **7 is a proposal: no document gives a number, and the owners decide.**
- `search` is a whole username or a whole transfer reference.
- **Consent first (D246).** Without it, using a code answers 403 `consent_required` and the code stays unused: otherwise the month would run while only the trial lesson is open.
- Using one answers 201 `{"plan", "starts_at", "ends_at"}`. It starts now, or when the plan the student already has ends. Months are calendar months.
- Errors a student meets, each with an Arabic `message`: 404 `activation_code_wrong` (also for a revoked code and for another account's, so it tells nothing), 409 `activation_code_used`, 409 `activation_code_expired`. 20 tries an hour.
- Nothing here has a price, and no transfer is checked: the owner matches it in the bank's application first.

### Batches, for paper

| | Permission | Body |
|---|---|---|
| `POST /activation-codes/batches` | `activation_code.batch` | `{"label", "reason", "plan", "months"?, "size", "valid_days"?}` |
| `GET /activation-codes/batches?before=&limit=` | `activation_code.read` | |
| `POST /activation-codes/batches/{id}/activate` | `activation_code.batch` | |
| `POST /activation-codes/batches/{id}/stop` | `activation_code.batch` | `{"reason"}` |

- Whoever holds such a code may use it, so it is like cash. A code names its student once it is used.
- `codes` (`[{"serial", "code"}]`) is in the first answer only. The page writes the file from it. They are drawn at random, so the same operation id sent again answers `"codes": null`. If the file is lost, stop the batch and make another.
- The codes open nothing before `activate`. Until then a student is told the code is wrong.
- `stop` ends every unused code at once. Plans already opened stay. One code alone: `POST /activation-codes/{id}/revoke`.
- At most `CODE_BATCH_MAX` (200) in a batch and `CODE_BATCH_MAX_A_DAY` (500) in 24 hours (409 `codes_of_the_day_reached` with `left`). `valid_days` is 90 when left out. **These three numbers are proposals: the owners decide.**
- Errors: 404 `code_batch_not_found`, 409 `code_batch_over`.
- **Before this opens to the public, making a batch must ask for the owner's second step** (`require_recent_code`, branch `security-1`).

## 5. The record: `GET /admin/actions` (`admin_action.read`)

`?actor=&student=&action=&outcome=&before=&limit=`. `action` is a permission name and may be repeated. Each line: `position, at, actor_kind, actor_id, actor_name, action, detail, outcome, target_kind, target_id, target_name, reason, device`.

- In it: signing in, opening one student (`student.read`), plans given and ended, codes issued and revoked, batches made, activated and stopped, roles made, changed, deleted, given and taken, staff accounts opened, changed, closed and erased, decisions on account recovery, questions withdrawn, and **every request a member of staff was refused** (`outcome: refused`).
- Not in it: reading a list or any other page, and a student's changes to their own account.
- A line is written in the same transaction as the change, so there is never one without the other. The database refuses to change or delete a line.
- `actor_kind` is `staff` today; `agent` is there for the agents of `Agent-Roles-AR.md`.
