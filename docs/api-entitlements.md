# Entitlements and consent contract (S04, S01)

Status: built, 2026-12-29. Exercised with HTTP calls on a real server (database of its own, sessions in memory) and by automated tests. The study endpoints are guarded since later the same day: section 7.

Source: `docs/plan/Student-Plans-AR.md` (the 61 features), D193, D194, D251 (plans), D196 (periods), D207 (repeated and late activation), D245 (quotas come from the price; no sale before it), D246 and D238 (consent, trial lesson), and the D200 table (S04 owns subscription cycles, the source of coverage and each service's balance; S01 owns the account).

All paths start with `/api/v1`. Writes need `Idempotency-Key`, and those of a signed-in caller `X-CSRF-Token`, as in `docs/api-auth.md`. The `/consents` routes ask for no session and no CSRF token, so they work on the student's own phone too. Errors have the same shape. Nothing here has a price.

## 1. The plans: `GET /entitlements/plans` (public)

```json
{
  "plans": [{"key": "basic", "title": "Basic", "feature_count": 43, "added_count": 43}],
  "features": [{"key": "practice.hints", "section": "التدريب والتقييم", "title": "تلميحات التدريب …", "plans": ["basic", "plus", "pro"], "fixed_limits": [{"maximum": 2, "per": "question"}]}]
}
```

- Three plans (43, 56, 61 features) and all 61 features, in the plan file's order and words. The catalogue is `s04_entitlements/catalogue.py`; a test parses the plan file's tables and fails when the two differ in anything.
- `fixed_limits` are the only numbers the file gives: two hints per question (S08 enforces it), three registered devices (S01 does), one active study device (S01, `docs/api-auth.md`).

## 2. My plan: `GET /entitlements/me` (student)

```json
{
  "current": {"plan": "plus", "title": "Plus", "source": "administrative", "starts_at": "…", "ends_at": "…"},
  "next": null,
  "consented": true,
  "features": [{
    "key": "video.follow_up_question", "section": "…", "title": "…", "plans": ["plus", "pro"], "fixed_limits": [],
    "open": true, "locked_by": null,
    "allowance": {"unit": "reply", "limit": null, "used": 3, "remaining": null, "near_limit": false}
  }]
}
```

- `current` is null without a plan. `next` is the first period still to start, or null.
- `locked_by` is the `code` a guarded endpoint would answer with. It describes ordinary lessons, not the trial lesson.
- `allowance` is there only for an open feature whose use is counted: `book.photo_search` (image), `video.follow_up_question` (reply), `mathlab.review_steps` (review), `video.voice_dialogue` (minute), `mathlab.paper_solution` (page). `limit` and `remaining` are null until the owners set the number. `near_limit` is true from 80% (D245). `used` includes what is held for an action still running.

Errors: 401, 404 `student_not_found` (a staff account).

## 3. Granting and revoking (staff)

| | Permission | Body | Answer |
|---|---|---|---|
| `POST /entitlements/grants` | `entitlement.grant` | `{"student_id", "plan", "starts_at"?, "ends_at", "reason"}` | 201, the entitlement |
| `POST /entitlements/grants/{id}/revoke` | `entitlement.revoke` | `{"reason"}` | 200, the entitlement |
| `GET /entitlements/students/{student_id}` | `entitlement.read` | | `{"student_id", "entitlements": […]}`, the latest period first |

An entitlement: `id`, `student_id`, `plan`, `source` (`administrative`, the only one today), `state`, `starts_at`, `ends_at`, `reason`, `granted_by`, `granted_at`, `revoked_at`, `revoked_by`, `revoke_reason`.

- `state` is read from the dates: `scheduled`, `active`, `ended`, `revoked`. Nothing is deleted and nothing is extended: another period is another entitlement.
- Times need an offset. `starts_at` left out means now.
- The same operation id activates once. Sent again after a revocation, it answers with the first result and opens nothing (D207, case 4).
- One plan at a time. Periods may touch and may not overlap. To change a plan now, revoke it and grant the other.
- One entitlement is one period, and quotas start again with each (D196). So grant month by month where a monthly quota matters.

Errors: 401, 403 without the permission, 404 `student_not_found` or `entitlement_not_found`, 409 `entitlement_overlap` (with `entitlement_id`), 409 `entitlement_over` (revoked before, or ended), 422 `period_in_the_past`, 422, and the operation id errors.

## 4. Consent (D246)

Before consent only the trial lesson is open, whatever plan the student holds.

**The student** (signed in):

| | Body | Answer |
|---|---|---|
| `GET /students/me/consent` | | `{"in_force", "consent", "adult_text", "text_version"}`. `consent` is the last one given, or null: `kind` (`guardian`, `self`), `given_at`, `text`, `text_version`, `withdrawn_at`, `withdrawn_by` |
| `POST /students/me/consent/link` | none | 201 `{"link", "expires_at"}`. The student sends it; the platform sends nothing |
| `POST /students/me/consent` | `{"birth_date", "text_version", "agreed": true}` | 201, for a student of 18 or more |
| `POST /students/me/consent/withdraw` | none | 200 `{"withdrawn_at"}` |

**The guardian** (no account; the link is all they have):

| | Body | Answer |
|---|---|---|
| `POST /consents/open` | `{"token"}` | 200 `{"student_name", "text", "text_version", "expires_at"}`. Changes nothing, and needs no operation id |
| `POST /consents/` | `{"token", "text_version", "agreed": true}` | 201 `{"given_at", "withdrawal_link"}` |
| `POST /consents/withdraw` | `{"token"}` from the withdrawal link | 200 `{"withdrawn_at"}` |

- Links are `FRONTEND_URL/consent#TOKEN` and `FRONTEND_URL/consent/withdraw#TOKEN`. The token is after `#`, which a browser does not send, so it stays out of server logs: the page reads it and posts it.
- A link works once, for 24 hours. Opening it does not use it. Several may be open; consenting through one closes the others.
- The withdrawal link has no end date and is shown to the guardian once, to keep. It withdraws that one consent and no later one. If it is lost, the student's own withdrawal is the other way. Changing `SECRET_KEY` breaks every link.
- The stored consent keeps the time and the exact text. `text_version` must be the one shown, so nobody agrees to a wording they did not read.
- The birth date is asked for only when a student consents alone, is kept with that consent, and is the student's word. A date under 18 is refused and not kept.
- Withdrawing locks everything but the trial lesson at once. The plan stays on record until its end. The erasure path (D210) is not built.

Errors: 404 `consent_link_invalid`, `consent_link_expired`, `no_consent`; 409 `consent_link_used`, `consent_already_given`, `consent_text_changed`; 403 `guardian_consent_required`; the operation id errors; 401 on the student's side.

## 5. How to guard an endpoint

```python
from ..s04_entitlements.access import require_feature

@router.post("/review", dependencies=[require_feature("mathlab.review_steps")])
async def review(...): ...
```

It needs a signed-in student and answers 403 with one of these, checked in this order. `message` is Arabic and can be shown as it is.

| `code` | Extra fields | When |
|---|---|---|
| `consent_required` | `message`, `feature` | no consent in force |
| `subscription_required` | `message`, `feature`, `needed_plan` | no plan now |
| `feature_not_in_plan` | `message`, `feature`, `needed_plan` | a lower plan |
| `quota_exhausted` | `message`, `feature`, `limit`, `remaining` | only from `reserve_usage` below |

- An unknown key fails when the app starts, not when a student calls.
- **The trial lesson.** S04 has no lessons, so the module that owns the request says whether it is about one, with a dependency that answers `True` or `False`. In a trial lesson everything Basic has is open, without a plan or consent.

  ```python
  @router.get("/books/{book_id}/pages/{page}", dependencies=[require_feature("book.full_page", trial_lesson=is_trial_page)])
  ```

  The library's own are in `s05_library/trial.py`.
- `after_end=` keeps a feature open for a time after a plan that had it: `ENDED_LONG_AGO` for reading the student's own work, `LAST_SAVE` (one day) for what was on the screen. It never replaces consent.
- Where the activity is in the body: `await check_feature(db, student_id, "book.search")`, with the same two options. It writes nothing.
- Import only `access` and `usage` from S04. The boundary test refuses its `models` and `ledger`.

### A service that costs money on each use

```python
from ..s04_entitlements.usage import confirm_usage, release_usage, reserve_usage

held = await reserve_usage(db, student_id, "mathlab.review_steps", operation_id=operation_id)
try:
    result = await ask_the_model(...)
except Exception:
    await release_usage(db, held.id)   # a failure costs the student nothing
    raise
# store the result, then, once the student has received it (D207):
await confirm_usage(db, held.id)
```

- `reserve_usage` checks the right to the feature too. Each call commits, so make it with no work of your own open on `db`.
- `operation_id` is the student's action. The same id again gets the same reservation and takes nothing more; `held.state` is `confirmed` when that action was already paid for, so return the stored result and do not ask the model again. A released one can be tried again under its id.
- A reservation nobody settles stays held. D200 says to check with the provider before trying again, so nothing releases it by itself. The job that reconciles them is not built.
- The quotas are `PERIOD_QUOTAS` in `catalogue.py`, empty today: use is counted and not capped, which D195 needs for measuring. **Set them before anything is sold.**

## 6. Events

S04: `EntitlementActivated`, `EntitlementRevoked` (the entitlement's id), `UsageReserved`, `UsageConfirmed`, `UsageReleased` (the reservation's id). S01: `ConsentLinkCreated`, `ConsentGiven`, `ConsentWithdrawn`. Nobody receives them yet. A period that ends by itself sends no event.

## 7. The guarded endpoints

Wired. All the keys but one are in Basic, so any plan opens all of these; correcting a sheet is in Plus.

| Endpoint | Feature key | When a plan ends |
|---|---|---|
| `GET /library/books/{book}/pages/{page}` and `…/image` | `book.full_page` | locked |
| `GET /library/explanation` | `video.recorded` | locked |
| `PUT /practice/explanation-position` | `video.board_sync` | locked |
| `PUT /practice/sheet` | `mathlab.sheet` | a sheet saved before: always saved. A first save: for one day |
| `POST /practice/sheet/new` | `mathlab.sheet` | locked |
| `POST /practice/sheet/restore` | `mathlab.draft` | locked |
| `POST /practice/sheet/correction` | `mathlab.review_steps` (Plus) | locked |
| `POST /practice/hints/open` | `practice.hints` | locked |
| `POST /practice/solutions/opened` | `mathlab.approved_answer` | locked |
| `PUT /practice/book-place` | `book.saved_place` | locked |
| `GET /practice/explanation-position` | `video.board_sync` | open |
| `GET /practice/sheet`, `…/archived`, `…/rejected-copies/{id}` | `mathlab.draft` | open |
| `GET /practice/hints` | `practice.hints` | open |
| `GET /practice/lesson-work` | `book.lesson_end` | open |
| `GET /library/books/{book_id}/lessons/{first_page}` | `book.lesson_end` | open |

- "Open" is D196: what the student did is kept and can be read. It needs a plan that once covered them, so it opens nothing to a student who never had one.
- None of that outlives consent. Once it is withdrawn, only the trial lesson answers, and a save on an open sheet is refused with 403 `consent_required` (D246). The web keeps the work on the screen and says why.
- **Never guarded:** the lists `GET /library/books`, `…/lessons` and `…/pages`, and `GET /practice/book-places`, because «موادي» is where a student finds the trial lesson; and the account, recovery, devices, consent and support (D157 to D162, D198).
- A page with no record answers 404 before anything is said about a plan, because no plan would open it.
- The page answer carries the solutions (`mathlab.approved_answer`) with it. Both keys are in Basic, so one guard is enough today.

**The trial lesson** is S05's data, set by the loader (`docs/api-library.md`). `s05_library/trial.py` answers whether a page, an activity or a lesson is in it, and each route passes that answer to S04. Every guarded endpoint above is open in it.

## 8. A plan for a student, from the command line

For local use and tests, from `backend/`, with the settings of the API it is meant for:

```
POSTGRES_DB=platform_night uv run python scripts/grant_plan.py STUDENT basic --by local_staff [--days 30]
POSTGRES_DB=platform_night uv run python scripts/grant_plan.py STUDENT none --by local_staff
```

- It is the grant of section 3, with its rules, events and record of who did it. `none` revokes the plan in force. `--by` names an account that holds `entitlement.grant` or `entitlement.revoke`.
- It gives no consent, and a plan opens nothing without one. For a test student, use «أتممت 18 سنة؟ وافق بنفسك» on `/plan/consent`.
- Where there is no staff account, `scripts/create_first_superuser.py` makes the first one.

## 9. The web

| Address | For |
|---|---|
| `/plan` | «باقتي»: the plan and its period, the counted allowances, what it opens, and the three plans without a price |
| `/plan/consent` | the student's link, the adult's own consent, and withdrawal |
| `/consent#TOKEN`, `/consent/withdraw#TOKEN` | the guardian, without an account |

A 403 with one of the four codes is shown as a lock with the API's `message` and one next step (`web/src/components/locked.tsx`), never as an error. `FRONTEND_URL` must be the address the web is served at, or the links lead elsewhere.
