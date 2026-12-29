/**
 * The whole API layer. Contracts: docs/api-auth.md, docs/api-library.md,
 * docs/api-practice.md and docs/api-entitlements.md.
 * The session lives in an HttpOnly cookie; nothing is kept in localStorage.
 */
const API_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "")
const CSRF_COOKIE = "csrf_token"

export type Student = {
  /** Stable internal id (UUID). */
  id: string
  username: string
  /** The name the student sees. */
  name: string
  grade: number
  track: string | null
  family_phone: string | null
  created_at: string
  /** Drawn faintly over the book pages (D123). Says nothing about the person. */
  watermark_code?: string | null
}

export type Credentials = { username: string; password: string }
export type Registration = Credentials & {
  name: string
  grade: number
  family_phone?: string
}

export type Device = {
  id: string
  name: string
  created_at: string
  last_activity_at: string
  /** Whether this browser is that device. */
  current: boolean
}
export type DeviceList = { limit: number; devices: Device[] }

export type ReviewStatus = "unreviewed" | "reviewed"

export type Book = {
  id: string
  title: string
  kind: "student_book" | "workbook"
  grade: number
  semester: number
  page_count: number
  /** The first and the last page that can be opened, with gaps between them. */
  pages_available: [number, number]
  pages_prepared: number
  review_status: ReviewStatus
  /** Open without a plan or consent, when the subject's is in this book. */
  trial_lesson: { first_page: number; last_page: number } | null
}

export type PreparedPage = {
  page: number
  printed_page_number: string | null
}

export type Lesson = {
  unit_number: string | null
  unit_name: string | null
  lesson_number: string | null
  lesson_name: string | null
  /** PDF sheets, as in the page address, not printed numbers. */
  first_page: number
  last_page: number
  prepared: boolean
}

/** Pages in no lesson: a unit's opening or its test, an appendix. */
export type OtherPart = {
  unit_number: string | null
  unit_name: string | null
  /** The heading over the pages, or null for the opening of the unit itself. */
  title: string | null
  first_page: number
  last_page: number
}

/** `[x0, y0, x1, y1]`, fractions of the page from its top left corner. */
export type Box = [number, number, number, number]

export type BookElement = {
  id: string
  parent_id: string | null
  type: string
  reading_order: number
  bbox: Box
  /** Original text; maths is LaTeX between dollar signs. */
  text: string | null
  printed_label?: string | null
  number?: string | null
  reason?: string | null
  result?: string | null
  label?: string | null
  part_kind?: string | null
  /** Of a figure: the title printed on it. */
  title?: string | null
  /** Of a figure: `map`, `graph`, `photo` and so on. */
  figure_kind?: string | null
  /** Of a table: which side its first column is on. */
  direction?: string | null
  cells?: TableCell[] | null
  /** Of a heading: 1 is the title of the lesson. */
  level?: number | null
  /** `"unsettled"` when the reader could not settle something, else null. */
  unresolved?: string | null
  solution?: Solution | null
  /** Not in the contract yet: the page shows it only when it arrives. */
  meaning?: string | null
}

export type TableCell = {
  row: number
  column: number
  row_span: number
  column_span: number
  /** `column` or `row` when it heads one, else null. */
  header: string | null
  text: string
}

export type SolutionStep = {
  index: number
  text: string
  reason?: string | null
}

export type Solution = {
  /** Whose words `result` and `steps` are (D97, D98). */
  source: "teacher_guide" | "platform"
  source_reference?: string | null
  result?: string | null
  steps: SolutionStep[]
  /** The platform's own steps beside a guide that gives less. */
  platform_explanation?: SolutionStep[] | null
}

export type BookPage = {
  book_id: string
  page: number
  printed_page_number: string | null
  width: number
  height: number
  image_url: string
  previous_page: number | null
  next_page: number | null
  lesson: { lesson_number: string | null; lesson_name: string | null } | null
  review_status: ReviewStatus
  elements: BookElement[]
  relations: { type: string; source: string; target: string }[]
}

export type ExplanationStep = {
  id: string
  /** The numbered question it solves, when the example has several. */
  question_id?: string | null
  index: number
  text: string
  reason: string | null
  unresolved?: string | null
  start_ms: number
  end_ms: number
}

export type Explanation = {
  /** Where the activity starts: its position and sheet are kept under it. */
  activity_id: string
  status: "board_draft" | "published" | "not_prepared"
  version: number | null
  duration_ms: number | null
  question: string | null
  questions?: {
    id: string
    number: string | null
    text: string
    result: string | null
  }[]
  steps: ExplanationStep[] | null
  result: string | null
}

export type ExplanationPosition = {
  activity_id: string
  explanation_version: number
  position_ms: number
  step_index: number
  /** Grows with every write, so that a late one cannot undo a newer one. */
  client_sequence: number
}

