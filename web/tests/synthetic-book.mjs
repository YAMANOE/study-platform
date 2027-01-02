// A made-up book for the tests, following docs/api-library.md. Not one word or
// line of it comes from a real book. Page 3 carries solutions, hints and a
// meaning. Page 6 begins a second lesson, of which nothing more is there. Page 4 is as crowded as a page gets. Page 5
// has a note beside an example, and a frame that no element records. The history
// book has what whole books bring besides lessons: a cover, a crowded map, tables,
// options that are drawings, a test in two columns, and an appendix to read only.
import { readFileSync } from "node:fs"
import { crc32, deflateSync } from "node:zlib"

/**
 * Where each page opens, as the real backend works it out from these pictures:
 * tests/make-layouts.py writes it, and is run again when a page here changes.
 */
const layouts = JSON.parse(
  readFileSync(new URL("./synthetic-layouts.json", import.meta.url), "utf8"),
)

const WIDTH = 1000
const HEIGHT = 1400

export const books = [
  {
    id: "TEST_SE1",
    title: "الرياضيات",
    kind: "student_book",
    grade: 12,
    semester: 1,
    page_count: 40,
    pages_available: [1, 6],
    pages_prepared: 6,
    review_status: "unreviewed",
    // The first lesson. Page 6 and the workbook need a plan.
    trial_lesson: { first_page: 1, last_page: 5 },
    cover_url: "/api/v1/library/books/TEST_SE1/cover",
  },
  {
    id: "TEST_WB1",
    title: "الرياضيات",
    kind: "workbook",
    grade: 12,
    semester: 1,
    page_count: 20,
    pages_available: [5, 5],
    pages_prepared: 1,
    review_status: "reviewed",
    trial_lesson: null,
    // It has none, so the web draws one.
    cover_url: null,
  },
  // Of another grade: not among the subjects of a student in the twelfth.
  {
    id: "TEST_H11",
    title: "تاريخ الأردن",
    kind: "student_book",
    grade: 11,
    semester: 1,
    page_count: 10,
    pages_available: [1, 5],
    pages_prepared: 5,
    review_status: "unreviewed",
    trial_lesson: null,
    cover_url: "/api/v1/library/books/TEST_H11/cover",
  },
]

const lesson = {
  lesson_number: "1",
  lesson_name: "درس تجريبي",
  first_page: 1,
  last_page: 5,
}

export const lessons = {
  TEST_SE1: [
    { unit_number: "1", unit_name: "وحدة تجريبية", ...lesson, prepared: true },
    {
      unit_number: "1",
      unit_name: "وحدة تجريبية",
      lesson_number: "2",
      lesson_name: "درس تالٍ",
      first_page: 6,
      last_page: 8,
      prepared: false,
    },
  ],
  TEST_WB1: [
    {
      unit_number: "1",
      unit_name: "وحدة تجريبية",
      lesson_number: "2",
      lesson_name: "درس ناقص",
      first_page: 4,
      last_page: 6,
      prepared: false,
    },
  ],
  TEST_H11: [
    {
      unit_number: "1",
      unit_name: "وحدة الخرائط",
      lesson_number: "1",
      lesson_name: "درس الخريطة",
      first_page: 3,
      last_page: 3,
      prepared: true,
    },
  ],
}

const unit = { unit_number: "1", unit_name: "وحدة الخرائط" }
const noUnit = { unit_number: null, unit_name: null }
/** What each book has between its lessons (docs/api-library.md). */
export const otherParts = {
  TEST_SE1: [],
  TEST_WB1: [],
  TEST_H11: [
    { ...noUnit, title: "الغلاف", first_page: 1, last_page: 1 },
    { ...unit, title: null, first_page: 2, last_page: 2 },
    { ...unit, title: "اختبار الوحدة", first_page: 4, last_page: 4 },
    { ...noUnit, title: "ملحقات", first_page: 5, last_page: 5 },
  ],
}

/** `[row, column, header, text]` of cells that take one place each. */
const cells = (all) =>
  all.map(([row, column, header, text]) => ({
    row,
    column,
    row_span: 1,
    column_span: 1,
    header,
    text,
  }))

