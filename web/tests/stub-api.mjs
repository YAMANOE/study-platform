// A stand-in for the backend, following docs/api-auth.md, docs/api-library.md
// and docs/api-practice.md. In memory, for tests and for working on the front end
// alone. Never deploy it.
import { randomUUID } from "node:crypto"
import { createServer } from "node:http"

import {
  bookPage,
  books,
  explanation,
  lessons,
  pageImage,
} from "./synthetic-book.mjs"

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

  if (!session) return [401, { detail: "Not authenticated" }]

  if (route === "GET /api/v1/students/me")
    return [200, students.get(session.username).profile]

  const library = route.match(
    /^GET \/api\/v1\/library\/books(?:\/(\w+)\/(lessons|pages)(?:\/(\d+)(\/image)?)?)?$/,
  )
  if (library) {
    const [, bookId, kind, page, image] = library
    if (!bookId) return [200, { books }]
    if (!lessons[bookId]) return [404, { code: "book_not_found" }]
    if (kind === "lessons") return [200, { lessons: lessons[bookId] }]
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
    const key = `${kind} ${found.activity_id}`
    const stored = student.practice.get(key)
    const position = kind.endsWith("position")
    if (!sent)
      return stored
        ? [200, stored]
        : [404, { code: position ? "no_position" : "no_sheet" }]
    const { base_revision, ...content } = sent
    if (position) {
      if (stored && sent.client_sequence <= stored.client_sequence)
        return [409, { code: "stale_position", position: stored }]
      student.practice.set(key, sent)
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

const port = Number(process.env.PORT ?? 8000)
createServer(async (request, response) => {
  const [status, body, headers = {}] = await handle(request)
  response.writeHead(status, { "Content-Type": "application/json", ...headers })
  response.end(Buffer.isBuffer(body) ? body : JSON.stringify(body))
}).listen(port, "127.0.0.1", () => console.log(`Stub API on ${port}`))