export type SheetStart = {
  explanation_version: number
  position_ms: number
  step_index: number
}

/** The student's own work only: the board's lines are rebuilt from it. */
export type SheetWork = {
  started_from: SheetStart | null
  strokes: {
    tool: "pen" | "eraser"
    points: { x: number; y: number; p: number }[]
  }[]
  typed: string[]
}
export type StoredSheet = SheetWork & { activity_id: string; revision: number }

/** The answer when another sheet took the place of the one there was. */
export type ReplacedSheet = {
  revision: number
  /** Where the work that was on it is now, if there was any. */
  archived_sheet_id: string | null
}
export type ArchivedSheet = {
  id: string
  saved_at: string
  archived_at: string
  /** Later than `archived_at` while the student goes on from it. */
  restored_at: string | null
}

export type HintList = {
  activity_id: string
  /** How many the question has: 2, or 0. */
  prepared: number
  /** The ones this student asked for. */
  opened: { level: number; text: string }[]
}

/** Where the student stopped in one book (D54). */
export type PlaceInBook = {
  book_id: string
  page: number
  /** What was open there: an example or a question, and how (D121). */
  activity_id: string | null
  view: "question" | "explanation" | "sheet" | null
}
export type StoredPlace = PlaceInBook & {
  printed_page_number: string | null
  lesson_name: string | null
}

/** What was recorded of the student's work. It says nothing about mastery. */
export type ActivityWork = {
  activity_id: string
  page: number
  kind: "example" | "question"
  label: string | null
  number: string | null
  explanation: "opened" | "finished" | null
  hints_opened: number
  solution_opened: boolean
  sheet_written: boolean
}

export type PlanKey = "basic" | "plus" | "pro"
export type Feature = {
  key: string
  section: string
  title: string
  /** The plans that have it, the lowest first. */
  plans: PlanKey[]
}
export type PlanCatalogue = {
  plans: {
    key: PlanKey
    title: string
    feature_count: number
    /** How many of them the plan before it does not have. */
    added_count: number
  }[]
  features: Feature[]
}

export type PlanPeriod = {
  plan: PlanKey
  title: string
  starts_at: string
  ends_at: string
}
export type Allowance = {
  unit: "image" | "reply" | "review" | "minute" | "page"
  /** Null until the number is decided. Use is counted all the same. */
  limit: number | null
  used: number
  remaining: number | null
  near_limit: boolean
}
export type MyPlan = {
  current: PlanPeriod | null
  next: PlanPeriod | null
  consented: boolean
  features: (Feature & {
    open: boolean
    locked_by: string | null
    allowance: Allowance | null
  })[]
}

export type ConsentStatus = {
  in_force: boolean
  /** The last one given, withdrawn or not. */
  consent: {
    kind: "guardian" | "self"
    given_at: string
    text: string
    withdrawn_at: string | null
  } | null
  /** What a student of 18 or more agrees to alone. */
  adult_text: string
  text_version: string
}
/** What the guardian reads before agreeing. */
export type GuardianPage = {
  student_name: string
  text: string
  text_version: string
  expires_at: string
}

/** `status` is 0 when no answer arrived at all. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code?: string,
    readonly retryAfterSeconds?: number,
    /** What the server sent with its refusal, as it came. */
    readonly body?: unknown,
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
      body,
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

export function getDevices() {
  return request<DeviceList>("/students/me/devices")
}

export async function getBooks() {
  return (await request<{ books: Book[] }>("/library/books")).books
}

export function getBookIndex(bookId: string) {
  const path = `/library/books/${encodeURIComponent(bookId)}/lessons`
  return request<{ lessons: Lesson[]; other_parts: OtherPart[] }>(path)
}

export async function getPreparedPages(bookId: string) {
  const path = `/library/books/${encodeURIComponent(bookId)}/pages`
  return (await request<{ pages: PreparedPage[] }>(path)).pages
}

export async function getBookPage(bookId: string, page: number) {
  const path = `/library/books/${encodeURIComponent(bookId)}/pages/${page}`
  const data = await request<BookPage>(path)
  return { ...data, image_url: `${API_URL}${data.image_url}` }
}

const activity = (id: string) => `activity=${encodeURIComponent(id)}`

export function getExplanation(id: string) {
  return request<Explanation>(`/library/explanation?${activity(id)}`)
}

/** Null when nothing is stored yet, which the API answers with a 404. */
async function orNull<T>(code: string, asked: Promise<T>) {
  try {
    return await asked
  } catch (error) {
    if (error instanceof ApiError && error.code === code) return null
    throw error
  }
}

export function getExplanationPosition(id: string) {
  const path = `/practice/explanation-position?${activity(id)}`
  return orNull("no_position", request<ExplanationPosition>(path))
}

export function getSheet(id: string) {
  const path = `/practice/sheet?${activity(id)}`
  return orNull("no_sheet", request<StoredSheet>(path))
}

