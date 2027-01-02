// A stand-in for the backend, following docs/api-auth.md, docs/api-library.md,
// docs/api-practice.md, docs/api-entitlements.md and docs/api-exams.md. In memory, for tests and for working on the front end
// alone. Never deploy it.
import { randomUUID } from "node:crypto"
import { readFileSync } from "node:fs"
import { createServer } from "node:http"

import { assistant } from "./stub-assistant.mjs"
import { examRule, exams, runningExam } from "./stub-exams.mjs"
import { plan, planRule } from "./stub-plan.mjs"
import { progress } from "./stub-progress.mjs"
import { covers, isSummary, summary, summaryRule } from "./stub-summary.mjs"
import {
  bookContents,
  bookPage,
  books,
  explanation,
  hints,
  lessonActivities,
  lessonParts,
  lessons,
  otherParts,
  pageImage,
  preparedPages,
} from "./synthetic-book.mjs"

/** The answer of the real `GET /entitlements/plans`, as it came. */
const catalogue = JSON.parse(
  readFileSync(new URL("./plans.json", import.meta.url), "utf8"),
)

/** The answer of the real `GET /study-fields`: no list of subjects is confirmed. */
const FIELDS = [
  { key: "health", name: "الصحي", subjects: null },
  { key: "stem", name: "العلوم والتكنولوجيا والهندسة", subjects: null },
  { key: "human", name: "العلوم الإنسانية والاجتماعية", subjects: null },
  { key: "business", name: "الأعمال", subjects: null },
]
const isField = (track) => FIELDS.some(({ key }) => key === track)

const students = new Map() // username -> { password, profile, devices }
const sessions = new Map() // session id -> { username, csrf, browser }
const operations = new Map() // operation id -> { body, response }

function cookies(request) {
  return Object.fromEntries(
    (request.headers.cookie ?? "").split("; ").map((part) => part.split("=")),
  )
}