/** Twelve towns close together, one name twice, a way and an axis. */
const MAP_PARTS = [
  ...Array.from({ length: 12 }, (_, index) => [
    `f1.t${index + 1}`,
    "f1",
    "figure_part",
    [
      0.14 + 0.17 * (index % 4),
      0.14 + 0.05 * Math.floor(index / 4),
      0.27 + 0.17 * (index % 4),
      0.165 + 0.05 * Math.floor(index / 4),
    ],
    {
      text: index === 11 ? "بلدة 1" : `بلدة ${index + 1}`,
      label: index === 11 ? "بلدة 1" : `بلدة ${index + 1}`,
      part_kind: "label",
    },
  ]),
  [
    "f1.l",
    "f1",
    "figure_part",
    [0.12, 0.12, 0.8, 0.3],
    { text: "طريق الجيش", part_kind: "line" },
  ],
  [
    "f1.x",
    "f1",
    "figure_part",
    [0.12, 0.28, 0.8, 0.3],
    { text: "$1$ $2$ $x$", part_kind: "axis" },
  ],
]

/** Beside each other: the words of the group stand over one column only. */
const TEST_COLUMNS = [
  ["q1", 0.54, 0.18],
  ["q2", 0.54, 0.4],
  ["q3", 0.54, 0.62],
  ["q4", 0.08, 0.103],
  ["q5", 0.08, 0.33],
  ["q6", 0.08, 0.55],
].flatMap(([key, x, y], index) => [
  [
    `pr1.${key}`,
    "pr1",
    "question",
    [x, y, x + 0.38, y + 0.17],
    { text: `سؤال رقم ${index + 1} هو:`, number: String(index + 1) },
  ],
  ...["أ", "ب"].map((letter, at) => [
    `pr1.${key}.${at}`,
    `pr1.${key}`,
    "option",
    [x + 0.02, y + 0.05 + 0.05 * at, x + 0.2, y + 0.075 + 0.05 * at],
    { text: `${letter}- جواب ${at + 1}`, label: letter },
  ]),
])

