/**
 * The whole API layer. Contracts: docs/api-assistant.md, docs/api-auth.md, docs/api-library.md,
 * docs/api-practice.md, docs/api-entitlements.md, docs/api-exams.md and
 * docs/api-student-summary.md.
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

/** «الحقل» of grade 12 (D248). */
export type StudyField = {
  key: string
  name: string
}

export type Credentials = { username: string; password: string }
/** Step 1 of a new account. The phone and the email are both required. */
export type SignupStart = Credentials & { family_phone: string; email: string }
/** What the page needs for its clock. It does not say that a message arrived. */
export type CodeSent = {
  channel: "whatsapp" | "email"
  expires_at: string
  /** From when another one may be asked for. */
  resend_at: string
  codes_left: number
}
export type SignupState = {
  family_phone_verified: boolean
  email_verified: boolean
  /** Whether enough is confirmed for the last step. */
  ready_to_finish: boolean
  expires_at: string
}
export type SignupProfile = {
  name: string
  grade: number
  /** What the student said, and no consent (D246). */
  adult: boolean
  /** Of grade 12 only: the `key` of a `StudyField`. */
  track?: string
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

export type StudyDevice = {
  /** Null when no device studies now. */
  active_device: {
    id: string
    name: string
    last_activity_at: string
    /** When study came to it. */
    since: string
  } | null
  /** Whether it is this browser. */
  here: boolean
  registered: boolean
  /** Goes back with a move, so that of two at once one is refused. */
  version: number
  /** The next move asks for the password. */
  password_needed: boolean
  password_reason: "running_exam" | "unusual_moves" | null
}

export type OpenSession = {
  id: string
  device_id: string | null
  device_name: string
  signed_in_at: string
  last_activity_at: string
  current: boolean
  studying: boolean
}

/** What the end of a recovery gives: the next code, shown once. */
export type Recovered = { username: string; recovery_code: string }
export type RecoveryStatus = {
  reference: string
  state: "open" | "referred" | "approved" | "refused" | "completed"
  asked_at: string
  approved_until: string | null
  usable: boolean
}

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
  cover_url?: string | null
}

