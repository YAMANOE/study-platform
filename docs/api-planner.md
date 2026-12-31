# Study plan contract (S11)

Status: built, 2026-12-31. Exercised by automated tests on PostgreSQL, by `web/tests/planner.spec.ts` against the stub, and in a browser against the real API with the real books of grades 11 and 12.

Source decisions: D143 (what is fixed, protected or flexible, limits, undo), D144 (making the plan, the preview), D145 (exams), D54, D55 and D121 (a task opens its place in the book), D146 and D241 (opening completes nothing), D233 (a missed task keeps being accounted for), D212 (older writes are refused), and `Student-Plans-AR.md` (by hand from Basic, the planner from Plus). S11 owns the plan: the D200 table gives it "أدلة الإتقان والتأسيس ودفتر الأخطاء والجدول". The code is `backend/src/modules/s11_progress/planner/`.

All paths start with `/api/v1/plan`. A signed-in student session is required, and every answer is about that student alone. Every write needs `X-CSRF-Token`, `Idempotency-Key` and the active study device, as in `docs/api-auth.md`. The preview writes nothing, so it needs no operation id.

**Time** is the wall clock of Jordan (`Asia/Amman`): a `day` (`2027-01-12`) and `start_minute`, minutes since midnight in fives. The week begins on Sunday, and weekday 0 is Sunday.

## 1. What a plan opens

| Endpoint | Feature key | From | When a plan ends |
|---|---|---|---|
| `GET /plan`, `/tasks/{id}`, `/setup` | `plan.manual_week` | Basic | open |
| writes to `/tasks…`, `PUT /settings` | `plan.manual_week` | Basic | locked |
| `POST /preview`, `/apply`, `/undo` | `plan.smart` | Plus | locked |

A locked one answers 403 with the `code` and the Arabic `message` of `docs/api-entitlements.md`.

## 2. Reading: `GET /plan?first=…&last=…`

At most 62 days (else 422 `plan_days`).

```json
{"today": "2027-01-12", "minute": 981, "empty": false, "last_plan": "…", "daily_limit_minutes": 120,
 "tasks": [], "waiting": [], "exams": [{"subject": "…", "day": "2027-01-20"}],
 "protected": [{"day": "2027-01-13", "start_minute": 960, "end_minute": 1050, "label": "حصة خصوصية", "subject": "…"}]}
```

`tasks` are on those days, in order. `waiting` is what has no day, or was missed before those days. `empty` is true until the first task is ever made. `last_plan` is the plan of the planner that can still be taken back.

A task:

```json
{"id": "…", "version": 3, "subject": "…", "book_id": "…", "book_kind": "student_book",
 "lesson": {"book_id": "…", "first_page": 103, "lesson_number": "3", "lesson_name": "…", "unit_number": "3", "unit_name": "…"},
 "page": 103, "printed_page_number": "103", "last_page": 106, "activity_id": null,
 "day": "2027-01-12", "start_minute": 960, "minutes": 45, "pinned": false,
 "origin": "planner", "reason": "next_in_book", "state": "planned", "done_by": null,
 "moved_from": {"day": "2027-01-11", "start_minute": 1020}, "can_undo": true}
```

`state` is worked out at each reading, so no job has to run:

- `done`: `done_by` is `student` (a tick, which says nothing of mastery) or `evidence`.
- `missed`: its day is over, or its hour is over and it was never begun. It is never deleted, moved or called done by itself.
- `started`: opened from the plan, or a bank question of its lesson was answered that day.
- `planned`: the rest.

**Evidence.** Handing in the exam of a lesson completes the tasks to study that lesson that existed by then and are not on a later day. A task on one question is not completed by it. `PracticeScored` only begins the lesson's task of that day. Opening, listening, hints and solutions complete nothing. A sheet written in MathLab does not either: nothing reads it yet.

## 3. Tasks

| Request | Body | Does |
|---|---|---|
| `POST /tasks` (201) | `place`, `day`, `start_minute`, `minutes` (45) | adds one by hand |
| `PATCH /tasks/{id}` | `version`, and any of `place`, `when` (`day`, `start_minute`), `minutes`, `pinned` | changes, moves, pins |
| `POST /tasks/{id}/start` | none | begun |
| `POST /tasks/{id}/done` | `version`, `done` | the student's tick, or not |
| `POST /tasks/{id}/remove` | `version` | removes it |
| `POST /tasks/{id}/undo` | `version` | takes the last change back, also a removal. Once |

`place` is `{"book_id": "…"}` with `first_page` (a whole lesson), `page` or `activity_id`; the narrowest one counts. `minutes` is 5 to 240.

