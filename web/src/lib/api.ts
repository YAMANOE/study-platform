/**
 * The whole API layer. Contract: docs/api-auth.md.
 * The session lives in an HttpOnly cookie; nothing is kept in localStorage.
 */
const API_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "")
const CSRF_COOKIE = "csrf_token"

export type Student = {
  /** Stable internal id (UUID). */
  id: string
  username: string
  family_phone: string | null
  created_at: string
}

export type Credentials = { username: string; password: string }
export type Registration = Credentials & { family_phone?: string }

/** `status` is 0 when no answer arrived at all. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code?: string,
    readonly retryAfterSeconds?: number,
  ) {
    super(`API error ${status}${code ? ` (${code})` : ""}`)
    this.name = "ApiError"
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/v1${path}`, {
      ...init,
      credentials: "include",
    })
  } catch {
    throw new ApiError(0)
  }

  // A proxy in front of the API can answer with something that is not JSON.
  const body = await response.json().catch(() => undefined)
  if (!response.ok) {
    const retryAfter = Number(response.headers.get("Retry-After"))
    throw new ApiError(
      response.status,
      typeof body?.code === "string" ? body.code : undefined,
      retryAfter > 0 ? retryAfter : undefined,
    )
  }
  return body as T
}

async function csrfToken(): Promise<string> {
  const cookie = document.cookie
    .split("; ")
    .find((part) => part.startsWith(`${CSRF_COOKIE}=`))
  if (cookie) return decodeURIComponent(cookie.slice(CSRF_COOKIE.length + 1))

  const fresh = await request<{ csrf_token: string }>("/auth/csrf/refresh", {
    method: "POST",
  })
  return fresh.csrf_token
}

/** The signed-in student, or `null` when nobody (or a staff account) is. */
export async function getMe(): Promise<Student | null> {
  try {
    return await request<Student>("/students/me")
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401 || error.code === "student_not_found")
        return null
    }
    throw error
  }
}

export async function login({ username, password }: Credentials) {
  await request("/auth/login", {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  })
}

/** Retrying the same sign-up must send the same `operationId`. */
export async function register(data: Registration, operationId: string) {
  await request<Student>("/students/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": operationId,
    },
    body: JSON.stringify(data),
  })
}

export async function logout() {
  try {
    await request("/auth/logout", {
      method: "POST",
      headers: { "X-CSRF-Token": await csrfToken() },
    })
  } catch (error) {
    // 401: the session had already ended, which is what was asked for.
    if (!(error instanceof ApiError && error.status === 401)) throw error
  }
}