/** «موادي»: a subject of the student, with the books that are ready. */
export type SubjectRead = {
  title: string
  books: Book[]
}
export type SubjectList = {
  /** These are all the subjects of the field, and not only those with a book. */
  complete: boolean
  subjects: SubjectRead[]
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

/** The exam under way that keeps hints, explanations and solutions closed. */
export type RunningExam = { attempt_id: string; message: string }

/** Blank rows of the page, from the first to the last, as parts of its height. */
export type BlankRows = [number, number]

/** Examples and questions with one opening above them and one below. */
export type LayoutRow = {
  /** The page is cut at the last of these. */
  above: BlankRows
  /** And at the first of these. */
  below: BlankRows
  /** Where the side of a frame crosses the opening at their right. */
  frame: number | null
  /** One under the other, and not side by side. */
  stacked: boolean
  /** Element ids, from the left, or from the top when stacked. */
  units: string[]
}

/** A part of the page that opens in columns, from the right. */
export type LayoutSplit = {
  top: number
  bottom: number
  columns: { left: number; right: number; rows: LayoutRows }[]
}

export type LayoutRows = (LayoutRow | LayoutSplit)[]

/** Where the page opens so that nothing of ours lies on its print. */
export type PageLayout = {
  rows: LayoutRows
  /** The pieces it is read in on a phone, in reading order. */
  parts: {
    box: Box
    side: "right" | "left" | "middle"
    /** The example or question it is. */
    unit: string | null
  }[]
  /** The figures whose parts have names, with a blank row under each. */
  figures: { id: string; cut: number }[]
}

/** A printed line of the book's own contents page. */
export type ContentsLine = {
  kind: "unit" | "lesson" | "part"
  /** «الدرس 1», as printed. */
  label: string | null
  title: string
  printed_page_number: string | null
  /** The sheet it opens, or null when that is not prepared. */
  page: number | null
  /** The sheet its lesson starts on. */
  first_page: number | null
  /** Which unit of this page it stands under. */
  unit: number
  words: Box
  /** The left and right edge of the printed page number. */
  number: [number, number] | null
}

export type ContentsPage = PreparedPage & {
  width: number
  height: number
  image_url: string
  image_widths?: number[]
  lines: ContentsLine[]
}

export type BookPage = {
  book_id: string
  page: number
  printed_page_number: string | null
  width: number
  height: number
  image_url: string
  /** What the image can be asked for in, in pixels. The last is its own. */
  image_widths?: number[]
  previous_page: number | null
  next_page: number | null
  lesson: {
    lesson_number: string | null
    lesson_name: string | null
    first_page: number
    last_page: number
  } | null
  review_status: ReviewStatus
  /** Null when the server could not read the picture. */
  layout: PageLayout | null
  elements: BookElement[]
  relations: { type: string; source: string; target: string }[]
  /** Then `solution` is null on every question of the page. */
  help_closed?: RunningExam | null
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
  not_prepared_reason?: "no_steps" | "page_missing" | null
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
  /** The recorded explanation. Left out or null, its steps are played instead. */
  video_url?: string | null
  /** WebVTT of what is said in it. */
  captions_url?: string | null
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

/** One line of ink, as points and never as a picture. */
export type SheetStroke = {
  /** «eraser» is only on sheets from before the board: there it was a stroke. */
  tool: "pen" | "eraser"
  /** In columns of writing (docs/api-practice.md, section 3). `p` is pressure. */
  points: { x: number; y: number; p: number }[]
  /** The name and not the tone, which follows light and dark. */
  color?: "blue" | "green" | "violet" | "rose"
  width?: "thin" | "bold"
  /** Set aside by the student: not part of the solution (D112). */
  draft?: boolean
}

/** The student's own work only: the board's lines are rebuilt from it. */
export type SheetWork = {
  started_from: SheetStart | null
  strokes: SheetStroke[]
  typed: string[]
}
export type StoredSheet = SheetWork & { activity_id: string; revision: number }

export type Verdict =
  "right" | "first_wrong" | "follows_wrong" | "unfinished" | "unreadable"

/** What came of «صحّح حلّي». */
export type Correction = {
  activity_id: string
  revision: number
  /** Made up by the stand-in of development, which read nothing. */
  sample: boolean
  complete: boolean
  lines: {
    number: number
    /** Left, top, right, bottom, in the units of the strokes. Null if typed. */
    box: [number, number, number, number] | null
    typed: number | null
    verdict: Verdict
    reason: string | null
    model_step: number | null
  }[]
}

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
  saved_at?: string
}

/** What was recorded of the student's work. It says nothing about mastery. */
export type ActivityWork = {
  activity_id: string
  page: number
  kind: "example" | "question"
  label: string | null
  number: string | null
  /** Where it is on its page. */
  box: Box
  explanation: "opened" | "finished" | null
  hints_opened: number
  solution_opened: boolean
  sheet_written: boolean
}

/** A page of a lesson as a picture, to be shown small or cut. */
export type LessonPicture = PreparedPage & {
  width: number
  height: number
  image_url: string
  image_widths?: number[]
}

/** What a lesson's end is made of. Every name in it is the book's own. */
export type LessonParts = {
  first_page: number
  last_page: number
  pages: LessonPicture[]
  /** The rules, theorems and definitions printed in a box. */
  laws: {
    id: string
    page: number
    label: string
    name: string | null
    box: Box
    /** The first example printed after it. */
    example: { activity_id: string; page: number; label: string } | null
  }[]
  /** The boxes to check oneself, which are «اختبر نفسك» (D255). */
  checks: {
    id: string
    page: number
    label: string
    box: Box
    questions: string[]
  }[]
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

export type AttemptSummary = {
  id: string
  state: "in_progress" | "submitted"
  started_at: string
  submitted_at: string | null
  score: number | null
  percentage: number | null
  /** Where one in progress stands for this device. Null once submitted. */
  running: {
    /** Of the time that is left when this device goes on with it now. */
    remaining_ms: number
    ends_at: string
    stopped_by_fault: boolean
    answered: number
    other_device: boolean
  } | null
}
export type LessonRef = { book_id: string; first_page: number }
/** What is known of an exam before starting it (D131). */
export type Exam = {
  id: string
  title: string
  subject: string
  grade: number
  kind: "lesson" | "unit"
  scope: string
  /** The lessons it covers, by the sheet each starts on. May be empty. */
  lessons: LessonRef[]
  duration_minutes: number
  question_count: number
  total_marks: number
  /** Then a lost connection does not stop the clock (D130). */
  counted_by_school: boolean
  outage_allowance_seconds: number
  review_status: ReviewStatus
  attempt: AttemptSummary | null
}
export type ExamQuestion = {
  id: string
  text: string
  figure: { svg: string; description: string | null } | null
  options: { id: string; text: string }[]
  marks: number
}
export type Receipt = {
  receipt_id: string
  submitted_at: string
  submitted_by: "student" | "time"
  answered: number
  question_count: number
}
export type AttemptClock = {
  remaining_ms: number
  /** If nothing stops the clock from now on. */
  ends_at: string
  /** Of the five minutes for a lost connection, for the whole attempt. */
  allowance_left_ms: number
  stopped_by_fault: boolean
  contact_every_ms: number
}
/** One of `clock` and `receipt` is there. */
export type AttemptStatus = {
  id: string
  exam_id: string
  state: "in_progress" | "submitted"
  clock: AttemptClock | null
  receipt: Receipt | null
}
export type StoredAnswer = {
  question_id: string
  option_id: string | null
  /** Grows with every choice, so that a late one cannot undo a newer one. */
  sequence: number
  marked: boolean
}
export type Attempt = AttemptStatus & {
  title: string
  subject: string
  kind: Exam["kind"]
  counted_by_school: boolean
  questions: ExamQuestion[]
  answers: StoredAnswer[]
}
export type ReviewedQuestion = ExamQuestion & {
  option_id: string | null
  outcome: "correct" | "wrong" | "blank"
  answer: string
  solution: string[]
  why_wrong: string | null
  /** Told only here, after the submission. */
  lesson: LessonRef | null
  spent_seconds: number
  changes: { option_id: string; saved_at: string }[]
}
export type ExamResult = {
  exam_id: string
  title: string
  subject: string
  kind: Exam["kind"]
  review_status: ReviewStatus
  started_at: string
  receipt: Receipt
  score: number
  total_marks: number
  percentage: number
  correct: number
  wrong: number
  blank: number
  questions: ReviewedQuestion[]
}

/** Counts of what happened. They judge nothing (docs/api-progress.md). */
export type Tally = { correct: number; wrong: number; blank: number }
export type LessonPlace = {
  book_id: string
  first_page: number
  lesson_number: string | null
  lesson_name: string | null
  unit_number: string | null
  unit_name: string | null
}
/** An idea the student met in exams, with each answered question on it. */
export type IdeaRecord = Tally & {
  idea: string
  /** The first one first. A question left blank is none. */
  tries: {
    attempt_id: string
    exam_title: string
    question_number: number
    submitted_at: string
    outcome: "correct" | "wrong"
  }[]
}
export type SubjectRecord = Tally & {
  subject: string
  grade: number
  exams: (Tally & {
    attempt_id: string
    title: string
    submitted_at: string
    score: number
    total_marks: number
  })[]
  /** Questions whose exam names no idea for them. */
  without_idea: number
  ideas: IdeaRecord[]
  lessons: (Tally & {
    lesson: LessonPlace
    /** By name, those its own exams asked about. */
    ideas: string[]
    /** Questions where a hint or the solution was opened. */
    hints: number
    solutions: number
  })[]
}
export type MistakeState = "active" | "reviewed"
/** A card of «دفتر أخطائي» (D141). */
export type Mistake = {
  id: string
  subject: string
  idea: string | null
  /** Null while no attempt proves one. */
  cause: string | null
  state: MistakeState
  reviewed_at: string | null
  note: string | null
  lesson: LessonPlace | null
  scope: string
  /** The last one first. */
  occurrences: {
    attempt_id: string
    exam_title: string
    question_id: string
    question_number: number
    submitted_at: string
  }[]
}
export type MistakeFilter = {
  state?: MistakeState
  subject?: string
  unit?: string
  book?: string
  first_page?: number
}
export type MistakeList = {
  /** Both of the whole notebook, whatever the filter. */
  active: number
  reviewed: number
  subjects: string[]
  lessons: { subject: string; lesson: LessonPlace }[]
  mistakes: Mistake[]
}
export type OpenMistake = Mistake & {
  question: ReviewedQuestion
  /** Of the exam it comes from. */
  review_status: ReviewStatus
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

/**
 * Whose page this is. A sibling can sign in on this browser in another tab,
 * and this one must not read or write in their account (D157): the server
 * compares the two, because the cookie is shared by all the tabs.
 */
let pageOf: string | undefined

const refusalWatchers = new Set<(error: ApiError) => void>()
/** For a refusal that concerns the whole app, whichever request met it. */
export function watchRefusals(watcher: (error: ApiError) => void) {
  refusalWatchers.add(watcher)
}

/** The answer as it begins, or its refusal. */
async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  if (pageOf) headers.set("X-Student-Id", pageOf)
  let response: Response
  try {
    response = await fetch(`${API_URL}/api/v1${path}`, {
      ...init,
      headers,
      credentials: "include",
    })
  } catch {
    throw new ApiError(0)
  }

  if (!response.ok) {
    // A proxy in front of the API can answer with something that is not JSON.
    const body = await response.json().catch(() => undefined)
    const retryAfter = Number(response.headers.get("Retry-After"))
    const error = new ApiError(
      response.status,
      typeof body?.code === "string" ? body.code : undefined,
      retryAfter > 0 ? retryAfter : undefined,
      body,
    )
    for (const watcher of refusalWatchers) watcher(error)
    throw error
  }
  return response
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init)
  return response.json().catch(() => undefined)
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
    const me = await request<Student>("/students/me")
    pageOf = me.id
    return me
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401 || error.code === "student_not_found")
        return null
    }
    throw error
  }
}

