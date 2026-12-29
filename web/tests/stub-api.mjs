// A stand-in for the backend, following docs/api-auth.md, docs/api-library.md,
// docs/api-practice.md and docs/api-entitlements.md. In memory, for tests and for working on the front end
// alone. Never deploy it.
import { randomUUID } from "node:crypto"
import { readFileSync } from "node:fs"
import { createServer } from "node:http"

import {
  bookPage,
  books,
  explanation,
  hints,
  lessonActivities,
  lessons,
  otherParts,
  pageImage,
  preparedPages,
} from "./synthetic-book.mjs"

/** The answer of the real `GET /entitlements/plans`, as it came. */
const catalogue = JSON.parse(
  readFileSync(new URL("./plans.json", import.meta.url), "utf8"),
)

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

  if (route === "POST /api/v1/students/") {
    const operationId = request.headers["idempotency-key"]
    if (!operationId) return [400, { code: "operation_id_required" }]
    const done = operations.get(operationId)
    if (done && done.body !== raw)
      return [409, { code: "operation_id_conflict" }]
    if (done) return [201, done.response, { "Idempotency-Replayed": "true" }]

    const {
      username,
      password,
      name,
      grade,
      track = null,
      family_phone = null,
      ...rest
    } = JSON.parse(raw)
    if (
      Object.keys(rest).length > 0 ||
      !/^[a-z0-9_]{2,32}$/.test(username) ||
      !/^.{8,}$/su.test(password) ||
      password.toLowerCase() === username ||
      !/^.{2,30}$/su.test(name?.trim() ?? "") ||
      ![11, 12].includes(grade) ||
      (family_phone !== null && !/^\+?[0-9]{8,15}$/.test(family_phone))
    )
      return [422, { detail: "Invalid input" }]
    if (students.has(username)) return [409, { code: "username_taken" }]

    const profile = {
      id: randomUUID(),
      username,
      name: name.trim(),
      grade,
      track,
      family_phone,
      created_at: new Date().toISOString(),
      watermark_code: `ط-${String(4821300 + students.size)}`,
    }
    students.set(username, { password, profile, devices: [] })
    operations.set(operationId, { body: raw, response: profile })
    return [201, profile]
  }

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
    sessions.set(id, { username, csrf, browser })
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

  if (route === "GET /api/v1/entitlements/plans") return [200, catalogue]
  if (request.url.startsWith("/api/v1/entitlements/grants"))
    return staffGrant(route, JSON.parse(raw))
  if (request.url.startsWith("/api/v1/consents/")) return guardian(request, raw)

  if (!session) return [401, { detail: "Not authenticated" }]

  if (route === "GET /api/v1/students/me")
    return [200, students.get(session.username).profile]

  const own = students.get(session.username)
  if (route === "GET /api/v1/entitlements/me") return [200, myPlan(own)]
  if (request.url.startsWith("/api/v1/students/me/consent"))
    return ownConsent(own, request, raw, csrfOk)
  const locked = guard(own, request, raw)
  if (locked) return locked

  const library = route.match(
    /^GET \/api\/v1\/library\/books(?:\/(\w+)\/(lessons|pages)(?:\/(\d+)(\/image)?)?)?$/,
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
    if (!image) return [200, found]
    return [
      200,
      pageImage(bookId, Number(page)),
      { "Content-Type": "image/png", "Cache-Control": "private" },
    ]
  }

  const student = students.get(session.username)
  const flow = lessonFlow(student, request, raw, csrfOk)
  if (flow) return flow
  const sheets = request.url.match(
    /^\/api\/v1\/practice\/sheet\/(new|restore|archived)(?:\?activity=(.+))?$/,
  )
  if (sheets) return sheetReplaced(student, sheets, request, raw, csrfOk)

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

const CONSENT = {
  text: "نص تجريبي للموافقة.\nالسطر الثاني من النص.",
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
  }
  const others = student.places.filter(
    ({ book_id }) => book_id !== sent.book_id,
  )
  student.places = [place, ...others]
  return [200, place]
}

const port = Number(process.env.PORT ?? 8000)
createServer(async (request, response) => {
  const [status, body, headers = {}] = await handle(request)
  response.writeHead(status, { "Content-Type": "application/json", ...headers })
  response.end(Buffer.isBuffer(body) ? body : JSON.stringify(body))
}).listen(port, "127.0.0.1", () => console.log(`Stub API on ${port}`))