async function handle(request) {
  let raw = ""
  for await (const chunk of request) raw += chunk
  const route = `${request.method} ${request.url}`
  const session = sessions.get(cookies(request).session_id)
  const csrfOk = request.headers["x-csrf-token"] === session?.csrf

  if (request.url.startsWith("/api/v1/signups/")) return signUp(request, raw)

  if (route === "POST /api/v1/auth/login") {
    const form = new URLSearchParams(raw)
    const username = form.get("username")
    if (username === "locked_out")
      return [429, { detail: "Too many attempts" }, { "Retry-After": "300" }]
    const student = students.get(username)
    if (!student || student.password !== form.get("password"))
      return [401, { detail: "Wrong username or password" }]
    const id = randomUUID()
    const csrf = randomUUID()
    const browser = cookies(request).browser_id ?? randomUUID()
    // The account before is locked: a browser holds one session (D157).
    sessions.delete(cookies(request).session_id)
    sessions.set(id, { username, csrf, browser, at: new Date().toISOString() })
    return [
      200,
      { id: 1, username, csrf_token: csrf },
      {
        "Set-Cookie": [
          `session_id=${id}; Path=/; HttpOnly; SameSite=Lax`,
          `csrf_token=${csrf}; Path=/; SameSite=Lax`,
          `browser_id=${browser}; Path=/; HttpOnly; SameSite=Lax; Max-Age=34560000`,
        ],
      },
    ]
  }

  if (route === "GET /api/v1/study-fields")
    return [200, { curriculum_version: "2026/2027", grade: 12, fields: FIELDS }]
  if (route === "GET /api/v1/entitlements/plans") return [200, catalogue]
  if (request.url.startsWith("/api/v1/entitlements/grants"))
    return staffGrant(route, JSON.parse(raw))
  if (request.url.startsWith("/api/v1/consents/")) return guardian(request, raw)
  if (request.url.startsWith("/api/v1/recovery/")) return recovery(request, raw)

  if (!session) return [401, { detail: "Not authenticated" }]

  const asking = request.headers["x-student-id"]
  if (asking && asking !== students.get(session.username).profile.id)
    return [409, { code: "another_account", message: "حساب آخر مفتوح." }]
  session.at = new Date().toISOString()

  if (route === "GET /api/v1/students/me")
    return [200, students.get(session.username).profile]

  const cover = covers(request)
  if (cover) return cover

  const own = students.get(session.username)
  if (route === "GET /api/v1/entitlements/me") return [200, myPlan(own)]
  if (request.url.startsWith("/api/v1/students/me/consent"))
    return ownConsent(own, request, raw, csrfOk)
  const mine = account(own, session, request, raw, csrfOk)
  if (mine) return mine
  const locked = guard(own, request, raw)
  if (locked) return locked
  const closed = helpGuard(own, request)
  if (closed) return closed
  const elsewhere = studyGuard(own, session, request)
  if (elsewhere) return elsewhere

  const contents = route.match(
    /^GET \/api\/v1\/library\/books\/(\w+)\/contents$/,
  )
  if (contents)
    return lessons[contents[1]]
      ? [200, { pages: bookContents(contents[1]) }]
      : [404, { code: "book_not_found" }]

  // No field's list is confirmed yet, so these are the subjects with a book.
  if (route === "GET /api/v1/library/subjects") {
    const ready = books.filter(({ grade }) => grade === own.profile.grade)
    const subjects = Map.groupBy(ready, ({ title }) => title)
    return [
      200,
      {
        complete: false,
        subjects: [...subjects].map(([title, its]) => ({
          title,
          exam: null,
          books: its,
        })),
      },
    ]
  }

  const ending = route.match(
    /^GET \/api\/v1\/library\/books\/(\w+)\/lessons\/(\d+)$/,
  )
  if (ending) {
    const parts = lessonParts(ending[1], Number(ending[2]))
    return parts ? [200, parts] : [404, { code: "lesson_not_found" }]
  }

  const library = route.match(
    /^GET \/api\/v1\/library\/books(?:\/(\w+)\/(lessons|pages)(?:\/(\d+)(\/image)?)?)?(?:\?width=\d+)?$/,
  )
  if (library) {
    const [, bookId, kind, page, image] = library
    if (!bookId) return [200, { books }]
    if (!lessons[bookId]) return [404, { code: "book_not_found" }]
    if (kind === "lessons")
      return [
        200,
        { lessons: lessons[bookId], other_parts: otherParts[bookId] },
      ]
    if (!page) return [200, { pages: preparedPages(bookId) }]
    const found = bookPage(bookId, Number(page))
    if (!found) return [404, { code: "page_not_prepared" }]
    if (!image) return [200, withoutHelp(own, found)]
    return [
      200,
      pageImage(bookId, Number(page)),
      { "Content-Type": "image/png", "Cache-Control": "private" },
    ]
  }

  const student = students.get(session.username)
  const said = assistant(student, request, raw, csrfOk, (key) =>
    refusal(student, key),
  )
  if (said) return said
  const sitting = exams(student, session, request, raw, csrfOk, takeStudy)
  if (sitting) return sitting
  const planned = plan(student, request, raw, csrfOk, () =>
    takeStudy(student, session),
  )
  if (planned) return planned
  const summed = summary(student, session, request, raw, csrfOk)
  if (summed) return summed
  const learnt = progress(student, session, request, raw, csrfOk)
  if (learnt) return learnt
  const flow = lessonFlow(student, request, raw, csrfOk)
  if (flow) return flow
  const sheets = request.url.match(
    /^\/api\/v1\/practice\/sheet\/(new|restore|archived)(?:\?activity=(.+))?$/,
  )
  if (sheets) return sheetReplaced(student, sheets, request, raw, csrfOk)

  // No model that reads sheets is set up, as on the platform today. A test
  // that wants a result answers in its place.
  if (request.url === "/api/v1/practice/sheet/correction") {
    if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
    const { activity_id, revision } = JSON.parse(raw)
    const key = `practice/sheet ${explanation(activity_id)?.activity_id}`
    const sheet = student.practice?.get(key)
    if (!sheet) return [404, { code: "no_sheet" }]
    if (sheet.revision !== revision) return [409, { code: "sheet_changed" }]
    return [
      503,
      { code: "correction_unavailable", message: "التصحيح غير جاهز بعد." },
    ]
  }

  const practice = request.url.match(
    /^\/api\/v1\/(library\/explanation|practice\/explanation-position|practice\/sheet)(?:\?activity=(.+))?$/,
  )
  if (practice) {
    const [, kind, asked] = practice
    if (request.method === "PUT" && !csrfOk)
      return [403, { detail: "CSRF token validation failed" }]
    if (request.method === "PUT" && !request.headers["idempotency-key"])
      return [400, { code: "operation_id_required" }]
    const sent = request.method === "PUT" ? JSON.parse(raw) : undefined
    const found = explanation(sent?.activity_id ?? decodeURIComponent(asked))
    if (!found) return [404, { code: "activity_not_found" }]
    if (kind === "library/explanation") return [200, found]
    student.practice ??= new Map()
    const position = kind.endsWith("position")
    const key = `${kind} ${found.activity_id}`
    // Each version of an explanation has a place of its own (D228).
    const places = position ? (student.practice.get(key) ?? {}) : undefined
    const stored = position
      ? places[sent?.explanation_version ?? Math.max(...Object.keys(places))]
      : student.practice.get(key)
    if (!sent)
      return stored
        ? [200, stored]
        : [404, { code: position ? "no_position" : "no_sheet" }]
    const { base_revision, ...content } = sent
    if (position) {
      if (stored && sent.client_sequence <= stored.client_sequence)
        return [409, { code: "stale_position", position: stored }]
      places[sent.explanation_version] = {
        ...sent,
        furthest: Math.max(stored?.furthest ?? 0, sent.position_ms),
      }
      student.practice.set(key, places)
      return [200, sent]
    }
    // The limits of backend/src/modules/s08_practice/constants.py.
    for (const [limit, maximum, received] of [
      ["strokes", 2000, sent.strokes.length],
      ["points", 30_000, sent.strokes.flatMap(({ points }) => points).length],
      ["typed_lines", 200, sent.typed.length],
      [
        "typed_line_length",
        1000,
        Math.max(0, ...sent.typed.map((line) => [...line].length)),
      ],
    ])
      if (received > maximum)
        return [422, { code: "sheet_limit", limit, maximum, received }]
    if (!stored && base_revision !== 0) return [404, { code: "no_sheet" }]
    if ((stored?.revision ?? 0) !== base_revision) {
      student.rejected = [...(student.rejected ?? []), content]
      const rejected_copy_id = randomUUID()
      return [409, { code: "sheet_conflict", sheet: stored, rejected_copy_id }]
    }
    const revision = base_revision + 1
    student.practice.set(key, { ...content, revision })
    return [200, { revision, saved_at: new Date().toISOString() }]
  }

  const shown = ({ browser, ...device }) => ({
    ...device,
    last_activity_at: new Date().toISOString(),
    current: browser === session.browser,
  })
  if (route === "GET /api/v1/students/me/devices")
    return [200, { limit: 3, devices: student.devices.map(shown) }]
  if (route.startsWith("POST /api/v1/students/me/devices")) {
    if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
    if (!request.headers["idempotency-key"])
      return [400, { code: "operation_id_required" }]
    const asked = JSON.parse(raw)
    const removed = route.match(/devices\/([^/]+)\/remove$/)?.[1]
    if (!removed) {
      if (student.devices.some((one) => one.browser === session.browser))
        return [409, { code: "device_already_registered" }]
      if (student.devices.length >= 3)
        return [409, { code: "device_limit_reached" }]
      const device = {
        id: randomUUID(),
        name: asked.name,
        created_at: new Date().toISOString(),
        browser: session.browser,
      }
      student.devices.push(device)
      return [201, shown(device)]
    }
    if (asked.password !== student.password)
      return [403, { code: "password_incorrect" }]
    const device = student.devices.find((one) => one.id === removed)
    if (!device) return [404, { code: "device_not_found" }]
    student.devices = student.devices.filter((one) => one !== device)
    if (student.study?.device === device)
      student.study = { device: null, version: student.study.version + 1 }
    const ended = [...sessions].filter(
      ([, one]) =>
        one.username === session.username && one.browser === device.browser,
    )
    for (const [id] of ended) sessions.delete(id)
    const { current } = shown(device)
    return [200, { id: removed, sessions_ended: ended.length, current }]
  }
  if (route === "POST /api/v1/auth/csrf/refresh")
    return [200, { csrf_token: session.csrf }]
  if (route === "POST /api/v1/auth/logout") {
    if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
    sessions.delete(cookies(request).session_id)
    return [
      200,
      { message: "Logged out successfully" },
      {
        "Set-Cookie": [
          "session_id=; Path=/; Max-Age=0",
          "csrf_token=; Path=/; Max-Age=0",
        ],
      },
    ]
  }
  return [404, { detail: "Not found" }]
}