const HISTORY_PAGES = {
  1: {
    elements: [
      [
        "h1",
        null,
        "heading",
        [0.3, 0.3, 0.7, 0.36],
        { level: 1, text: "الغلاف" },
      ],
    ],
  },
  2: {
    elements: [
      ["p1", null, "paragraph", [0.1, 0.3, 0.9, 0.36], { text: "فقرة" }],
      // Words over two branches, which are the questions.
      [
        "q1",
        null,
        "question",
        [0.1, 0.5, 0.9, 0.66],
        { text: "أفسّر ما يأتي:" },
      ],
      ["q1.a", "q1", "question", [0.1, 0.56, 0.8, 0.58], { text: "فرع أول" }],
      ["q1.b", "q1", "question", [0.1, 0.64, 0.8, 0.66], { text: "فرع ثانٍ" }],
    ],
    // The side of a box that no element records.
    frames: [[0.92, 0.4, 0.93, 0.8]],
  },
  3: {
    elements: [
      [
        "f1",
        null,
        "figure",
        [0.1, 0.1, 0.82, 0.32],
        { figure_kind: "map", title: "خريطة تجريبية" },
      ],
      ...MAP_PARTS,
      [
        "q1",
        null,
        "question",
        [0.1, 0.36, 0.9, 0.39],
        { text: "أملأ الجدول الآتي:", number: "1" },
      ],
      [
        "t1",
        null,
        "table",
        [0.1, 0.4, 0.9, 0.46],
        {
          direction: "rtl",
          cells: cells([
            [0, 0, "column", "الاسم"],
            [0, 1, "column", "القيمة $x^2$"],
            [0, 2, "column", "اسم عمود طويل في الجدول"],
            [0, 3, "column", "اسم عمود طويل ثانٍ في الجدول"],
            [1, 0, "row", "أول"],
            [1, 1, null, "$4$"],
            [1, 2, null, ""],
            [1, 3, null, ""],
          ]),
        },
      ],
      [
        "q2",
        null,
        "question",
        [0.1, 0.52, 0.9, 0.66],
        { text: "أختار الرسمة المناسبة:", number: "2" },
      ],
      ...["a", "b"].flatMap((letter, index) => [
        [
          `q2.${letter}`,
          "q2",
          "option",
          [0.12 + 0.4 * index, 0.56, 0.42 + 0.4 * index, 0.65],
          { label: letter },
        ],
        [
          `f${index + 2}`,
          null,
          "figure",
          [0.15 + 0.4 * index, 0.56, 0.42 + 0.4 * index, 0.65],
          {},
        ],
      ]),
      [
        "ex1",
        null,
        "example",
        [0.1, 0.72, 0.9, 0.95],
        {
          text: "أنشئ جدولًا وأرسم:",
          printed_label: "مثال 1",
          result:
            "$a=\\frac{1}{2}, b=\\frac{3}{4}, c=\\frac{5}{6}, d=\\frac{7}{8}, m=\\frac{9}{10}$",
        },
      ],
      [
        "ex1.s1",
        "ex1",
        "solution_step",
        [0.1, 0.75, 0.9, 0.77],
        { text: "كما في الجدول الآتي:" },
      ],
      [
        "t2",
        null,
        "table",
        [0.3, 0.78, 0.7, 0.82],
        {
          direction: "ltr",
          cells: cells([
            [0, 0, "row", "$x$"],
            [0, 1, null, "$7$"],
            [1, 0, "row", "$y$"],
            [1, 1, null, "$8$"],
          ]),
        },
      ],
      [
        "ex1.s2",
        "ex1",
        "solution_step",
        [0.1, 0.84, 0.9, 0.86],
        { text: "أرسم الشكل." },
      ],
      ["f4", null, "figure", [0.3, 0.87, 0.6, 0.94], {}],
    ],
    uses: [
      ["q2.a", "f2"],
      ["q2.b", "f3"],
      ["ex1.s2", "f4"],
    ],
    tables: [
      ["q1", "t1"],
      ["ex1.s1", "t2"],
    ],
  },
  4: {
    elements: [
      [
        "h1",
        null,
        "heading",
        [0.6, 0.04, 0.92, 0.07],
        { level: 1, text: "اختبار الوحدة" },
      ],
      [
        "pr1",
        null,
        "practice",
        [0.08, 0.1, 0.92, 0.79],
        { text: "أختار رمز الإجابة الصحيحة:" },
      ],
      ...TEST_COLUMNS,
      [
        "h2",
        null,
        "heading",
        [0.5, 0.84, 0.92, 0.87],
        { level: 2, text: "الصورة: $x^2+1=0$" },
      ],
      [
        "q7",
        null,
        "question",
        [0.5, 0.9, 0.92, 0.93],
        { text: "$x=1$", number: "7" },
      ],
    ],
  },
  5: {
    elements: [
      [
        "h1",
        null,
        "heading",
        [0.6, 0.04, 0.92, 0.07],
        { level: 1, text: "ملحقات" },
      ],
      ...Array.from({ length: 40 }, (_, index) => [
        `e${index + 1}`,
        null,
        "equation",
        [
          index % 2 ? 0.1 : 0.55,
          0.1 + 0.04 * Math.floor(index / 2),
          index % 2 ? 0.45 : 0.9,
          0.12 + 0.04 * Math.floor(index / 2),
        ],
        { text: `$a_{${index}}=b^2$` },
      ]),
    ],
  },
}

