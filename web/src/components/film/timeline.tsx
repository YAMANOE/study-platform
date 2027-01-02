import { type PointerEvent, useRef, useState } from "react"

import { RichText } from "@/components/rich-text"
import type { ExplanationStep } from "@/lib/api"
import { clockTime, spokenStep, stepName } from "@/lib/film"
import { currentStep } from "@/lib/practice"
import { cn } from "@/lib/utils"

/** This near to the mark of a step, a press means the step. */
const NEAR = { mouse: 12, thumb: 22 }
/** Further than this from where it began, a press is a drag. */
const DRAG = 4

/**
 * The line of time, from left to right as in every player and on the axes of
 * his book, with a mark where each step begins. A press goes there; a press on
 * a mark goes to the beginning of its step; a drag follows the finger.
 */
export function Timeline({
  steps,
  position,
  duration,
  dragging,
  onGrab,
  onMove,
  onDrop,
  onStep,
}: {
  steps: ExplanationStep[]
  position: number
  duration: number
  dragging: boolean
  onGrab: () => void
  onMove: (to: number) => void
  onDrop: () => void
  onStep: (step: ExplanationStep) => void
}) {
  const line = useRef<HTMLDivElement>(null)
  const slider = useRef<HTMLDivElement>(null)
  const held = useRef<{ id: number; x: number; y: number; far: boolean }>(
    undefined,
  )
  const [named, setNamed] = useState<number>()
  const now = currentStep(steps, position)
  const part = (ms: number) => `${(100 * ms) / duration}%`
  const side = (ms: number) =>
    ms < duration * 0.2 ? "start" : ms > duration * 0.8 ? "end" : undefined

  const at = (event: PointerEvent) => {
    const node = line.current
    if (!node) return 0
    const box = node.getBoundingClientRect()
    // In the full screen of an upright phone the picture is turned: its left
    // end is at the top.
    const turned = box.height > box.width
    const share = turned
      ? (event.clientY - box.top) / box.height
      : (event.clientX - box.left) / box.width
    const exact = Math.min(Math.max(share, 0), 1) * duration
    if (held.current?.far) return exact
    const near = event.pointerType === "mouse" ? NEAR.mouse : NEAR.thumb
    const reach = (near / (turned ? box.height : box.width)) * duration
    const close = steps
      .map(({ start_ms }) => start_ms)
      .sort((a, b) => Math.abs(a - exact) - Math.abs(b - exact))[0]
    return close !== undefined && Math.abs(close - exact) <= reach
      ? close
      : exact
  }

  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: the slider and the marks inside do the same for the keyboard.
    <div
      ref={line}
      className={cn("vf-line", dragging && "vf-dragging")}
      // The keyboard stays with the line, whose arrows then go on from here.
      onMouseDown={(event) => event.preventDefault()}
      onPointerDown={(event) => {
        if (event.button) return
        event.currentTarget.setPointerCapture(event.pointerId)
        slider.current?.focus({ preventScroll: true })
        const { pointerId: id, clientX: x, clientY: y } = event
        held.current = { id, x, y, far: false }
        onGrab()
        onMove(at(event))
      }}
      onPointerMove={(event) => {
        const grip = held.current
        if (grip?.id !== event.pointerId) return
        grip.far ||=
          Math.hypot(event.clientX - grip.x, event.clientY - grip.y) > DRAG
        if (grip.far) onMove(at(event))
      }}
      onPointerUp={() => {
        if (held.current) onDrop()
        held.current = undefined
      }}
      onPointerCancel={() => {
        if (held.current) onDrop()
        held.current = undefined
      }}
    >
      <div
        ref={slider}
        role="slider"
        tabIndex={0}
        aria-label="موضع الفيديو"
        aria-valuemin={0}
        aria-valuemax={Math.round(duration / 1000)}
        aria-valuenow={Math.round(position / 1000)}
        aria-valuetext={`${clockTime(position)}، ${spokenStep(now)}`}
        className="vf-track"
      >
        {steps.map(({ id, start_ms }, index) => {
          const end = steps[index + 1]?.start_ms ?? duration
          const share = (position - start_ms) / (end - start_ms)
          return (
            <i
              key={id}
              style={{
                left: part(start_ms),
                width: `calc(${part(end - start_ms)} - ${index + 1 < steps.length ? 3 : 0}px)`,
              }}
            >
              <b
                style={{ width: `${Math.min(Math.max(share, 0), 1) * 100}%` }}
              />
            </i>
          )
        })}
        <span
          className="vf-knob"
          style={{ left: part(Math.min(position, duration)) }}
        />
      </div>
      {steps.map((step) => (
        <button
          key={step.id}
          type="button"
          data-mark={step.index}
          aria-label={`${spokenStep(step)}، ${clockTime(step.start_ms)}`}
          className="vf-mark"
          style={{ left: part(step.start_ms) }}
          // The line itself answers a pointer: this is the keyboard's press.
          onClick={({ detail }) => detail === 0 && onStep(step)}
          onPointerEnter={() => setNamed(step.index)}
          onPointerLeave={() => setNamed(undefined)}
          onFocus={({ currentTarget }) =>
            currentTarget.matches(":focus-visible") && setNamed(step.index)
          }
          onBlur={() => setNamed(undefined)}
        >
          <i />
          {named === step.index && !dragging && (
            <Tip side={side(step.start_ms)}>{stepName(step)}</Tip>
          )}
        </button>
      ))}
      {dragging && (
        <span className="vf-drag" style={{ left: part(position) }}>
          <Tip side={side(position)}>
            {`${clockTime(position)}  ${stepName(now)}`}
          </Tip>
        </span>
      )}
    </div>
  )
}

function Tip({ side, children }: { side?: "start" | "end"; children: string }) {
  return (
    <span data-side={side} aria-hidden="true" className="vf-tip">
      <RichText text={children} fallback={null} />
    </span>
  )
}
