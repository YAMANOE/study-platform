import { z } from "zod"

import { ApiError } from "@/lib/api"

/** Arabic keyboards type ٠-٩ (and Persian ones ۰-۹); the API takes 0-9. */
export function westernDigits(value: string) {
  return value.replace(/[٠-٩۰-۹]/g, (digit) =>
    String((digit.codePointAt(0) ?? 0) & 0xf),
  )
}

/** As the API keeps it: capitals become small, digits Western. */
export function cleanUsername(value: string) {
  return westernDigits(value).toLowerCase()
}

const username = z.string().transform((value) => cleanUsername(value).trim())

/** Characters as the API counts them, not UTF-16 units. */
export function characters(value: string) {
  return [...value].length
}

/** The rule is the server's (PASSWORD_* in .env.example); keep the two alike. */
export function longEnough(password: string) {
  return characters(password.normalize("NFKC")) >= 8
}

/** The rule of a new password, without the username it must differ from. */
export const newPasswordSchema = z.string().refine(longEnough, {
  message: "اكتب كلمة مرور من 8 خانات على الأقل.",
})

export const recoverSchema = z.object({
  username: username.pipe(z.string().min(1, "اكتب اسم المستخدم.")),
  recovery_code: z.string().trim().min(1, "اكتب رمز الاستعادة."),
  new_password: newPasswordSchema,
})

export const recoveryRequestSchema = z.object({
  username,
  statement: z
    .string()
    .trim()
    .refine((value) => characters(value) >= 1 && characters(value) <= 1000, {
      message: "اكتب ما تعرفه عن حسابك، حتى 1000 خانة.",
    }),
})

export const addDeviceSchema = z.object({
  name: z
    .string()
    .trim()
    .refine((value) => characters(value) >= 1 && characters(value) <= 60, {
      message: "اكتب اسم الجهاز، حتى 60 خانة.",
    }),
})

export const removeDeviceSchema = z.object({
  password: z.string().min(1, "اكتب كلمة المرور."),
})

const birthPart = z
  .string()
  .transform((value) => Number(westernDigits(value).trim() || Number.NaN))

/** `YYYY-MM-DD` of a day there was, or `null`. */
function realDay(year: number, month: number, day: number) {
  const at = new Date(Date.UTC(year, month - 1, day))
  const real =
    year >= 1900 &&
    at.getUTCMonth() === month - 1 &&
    at.getUTCDate() === day &&
    at.getTime() <= Date.now()
  return real ? at.toISOString().slice(0, 10) : null
}

/** The birth date, asked for only from a student who consents alone (D246). */
export const birthDateSchema = z
  .object({ day: birthPart, month: birthPart, year: birthPart })
  .transform(({ day, month, year }, context) => {
    const birth_date = realDay(year, month, day)
    if (birth_date) return { birth_date }
    context.addIssue({
      code: "custom",
      path: ["day"],
      message: "اكتب تاريخ ميلادك كاملًا بالأرقام: اليوم ثم الشهر ثم السنة.",
    })
    return z.NEVER
  })

/**
 * Why the server would not keep a sheet. `tooMuch` means the same sheet will be
 * refused every time, so something has to go from it first.
 */
export function refusedSheet(error: unknown): {
  message: string
  tooMuch: boolean
} {
  const { status, body } =
    error instanceof ApiError ? error : { status: 0, body: undefined }
  const limit = (body as { limit?: string } | undefined)?.limit
  const kept = "كل اللي كتبته باقي هون على الورقة"
  if (limit === "typed_lines" || limit === "typed_line_length")
    return {
      message: `${
        limit === "typed_lines"
          ? "صارت السطور المكتوبة بالكيبورد أكثر من اللي بنقدر نحفظه."
          : "في سطر مكتوب بالكيبورد أطول من اللي بنقدر نحفظه."
      } ${kept}، بس آخر تعديل ما انحفظ. احذف سطرًا أو قصّره، وبنحفظها لحالها.`,
      tooMuch: true,
    }
  if (status === 413 || limit)
    return {
      message: `الورقة صارت أكبر من اللي بنقدر نحفظه. ${kept}، بس آخر تعديل ما انحفظ. اكبس «تراجع» أو احذف سطرًا، وبنحفظها لحالها.`,
      tooMuch: true,
    }
  if (status === 422)
    return {
      message: `في إشي على الورقة ما قدرنا نحفظه. ${kept}، بس آخر تعديل ما انحفظ. اكبس «تراجع» أو عدّل آخر سطر، وبنحفظها لحالها.`,
      tooMuch: true,
    }
  if (status === 401)
    return {
      message: `انتهى دخولك لحسابك، فتوقف الحفظ. ${kept}. سجّل دخولك بصفحة ثانية، وارجع هون واكبس «حاول مرة ثانية».`,
      tooMuch: false,
    }
  return {
    message: `ما قدرنا نحفظ آخر تعديل. ${kept}، ولا تسكّر الصفحة قبل ما ينحفظ.`,
    tooMuch: false,
  }
}

/** These come with words of the server's own for the student. */
const SAID_BY_THE_SERVER = [
  "study_on_another_device",
  "study_device_changed",
  "study_confirmation_required",
  "device_not_registered",
  "another_account",
  "exam_in_progress",
]

/** The refusals of a code that is asked for (docs/api-auth.md, «Sign-up»). */
function codeNotSent(error: unknown) {
  if (!(error instanceof ApiError)) return undefined
  if (error.code === "channel_unavailable")
    return "لا نستطيع إرسال الرمز الآن. حاول مرة ثانية بعد قليل."
  if (error.code !== "too_many_codes") return undefined
  return `طُلبت رموز كثيرة. ${tryAgainAt(error.retryAfterSeconds)}`
}

function tryAgainAt(seconds: number | undefined) {
  if (!seconds) return "انتظر قليلًا ثم حاول مرة ثانية."
  // Rounded up to the next minute, so the time shown is never too early.
  const at = new Date(
    Math.ceil((Date.now() + seconds * 1000) / 60_000) * 60_000,
  )
  const time = at.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  })
  return `حاول مرة ثانية بعد الساعة\u00a0${time}.`
}

/** What went wrong and what to do, for errors that belong to no single field. */
export function apiErrorMessage(error: unknown): string {
  const unsent = codeNotSent(error)
  if (unsent) return unsent
  if (
    error instanceof ApiError &&
    SAID_BY_THE_SERVER.includes(error.code ?? "")
  ) {
    const { message } = (error.body ?? {}) as { message?: unknown }
    if (typeof message === "string") return message
  }
  const status = error instanceof ApiError ? error.status : undefined
  if (status === 0) {
    return "لم يصل الطلب إلى الخادم. تأكّد من اتصالك بالإنترنت ثم حاول مرة ثانية."
  }
  if (status === 429) {
    return `المحاولات كثيرة. ${tryAgainAt(
      error instanceof ApiError ? error.retryAfterSeconds : undefined,
    )}`
  }
  return "لم يكتمل الطلب بسبب عطل عندنا. حاول مرة ثانية بعد قليل."
}