/** `[key, parent key, type, box, fields]`, in reading order. */
const PAGES = {
  1: {
    elements: [
      ["h1", null, "heading", [0.6, 0.05, 0.9, 0.08], { text: "عنوان" }],
      [
        "ex1",
        null,
        "example",
        [0.1, 0.12, 0.9, 0.5],
        { text: "أحسب قيمة كل مما يأتي:", printed_label: "مثال 1" },
      ],
      [
        "ex1.q1",
        "ex1",
        "question",
        [0.1, 0.2, 0.9, 0.34],
        { text: "$a=2+3$", number: "1", result: "$5$" },
      ],
      [
        "ex1.q1.s1",
        "ex1.q1",
        "solution_step",
        [0.1, 0.24, 0.9, 0.26],
        { text: "$a=2+3$", reason: "المعطى" },
      ],
      [
        "ex1.q1.s2",
        "ex1.q1",
        "solution_step",
        [0.1, 0.27, 0.9, 0.29],
        { text: "$=\\frac{10}{2}$", reason: "بكتابة $a$، كسرًا" },
      ],
      [
        "ex1.q1.s3",
        "ex1.q1",
        "solution_step",
        [0.1, 0.3, 0.9, 0.32],
        { text: "$=5$" },
      ],
      [
        "ex1.q2",
        "ex1",
        "question",
        [0.1, 0.37, 0.9, 0.5],
        { text: "$b=4\\times 2$", number: "2", result: "$8$" },
      ],
      [
        "ex1.q2.s1",
        "ex1.q2",
        "solution_step",
        [0.1, 0.42, 0.9, 0.44],
        // Not valid LaTeX on purpose: the page region must stand in for it.
        { text: "$b=\\frac{4$", reason: "سبب" },
      ],
      [
        "ex1.q2.s2",
        "ex1.q2",
        "solution_step",
        [0.1, 0.46, 0.9, 0.48],
        { text: "غير مؤكد", unresolved: "لم تتأكّد قراءة هذا الجزء" },
      ],
      [
        "pr1",
        null,
        "practice",
        [0.1, 0.56, 0.9, 0.7],
        { text: "أحسب:", printed_label: "أتدرّب" },
      ],
      [
        "pr1.a",
        "pr1",
        "question",
        [0.1, 0.62, 0.3, 0.635],
        { text: "$c=7-1$", number: "a" },
      ],
      [
        "pr1.b",
        "pr1",
        "question",
        [0.6, 0.62, 0.8, 0.635],
        { text: "$d=9\\div 3$", number: "b" },
      ],
      [
        "ex2",
        null,
        "example",
        [0.1, 0.78, 0.9, 0.92],
        { text: "أحسب $m$:", printed_label: "مثال 2" },
      ],
      [
        "ex2.s1",
        "ex2",
        "solution_step",
        [0.1, 0.84, 0.9, 0.86],
        { text: "$m=1+1$" },
      ],
    ],
    continues: ["ex2"],
  },
  2: {
    elements: [
      ["ex2", null, "example", [0.1, 0.08, 0.9, 0.2], { result: "$2$" }],
      [
        "ex2.s2",
        "ex2",
        "solution_step",
        [0.1, 0.1, 0.9, 0.13],
        { text: "$m=2$", reason: "بالجمع" },
      ],
      ["f1", null, "figure", [0.1, 0.3, 0.5, 0.55], {}],
      [
        "f1.x",
        "f1",
        "figure_part",
        [0.1, 0.42, 0.5, 0.44],
        { text: "$x$ $1$ $2$", part_kind: "axis" },
      ],
      [
        "f1.p",
        "f1",
        "figure_part",
        [0.3, 0.34, 0.33, 0.36],
        { text: "$P$", part_kind: "point" },
      ],
      [
        "pr1",
        null,
        "question",
        [0.1, 0.62, 0.9, 0.7],
        { text: "أصف الشكل.", printed_label: "أتدرّب" },
      ],
    ],
    uses: [["pr1", "f1"]],
  },
  3: {
    elements: [
      ["pr1", null, "practice", [0.1, 0.1, 0.9, 0.4], { text: "أحسب:" }],
      [
        "pr1.q1",
        "pr1",
        "question",
        [0.1, 0.15, 0.9, 0.2],
        {
          text: "$e=6\\times 7$",
          number: "1",
          solution: {
            source: "platform",
            source_reference: null,
            result: null,
            steps: [
              { index: 1, text: "$e=6\\times 7$", reason: "المعطى" },
              { index: 2, text: "$=42$", reason: null },
              {
                index: 3,
                text: "$h(7)=\\frac{12}{4}\\times(-1)+\\sqrt{x+1}\\times\\frac{\\pi}{2}(3x-2)=2\\times(-1)=-2$",
                reason: "بالتعويض عن $x$",
              },
              {
                index: 4,
                text: "$w=(2x+1)\\times(3x+2)\\times(4x+3)\\times(5x+4)\\times(6x+5)$",
                reason: "ضرب طويل",
              },
            ],
            platform_explanation: null,
          },
        },
      ],
      [
        "pr1.q2",
        "pr1",
        "question",
        [0.1, 0.28, 0.9, 0.33],
        {
          text: "$g=8-3$",
          number: "2",
          solution: {
            source: "teacher_guide",
            source_reference: "دليل تجريبي، صفحة 1",
            result: "$5$",
            steps: [],
            platform_explanation: [
              { index: 1, text: "$g=8-3=5$", reason: "بالطرح" },
            ],
          },
        },
      ],
      ["f1", null, "figure", [0.3, 0.5, 0.7, 0.7], {}],
      [
        "f1.l",
        "f1",
        "figure_part",
        [0.32, 0.55, 0.68, 0.6],
        { part_kind: "line", meaning: "خط مستقيم في رسمة تجريبية." },
      ],
    ],
  },
  4: {
    // Three questions in a row, rows close together, and lines of Arabic: the
    // spacing of the most crowded kind of page.
    elements: [
      ["pr1", null, "practice", [0.07, 0.09, 0.9, 0.8], { text: "أحسب:" }],
      ...Array.from({ length: 18 }, (_, index) => {
        const x = [0.07, 0.37, 0.61][index % 3]
        const y = 0.16 + 0.066 * Math.floor(index / 3)
        const text = `$x_{${index + 1}}$`
        const box = [x, y, x + 0.22, y + 0.027]
        return [
          `pr1.q${index + 1}`,
          "pr1",
          "question",
          box,
          { text, number: String(index + 1) },
        ]
      }),
      ...Array.from({ length: 5 }, (_, index) => [
        `pr1.q${index + 19}`,
        "pr1",
        "question",
        [0.35, 0.62 + 0.0375 * index, 0.9, 0.644 + 0.0375 * index],
        { text: "سؤال مكتوب", number: String(index + 19) },
      ]),
    ],
  },
  5: {
    elements: [
      ["p1", null, "paragraph", [0.1, 0.1, 0.66, 0.16], { text: "فقرة" }],
      ["p2", null, "paragraph", [0.1, 0.18, 0.66, 0.24], { text: "فقرة" }],
      ["n1", null, "paragraph", [0.72, 0.13, 0.92, 0.42], { text: "ملاحظة" }],
      ["ex1", null, "example", [0.1, 0.27, 0.66, 0.38], {}],
      [
        "ex1.s1",
        "ex1",
        "solution_step",
        [0.1, 0.27, 0.66, 0.31],
        { text: "$k=1+3$" },
      ],
      [
        "ex1.s2",
        "ex1",
        "solution_step",
        [0.1, 0.34, 0.66, 0.38],
        { text: "$=4$" },
      ],
      [
        "pr1",
        null,
        "practice",
        [0.1, 0.52, 0.66, 0.6],
        { text: "أحسب:", printed_label: "أتحقّق" },
      ],
      [
        "pr1.a",
        "pr1",
        "question",
        [0.1, 0.56, 0.3, 0.6],
        { text: "$n=2+2$", number: "a" },
      ],
      ["p3", null, "paragraph", [0.1, 0.7, 0.66, 0.76], { text: "فقرة" }],
      // An example of three parts, each with two lines and their reasons.
      [
        "ex2",
        null,
        "example",
        [0.1, 0.8, 0.66, 0.96],
        { text: "أحسب:", printed_label: "مثال 3" },
      ],
      ...[1, 2, 3].flatMap((part) => {
        const y = 0.77 + 0.05 * part
        const key = `ex2.q${part}`
        const line = (step, from, fields) => [
          `${key}.s${step}`,
          key,
          "solution_step",
          [0.1, y + from, 0.66, y + from + 0.012],
          fields,
        ]
        return [
          [
            key,
            "ex2",
            "question",
            [0.1, y, 0.66, y + 0.035],
            { text: `$r=${part}+4+x$`, number: String(part) },
          ],
          line(1, 0.003, {
            text: `$r=${part}+4+x$`,
            reason: `المعطى ${part}`,
          }),
          line(2, 0.02, {
            text: `$r=${part + 4}+x$`,
            reason: `بالجمع ${part}`,
          }),
        ]
      }),
    ],
    // The line under the box of the practice.
    frames: [[0.07, 0.611, 0.7, 0.614]],
  },
  6: {
    elements: [
      ["p1", null, "paragraph", [0.1, 0.1, 0.9, 0.2], { text: "فقرة" }],
      ["q1", null, "question", [0.1, 0.3, 0.9, 0.34], { text: "$v=5+5$" }],
      [
        "pr1",
        null,
        "practice",
        [0.1, 0.5, 0.9, 0.62],
        { text: "أحسب:", printed_label: "أتدرّب" },
      ],
      ...["a", "b"].map((letter, index) => [
        `pr1.${letter}`,
        "pr1",
        "question",
        [0.1 + 0.45 * index, 0.58, 0.4 + 0.45 * index, 0.62],
        {
          text: `$${letter}=${index + 1}$`,
          number: letter,
          solution: {
            source: "platform",
            source_reference: null,
            result: `$${letter}=${index + 1}$`,
            steps: [],
            platform_explanation: null,
          },
        },
      ]),
    ],
  },
  // The book's own contents page: the lessons above, and one that is not here.
  20: {
    elements: [
      [
        "h1",
        null,
        "heading",
        [0.35, 0.08, 0.65, 0.12],
        { level: 1, text: "قائمة المحتويات" },
      ],
      [
        "t1",
        null,
        "table",
        [0.12, 0.2, 0.88, 0.42],
        {
          direction: "rtl",
          cells: cells([
            [0, 0, "row", "الوحدة 1"],
            [0, 1, null, "وحدة تجريبية"],
            [0, 2, null, "11"],
            [1, 0, "row", "الدرس 1"],
            [1, 1, null, "درس تجريبي"],
            [1, 2, null, "11"],
            [2, 0, "row", "الدرس 2"],
            [2, 1, null, "درس تالٍ"],
            [2, 2, null, "16"],
            [3, 0, "row", "اختبار نهاية الوحدة"],
            [3, 1, null, "19"],
          ]),
        },
      ],
    ],
    // Four lines: the page number, the dots, and the words.
    print: [0, 1, 2, 3].flatMap((line) => {
      const top = 0.2 + 0.065 * line
      const dots = Array.from({ length: 20 }, (_, at) => [
        0.2 + 0.015 * at,
        top + 0.02,
        0.203 + 0.015 * at,
        top + 0.023,
      ])
      return [
        [0.12, top, 0.15, top + 0.023],
        ...dots,
        [0.55 + 0.05 * line, top, 0.88, top + 0.023],
      ]
    }),
  },
}
const WORKBOOK_PAGES = {
  5: {
    elements: [
      [
        "q1",
        null,
        "question",
        [0.1, 0.1, 0.9, 0.14],
        { text: "$u=9-1$", number: "1" },
      ],
    ],
  },
}
const pagesOf = (bookId) =>
  ({ TEST_SE1: PAGES, TEST_WB1: WORKBOOK_PAGES, TEST_H11: HISTORY_PAGES })[
    bookId
  ] ?? {}

