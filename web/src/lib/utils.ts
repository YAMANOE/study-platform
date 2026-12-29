import { type ClassValue, clsx } from "clsx"
import { extendTailwindMerge } from "tailwind-merge"

// tailwind-merge must know our own names, or it reads `text-title` as a colour.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: [
        "equation",
        "current-task",
        "title",
        "question",
        "section",
        "subject",
        "body",
        "meta",
      ],
      radius: ["sheet", "current-task", "button", "answer", "task", "chip"],
      shadow: ["glass", "glass-small"],
      "font-weight": ["regular"],
    },
  },
})

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** «29 كانون الأول، 14:05», with Western digits (DESIGN.md section 2). */
export function dayAndTime(iso: string) {
  const at = new Date(iso)
  const day = at.toLocaleDateString("ar-JO-u-nu-latn", {
    day: "numeric",
    month: "long",
  })
  const time = at.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  })
  return `${day}، ${time}`
}
