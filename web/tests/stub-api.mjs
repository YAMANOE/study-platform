// A stand-in for the backend, following docs/api-auth.md. In memory, for tests
// and for working on the front end alone. Never deploy it.
import { randomUUID } from "node:crypto"
import { createServer } from "node:http"

const students = new Map() // username -> { password, profile }
const sessions = new Map() // session id -> { username, csrf }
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

    const { username, password, family_phone = null, ...rest } = JSON.parse(raw)
    if (
      Object.keys(rest).length > 0 ||
      !/^[a-z0-9_]{2,32}$/.test(username) ||
      !/^(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[^A-Za-z0-9]).{8,}$/.test(
        password,
      ) ||
      (family_phone !== null && !/^\+?[0-9]{8,15}$/.test(family_phone))
    )
      return [422, { detail: "Invalid input" }]
    if (students.has(username)) return [409, { code: "username_taken" }]

    const profile = {
      id: randomUUID(),
      username,
      family_phone,
      created_at: new Date().toISOString(),
    }
    students.set(username, { password, profile })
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
    sessions.set(id, { username, csrf })
    return [
      200,
      { id: 1, username, csrf_token: csrf },
      {
        "Set-Cookie": [
          `session_id=${id}; Path=/; HttpOnly; SameSite=Lax`,
          `csrf_token=${csrf}; Path=/; SameSite=Lax`,
        ],
      },
    ]
  }

  if (!session) return [401, { detail: "Not authenticated" }]

  if (route === "GET /api/v1/students/me")
    return [200, students.get(session.username).profile]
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

const port = Number(process.env.PORT ?? 8000)
createServer(async (request, response) => {
  const [status, body, headers = {}] = await handle(request)
  response.writeHead(status, { "Content-Type": "application/json", ...headers })
  response.end(JSON.stringify(body))
}).listen(port, "127.0.0.1", () => console.log(`Stub API on ${port}`))