const signups = new Map() // token -> what was typed, and what was confirmed
const RESEND_MS = 30_000

/**
 * The steps of `s01_identity/signup`. As the code, 000000 is wrong, 111111 has
 * expired, 222222 was guessed at too often, 333333 finds the number full, and
 * any other one is right.
 */
function signUp(request, raw) {
  const step = request.url.replace("/api/v1/signups/", "")
  const asked = JSON.parse(raw)
  const taken = (name) =>
    students.has(name) ||
    [...signups.values()].some((one) => one.verified && one.username === name)
  if (step === "username") return [200, { available: !taken(asked.username) }]

  if (step === "open") return signUpStep(step, asked, taken)

  const operationId = request.headers["idempotency-key"]
  if (!operationId) return [400, { code: "operation_id_required" }]
  const done = operations.get(operationId)
  if (done && done.body !== raw) return [409, { code: "operation_id_conflict" }]
  if (done) return [...done.response, { "Idempotency-Replayed": "true" }]
  const answer = signUpStep(step, asked, taken)
  if (answer[0] < 300)
    operations.set(operationId, { body: raw, response: answer })
  return answer
}

function signUpStep(step, asked, taken) {
  const badContact = ({ family_phone, email }) => {
    if (!/^(\+962|0)7[789]\d{7}$/.test(family_phone))
      return [422, { code: "phone_invalid" }]
    if (!/^\S+@\S+\.\S{2,}$/.test(email))
      return [422, { code: "email_invalid" }]
  }
  const sent = () => ({
    channel: "whatsapp",
    expires_at: new Date(Date.now() + 600_000).toISOString(),
    resend_at: new Date(Date.now() + RESEND_MS).toISOString(),
    codes_left: 4,
  })
  if (step === "") {
    const { username, password } = asked
    if (
      !/^[a-z0-9_]{2,32}$/.test(username) ||
      !/^.{8,}$/su.test(password) ||
      password.toLowerCase() === username
    )
      return [422, { detail: "Invalid input" }]
    const problem = badContact(asked)
    if (problem) return problem
    if (taken(username)) return [409, { code: "username_taken" }]
    const token = randomUUID()
    signups.set(token, { ...asked, verified: false })
    const expires_at = new Date(Date.now() + 3_600_000).toISOString()
    return [201, { signup_token: token, expires_at, code: sent() }]
  }

  const signup = signups.get(asked.signup_token)
  if (!signup) return [404, { code: "signup_not_found" }]
  const state = () => ({
    family_phone_verified: signup.verified,
    email_verified: false,
    ready_to_finish: signup.verified,
    expires_at: new Date(Date.now() + 3_600_000).toISOString(),
  })
  if (step === "open") {
    const { username, family_phone, email } = signup
    return [200, { ...state(), username, family_phone, email }]
  }
  if (step === "contact" || step === "code") {
    if (signup.verified) return [409, { code: "contact_already_confirmed" }]
    if (step === "contact") {
      const problem = badContact(asked)
      if (problem) return problem
      signup.family_phone = asked.family_phone
      signup.email = asked.email
    }
    return [200, sent()]
  }
  if (step === "confirm") {
    if (asked.code === "000000")
      return [403, { code: "code_wrong", attempts_left: 4 }]
    if (asked.code === "111111") return [409, { code: "code_expired" }]
    if (asked.code === "222222") return [409, { code: "code_attempts_used" }]
    if (asked.code === "333333") return [409, { code: "phone_limit_reached" }]
    if (signup.verified) return [409, { code: "code_used" }]
    if (taken(signup.username)) return [409, { code: "username_taken" }]
    signup.verified = true
    return [200, state()]
  }
  if (step === "finish") {
    const { name, grade, adult, track = null, signup_token, ...rest } = asked
    if (
      Object.keys(rest).length > 0 ||
      !/^.{2,30}$/su.test(name?.trim() ?? "") ||
      ![11, 12].includes(grade) ||
      typeof adult !== "boolean" ||
      (grade === 12 ? !isField(track) : track !== null)
    )
      return [422, { detail: "Invalid input" }]
    if (!signup.verified) return [409, { code: "contact_not_confirmed" }]
    if (students.has(signup.username)) return [409, { code: "username_taken" }]
    const profile = {
      id: randomUUID(),
      username: signup.username,
      name: name.trim(),
      grade,
      track,
      adult,
      family_phone: signup.family_phone,
      family_phone_verified: true,
      email: signup.email,
      email_verified: false,
      created_at: new Date().toISOString(),
      watermark_code: `ط-${String(4821300 + students.size)}`,
    }
    students.set(signup.username, {
      password: signup.password,
      profile,
      devices: [],
    })
    signups.delete(signup_token)
    return [201, profile]
  }
  return [404, { detail: "Not found" }]
}