export async function getStudyFields() {
  return (await request<{ fields: StudyField[] }>("/study-fields")).fields
}

export function chooseField(track: string, operationId: string) {
  const body = JSON.stringify({ track })
  return write<{ track: string }>(
    "POST",
    "/students/me/field",
    body,
    operationId,
  )
}

export function getDevices() {
  return request<DeviceList>("/students/me/devices")
}

export async function getBooks() {
  return (await request<{ books: Book[] }>("/library/books")).books
}

export function getSubjects() {
  return request<SubjectList>("/library/subjects")
}

export function getBookIndex(bookId: string) {
  const path = `/library/books/${encodeURIComponent(bookId)}/lessons`
  return request<{ lessons: Lesson[]; other_parts: OtherPart[] }>(path)
}

export async function getLessonParts(bookId: string, firstPage: number) {
  const path = `/library/books/${encodeURIComponent(bookId)}/lessons/${firstPage}`
  const parts = await request<LessonParts>(path)
  return {
    ...parts,
    pages: parts.pages.map((page) => ({
      ...page,
      image_url: `${API_URL}${page.image_url}`,
    })),
  }
}

/** The pages of the book that list its lessons, line by line. */
export async function getBookContents(bookId: string) {
  const path = `/library/books/${encodeURIComponent(bookId)}/contents`
  const { pages } = await request<{ pages: ContentsPage[] }>(path)
  return pages.map((page) => ({
    ...page,
    image_url: `${API_URL}${page.image_url}`,
  }))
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

/**
 * An `<img>` that failed does not say why. Answers how many seconds to wait
 * before asking again: 0 when the image is there after all, and nothing when
 * waiting would not bring it.
 */
export async function imageWait(url: string): Promise<number | undefined> {
  try {
    const { ok, status, headers } = await fetch(url, { credentials: "include" })
    if (status === 429) return Number(headers.get("Retry-After")) || 5
    return ok ? 0 : undefined
  } catch {
    return undefined
  }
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

const writing = async (operationId: string) => ({
  "Content-Type": "application/json",
  "Idempotency-Key": operationId,
  "X-CSRF-Token": await csrfToken(),
})

async function write<T>(
  method: "PUT" | "POST" | "PATCH",
  path: string,
  body: string,
  operationId: string,
  init?: RequestInit,
) {
  const headers = await writing(operationId)
  return request<T>(path, { ...init, method, headers, body })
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

/** Corrects the saved sheet of this revision. It changes nothing. */
export function correctSheet(
  id: string,
  revision: number,
  signal?: AbortSignal,
) {
  const body = JSON.stringify({ activity_id: id, revision })
  const path = "/practice/sheet/correction"
  const operationId = crypto.randomUUID()
  return write<Correction>("POST", path, body, operationId, { signal })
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

/** Of the student's grade, or of the one lesson. */
export async function getExams(lesson?: { bookId: string; first: number }) {
  const of = lesson
    ? `?book=${encodeURIComponent(lesson.bookId)}&first_page=${lesson.first}`
    : ""
  return (await request<{ exams: Exam[] }>(`/exams${of}`)).exams
}

export function getExam(id: string) {
  return request<Exam>(`/exams/${encodeURIComponent(id)}`)
}

/** The clock starts with the answer to this (D130). */
export function startAttempt(examId: string, operationId: string) {
  const path = `/exams/${encodeURIComponent(examId)}/attempts`
  return write<Attempt>("POST", path, "null", operationId)
}

export function getExamResult(attemptId: string) {
  return request<ExamResult>(`/exams/attempts/${attemptId}/result`)
}

/**
 * How long an answer may take while an exam runs. After it the connection
 * counts as lost: the paper must not stay open over a dead line.
 */
const EXAM_ANSWER_MS = 5000
/** The paper comes with its figures, and nothing is on the screen meanwhile. */
const EXAM_PAPER_MS = 15_000

const inTime = (ms = EXAM_ANSWER_MS) => ({ signal: AbortSignal.timeout(ms) })

export function getAttempt(id: string) {
  return request<Attempt>(`/exams/attempts/${id}`, inTime(EXAM_PAPER_MS))
}

export function postPresence(
  id: string,
  said: { away: boolean; viewing: string | null },
  operationId: string,
) {
  // The last one must still leave when the student closes the page.
  const init = { ...inTime(), keepalive: true }
  const path = `/exams/attempts/${id}/presence`
  const body = JSON.stringify(said)
  return write<AttemptStatus>("POST", path, body, operationId, init)
}

export function putAnswer(
  id: string,
  answer: { question_id: string; option_id: string; sequence: number },
  operationId: string,
) {
  const path = `/exams/attempts/${id}/answers`
  const body = JSON.stringify(answer)
  return write<StoredAnswer>("PUT", path, body, operationId, inTime())
}

export function putMark(
  id: string,
  mark: { question_id: string; marked: boolean },
  operationId: string,
) {
  const path = `/exams/attempts/${id}/marks`
  const body = JSON.stringify(mark)
  return write<StoredAnswer>("PUT", path, body, operationId, inTime())
}

export function moveAttempt(id: string, operationId: string) {
  const path = `/exams/attempts/${id}/move`
  return write<Attempt>("POST", path, "null", operationId)
}

export function submitAttempt(id: string, operationId: string) {
  const path = `/exams/attempts/${id}/submit`
  return write<Receipt>("POST", path, "null", operationId, inTime())
}

export async function getProgressRecord() {
  return (await request<{ subjects: SubjectRecord[] }>("/progress/record"))
    .subjects
}

export function getMistakes(filter: MistakeFilter) {
  const asked = new URLSearchParams()
  for (const [name, value] of Object.entries(filter))
    if (value !== undefined) asked.set(name, String(value))
  return request<MistakeList>(`/progress/mistakes?${asked}`)
}

export function getMistake(id: string) {
  return request<OpenMistake>(`/progress/mistakes/${id}`)
}

export function putMistakeNote(id: string, note: string, operationId: string) {
  const path = `/progress/mistakes/${id}/note`
  return write<Mistake>("PUT", path, JSON.stringify({ note }), operationId)
}

/** Takes a card back from «راجعتها». */
export function restoreMistake(id: string, operationId: string) {
  const path = `/progress/mistakes/${id}/restore`
  return write<Mistake>("POST", path, "null", operationId)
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

export function getStudyDevice() {
  return request<StudyDevice>("/students/me/study-device")
}

/** Moves study to this browser. `password` only when the server asks for it. */
export function moveStudyHere(
  asked: { version: number; password?: string },
  operationId: string,
) {
  const path = "/students/me/study-device"
  return write<StudyDevice>("POST", path, JSON.stringify(asked), operationId)
}

export async function getSessions() {
  const path = "/students/me/sessions"
  return (await request<{ sessions: OpenSession[] }>(path)).sessions
}

/** Ends one session, or all the others when none is named. */
export function endSessions(
  { id, password }: { id?: string; password: string },
  operationId: string,
) {
  const path = `/students/me/sessions/${id ? `${id}/end` : "end-others"}`
  const body = JSON.stringify({ password })
  return write<{ current: boolean }>("POST", path, body, operationId)
}

export function getRecoveryCodeStatus() {
  const path = "/students/me/recovery-code"
  return request<{ issued_at: string | null }>(path)
}

/** The first code or the next one. It is in this answer and nowhere else. */
export async function takeRecoveryCode(password: string, operationId: string) {
  const path = "/students/me/recovery-code"
  const body = JSON.stringify({ password })
  return (
    await write<{ recovery_code: string }>("POST", path, body, operationId)
  ).recovery_code
}

/** Whoever recovers an account is signed in nowhere. */
export function recoverWithCode(
  data: { username: string; recovery_code: string; new_password: string },
  operationId: string,
) {
  return fromLink<Recovered>("/recovery/code", data, operationId)
}

export function askForRecovery(
  data: { username: string | null; statement: string },
  operationId: string,
) {
  const path = "/recovery/requests"
  return fromLink<{ reference: string; link: string }>(path, data, operationId)
}

export function openRecovery(token: string) {
  return fromLink<RecoveryStatus>("/recovery/requests/open", { token })
}

export function completeRecovery(
  data: { token: string; new_password: string },
  operationId: string,
) {
  const path = "/recovery/requests/complete"
  return fromLink<Recovered>(path, data, operationId)
}

export async function login({ username, password }: Credentials) {
  // From here on the page belongs to whoever signs in.
  pageOf = undefined
  await request("/auth/login", {
    method: "POST",
    body: new URLSearchParams({ username, password }),
  })
}

/** It holds nothing: the name can go to someone else until the code is confirmed. */
export async function usernameIsFree(username: string) {
  const path = "/signups/username"
  return (await fromLink<{ available: boolean }>(path, { username })).available
}

/**
 * Starts a sign-up and sends the first code. There is no account before
 * `finishSignup`; until then the token stands for it, for an hour.
 */
export function startSignup(data: SignupStart, operationId: string) {
  return fromLink<{ signup_token: string; expires_at: string; code: CodeSent }>(
    "/signups/",
    data,
    operationId,
  )
}

/** Another code to the family's number. The one before stops working. */
export function sendSignupCode(signup_token: string, operationId: string) {
  const body = { signup_token, channel: "whatsapp" }
  return fromLink<CodeSent>("/signups/code", body, operationId)
}

/** Only before the number is confirmed. Sends a code to the new one. */
export function changeSignupContact(
  data: { signup_token: string; family_phone: string; email: string },
  operationId: string,
) {
  return fromLink<CodeSent>("/signups/contact", data, operationId)
}

export function confirmSignupCode(
  data: { signup_token: string; code: string },
  operationId: string,
) {
  return fromLink<SignupState>("/signups/confirm", data, operationId)
}

/** Where a sign-up stands, when the answer that said it was lost. */
export function openSignup(signup_token: string) {
  return fromLink<SignupState>("/signups/open", { signup_token })
}

/** Makes the account. It signs nobody in. */
export function finishSignup(
  data: SignupProfile & { signup_token: string },
  operationId: string,
) {
  return fromLink<Student>("/signups/finish", data, operationId)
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
  pageOf = undefined
}

/** A place in a book, for a task of the plan. The narrowest one named counts. */
export type TaskPlace = {
  book_id: string
  first_page?: number
  page?: number
  activity_id?: string
}
/** Jordan's wall clock: a day, and the minutes since midnight. */
export type TaskTime = { day: string | null; start_minute: number | null }
export type PlanTask = TaskTime & {
  id: string
  version: number
  subject: string
  book_id: string
  book_kind: Book["kind"]
  lesson: LessonPlace | null
  page: number
  printed_page_number: string | null
  last_page: number
  activity_id: string | null
  minutes: number
  /** The planner does not move it (D143). */
  pinned: boolean
  origin: "student" | "planner"
  reason: "next_in_book" | "exam_near" | null
  state: "planned" | "started" | "done" | "missed"
  done_by: "student" | "evidence" | null
  moved_from: { day: string; start_minute: number | null } | null
  can_undo: boolean
}
export type ProtectedOn = {
  day: string
  start_minute: number
  end_minute: number
  label: string
  subject: string | null
}
export type ExamDay = { subject: string; day: string }
/** Some days of the plan, and what waits for a time (docs/api-planner.md). */
export type StudyPlan = {
  today: string
  minute: number
  tasks: PlanTask[]
  waiting: PlanTask[]
  protected: ProtectedOn[]
  exams: ExamDay[]
  daily_limit_minutes: number | null
  empty: boolean
  last_plan: string | null
}
type Hours = { start_minute: number; end_minute: number }
export type PlanSettings = {
  daily_limit_minutes: number
  session_minutes: number
  /** 0 is Sunday. */
  free: (Hours & { weekday: number })[]
  protected: (Hours & {
    label: string
    subject: string | null
    weekday: number | null
    day: string | null
  })[]
  exams: ExamDay[]
  subjects: {
    subject: string
    included: boolean
    book_id: string | null
    first_page: number | null
  }[]
}
export type SavedSettings = { version: number; settings: PlanSettings }
export type PlanSetup = SavedSettings & {
  today: string
  subjects: {
    subject: string
    lessons: (LessonPlace & { behind: boolean })[]
    begins_at: number | null
  }[]
}
export type PlannedSession = Pick<
  PlanTask,
  | "minutes"
  | "subject"
  | "book_id"
  | "book_kind"
  | "page"
  | "last_page"
  | "printed_page_number"
> & {
  day: string
  start_minute: number
  lesson: LessonPlace
  reason: NonNullable<PlanTask["reason"]>
}
export type PlanPreview = {
  /** Goes back when it is applied: what is applied is what was seen (D144). */
  fingerprint: string
  first_day: string
  last_day: string
  sessions: PlannedSession[]
  subjects: {
    subject: string
    lessons_finished: number
    lessons_after: number
    finished_on: string | null
    exam_on: string | null
    lessons_after_exam: number
  }[]
  replaced: number
  kept: number
}

export function getStudyPlan(first: string, last: string) {
  return request<StudyPlan>(`/plan?first=${first}&last=${last}`)
}

export function getPlanTask(id: string) {
  return request<PlanTask>(`/plan/tasks/${id}`)
}

export function addPlanTask(
  asked: TaskTime & { place: TaskPlace; minutes: number },
  operationId: string,
) {
  const body = JSON.stringify(asked)
  return write<PlanTask>("POST", "/plan/tasks", body, operationId)
}

export function changePlanTask(
  { id, version }: PlanTask,
  changes: {
    place?: TaskPlace
    when?: TaskTime
    minutes?: number
    pinned?: boolean
  },
) {
  const body = JSON.stringify({ version, ...changes })
  const operation = crypto.randomUUID()
  return write<PlanTask>("PATCH", `/plan/tasks/${id}`, body, operation)
}

/** The version makes a press that arrives twice harmless. */
const onTask = <T>(id: string, what: string, body: object) =>
  write<T>(
    "POST",
    `/plan/tasks/${id}/${what}`,
    JSON.stringify(body),
    crypto.randomUUID(),
    // It is small, and must still leave when the page is left for the book.
    { keepalive: true },
  )

export const startPlanTask = ({ id }: PlanTask) =>
  onTask<PlanTask>(id, "start", {})
export const markPlanTask = ({ id, version }: PlanTask, done: boolean) =>
  onTask<PlanTask>(id, "done", { version, done })
export const removePlanTask = ({ id, version }: PlanTask) =>
  onTask<{ id: string; version: number }>(id, "remove", { version })
/** Of the last change, and of a task just removed. */
export const undoPlanTask = ({
  id,
  version,
}: Pick<PlanTask, "id" | "version">) =>
  onTask<PlanTask>(id, "undo", { version })

export function getPlanSetup() {
  return request<PlanSetup>("/plan/setup")
}

export function putPlanSettings(asked: SavedSettings, operationId: string) {
  const body = JSON.stringify(asked)
  return write<SavedSettings>("PUT", "/plan/settings", body, operationId)
}

/** «جرّب قبل ما تعتمد»: it changes nothing. */
export async function previewPlan(settings: PlanSettings, signal: AbortSignal) {
  return request<PlanPreview>("/plan/preview", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": await csrfToken(),
    },
    body: JSON.stringify(settings),
    signal,
  })
}

export function applyPlan(
  asked: SavedSettings & { fingerprint: string },
  operationId: string,
) {
  const body = JSON.stringify(asked)
  return write<{ id: string; added: number }>(
    "POST",
    "/plan/apply",
    body,
    operationId,
  )
}

export function undoPlan(operationId: string) {
  return write<{ id: string }>("POST", "/plan/undo", "null", operationId)
}

// --- the student's summaries (docs/api-student-summary.md) ----------------------

/** Answers by the first try (D241). `right` = `alone` + `with_help`. */
export type AnswerCount = {
  right: number
  alone: number
  with_help: number
  wrong: number
  /** Of the wrong ones: the solution was opened afterwards. */
  solution_opened: number
  solved_later: number
  right_in_exams: number
  wrong_in_exams: number
}
/** A day, where the two are the same, or a stretch of days. */
export type AnswersOfDays = AnswerCount & { first: string; last: string }
export type AnswerPeriod = AnswersOfDays & {
  /** The oldest first. The last one ends today. */
  points: AnswersOfDays[]
  previous: AnswerCount | null
  /** In right answers. Null when the student had not begun by then. */
  change: number | null
}
export type TaskCount = {
  planned: number
  done: number
  planned_minutes: number
  /** The planned length of what is done: nobody measures how long one sat. */
  done_minutes: number
}
export type TasksOfDays = TaskCount & {
  first: string
  last: string
  days: (TaskCount & { day: string })[]
}
export type BookPosition = {
  page: number
  printed_page_number: string | null
  /** Where the student stopped, from 0 to 1, and not how much they read. */
  share: number
  saved_at: string
}
export type BookOnHome = {
  book_id: string
  subject: string
  kind: Book["kind"]
  grade: number
  semester: number
  page_count: number
  /** Null when the student never opened it. */
  place: BookPosition | null
}
export type ExamOnHome = {
  attempt_id: string
  title: string
  subject: string
  kind: "lesson" | "unit"
  submitted_at: string
  score: number
  total_marks: number
}
export type StudentHome = {
  /** Jordan's day. */
  today: string
  /** The last book read. Null: none was opened. */
  stopped:
    | (BookOnHome & {
        place: BookPosition
        lesson: LessonPlace | null
        activity: {
          activity_id: string
          kind: "example" | "question"
          label: string | null
          number: string | null
        } | null
        view: StoredPlace["view"]
      })
    | null
  today_tasks: PlanTask[]
  /** Null when the student never had a task. */
  tasks: TasksOfDays | null
  /** Null when the student never answered a question. */
  practice: { days: AnswerPeriod; weeks: AnswerPeriod } | null
  books: BookOnHome[]
  exams: ExamOnHome[]
  more_exams: boolean
}
export type LessonAnswers = AnswerCount & {
  subject: string | null
  book_id: string | null
  first_page: number | null
  lesson: LessonPlace | null
}
export type PracticeDetail = {
  first: string
  last: string
  began_on: string | null
  count: AnswerCount
  days: AnswersOfDays[]
  subjects: (AnswerCount & { subject: string | null })[]
  /** The bank has a question of the lesson to give now. */
  most_wrong: (LessonAnswers & { can_practise: boolean })[]
  /** One for each lesson on each day. This is what is paged. */
  rows: (LessonAnswers & { day: string })[]
  has_more: boolean
}
export type TaskDetail = TaskCount & {
  today: string
  first: string
  last: string
  days: (TaskCount & { day: string; tasks: PlanTask[] })[]
}
export type BookSummary = BookOnHome & {
  cover_url: string | null
  /** In its lessons, left unsolved by the book. */
  questions: number
  /** Of those, with something on the student's sheet. */
  written: number
}
export type LessonProgress = LessonPlace & {
  last_page: number
  printed_page_number: string | null
  state: "done" | "in_progress" | "not_started"
  questions: number
  written: number
  hints: number
  solutions: number
}
export type BookDetail = BookSummary & { lessons: LessonProgress[] }
export type ExamWithLessons = Tally & {
  attempt_id: string
  title: string
  subject: string
  submitted_at: string
  score: number
  total_marks: number
  lessons: (Tally & {
    lesson: LessonPlace | null
    questions: { number: number; outcome: "correct" | "wrong" | "blank" }[]
  })[]
}

export const getHome = () => request<StudentHome>("/progress/home")

const between = (first: string, last: string) =>
  new URLSearchParams({ first, last })

/** With every row of these days: the pages of the answer are asked in turn. */
export async function getPracticeDetail(first: string, last: string) {
  const ask = (page: number) => {
    const asked = between(first, last)
    asked.set("page", String(page))
    asked.set("items_per_page", "100")
    return request<PracticeDetail>(`/progress/practice?${asked}`)
  }
  const found = await ask(1)
  for (let page = 2, more = found.has_more; more; page++) {
    const next = await ask(page)
    found.rows.push(...next.rows)
    more = next.has_more
  }
  return found
}

export const getTaskDetail = (first: string, last: string) =>
  request<TaskDetail>(`/progress/tasks?${between(first, last)}`)

export const getBookSummaries = async () =>
  (await request<{ books: BookSummary[] }>("/progress/books")).books

export const getBookDetail = (id: string) =>
  request<BookDetail>(`/progress/books/${encodeURIComponent(id)}`)

export const getExamDetails = (page: number) =>
  request<{ exams: ExamWithLessons[]; has_more: boolean }>(
    `/progress/exams?page=${page}`,
  )

/** Of every book that has one, also of those that are not ready. */
export const getCovers = async () =>
  (
    await request<{ covers: { book_id: string; cover_url: string }[] }>(
      "/library/covers",
    )
  ).covers

/** Where the browser finds a picture the API named. */
export const pictureUrl = (path: string) => `${API_URL}${path}`

// --- the assistant (docs/api-assistant.md) ----------------------------------------

/** What the question is about: the page, and what is open on it. */
export type AskedPlace = {
  book_id: string
  page: number
  activity_id: string | null
  view: "page" | "question" | "explanation" | "sheet"
}
/** What of it goes with the question. */
export type Sees = { page: boolean; question: boolean; writing: boolean }

export type Citation = {
  /** What `[[n]]` in the text names. */
  n: number
  source: "book" | "teacher_guide" | "platform"
  book_id: string
  book_title: string
  book_kind: Book["kind"] | "teacher_guide"
  page: number
  printed_page_number: string | null
  element_id: string
  kind:
    | "rule"
    | "definition"
    | "example"
    | "example_step"
    | "question"
    | "solution"
    | "figure"
    | "table"
    | "text"
  label: string | null
  /** Null for a teacher's guide: its page is named and not shown. */
  picture: {
    region: Box
    width: number
    height: number
    image_widths: number[]
  } | null
}

export type AssistantAction =
  | { do: "open_hint"; activity_id: string; level: 1 | 2 }
  | { do: "show_solution"; activity_id: string }
  | {
      do: "open_page"
      book_id: string
      page: number
      printed_page_number: string | null
      element_id: string | null
    }
  | { do: "choose_subject"; label: string; book_id: string | null }
  | { do: "choose_book"; label: string; book_id: string; page: number }
  | { do: "start_exam"; exam_id: string; title: string }

export type AssistantMessage = {
  id: string
  author: "student" | "assistant"
  kind: string | null
  state: "pending" | "done" | "stopped" | "failed"
  text: string
  citations: Citation[]
  actions: AssistantAction[]
  steps: { what: string; message: string; actions: AssistantAction[] }[]
}

export type AssistantTalk = {
  id: string
  place: { book_id: string; page: number } | null
  page_name: (PreparedPage & { lesson_name: string | null }) | null
  last_message_at: string
}

/** Whether one may ask now, and why not in the server's words. */
export const getAllowance = () =>
  request<{ available: boolean; message: string | null }>(
    "/assistant/allowance",
  )

export const getTalks = async () =>
  (
    await request<{ conversations: AssistantTalk[] }>(
      "/assistant/conversations",
    )
  ).conversations

export const getTalk = (id: string) =>
  request<AssistantTalk & { messages: AssistantMessage[] }>(
    `/assistant/conversations/${id}`,
  )

/** An empty one: each question says where it is asked from. */
export const startTalk = (operationId: string) =>
  write<{ id: string }>("POST", "/assistant/conversations", "{}", operationId)

export const stopAnswer = (id: string) =>
  write("POST", `/assistant/messages/${id}/stop`, "{}", crypto.randomUUID())

/** What is heard while an answer is written. */
export type Heard =
  | { event: "begin"; data: { answer_id: string } }
  | { event: "text"; data: { text: string; citations: Citation[] } }
  | { event: "end"; data: AssistantMessage }
  | { event: "error"; data: { code: string; message?: string } }

/**
 * Asks, and hears the answer as it is written. `EventSource` cannot send this,
 * so the events are read from the body of the answer.
 */
export async function* ask(
  talk: string,
  body: { text: string; place?: AskedPlace; sees: Sees },
  operationId: string,
): AsyncGenerator<Heard> {
  const response = await send(`/assistant/conversations/${talk}/messages`, {
    method: "POST",
    headers: { ...(await writing(operationId)), Accept: "text/event-stream" },
    body: JSON.stringify(body),
  })
  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader()
  let waiting = ""
  try {
    while (reader) {
      const { done, value } = await reader.read().catch(() => {
        throw new ApiError(0)
      })
      if (done) return
      const blocks = (waiting + value).split("\n\n")
      waiting = blocks.pop() ?? ""
      for (const block of blocks) {
        const [, event, data] = /^event: (\w+)\ndata: (.*)$/.exec(block) ?? []
        if (event) yield { event, data: JSON.parse(data) } as Heard
      }
    }
  } finally {
    // Whoever listened has left, and hears nothing more of it.
    reader?.cancel().catch(() => {})
  }
}