- One hour holds one thing: another task or a protected time there is 409 `plan_time_taken`. A day holds any number without an hour. Changes of one student wait for each other, so of two at once one is refused.
- A new time that has passed is 422 `plan_time_past`. Undo may go back to one.
- An older `version` is 409 `plan_task_changed`, with the present `task`. A finished one is not changed (`plan_task_done`). More than 400 open tasks is `plan_full`. Others: `plan_nothing_to_undo`, `plan_over_midnight`, `plan_too_far` (more than a year), 404 `plan_task_not_found`.
- The pin is against the planner. The student moves a pinned task as any other. Without an hour there is nothing to pin.
- The day's limit binds the planner. A task by hand may pass it; the screen says so.

These errors carry an Arabic `message` to show as it is, except the 404, `plan_days`, `plan_too_far`, `plan_over_midnight` and `plan_unknown_choice`, which the screens do not lead to.

## 4. The student's time

`GET /plan/setup` answers `version` (0 while nothing is saved), `settings`, `today`, and `subjects`: the lessons of each subject of the grade in the order they are studied, which are `behind` the student, and `begins_at`.

```json
{"daily_limit_minutes": 120, "session_minutes": 45,
 "free": [{"weekday": 0, "start_minute": 960, "end_minute": 1140}],
 "protected": [{"label": "حصة خصوصية", "subject": "…", "weekday": 3, "day": null, "start_minute": 960, "end_minute": 1050}],
 "exams": [{"subject": "…", "day": "2027-01-20"}],
 "subjects": [{"subject": "…", "included": true, "book_id": "…", "first_page": 103}]}
```

A protected time is weekly (`weekday`) or once (`day`). `PUT /plan/settings` with `{"version", "settings"}` saves them and moves no task. An older version is 409 `plan_settings_changed`.

## 5. The planner

`POST /plan/preview` takes settings and answers the plan they would give. It changes nothing, however often it is asked. `POST /plan/apply` takes `{"version", "settings", "fingerprint"}` and saves the settings and the plan together. If the plan would no longer be the one that was seen: 409 `plan_preview_stale`, and nothing is saved. If nothing fits: 422 `plan_empty`. `POST /plan/undo` takes the last plan back.

The rule is in `schedule.py`. It is pure, calls no model, and gives the same plan for the same inputs:

1. **Days**: from now to the Saturday of next week, so there is always one whole week ahead.
2. **Lines**: each subject is its student's book in order, the workbook's lesson behind the same lesson. It begins at the lesson the student named, else the one they stopped reading in, else the first.
3. **Left out**: a lesson whose exam was handed in, or whose every activity was written on or its explanation finished; and pages covered by finished tasks or by ones that stay.
4. **Length**: 10 minutes for a page of the student's book and 15 for one of the workbook, cut into sessions of the student's length over whole pages.
5. **Hours**: only those the student called free, from the earliest, on quarter hours, never over a protected time or a task that stays, nor over the day's limit (tasks that stay count), with 15 minutes between two sessions.
6. **Turns**: the subject with the fewest sessions so far, then the library's order. A subject whose exam is within 7 days goes first, at most two sessions a day while another subject waits.
7. **Replaced**: open tasks the planner made before, missed ones included. The student's own, the pinned, the finished, and those begun today stay. So missed work is shared out again within the limit and never heaped on tomorrow.

`subjects` in the answer says what the plan reaches: lessons finished by the last day, lessons after it, the day the last one would end at this pace (null when not within a year), and those that would not be ready before the exam. A lesson and its part of the workbook count as one.

Undo removes the sessions the student has not touched, and brings the replaced ones back to their hours. One whose hour was taken since returns without an hour. The saved times stay.

## 6. Events

`PlanTaskAdded`, `PlanTaskChanged`, `PlanTaskDone`, `PlanTaskRemoved` (the task and its version), `PlanApplied`, `PlanUndone` (the plan), `PlanSettingsSaved` (the student), each in the transaction of its change. Nobody receives them yet; reminders are S14's.

S11 now receives `PracticeScored` too, for the plan alone.

## 7. The web

| Address | For |
|---|---|
| `/`, `/?day=…` | a day: its hours, the task of the moment, adding one |
| `/week`, `/week?from=…` | a week: dragging on a wide screen, a list with «غيّر الموعد» on a phone |
| `/?add=…`, `/week?add=…` | the form of a task by hand |
| `/task/{id}` | one task on the real page |
| `/arrange` | «أنشئ خطتي» and «جرّب قبل ما تعتمد» |

## 8. Not built

«خفّف يومي», «عندي 10 دقايق», the emergency plan by level of mastery (D145), the plan by voice or conversation, moving flexible tasks by itself with a standing permission (D143), periodic reviews in the plan (D141, D142: nothing says yet what is due), reminders (D147 to D149), and tasks for a subject whose books are not in the library.