const newCode = () =>
  randomUUID()
    .replaceAll("-", "")
    .slice(0, 16)
    .toUpperCase()
    .match(/.{4}/g)
    .join("-")
const plain = (code) => code.replace(/[\s-]/g, "").toUpperCase()

/** docs/api-auth.md: the study device, the sessions and the recovery code. */
function account(student, session, request, raw, csrfOk) {
  const what = request.url.replace("/api/v1/students/me/", "")
  const sent = request.method === "POST" && raw ? JSON.parse(raw) : {}
  if (!/^(field$|study-device|sessions|recovery-code)/.test(what))
    return undefined
  if (request.method === "POST" && !csrfOk)
    return [403, { detail: "CSRF token validation failed" }]
  if (request.method === "POST" && !request.headers["idempotency-key"])
    return [400, { code: "operation_id_required" }]
  const wrong = sent.password !== student.password

  if (what === "field") {
    if (!isField(sent.track)) return [422, { detail: "Invalid input" }]
    if (student.profile.grade !== 12)
      return [409, { code: "no_field_in_grade" }]
    student.profile.track = sent.track
    return [200, { track: sent.track }]
  }

  if (what === "study-device") {
    if (request.method === "GET") return [200, studyState(student, session)]
    if (sent.password && wrong) return [403, { code: "password_incorrect" }]
    const device = deviceHere(student, session)
    if (!device) return [409, NO_PLACE]
    const { study } = student
    if (study?.device === device) {
      study.confirmed ||= !!sent.password
      return [200, studyState(student, session)]
    }
    if (sent.version !== (study?.version ?? 0))
      return [
        409,
        {
          code: "study_device_changed",
          message: "تغيّر جهاز الدراسة.",
          study: studyState(student, session),
        },
      ]
    if (studyState(student, session).password_needed && !sent.password)
      return [
        403,
        { code: "study_confirmation_required", message: "اكتب كلمة المرور." },
      ]
    student.moves = sent.password ? 0 : (student.moves ?? 0) + 1
    student.study = {
      device,
      version: (study?.version ?? 0) + 1,
      confirmed: !!sent.password,
    }
    return [200, studyState(student, session)]
  }

  if (what === "recovery-code") {
    if (request.method === "GET")
      return [200, { issued_at: student.recovery?.issued_at ?? null }]
    if (wrong) return [403, { code: "password_incorrect" }]
    const issued_at = new Date().toISOString()
    student.recovery = { code: newCode(), issued_at }
    return [201, { recovery_code: student.recovery.code, issued_at }]
  }

  const own = [...sessions].filter(
    ([, { username }]) => username === session.username,
  )
  if (what === "sessions")
    return [
      200,
      {
        sessions: own
          .map(([id, one]) => {
            const device = student.devices.find(
              ({ browser }) => browser === one.browser,
            )
            return {
              id,
              device_id: device?.id ?? null,
              device_name: device?.name ?? "حاسوب، Chrome",
              signed_in_at: one.at,
              last_activity_at: one.at,
              current: one === session,
              studying: !!device && student.study?.device === device,
            }
          })
          .sort((a, b) => (a.last_activity_at < b.last_activity_at ? 1 : -1)),
      },
    ]
  if (wrong) return [403, { code: "password_incorrect" }]
  const asked = what.match(/^sessions\/(.+)\/end$/)?.[1]
  const going = own.filter(([id, one]) =>
    asked ? id === asked : one !== session,
  )
  if (asked && going.length === 0) return [404, { code: "session_not_found" }]
  for (const [id] of going) sessions.delete(id)
  return [200, { sessions_ended: going.length, current: false }]
}

const NO_PLACE = {
  code: "device_not_registered",
  message: "هذا الجهاز غير مسجّل، وعندك 3 أجهزة.",
}

/** This browser's device, registered now when there is room for it. */
function deviceHere(student, { browser }) {
  const known = student.devices.find((one) => one.browser === browser)
  if (known || student.devices.length >= 3) return known
  const created_at = new Date().toISOString()
  const device = {
    id: randomUUID(),
    name: "حاسوب، Chrome",
    created_at,
    browser,
  }
  student.devices.push(device)
  return device
}

