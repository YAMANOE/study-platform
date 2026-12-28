import { z } from "zod"

import { ApiError } from "@/lib/api"

/** Arabic keyboards type ٠-٩ (and Persian ones ۰-۹); the API takes 0-9. */
function westernDigits(value: string) {
  return value.replace(/[٠-٩۰-۹]/g, (digit) =>
    String((digit.codePointAt(0) ?? 0) & 0xf),
  )
}

const username = z
  .string()
  .transform((value) => westernDigits(value).trim().toLowerCase())

const PASSWORD_NEEDS: [RegExp, string][] = [
  [/^.{8,}$/su, "8 خانات على الأقل"],
  [/[A-Z]/, "حرف إنجليزي كبير"],
  [/[a-z]/, "حرف إنجليزي صغير"],
  [/[0-9]/, "رقم"],
  [/[^\p{L}\p{N}\s]/u, "رمز"],
]

export const loginSchema = z.object({
  username: username.pipe(z.string().min(1, "اكتب اسم المستخدم.")),
  password: z.string().min(1, "اكتب كلمة المرور."),
})

export const signupSchema = z.object({
  username: username.pipe(
    z
      .string()
      .min(1, "اكتب اسم المستخدم.")
      .regex(
        /^([a-z0-9_]{2,32})?$/,
        "استخدم أحرفًا إنجليزية أو أرقامًا أو الشرطة السفلية، من 2 إلى 32 خانة.",
      ),
  ),
  password: z.string().superRefine((value, context) => {
    const missing = PASSWORD_NEEDS.filter(([rule]) => !rule.test(value))
    if (missing.length > 0) {
      context.addIssue({
        code: "custom",
        message: `ينقص كلمة المرور: ${missing.map(([, need]) => need).join("، ")}.`,
      })
    }
  }),
  family_phone: z
    .string()
    .transform((value) => westernDigits(value).replace(/[\s()-]/g, ""))
    .pipe(
      z
        .string()
        .regex(
          /^(\+?[0-9]{8,15})?$/,
          "اكتب رقم الهاتف من 8 إلى 15 رقمًا، أو اترك الخانة فارغة.",
        ),
    ),
})

/** What went wrong and what to do, for errors that belong to no single field. */
export function apiErrorMessage(error: unknown): string {
  const status = error instanceof ApiError ? error.status : undefined
  if (status === 0) {
    return "لم يصل الطلب إلى الخادم. تأكّد من اتصالك بالإنترنت ثم حاول مرة ثانية."
  }
  if (status === 429) {
    const seconds = error instanceof ApiError && error.retryAfterSeconds
    if (!seconds) return "المحاولات كثيرة. انتظر قليلًا ثم حاول مرة ثانية."
    // Rounded up to the next minute, so the time shown is never too early.
    const at = new Date(
      Math.ceil((Date.now() + seconds * 1000) / 60_000) * 60_000,
    )
    const time = at.toLocaleTimeString("en-GB", {
      hour: "2-digit",
      minute: "2-digit",
    })
    return `المحاولات كثيرة. حاول مرة ثانية بعد الساعة\u00a0${time}.`
  }
  return "لم يكتمل الطلب بسبب عطل عندنا. حاول مرة ثانية بعد قليل."
}
