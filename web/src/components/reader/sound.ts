import { useSyncExternalStore } from "react"

/**
 * The sound of a page that is turned: noise, shaped by the Web Audio API. No
 * file and nobody's recording. Nothing is made before the student's first
 * press, and the choice is kept on this device.
 */
const KEY = "page-sound"
const watchers = new Set<() => void>()
let on = read()
let context: AudioContext | undefined
let noise: AudioBuffer | undefined

function read() {
  try {
    return localStorage.getItem(KEY) !== "off"
  } catch {
    return true
  }
}

export function setSound(next: boolean) {
  on = next
  try {
    localStorage.setItem(KEY, next ? "on" : "off")
  } catch {
    // It then holds until the page is closed.
  }
  for (const watcher of watchers) watcher()
  if (next) paper("land")
}
const watch = (watcher: () => void) => {
  watchers.add(watcher)
  return () => {
    watchers.delete(watcher)
  }
}
export const useSound = () => useSyncExternalStore(watch, () => on)

/** A browser lets a page be heard only after a press. */
function wake() {
  if (context) {
    if (context.state === "suspended") context.resume().catch(() => {})
    return
  }
  // Muted, it is not made at all.
  if (!on || !window.AudioContext) return
  try {
    context = new AudioContext()
  } catch {
    return
  }
  const length = Math.round(context.sampleRate * 1.2)
  noise = context.createBuffer(1, length, context.sampleRate)
  const data = noise.getChannelData(0)
  // Small cracks in an even hiss, as paper has.
  let crack = 0
  for (let at = 0; at < length; at += 1) {
    if (Math.random() < 0.0018) crack = 1
    crack *= 0.9965
    data[at] = (Math.random() * 2 - 1) * (0.55 + 0.45 * crack)
  }
}

/** While the book is open. Gives back what puts it away. */
export function listen() {
  document.addEventListener("pointerdown", wake, true)
  document.addEventListener("keydown", wake, true)
  return () => {
    document.removeEventListener("pointerdown", wake, true)
    document.removeEventListener("keydown", wake, true)
    context?.close().catch(() => {})
    context = undefined
    noise = undefined
  }
}

function puff(
  at: number,
  ms: number,
  from: number,
  to: number,
  volume: number,
) {
  if (!context || !noise) return
  const start = context.currentTime + at
  const long = ms / 1000
  const source = context.createBufferSource()
  const band = context.createBiquadFilter()
  const high = context.createBiquadFilter()
  const gain = context.createGain()
  source.buffer = noise
  band.type = "bandpass"
  band.Q.value = 0.7
  band.frequency.setValueAtTime(from, start)
  band.frequency.exponentialRampToValueAtTime(to, start + long)
  high.type = "highpass"
  high.frequency.value = 500
  gain.gain.setValueAtTime(0.0001, start)
  gain.gain.exponentialRampToValueAtTime(volume, start + long * 0.35)
  gain.gain.exponentialRampToValueAtTime(0.0001, start + long)
  source.connect(band).connect(high).connect(gain).connect(context.destination)
  source.start(start, Math.random() * 0.4, long + 0.05)
  source.onended = () => {
    for (const node of [source, band, high, gain]) node.disconnect()
  }
}

/** `tick`: a page that changes at once, for a student who wants no movement. */
export function paper(what: "turn" | "lift" | "land" | "tick", ms = 720) {
  if (!on || !context) return
  if (what === "tick") puff(0, 50, 2400, 1600, 0.05)
  else if (what === "lift") puff(0, 170, 3200, 4200, 0.045)
  else if (what === "land") puff(0, 240, 2600, 900, 0.11)
  else {
    puff(0, ms * 0.55, 2600, 4600, 0.07)
    puff((ms * 0.42) / 1000, ms * 0.55, 3800, 1100, 0.11)
  }
}