function studyState(student, { browser }) {
  const { device, version = 0 } = student.study ?? {}
  const now = new Date().toISOString()
  const password_reason = runningExam(student)
    ? "running_exam"
    : (student.moves ?? 0) >= 6
      ? "unusual_moves"
      : null
  return {
    active_device: device
      ? {
          id: device.id,
          name: device.name,
          last_activity_at: now,
          since: device.created_at,
        }
      : null,
    here: device?.browser === browser,
    registered: student.devices.some((one) => one.browser === browser),
    version,
    password_needed: !!password_reason,
    password_reason,
  }
}

/** Studying takes the place when it is free, and is refused elsewhere (D160). */
function studyGuard(student, session, { method, url }) {
  const studies =
    /^\/api\/v1\/library\/(books\/\w+\/pages\/\d+$|explanation)/.test(url) ||
    (method !== "GET" && url.startsWith("/api/v1/practice/"))
  return studies ? takeStudy(student, session) : undefined
}

/** Why this browser may not study now, or nothing once it is the one. */
function takeStudy(student, session) {
  if (!student.study?.device) {
    const device = deviceHere(student, session)
    if (!device) return [409, NO_PLACE]
    student.study = { device, version: (student.study?.version ?? 0) + 1 }
  }
  if (student.study.device.browser === session.browser) return undefined
  return [
    409,
    {
      code: "study_on_another_device",
      message:
        "دراستك مفتوحة على جهاز آخر. انقلها إلى هذا الجهاز لتكمل من آخر عمل محفوظ.",
      study: studyState(student, session),
    },
  ]
}

/** D131, D132: no hint, explanation or solution while an exam runs. */
function helpGuard(student, { url }) {
  const help =
    /^\/api\/v1\/(library\/explanation|practice\/(hints|solutions)|progress\/mistakes)/.test(
      url,
    )
  const exam = help && runningExam(student)
  return exam && [409, { code: "exam_in_progress", ...exam }]
}

function withoutHelp(student, page) {
  const help_closed = runningExam(student) ?? null
  const elements = page.elements.map((one) =>
    help_closed && one.solution ? { ...one, solution: null } : one,
  )
  return { ...page, elements, help_closed }
}

const requests = new Map() // token -> { reference, state, asked_at, username }

/** Recovering an account, for someone who is signed in nowhere. */
function recovery(request, raw) {
  const what = request.url.replace("/api/v1/recovery/", "")
  const sent = JSON.parse(raw)
  const reset = (username) => {
    const student = students.get(username)
    student.password = sent.new_password
    for (const [id, one] of sessions)
      if (one.username === username) sessions.delete(id)
    student.recovery = { code: newCode(), issued_at: new Date().toISOString() }
    return [200, { username, recovery_code: student.recovery.code }]
  }
  if (what === "code") {
    const code = students.get(sent.username)?.recovery?.code
    if (!code || plain(code) !== plain(sent.recovery_code))
      return [403, { code: "recovery_refused" }]
    return reset(sent.username)
  }
  if (what === "requests") {
    const token = `${randomUUID()}=`
    const reference = token.slice(0, 8).toUpperCase()
    const { username } = sent
    const asked_at = new Date().toISOString()
    requests.set(token, { reference, state: "open", asked_at, username })
    const link = `${request.headers.origin}/recover/request#${token}`
    return [201, { reference, link }]
  }
  // The staff's decision, which here asks nobody who they are.
  if (what === "stub-approve") {
    for (const one of requests.values())
      if (one.reference === sent.reference) one.state = "approved"
    return [200, {}]
  }
  const asked = requests.get(sent.token)
  if (!asked) return [404, { code: "recovery_request_not_found" }]
  const { reference, state, asked_at, username } = asked
  if (what === "requests/open") {
    const approved_until = new Date(Date.now() + 86_400_000).toISOString()
    const usable = state === "approved"
    return [200, { reference, state, asked_at, approved_until, usable }]
  }
  if (state !== "approved") return [409, { code: "recovery_not_approved" }]
  asked.state = "completed"
  return reset(username)
}

const CONSENT = {
  // In the shape of the real one: named lines, one with no name, and the last.
  text: [
    "ماذا نجمع: سطر تجريبي أول، وفيه فاصلة.",
    "لماذا: سطر تجريبي ثانٍ.",
    "أين تُخزَّن: سطر تجريبي ثالث. وجملة بعده.",
    "سحب الموافقة: سطر تجريبي رابع.",
    "هذه الصفحة لا تعرض علامات الطالب ولا محادثاته.",
    "سطر تجريبي أخير، قرأت ما سبق وأوافق عليه.",
  ].join("\n"),
  adult_text: "نص تجريبي لمن أتم 18 سنة.",
  text_version: "test.draft",
}
const links = new Map() // token -> { student, expires_at, used }
const withdrawals = new Map() // token -> the consent it withdraws

const consentOf = ({ consents = [] }) =>
  consents.find(({ withdrawn_at }) => !withdrawn_at)
const heldPlans = ({ grants = [] }) =>
  grants.filter(({ starts_at }) => Date.parse(starts_at) <= Date.now())
const planOf = (student) =>
  heldPlans(student).find(({ ends_at }) => Date.parse(ends_at) > Date.now())
const feature = (key) => catalogue.features.find((one) => one.key === key)
const has = (plan, key) => feature(key).plans.includes(plan)

