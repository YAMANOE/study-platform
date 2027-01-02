// The assistant of docs/api-assistant.md, answering by the words it is asked with. It makes nothing up of its own: each
// answer is one of the kinds the real one gives, about the made-up book.
import { randomUUID } from "node:crypto"

import { runningExam } from "./stub-exams.mjs"
import { bookPage, books } from "./synthetic-book.mjs"

const MISSING =
  "ما لقيت جواب هذا السؤال في كتابك، فما بخترع جواب ولا رقم صفحة. اكتبه بكلمات ثانية، أو افتح الصفحة اللي قصدك عنها."
const FAILED = "ما وصل الجواب. ما انخصم منك شي، جرّب مرة ثانية."
const OFF = "المساعد غير متاح الآن. الكتاب والفيديو والتدريب متاحة."

function cite(n, element_id, kind, more = {}) {
  const [book_id, sheet] = element_id.split("/")
  const page = bookPage(book_id, Number(sheet.slice(1)))
  const { bbox } = page.elements.find(({ id }) => id === element_id)
  const book = books.find(({ id }) => id === book_id)
  const { width, height } = page
  return {
    n,
    source: "book",
    book_id,
    book_title: book.title,
    book_kind: book.kind,
    page: page.page,
    printed_page_number: page.printed_page_number,
    element_id,
    kind,
    label: null,
    picture: { region: bbox, width, height, image_widths: [width] },
    ...more,
  }
}

function answerTo(text, place) {
  const open = place?.activity_id
  if (/تلميح/.test(text) && open)
    return {
      kind: "ladder",
      text: "للسؤال تلميحان، وما فتحت ولا واحد بعد. ابدأ بالأول وارجع لمحاولتك.",
      actions: [{ do: "open_hint", activity_id: open, level: 1 }],
    }
  if (/كأس العالم/.test(text))
    return {
      kind: "missing",
      text: MISSING,
      actions: [
        {
          do: "open_page",
          book_id: "TEST_SE1",
          page: 1,
          printed_page_number: "11",
          element_id: null,
        },
      ],
    }
  if (/دليل/.test(text))
    return {
      kind: "answer",
      text: "السبب مكتوب في دليل المعلّم [[1]].",
      citations: [
        cite(1, "TEST_SE1/p001/ex1", "text", {
          source: "teacher_guide",
          book_kind: "teacher_guide",
          label: "دليل المعلّم",
          picture: null,
        }),
      ],
    }
  if (!place && !/كتاب/.test(text))
    return {
      kind: "choose",
      text: "أي مادة قصدك؟",
      actions: [
        { do: "choose_subject", label: "الرياضيات", book_id: "TEST_SE1" },
        { do: "choose_subject", label: "مادة ثانية", book_id: null },
      ],
    }
  return {
    kind: "answer",
    text: "أول خطوة في المثال بتكتب الاقتران كما هو [[1]]. بعدها بتشتق الطبقة $x$ اللي برّا [[2]].",
    citations: [
      cite(1, "TEST_SE1/p001/ex1.q1.s1", "example_step"),
      cite(2, "TEST_SE1/p002/ex2.s2", "example_step"),
    ],
  }
}

const event = (name, data) =>
  `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`

/** `undefined` for what is not the assistant's. */
export function assistant(student, request, raw, csrfOk, refuse) {
  const { pathname } = new URL(request.url, "http://stub")
  if (!pathname.startsWith("/api/v1/assistant/")) return undefined
  const what = pathname.replace("/api/v1/assistant/", "")
  const locked = refuse("video.follow_up_question")
  if (locked) return [403, { detail: "Locked", ...locked }]
  student.talks ??= []
  if (what === "allowance") {
    const available = student.profile.username?.startsWith("nokey") !== true
    return [200, { available, message: available ? null : OFF }]
  }
  const exam = runningExam(student)
  if (exam) return [409, { code: "exam_in_progress", ...exam }]
  const [, id, more] = what.match(/^conversations\/([^/]+)(\/messages)?$/) ?? []
  const talk = student.talks.find((one) => one.id === id)
  if (request.method === "GET") {
    if (what === "conversations")
      return [200, { conversations: [...student.talks].reverse() }]
    return talk ? [200, talk] : [404, { code: "conversation_not_found" }]
  }
  if (!csrfOk) return [403, { detail: "CSRF token validation failed" }]
  const sent = JSON.parse(raw)
  if (what === "conversations") {
    const made = {
      id: randomUUID(),
      place: null,
      page_name: null,
      messages: [],
    }
    student.talks.push({ ...made, last_message_at: new Date().toISOString() })
    return [201, { id: made.id }]
  }
  if (!talk || !more) return [404, { code: "conversation_not_found" }]
  student.asked = sent
  const place = sent.sees.page ? sent.place : undefined
  const stream = { "Content-Type": "text/event-stream" }
  const answer_id = randomUUID()
  const begin = event("begin", { question_id: randomUUID(), answer_id })
  if (/عطل/.test(sent.text)) {
    const error = event("error", { code: "assistant_failed", message: FAILED })
    return [200, Buffer.from(begin + error), stream]
  }
  const found = answerTo(sent.text, place)
  const answer = {
    id: answer_id,
    author: "assistant",
    state: "done",
    citations: [],
    actions: [],
    steps: [],
    ...found,
  }
  const question = {
    ...answer,
    id: randomUUID(),
    author: "student",
    kind: null,
  }
  Object.assign(question, { text: sent.text, citations: [], actions: [] })
  talk.messages.push(question, answer)
  if (place) {
    const page = bookPage(place.book_id, place.page)
    talk.place = { book_id: place.book_id, page: place.page }
    talk.page_name = {
      page: place.page,
      printed_page_number: page.printed_page_number,
      lesson_name: page.lesson?.lesson_name ?? null,
    }
  }
  const { text, citations } = answer
  const heard = event("text", { text, citations })
  return [200, Buffer.from(begin + heard + event("end", answer)), stream]
}
