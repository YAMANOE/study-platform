# Entitlements and consent contract (S04, S01)

Status: built, 2026-12-29. Exercised with HTTP calls on a real server (database of its own, sessions in memory) and by automated tests. No existing endpoint is guarded yet: section 7 lists which should be, and by what.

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
- `fixed_limits` are the only numbers the file gives: two hints per question (S08 enforces it), three registered devices (S01 does), one active study session (not built).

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

- Links are `FRONTEND_URL/consent#TOKEN` and `FRONTEND_URL/consent/withdraw#TOKEN`. The web has neither page yet. The token is after `#`, which a browser does not send, so it stays out of server logs: the page reads it and posts it.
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

  No lesson is marked as a trial lesson today, so `is_trial_page` does not exist yet.
- Inside a service: `await check_feature(db, student_id, "book.search")`. It writes nothing.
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

## 7. Existing endpoints to guard

Not wired. The keys are from the plan file; all of these are in Basic.

| Endpoint | Feature key | Trial lesson |
|---|---|---|
| `GET /library/books`, `/library/books/{book}/lessons`, `/library/books/{book}/pages` | `book.library` | leave open: a student without a plan needs the lists to find the trial lesson |
| `GET /library/books/{book}/pages/{page}` and `…/image` | `book.full_page` | yes |
| `GET /library/explanation` | `video.recorded` | yes |
| `PUT /practice/explanation-position` (and `GET`) | `video.board_sync` | yes |
| `PUT /practice/sheet`, `POST /practice/sheet/new` | `mathlab.sheet` | yes |
| `GET /practice/sheet`, `/practice/sheet/archived`, `/practice/sheet/rejected-copies/{id}`, `POST /practice/sheet/restore` | `mathlab.draft` | yes |
| `GET /practice/hints`, `POST /practice/hints/open` | `practice.hints` | yes |
| `POST /practice/solutions/opened` | `mathlab.approved_answer` | yes |
| `GET /practice/lesson-work` | `book.lesson_end` | yes |
| `GET /practice/book-places`, `PUT /practice/book-place` | `book.saved_place` | yes |

- The page answer carries the solutions (`mathlab.approved_answer`) with it. Both keys are in Basic, so one guard is enough today.
- D196 keeps drafts and progress when a plan ends and stops only new paid work. So leave the `GET` routes of a student's own work open after a plan ends, and do not let the guard refuse the last save of a sheet that is open on the screen.
- Wiring these locks out every existing student at once, the test accounts too: none has consent or a plan.
- **Never guard** the account, recovery, devices, consent, support and payment complaints, although `rights.*` are rows of the Basic column: a student without a plan needs them (D157 to D162, D198).
