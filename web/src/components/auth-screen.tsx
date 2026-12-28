import type * as React from "react"

import { Sheet, Sky } from "@/components/screen"

/** The one-column frame of the log-in and sign-up screens. */
export function AuthScreen({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) {
  return (
    <Sky className="lg:items-center lg:p-6">
      <h1 className="w-full max-w-140 px-5 pt-14 pb-3.5 text-title max-lg:max-w-none">
        {title}
      </h1>
      <Sheet className="w-full pb-9 lg:max-w-140 lg:flex-none">
        {children}
      </Sheet>
    </Sky>
  )
}

/** Always in the page, so screen readers announce text that appears in it. */
export function FormError({ children }: { children?: string }) {
  return (
    <div role="alert">
      {children && (
        <p className="flex items-start gap-2 rounded-task bg-wrong-tint px-3.5 py-2.5 text-body text-wrong">
          <svg
            aria-hidden="true"
            width="22"
            height="22"
            viewBox="0 0 22 22"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            className="mt-0.75 flex-none"
          >
            <circle cx="11" cy="11" r="9.5" />
            <path d="M11 6.5v5.500M11 15.300v.1" />
          </svg>
          <span>{children}</span>
        </p>
      )}
    </div>
  )
}