/** Two prepared hints, as in the loader's file (D96). */
export const hints = {
  "TEST_SE1/p003/pr1.q1": ["تلميح أول: ابدأ من $6$", "تلميح ثانٍ"],
  "TEST_SE1/p006/pr1.a": ["تلميح للفرع الأول", "تلميح ثانٍ للفرع الأول"],
}

export const preparedPages = (bookId) =>
  Object.keys(pagesOf(bookId)).map((page) => ({
    page: Number(page),
    printed_page_number: String(Number(page) + 10),
  }))

export function bookPage(bookId, page) {
  const PAGES = pagesOf(bookId)
  const found = PAGES[page]
  if (!found) return undefined
  const id = (key, on = page) =>
    `${bookId}/p${String(on).padStart(3, "0")}/${key}`
  const relation = (type, source, target) => ({ type, source, target })
  return {
    book_id: bookId,
    page,
    printed_page_number: String(page + 10),
    width: WIDTH,
    height: HEIGHT,
    image_url: `/api/v1/library/books/${bookId}/pages/${page}/image`,
    previous_page: PAGES[page - 1] ? page - 1 : null,
    next_page: PAGES[page + 1] ? page + 1 : null,
    lesson:
      lessons[bookId].find(
        ({ first_page, last_page }) => first_page <= page && page <= last_page,
      ) ?? null,
    review_status: "unreviewed",
    layout: layoutOf(bookId, page),
    elements: found.elements.map(
      ([key, parent, type, bbox, fields], order) => ({
        id: id(key),
        parent_id: parent && id(parent),
        type,
        reading_order: order,
        bbox,
        text: "",
        segments: [],
        printed_label: null,
        number: null,
        step_number: null,
        reason: null,
        result: null,
        label: null,
        unresolved: null,
        ...fields,
      }),
    ),
    relations: [
      ...(found.continues ?? []).map((key) =>
        relation("continues_on_next_page", id(key), id(key, page + 1)),
      ),
      ...(found.uses ?? []).map(([key, figure]) =>
        relation("uses_figure", id(key), id(figure)),
      ),
      ...(found.tables ?? []).map(([key, table]) =>
        relation("uses_table", id(key), id(table)),
      ),
    ],
  }
}

