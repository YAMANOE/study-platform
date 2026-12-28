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