/** Section 5 of the contract, in its order. `kept`: the student's own work. */
function refusal(student, key, { trial = false, kept = false } = {}) {
  const needed_plan = feature(key).plans[0]
  const { title } = catalogue.plans.find((one) => one.key === needed_plan)
  if (trial && needed_plan === "basic") return undefined
  if (!consentOf(student))
    return {
      code: "consent_required",
      message: "نحتاج موافقة ولي أمرك أولًا، أو موافقتك أنت إذا أتممت 18 سنة.",
      feature: key,
    }
  const held = kept ? heldPlans(student) : [planOf(student)].filter(Boolean)
  if (held.some(({ plan }) => has(plan, key))) return undefined
  if (!planOf(student))
    return {
      code: "subscription_required",
      message: "هذه الميزة تحتاج اشتراكًا ساريًا.",
      feature: key,
      needed_plan,
    }
  return {
    code: "feature_not_in_plan",
    message: `هذه الميزة ليست ضمن باقتك. تبدأ من باقة ${title}.`,
    feature: key,
    needed_plan,
  }
}

const isTrial = (bookId, page) => {
  const trial = books.find(({ id }) => id === bookId)?.trial_lesson
  return !!trial && trial.first_page <= page && page <= trial.last_page
}
const isTrialActivity = (id) => {
  const [bookId, sheet = ""] = (id ?? "").split("/")
  return isTrial(bookId, Number(sheet.slice(1)))
}

/** Section 7: which feature each route asks for, and what stays open. */
function guard(student, { method, url }, raw) {
  const { pathname, searchParams } = new URL(url, "http://stub")
  const at = pathname.replace("/api/v1/", "")
  const page = at.match(/^library\/books\/(\w+)\/pages\/(\d+)/)
  const sent = method === "GET" || !raw ? {} : JSON.parse(raw)
  const asked = searchParams.get("activity") ?? sent?.activity_id
  const own = { trial: isTrialActivity(asked), kept: method === "GET" }
  const archived = (student.archived ?? []).find(
    ({ id }) => id === sent?.archived_sheet_id,
  )
  const lesson = [searchParams.get("book"), searchParams.get("first_page")]
  if (/^exams(\/|$)/.test(at)) {
    const [key, { lesson: of, kept }] = examRule(method, at, searchParams) ?? [
      undefined,
      {},
    ]
    const trial = !!of && isTrial(of.book_id, of.first_page)
    const locked = key && refusal(student, key, { trial, kept })
    return locked && [403, { detail: "Locked", ...locked }]
  }
  if (/^plan(\/|$)/.test(at)) {
    const [key, kept] = planRule(method, at)
    const locked = refusal(student, key, { kept })
    return locked && [403, { detail: "Locked", ...locked }]
  }
  if (isSummary(at)) {
    const key = summaryRule(at)
    const locked = refusal(student, key ?? "progress.record", { kept: true })
    if (!locked || (!key && locked.code !== "consent_required"))
      return undefined
    return [403, { detail: "Locked", ...locked }]
  }
  if (at.startsWith("progress/")) {
    const key =
      at === "progress/record" ? "progress.record" : "progress.mastery"
    const locked = refusal(student, key, { kept: method === "GET" })
    return locked && [403, { detail: "Locked", ...locked }]
  }
  const ending = at.match(/^library\/books\/(\w+)\/lessons\/(\d+)$/)
  if (ending) {
    const trial = isTrial(ending[1], Number(ending[2]))
    const locked = refusal(student, "book.lesson_end", { trial, kept: true })
    return locked && [403, { detail: "Locked", ...locked }]
  }
  const rule =
    page && bookPage(page[1], Number(page[2]))
      ? ["book.full_page", { trial: isTrial(page[1], Number(page[2])) }]
      : {
          "library/explanation": ["video.recorded", { ...own, kept: false }],
          "practice/explanation-position": ["video.board_sync", own],
          "practice/sheet":
            method === "GET"
              ? ["mathlab.draft", own]
              : ["mathlab.sheet", { ...own, kept: true }],
          "practice/sheet/new": ["mathlab.sheet", own],
          "practice/sheet/archived": ["mathlab.draft", own],
          "practice/sheet/correction": ["mathlab.review_steps", own],
          "practice/sheet/restore": [
            "mathlab.draft",
            { trial: isTrialActivity(archived?.activity) },
          ],
          "practice/hints": ["practice.hints", own],
          "practice/hints/open": ["practice.hints", own],
          "practice/solutions/opened": [
            "mathlab.approved_answer",
            { trial: !!sent?.activity_ids?.every(isTrialActivity) },
          ],
          "practice/lesson-work": [
            "book.lesson_end",
            { trial: isTrial(lesson[0], Number(lesson[1])), kept: true },
          ],
          "practice/book-place": [
            "book.saved_place",
            { trial: isTrial(sent?.book_id, sent?.page) },
          ],
        }[at]
  const refused = rule && refusal(student, ...rule)
  return refused && [403, { detail: "Locked", ...refused }]
}

function myPlan(student) {
  const period = (one) => {
    if (!one) return null
    const { title } = catalogue.plans.find(({ key }) => key === one.plan)
    const { plan, starts_at, ends_at } = one
    return { plan, title, source: "administrative", starts_at, ends_at }
  }
  const units = {
    "book.photo_search": "image",
    "video.follow_up_question": "reply",
    "mathlab.review_steps": "review",
    "video.voice_dialogue": "minute",
    "mathlab.paper_solution": "page",
  }
  return {
    current: period(planOf(student)),
    next: null,
    consented: !!consentOf(student),
    features: catalogue.features.map((one) => {
      const refused = refusal(student, one.key)
      const unit = !refused && units[one.key]
      const allowance = unit
        ? { unit, limit: null, used: 0, remaining: null, near_limit: false }
        : null
      return {
        ...one,
        open: !refused,
        locked_by: refused?.code ?? null,
        allowance,
      }
    }),
  }
}