function layoutOf(bookId, page) {
  const { contents, ...layout } = layouts[`${bookId}/${page}`] ?? {}
  return contents ? layout : null
}

/** docs/api-library.md: the lines of a contents page, and what each opens. */
export function bookContents(bookId) {
  const pages = preparedPages(bookId)
  return pages.flatMap((one) => {
    const { contents = [] } = layouts[`${bookId}/${one.page}`] ?? {}
    if (contents.length === 0) return []
    const { width, height, image_url } = bookPage(bookId, one.page)
    const lines = contents.map((line) => {
      const page =
        pages.find(
          ({ printed_page_number }) =>
            printed_page_number === line.printed_page_number,
        )?.page ?? null
      const lesson = lessons[bookId].some((each) => each.first_page === page)
      const first_page = line.kind === "lesson" && lesson ? page : null
      return { ...line, page, first_page, unit: 0 }
    })
    return [{ ...one, width, height, image_url, lines }]
  })
}

const everything = () =>
  ["TEST_SE1", "TEST_WB1", "TEST_H11"].flatMap((bookId) =>
    Object.keys(pagesOf(bookId)).flatMap((page) => {
      const { elements, relations } = bookPage(bookId, Number(page))
      return elements.map((element) => ({ ...element, relations }))
    }),
  )

