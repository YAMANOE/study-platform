import { useId, useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"

/** The exact words a person agrees to, as the API sends them (D246). */
export function ConsentText({
  text,
  version,
}: {
  text: string
  version: string
}) {
  return (
    <div className="flex flex-col gap-2">
      {version.endsWith(".draft") && (
        <p
          role="note"
          className="rounded-chip bg-info-tint px-3 py-1.5 text-meta text-info"
        >
          هذا النص مسودة، ولم يراجعه محامٍ بعد.
        </p>
      )}
      <p data-consent-text className="whitespace-pre-line text-body">
        {text}
      </p>
    </div>
  )
}

/** A link for the person to send or keep. Nothing here sends it anywhere. */
export function LinkToKeep({ label, link }: { label: string; link: string }) {
  const id = useId()
  const [copied, setCopied] = useState<boolean>()
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <label htmlFor={id} className="text-section">
          {label}
        </label>
        <Input
          id={id}
          readOnly
          value={link}
          onFocus={(event) => event.currentTarget.select()}
          className="text-start"
        />
      </div>
      <Button
        onClick={() =>
          navigator.clipboard
            .writeText(link)
            .then(() => setCopied(true))
            .catch(() => setCopied(false))
        }
      >
        انسخ الرابط
      </Button>
      <p role="status" className="text-body empty:hidden">
        {copied === true && "نُسخ الرابط."}
        {copied === false && "لم يُنسخ الرابط. حدّده في الخانة وانسخه بيدك."}
      </p>
      {"share" in navigator && (
        <Button
          variant="quiet"
          // Closing the phone's share sheet is no failure.
          onClick={() => navigator.share({ url: link }).catch(() => {})}
        >
          شارك الرابط
        </Button>
      )}
    </div>
  )
}