/** The staff routes, which here ask nobody who they are. */
function staffGrant(route, sent) {
  const revoked = route.match(/grants\/([^/]+)\/revoke$/)?.[1]
  const student = [...students.values()].find(
    ({ profile, grants = [] }) =>
      profile.id === sent.student_id || grants.some(({ id }) => id === revoked),
  )
  if (!student) return [404, { code: "student_not_found" }]
  if (revoked) {
    const held = student.grants.find(({ id }) => id === revoked)
    held.ends_at = new Date().toISOString()
    return [200, held]
  }
  if (planOf(student)) return [409, { code: "entitlement_overlap" }]
  const { student_id, plan, ends_at } = sent
  const starts_at = new Date().toISOString()
  const grant = { id: randomUUID(), student_id, plan, starts_at, ends_at }
  student.grants = [...(student.grants ?? []), grant]
  return [201, grant]
}

function giveConsent(student, kind, text) {
  const given_at = new Date().toISOString()
  const consent = { kind, given_at, text, withdrawn_at: null }
  student.consents = [consent, ...(student.consents ?? [])]
  for (const link of links.values())
    if (link.student === student) link.expires_at = given_at
  return consent
}

/** Section 4, the student's side. */
function ownConsent(student, request, raw, csrfOk) {
  const what = request.url.replace("/api/v1/students/me/consent", "")
  const current = consentOf(student)
  if (request.method === "GET")
    return [
      200,
      {
        in_force: !!current,
        consent: student.consents?.[0] ?? null,
        adult_text: CONSENT.adult_text,
        text_version: CONSENT.text_version,
      },
    ]
  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  if (!request.headers["idempotency-key"])
    return [400, { code: "operation_id_required" }]
  if (what === "/withdraw") {
    if (!current) return [404, { code: "no_consent" }]
    current.withdrawn_at = new Date().toISOString()
    return [200, { withdrawn_at: current.withdrawn_at }]
  }
  if (current) return [409, { code: "consent_already_given" }]
  if (what === "/link") {
    const token = `${randomUUID()}=`
    const expires_at = new Date(Date.now() + 86_400_000).toISOString()
    links.set(token, { student, expires_at, used: false })
    return [
      201,
      { link: `${request.headers.origin}/consent#${token}`, expires_at },
    ]
  }
  const { birth_date, text_version, agreed } = JSON.parse(raw)
  if (agreed !== true || !/^\d{4}-\d{2}-\d{2}$/.test(birth_date))
    return [422, { detail: [] }]
  const adult = new Date()
  adult.setFullYear(adult.getFullYear() - 18)
  if (new Date(birth_date) > adult)
    return [403, { code: "guardian_consent_required" }]
  if (text_version !== CONSENT.text_version)
    return [409, { code: "consent_text_changed" }]
  return [201, giveConsent(student, "self", CONSENT.adult_text)]
}

/** Section 4, the guardian's side: no session, only the token. */
function guardian(request, raw) {
  const what = request.url.replace("/api/v1/consents/", "")
  const { token, text_version, agreed } = JSON.parse(raw)
  if (what !== "open" && !request.headers["idempotency-key"])
    return [400, { code: "operation_id_required" }]
  if (what === "withdraw") {
    const consent = withdrawals.get(token)
    if (!consent) return [404, { code: "consent_link_invalid" }]
    if (consent.withdrawn_at) return [404, { code: "no_consent" }]
    consent.withdrawn_at = new Date().toISOString()
    return [200, { withdrawn_at: consent.withdrawn_at }]
  }
  const link = links.get(token)
  if (!link) return [404, { code: "consent_link_invalid" }]
  if (link.used) return [409, { code: "consent_link_used" }]
  if (Date.parse(link.expires_at) <= Date.now())
    return [404, { code: "consent_link_expired" }]
  if (what === "open")
    return [
      200,
      {
        student_name: link.student.profile.name,
        text: CONSENT.text,
        text_version: CONSENT.text_version,
        expires_at: link.expires_at,
      },
    ]
  if (agreed !== true) return [422, { detail: [] }]
  if (text_version !== CONSENT.text_version)
    return [409, { code: "consent_text_changed" }]
  link.used = true
  const consent = giveConsent(link.student, "guardian", CONSENT.text)
  const withdrawal = `${randomUUID()}=`
  withdrawals.set(withdrawal, consent)
  return [
    201,
    {
      given_at: consent.given_at,
      withdrawal_link: `${request.headers.origin}/consent/withdraw#${withdrawal}`,
    },
  ]
}