/** The example parts and the unsolved questions of a lesson, where each starts. */
export function lessonActivities(bookId, firstPage) {
  const lesson = lessons[bookId]?.find((one) => one.first_page === firstPage)
  if (!lesson) return undefined
  const pages = preparedPages(bookId)
    .filter(({ page }) => page >= firstPage && page <= lesson.last_page)
    .map(({ page }) => bookPage(bookId, page))
  const tails = pages.flatMap(({ relations }) =>
    relations
      .filter(({ type }) => type === "continues_on_next_page")
      .map(({ target }) => target),
  )
  return pages.flatMap(({ page, elements }) => {
    const around = (one) =>
      one
        ? [one, ...around(elements.find(({ id }) => id === one.parent_id))]
        : []
    return (
      elements
        .filter(({ type }) => type === "example" || type === "question")
        .filter(({ id }) => !tails.includes(id))
        // Only the words over their branches.
        // An example is listed by its numbered parts, when it has them.
        .filter(
          ({ id }) =>
            !elements.some(
              (one) => one.parent_id === id && one.type === "question",
            ),
        )
        .map((one) => ({
          activity_id: one.id,
          page,
          kind: around(one).some(({ type }) => type === "example")
            ? "example"
            : "question",
          label:
            around(one).find((each) => each.printed_label)?.printed_label ??
            null,
          number: one.type === "question" ? one.number : null,
          box: one.bbox,
        }))
    )
  })
}

/** docs/api-practice.md section 1, with two seconds for every step. */
export function explanation(asked) {
  const all = everything()
  const continued = all
    .flatMap(({ relations }) => relations)
    .filter(({ type }) => type === "continues_on_next_page")
  const id = continued.find(({ target }) => target === asked)?.source ?? asked
  const next = continued.find(({ source }) => source === id)?.target
  const whole = all.find((one) => one.id === id)
  if (!whole || !["example", "question"].includes(whole.type)) return undefined
  const parts = [id, next].filter(Boolean)
  const questions = all.filter(
    ({ parent_id, type }) => parts.includes(parent_id) && type === "question",
  )
  const owners = [...parts, ...questions.map((one) => one.id)]
  const steps = all.filter(
    ({ parent_id, type }) =>
      type === "solution_step" && owners.includes(parent_id),
  )
  const empty = {
    activity_id: id,
    has_voice: false,
    video_url: null,
    captions_url: null,
    version: null,
    duration_ms: null,
    question: null,
    questions: [],
    steps: [],
    result: null,
  }
  if (steps.length === 0) return { ...empty, status: "not_prepared" }
  const step = 2000
  return {
    ...empty,
    status: "board_draft",
    version: 1,
    duration_ms: steps.length * step,
    question: whole.text,
    questions: questions.map(({ id: key, number, text, result }) => ({
      id: key,
      number,
      text,
      result,
    })),
    steps: steps.map(
      ({ id: key, parent_id, text, reason, unresolved }, at) => ({
        id: key,
        question_id: parts.includes(parent_id) ? null : parent_id,
        index: at + 1,
        text,
        reason,
        unresolved: unresolved && "unsettled",
        start_ms: at * step,
        end_ms: (at + 1) * step,
      }),
    ),
    result:
      all.findLast((one) => parts.includes(one.id) && one.result)?.result ??
      null,
  }
}