async function write<T>(
  method: "PUT" | "POST",
  path: string,
  body: string,
  operationId: string,
  init?: RequestInit,
) {
  return request<T>(path, {
    ...init,
    method,
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": operationId,
      "X-CSRF-Token": await csrfToken(),
    },
    body,
  })
}

export function putExplanationPosition(body: string, operationId: string) {
  // It is small, and must still leave when the student closes the page.
  const init = { keepalive: true }
  const path = "/practice/explanation-position"
  return write("PUT", path, body, operationId, init)
}

export function putSheet(body: string, operationId: string) {
  const path = "/practice/sheet"
  return write<{ revision: number }>("PUT", path, body, operationId)
}

/** Archives the sheet of an activity and leaves a clean one (D180). */
export function startNewSheet(id: string, operationId: string) {
  const body = JSON.stringify({ activity_id: id })
  const path = "/practice/sheet/new"
  return write<ReplacedSheet>("POST", path, body, operationId)
}

/** Archives the sheet there is now, and puts this one in its place. */
export function restoreSheet(archivedId: string, operationId: string) {
  const body = JSON.stringify({ archived_sheet_id: archivedId })
  const path = "/practice/sheet/restore"
  return write<ReplacedSheet>("POST", path, body, operationId)
}

/** The last one put away comes first. */
export async function getArchivedSheets(id: string) {
  const path = `/practice/sheet/archived?${activity(id)}`
  return (await request<{ archived_sheets: ArchivedSheet[] }>(path))
    .archived_sheets
}

export function getHints(id: string) {
  return request<HintList>(`/practice/hints?${activity(id)}`)
}

export function openHint(id: string, level: number, operationId: string) {
  const body = JSON.stringify({ activity_id: id, level })
  return write<HintList>("POST", "/practice/hints/open", body, operationId)
}

export function postSolutionsOpened(body: string, operationId: string) {
  const path = "/practice/solutions/opened"
  return write("POST", path, body, operationId, { keepalive: true })
}

export async function getBookPlaces() {
  const path = "/practice/book-places"
  return (await request<{ places: StoredPlace[] }>(path)).places
}

export function putBookPlace(body: string, operationId: string) {
  const init = { keepalive: true }
  return write("PUT", "/practice/book-place", body, operationId, init)
}

export async function getLessonWork(bookId: string, firstPage: number) {
  const book = encodeURIComponent(bookId)
  const path = `/practice/lesson-work?book=${book}&first_page=${firstPage}`
  return (await request<{ activities: ActivityWork[] }>(path)).activities
}

export function getPlans() {
  return request<PlanCatalogue>("/entitlements/plans")
}

export function getMyPlan() {
  return request<MyPlan>("/entitlements/me")
}

export function getConsent() {
  return request<ConsentStatus>("/students/me/consent")
}

/** The student sends it. The platform sends nothing (D246). */
export function createConsentLink(operationId: string) {
  const path = "/students/me/consent/link"
  return write<{ link: string; expires_at: string }>(
    "POST",
    path,
    "null",
    operationId,
  )
}

export function consentAsAdult(
  data: { birth_date: string; text_version: string },
  operationId: string,
) {
  const body = JSON.stringify({ ...data, agreed: true })
  return write("POST", "/students/me/consent", body, operationId)
}

export function withdrawConsent(operationId: string) {
  return write("POST", "/students/me/consent/withdraw", "null", operationId)
}

/** The guardian has no account: the token of the link is all they send. */
function fromLink<T>(path: string, body: object, operationId?: string) {
  return request<T>(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(operationId && { "Idempotency-Key": operationId }),
    },
    body: JSON.stringify(body),
  })
}

export function openConsentLink(token: string) {
  return fromLink<GuardianPage>("/consents/open", { token })
}

export function consentAsGuardian(
  data: { token: string; text_version: string },
  operationId: string,
) {
  return fromLink<{ given_at: string; withdrawal_link: string }>(
    "/consents/",
    { ...data, agreed: true },
    operationId,
  )
}

export function withdrawAsGuardian(token: string, operationId: string) {
  return fromLink("/consents/withdraw", { token }, operationId)
}

/** Registers this browser. The server recognises it by a cookie. */
export async function addDevice(name: string, operationId: string) {
  await request<Device>("/students/me/devices", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": operationId,
      "X-CSRF-Token": await csrfToken(),
    },
    body: JSON.stringify({ name }),
  })
}

export async function removeDevice(
  { id, password }: { id: string; password: string },
  operationId: string,
) {
  return request<{ sessions_ended: number; current: boolean }>(
    `/students/me/devices/${id}/remove`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": operationId,
        "X-CSRF-Token": await csrfToken(),
      },
      body: JSON.stringify({ password }),
    },
  )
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