/** docs/api-practice.md: a new sheet, the archived ones, and going back. */
function sheetReplaced(student, [, kind, asked], request, raw, csrfOk) {
  student.practice ??= new Map()
  student.archived ??= []
  const now = new Date().toISOString()
  if (kind === "archived") {
    const activity = explanation(decodeURIComponent(asked))?.activity_id
    const archived_sheets = student.archived
      .filter((one) => one.activity === activity)
      .sort((a, b) => b.order - a.order)
      .map(({ id, archived_at, restored_at }) => ({
        id,
        saved_at: archived_at,
        archived_at,
        restored_at,
      }))
    return [200, { activity_id: activity, archived_sheets }]
  }
  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  const operationId = request.headers["idempotency-key"]
  if (!operationId) return [400, { code: "operation_id_required" }]
  const done = operations.get(operationId)
  if (done && done.body !== raw) return [409, { code: "operation_id_conflict" }]
  if (done) return [200, done.response, { "Idempotency-Replayed": "true" }]

  const sent = JSON.parse(raw)
  const wanted = student.archived.find(
    ({ id }) => id === sent.archived_sheet_id,
  )
  if (kind === "restore" && !wanted) return [404, { code: "no_archived_sheet" }]
  const activity_id =
    wanted?.activity ?? explanation(sent.activity_id)?.activity_id
  const key = `practice/sheet ${activity_id}`
  const { revision = 0, ...content } = student.practice.get(key) ?? {}
  let put
  if (content.strokes?.length || content.typed?.length) {
    const same = JSON.stringify(content)
    put = student.archived.find(
      (one) =>
        one.activity === activity_id && JSON.stringify(one.content) === same,
    )
    if (!put) {
      put = { id: randomUUID(), activity: activity_id, content }
      put.restored_at = null
      student.archived.push(put)
    }
    archivedSoFar += 1
    Object.assign(put, { archived_at: now, order: archivedSoFar })
  }
  if (wanted) wanted.restored_at = now
  const clean = { activity_id, started_from: null, strokes: [], typed: [] }
  if (revision)
    student.practice.set(key, {
      ...(wanted?.content ?? clean),
      revision: revision + 1,
    })
  const response = {
    activity_id,
    revision: revision && revision + 1,
    archived_sheet_id: put?.id ?? null,
  }
  operations.set(operationId, { body: raw, response })
  return [200, response]
}
let archivedSoFar = 0

/** Hints, opened solutions, places in the books, and the work in a lesson. */
function lessonFlow(student, request, raw, csrfOk) {
  const { pathname, searchParams } = new URL(request.url, "http://stub")
  const what = pathname.replace("/api/v1/practice/", "")
  const reads = ["hints", "book-places", "lesson-work"]
  const writes = ["hints/open", "solutions/opened", "book-place"]
  if (![...reads, ...writes].includes(what)) return undefined
  student.helped ??= new Map()
  student.places ??= []
  const helped = (id) => student.helped.get(id) ?? new Set()
  const help = (id, one) =>
    student.helped.set(id, new Set([...helped(id), one]))
  const list = (id) => ({
    activity_id: id,
    prepared: hints[id]?.length ?? 0,
    opened: (hints[id] ?? [])
      .map((text, index) => ({ level: index + 1, text }))
      .filter(({ level }) => helped(id).has(level)),
  })

  if (what === "hints") return [200, list(searchParams.get("activity"))]
  if (what === "book-places") return [200, { places: student.places }]
  if (what === "lesson-work") {
    const book = searchParams.get("book")
    const first = Number(searchParams.get("first_page"))
    const found = lessonActivities(book, first)
    if (!found) return [404, { code: "lesson_not_found" }]
    const written = ({ strokes = [], typed = [] } = {}) =>
      strokes.length + typed.length > 0
    const activities = found.map((one) => {
      const id = one.activity_id
      const places = student.practice?.get(
        `practice/explanation-position ${id}`,
      )
      const end = explanation(id)?.duration_ms
      return {
        ...one,
        explanation: places
          ? places[1]?.furthest >= end
            ? "finished"
            : "opened"
          : null,
        hints_opened: [1, 2].filter((level) => helped(id).has(level)).length,
        solution_opened: helped(id).has("solution"),
        sheet_written:
          written(student.practice?.get(`practice/sheet ${id}`)) ||
          (student.archived ?? []).some(({ activity }) => activity === id),
      }
    })
    return [200, { book_id: book, first_page: first, activities }]
  }

  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  if (!request.headers["idempotency-key"])
    return [400, { code: "operation_id_required" }]
  const sent = JSON.parse(raw)
  if (what === "hints/open") {
    const { activity_id: id, level } = sent
    if (![1, 2].includes(level)) return [422, { detail: [] }]
    if (!hints[id]) return [404, { code: "no_hints" }]
    if (level > list(id).opened.length + 1)
      return [409, { code: "hint_out_of_order" }]
    help(id, level)
    return [200, list(id)]
  }
  if (what === "solutions/opened") {
    if (!sent.activity_ids?.length) return [422, { detail: [] }]
    for (const id of sent.activity_ids) help(id, "solution")
    return [200, { recorded: sent.activity_ids.length }]
  }
  const page = bookPage(sent.book_id, sent.page)
  if (!page) return [404, { code: "page_not_prepared" }]
  const { activity_id } = sent
  if (activity_id && !page.elements.some(({ id }) => id === activity_id))
    return [404, { code: "activity_not_found" }]
  const place = {
    ...sent,
    printed_page_number: page.printed_page_number,
    lesson_name: page.lesson?.lesson_name ?? null,
    saved_at: new Date().toISOString(),
  }
  const others = student.places.filter(
    ({ book_id }) => book_id !== sent.book_id,
  )
  student.places = [place, ...others]
  return [200, place]
}

const port = Number(process.env.PORT ?? 8000)
createServer(async (request, response) => {
  // A page that is closed while it sends must not end the stub for the others.
  const answer = await handle(request).catch((error) => {
    if (!request.destroyed) console.error(request.url, error)
    return [500, { detail: "The stub failed" }]
  })
  const [status, body, headers = {}] = answer
  response.writeHead(status, { "Content-Type": "application/json", ...headers })
  response.end(Buffer.isBuffer(body) ? body : JSON.stringify(body))
}).listen(port, "127.0.0.1", () => console.log(`Stub API on ${port}`))