/**
 * Shapes instead of print: a grey bar for every element without children. No
 * two rows of it are alike, as in print, or a bar would pass for a colour.
 */
export function pageImage(bookId, page) {
  const { elements } = bookPage(bookId, page)
  const parents = new Set(elements.map((element) => element.parent_id))
  const pixels = Buffer.alloc(WIDTH * HEIGHT, 255)
  const { print = [] } = pagesOf(bookId)[page]
  for (const [x0, y0, x1, y1] of print)
    for (let y = Math.round(y0 * HEIGHT); y < y1 * HEIGHT; y++)
      pixels.fill(60, y * WIDTH + x0 * WIDTH, y * WIDTH + x1 * WIDTH)
  for (const { id, bbox, type } of elements) {
    if (type === "table" && print.length > 0) continue
    if (parents.has(id) && type !== "figure") continue
    const [x0, y0, x1, y1] = bbox
    for (let y = Math.round(y0 * HEIGHT); y < y1 * HEIGHT; y++)
      pixels.fill(
        type === "figure" ? 225 : y % 2 ? 150 : 110,
        y * WIDTH + Math.round(x0 * WIDTH),
        y * WIDTH + Math.round(x1 * WIDTH),
      )
  }
  for (const [x0, y0, x1, y1] of pagesOf(bookId)[page].frames ?? [])
    for (let y = Math.round(y0 * HEIGHT); y < y1 * HEIGHT; y++)
      pixels.fill(60, y * WIDTH + x0 * WIDTH, y * WIDTH + x1 * WIDTH)
  const rows = Buffer.alloc((WIDTH + 1) * HEIGHT)
  for (let y = 0; y < HEIGHT; y++)
    pixels.copy(rows, y * (WIDTH + 1) + 1, y * WIDTH, (y + 1) * WIDTH)

  const header = Buffer.alloc(13)
  header.writeUInt32BE(WIDTH, 0)
  header.writeUInt32BE(HEIGHT, 4)
  header[8] = 8 // bits for each pixel, grey
  const chunk = (name, data) => {
    const body = Buffer.concat([Buffer.from(name), data])
    const out = Buffer.alloc(body.length + 8)
    out.writeUInt32BE(data.length, 0)
    body.copy(out, 4)
    out.writeUInt32BE(crc32(body), body.length + 4)
    return out
  }
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk("IHDR", header),
    chunk("IDAT", deflateSync(rows)),
    chunk("IEND", Buffer.alloc(0)),
  ])
}

/** docs/api-library.md, what a lesson's end is made of. Two boxes and two rules. */
const CHECKS = ["TEST_SE1/p001/pr1", "TEST_SE1/p003/pr1"]
export function lessonParts(bookId, firstPage) {
  const lesson = lessons[bookId]?.find((one) => one.first_page === firstPage)
  const activities = lessonActivities(bookId, firstPage)
  if (!lesson || !activities) return undefined
  const pages = preparedPages(bookId)
    .filter(({ page }) => page >= firstPage && page <= lesson.last_page)
    .map(({ page }) => bookPage(bookId, page))
  const law = (key, page, label, name, box, example) => ({
    id: `${bookId}/p00${page}/${key}`,
    page,
    label,
    name,
    box,
    example,
  })
  const example = {
    activity_id: "TEST_SE1/p001/ex2",
    page: 1,
    label: "مثال 2",
  }
  const wide = [0.1, 0.05, 0.9, 0.2]
  return {
    book_id: bookId,
    first_page: firstPage,
    last_page: lesson.last_page,
    pages: pages.map(
      ({ page, printed_page_number, width, height, image_url }) => ({
        page,
        printed_page_number,
        width,
        height,
        image_url,
        image_widths: [240, 1000],
      }),
    ),
    laws:
      bookId === "TEST_SE1" && firstPage === 1
        ? [
            law("law1", 1, "نظرية", "قاعدة تجريبية $x^2$", wide, example),
            law("law2", 2, "مفهوم أساسي", null, wide, null),
          ]
        : [],
    checks: pages.flatMap(({ page, elements }) =>
      elements
        .filter(({ id }) => CHECKS.includes(id))
        .map(({ id, bbox }) => ({
          id,
          page,
          label: "أتحقَّق من فهمي",
          box: bbox,
          questions: activities
            .map(({ activity_id }) => activity_id)
            .filter((one) => one.startsWith(`${id}.`)),
        })),
    ),
  }
}
