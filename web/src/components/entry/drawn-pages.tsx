import type { ReactNode } from "react"

/**
 * The drawn pages of the entry screens. They are invented for the drawing and
 * come from no book.
 */

/** Left to right and in one piece, inside a line of Arabic. */
export function Ltr({ children }: { children: ReactNode }) {
  return <bdi dir="ltr">{children}</bdi>
}

export const SUBJECTS = {
  m: "الرياضيات",
  p: "الفيزياء",
  c: "الكيمياء",
  b: "الأحياء",
  a: "اللغة العربية",
  e: "الإنجليزي",
  i: "التربية الإسلامية",
  h: "تاريخ الأردن",
  d: "المهارات الرقمية",
} as const
export type SubjectKey = keyof typeof SUBJECTS

export type DrawnPage = {
  subject: SubjectKey
  number: number
  question: ReactNode
  hint: ReactNode
  answer: ReactNode
  /** Of the drawing. Without it the page has text in place of a drawing. */
  viewBox?: string
  art: ReactNode
}

export const PAGES = {
  m1: {
    subject: "m",
    number: 105,
    question: (
      <>
        جد ميل المماس عند <Ltr>x = 3</Ltr>
      </>
    ),
    hint: "اشتق أولًا، ثم عوّض",
    answer: (
      <>
        <Ltr>f ′(3) = 2</Ltr>
      </>
    ),
    viewBox: "0 0 176 150",
    art: (
      <>
        <path className="g" d="M8 65H170M36.2 6V146" />
        <path
          className="k"
          d="M28.1 21.5L36.2 46Q90.2 198 144.2 46L153.6 17.1"
        />
        <path className="v" d="M88.8 142.9L171.2 27" />
        <path className="g" strokeDasharray="3 4" d="M117.2 65V103" />
        <circle className="n" cx="117.2" cy="103" r="5" />
      </>
    ),
  },
  m2: {
    subject: "m",
    number: 62,
    question: "جد طول الوتر",
    hint: "مجموع مربّعي الضلعين",
    answer: (
      <>
        <Ltr>√(9 + 16) = 5</Ltr>
      </>
    ),
    viewBox: "0 0 180 130",
    art: (
      <>
        <path className="f" d="M30 108H150V18Z" />
        <path className="k" d="M138 108V96H150" />
        <text x="90" y="127">
          4
        </text>
        <text x="162" y="68">
          3
        </text>
        <text x="78" y="54">
          ?
        </text>
      </>
    ),
  },
  p1: {
    subject: "p",
    number: 38,
    question: "ما محصلة القوى على الصندوق؟",
    hint: "القوة = الكتلة × التسارع",
    answer: (
      <>
        <Ltr>F = 2 × 3 = 6 N</Ltr>
      </>
    ),
    viewBox: "0 0 216 124",
    art: (
      <>
        <path
          className="g"
          d="M8 104H208M20 104l-8 10M44 104l-8 10M68 104l-8 10M92 104l-8 10M116 104l-8 10M140 104l-8 10M164 104l-8 10M188 104l-8 10"
        />
        <rect className="f" x="42" y="44" width="78" height="60" rx="4" />
        <text x="81" y="80">
          2 kg
        </text>
        <path className="v" d="M122 74H190M180 65l10 9-10 9" />
        <text x="156" y="58">
          3 m/s²
        </text>
      </>
    ),
  },
  p2: {
    subject: "p",
    number: 91,
    question: "ما قيمة المقاومة؟",
    hint: "اقسم الجهد على التيار",
    answer: (
      <>
        <Ltr>12 ÷ 2 = 6 Ω</Ltr>
      </>
    ),
    viewBox: "0 0 200 126",
    art: (
      <>
        <path className="k" d="M58 24H30V100H86M98 100H170V24H142" />
        <path
          className="v"
          d="M58 24l7-12 14 24 14-24 14 24 14-24 14 24 7-12"
        />
        <path className="k" d="M86 84V116M98 91V109" />
        <text x="100" y="56">
          2 A
        </text>
        <text x="128" y="92">
          12 V
        </text>
      </>
    ),
  },
  c1: {
    subject: "c",
    number: 24,
    question: "كم رابطة تساهمية في الميثان؟",
    hint: "كل خط بين ذرّتين رابطة",
    answer: "4 روابط",
    viewBox: "0 0 170 140",
    art: (
      <>
        <path className="v" d="M85 57V31M85 83V109M72 70H46M98 70H124" />
        <circle className="f" cx="85" cy="70" r="17" />
        <text x="85" y="75">
          C
        </text>
        <text x="85" y="21">
          H
        </text>
        <text x="85" y="127">
          H
        </text>
        <text x="32" y="75">
          H
        </text>
        <text x="138" y="75">
          H
        </text>
      </>
    ),
  },
  c2: {
    subject: "c",
    number: 57,
    question: (
      <>
        محلول <Ltr>pH = 2</Ltr>: حمضي أم قاعدي؟
      </>
    ),
    hint: "قارنه بالعدد 7",
    answer: "حمضي",
    viewBox: "0 0 200 110",
    art: (
      <>
        <rect className="f" x="10" y="42" width="180" height="26" rx="13" />
        <path className="g" d="M55 42V68M100 36V74M145 42V68" />
        <path className="n" d="M36 38l-8-14h16z" />
        <text x="36" y="18">
          2
        </text>
        <text x="18" y="92">
          0
        </text>
        <text x="100" y="92">
          7
        </text>
        <text x="180" y="92">
          14
        </text>
      </>
    ),
  },
  b1: {
    subject: "b",
    number: 16,
    question: "أي جزء يحوي المادة الوراثية؟",
    hint: "ابحث قرب وسط الخلية",
    answer: "النواة",
    viewBox: "0 0 200 140",
    art: (
      <>
        <path
          className="f"
          d="M18 74C14 30 66 8 112 12C164 16 192 46 184 82C176 120 128 134 84 128C44 124 22 108 18 74Z"
        />
        <circle cx="98" cy="68" r="29" fill="#FFFFFF" className="v" />
        <circle className="n" cx="104" cy="63" r="10" />
        <ellipse
          className="k"
          cx="150"
          cy="88"
          rx="19"
          ry="10"
          transform="rotate(-24 150 88)"
        />
        <path
          className="k"
          d="M137 94l5-9 6 8 5-11 6 7M44 56c10-8 18-8 20-2M40 68c10-8 18-6 20 0M42 80c8-6 14-6 18 0"
        />
      </>
    ),
  },
  b2: {
    subject: "b",
    number: 73,
    question: (
      <>
        ما القاعدة المقابلة لـ <Ltr>A</Ltr> في <Ltr>DNA</Ltr>؟
      </>
    ),
    hint: (
      <>
        مش <Ltr>G</Ltr> ولا <Ltr>C</Ltr>
      </>
    ),
    answer: (
      <>
        <Ltr>T</Ltr>
      </>
    ),
    viewBox: "0 0 200 120",
    art: (
      <>
        <path
          className="g"
          d="M20 40V80M36 27V93M52 26V94M84 47V73M100 32V88M116 26V94M148 45V75M164 29V91M180 30V90"
        />
        <path
          className="v"
          d="M12 60C34 10 50 10 68 60S106 110 124 60S164 10 190 60"
        />
        <path
          className="k"
          d="M12 60C34 110 50 110 68 60S106 10 124 60S164 110 190 60"
        />
      </>
    ),
  },
  a1: {
    subject: "a",
    number: 44,
    question: "أعرب الكلمة المظللة.",
    hint: "على ماذا وقع الفعل؟",
    answer: "مفعول به منصوب",
    art: (
      <>
        <div className="par">
          بدأ الدوام باكرًا، ثم دخل الجميع إلى المكتبة. قرأ الطالبُ{" "}
          <mark>الكتابَ</mark> وكتب ملخّصًا قصيرًا عنه.
        </div>
      </>
    ),
  },
  a2: {
    subject: "a",
    number: 80,
    question: "ما نوع كلمة «كاتب»؟",
    hint: "جاءت على وزن فاعل",
    answer: "اسم فاعل",
    viewBox: "0 0 216 116",
    art: (
      <>
        <path
          className="bar"
          d="M122 18h80M12 18h80M122 46h80M12 46h80M122 74h80M12 74h80M122 102h80M12 102h80"
        />
        <circle className="n" cx="107" cy="46" r="3" />
      </>
    ),
  },
  e1: {
    subject: "e",
    number: 12,
    question: (
      <>
        <Ltr>She ___ here since 2019.</Ltr>
      </>
    ),
    hint: (
      <>
        مع <Ltr>since</Ltr> مضارع تام
      </>
    ),
    answer: (
      <>
        <Ltr>has lived</Ltr>
      </>
    ),
    art: (
      <>
        <div className="par" dir="ltr" lang="en">
          Huda moved to Irbid in 2019. She likes the city. She <mark>?</mark>{" "}
          here since 2019.
        </div>
      </>
    ),
  },
  e2: {
    subject: "e",
    number: 49,
    question: (
      <>
        <Ltr>If it rains, I ___ stay home.</Ltr>
      </>
    ),
    hint: "الشرط من النوع الأول",
    answer: (
      <>
        <Ltr>will</Ltr>
      </>
    ),
    viewBox: "0 0 216 116",
    art: (
      <>
        <path
          className="f"
          d="M12 10H140a10 10 0 0 1 10 10V38a10 10 0 0 1-10 10H40l-12 12V48H12a6 6 0 0 1-6-6V16a6 6 0 0 1 6-6Z"
        />
        <path
          className="k"
          d="M76 66H200a8 8 0 0 1 8 8V94a8 8 0 0 1-8 8H76a8 8 0 0 1-8-8V74a8 8 0 0 1 8-8Z"
        />
        <text x="78" y="34">
          If it rains …
        </text>
        <text x="138" y="89">
          I ? stay home
        </text>
      </>
    ),
  },
  i1: {
    subject: "i",
    number: 20,
    question: "ما أركان الإسلام؟",
    hint: "عددها خمسة، أولها الشهادتان",
    answer: "ثم الصلاة والزكاة…",
    viewBox: "0 0 216 124",
    art: (
      <>
        <rect className="v" x="10" y="6" width="196" height="112" rx="14" />
        <rect className="g" x="17" y="13" width="182" height="98" rx="9" />
        <path className="bar" d="M46 34h124M38 54h140M52 74h112M76 94h64" />
      </>
    ),
  },
  i2: {
    subject: "i",
    number: 66,
    question: "ما المصدر الثاني للتشريع؟",
    hint: "كل ما ورد عن النبي",
    answer: "السنة النبوية",
    viewBox: "0 0 216 120",
    art: (
      <>
        <rect className="f" x="38" y="8" width="140" height="38" rx="10" />
        <text x="108" y="32">
          القرآن الكريم
        </text>
        <path className="v" d="M108 48V70M101 63l7 8 7-8" />
        <rect className="k" x="58" y="74" width="100" height="38" rx="10" />
        <text x="108" y="98">
          ؟
        </text>
      </>
    ),
  },
  h1: {
    subject: "h",
    number: 31,
    question: "ماذا حدث عام 1946؟",
    hint: "نحتفل به في 25 أيار",
    answer: "استقلال المملكة",
    viewBox: "0 0 216 112",
    art: (
      <>
        <path className="g" d="M10 56H206" />
        <path className="v" d="M40 46V66M174 46V66" />
        <circle className="n" cx="108" cy="56" r="12" />
        <circle cx="108" cy="56" r="4.500" fill="#FFFFFF" />
        <text x="40" y="32">
          1921
        </text>
        <text x="108" y="32">
          1946
        </text>
        <text x="174" y="32">
          1952
        </text>
        <text x="40" y="92">
          الإمارة
        </text>
        <text x="108" y="94">
          ؟
        </text>
        <text x="174" y="92">
          الدستور
        </text>
      </>
    ),
  },
  h2: {
    subject: "h",
    number: 27,
    question: "متى تأسست الإمارة؟",
    hint: "قبل الاستقلال بـ 25 سنة",
    answer: "1921",
    viewBox: "0 0 216 90",
    art: (
      <>
        <rect className="f" x="8" y="24" width="66" height="42" rx="8" />
        <rect className="k" x="92" y="24" width="44" height="42" rx="8" />
        <text x="41" y="51">
          1946
        </text>
        <text x="83" y="51">
          −
        </text>
        <text x="114" y="51">
          25
        </text>
        <text x="148" y="51">
          =
        </text>
        <circle className="f" cx="184" cy="45" r="22" />
        <text x="184" y="51">
          ؟
        </text>
      </>
    ),
  },
  d1: {
    subject: "d",
    number: 53,
    question: (
      <>
        ما قيمة <Ltr>101</Ltr> بالعشري؟
      </>
    ),
    hint: "اجمع الخانات التي فيها 1",
    answer: (
      <>
        <Ltr>4 + 0 + 1 = 5</Ltr>
      </>
    ),
    viewBox: "0 0 200 116",
    art: (
      <>
        <rect className="f" x="16" y="10" width="168" height="44" />
        <rect className="k" x="16" y="10" width="168" height="92" />
        <path className="k" d="M72 10V102M128 10V102M16 54H184" />
        <text x="44" y="38">
          4
        </text>
        <text x="100" y="38">
          2
        </text>
        <text x="156" y="38">
          1
        </text>
        <text x="44" y="84">
          1
        </text>
        <text x="100" y="84">
          0
        </text>
        <text x="156" y="84">
          1
        </text>
      </>
    ),
  },
  d2: {
    subject: "d",
    number: 88,
    question: "ما ناتج البرنامج؟",
    hint: "الضرب قبل الجمع",
    answer: "7",
    viewBox: "0 0 216 90",
    art: (
      <>
        <rect className="f" x="6" y="24" width="62" height="42" rx="8" />
        <rect className="f" x="96" y="24" width="50" height="42" rx="8" />
        <circle className="k" cx="190" cy="45" r="20" />
        <path className="v" d="M70 45H93M148 45H167" />
        <text x="37" y="50">
          3 × 2
        </text>
        <text x="121" y="50">
          + 1
        </text>
        <text x="190" y="50">
          ?
        </text>
      </>
    ),
  },
} satisfies Record<string, DrawnPage>
export type PageId = keyof typeof PAGES

export function Drawing({ id }: { id: PageId }) {
  const { viewBox, art }: DrawnPage = PAGES[id]
  if (!viewBox) return art
  return (
    <svg aria-hidden="true" viewBox={viewBox}>
      {art}
    </svg>
  )
}
