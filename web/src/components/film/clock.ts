import { type RefObject, useCallback, useEffect, useRef, useState } from "react"

import { SPEEDS } from "@/lib/film"

/**
 * What drives the picture. The player knows only this, and not whether a
 * recording runs behind it or the steps are written one after another.
 * Times are in milliseconds of the film, whatever its speed.
 */
export type Clock = {
  position: number
  duration: number
  playing: boolean
  speed: number
  /** The place at this very moment, between two drawings of the screen. */
  at: RefObject<number>
  /** The film is asked to play and has nothing to show yet. */
  waiting: boolean
  /** The recording did not come. */
  broken: boolean
  /** Left out where the film has no sound. */
  sound?: { on: boolean; set: (on: boolean) => void }
  seek: (to: number) => void
  play: () => void
  pause: () => void
  nextSpeed: () => void
  /** Asks for the recording again. */
  retry: () => void
}

const after = (speed: number) =>
  SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length]

/** The clock of a written explanation. Nothing runs behind it. */
export function useBoardClock(
  duration: number,
  from: number,
  autoplay: boolean,
): Clock {
  const [position, setPosition] = useState(from)
  const [playing, setPlaying] = useState(autoplay)
  const [speed, setSpeed] = useState(1)
  const at = useRef(from)

  const seek = useCallback(
    (to: number) => {
      at.current = Math.min(Math.max(to, 0), duration)
      setPosition(at.current)
    },
    [duration],
  )

  useEffect(() => {
    if (!playing) return
    let last = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      // A page that was out of sight does not jump ahead by the time away.
      const passed = Math.min(Math.max(now - last, 0), 250)
      last = now
      at.current = Math.min(at.current + passed * speed, duration)
      setPosition(at.current)
      if (at.current >= duration) setPlaying(false)
      else frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, speed, duration])

  return {
    position,
    duration,
    playing,
    speed,
    at,
    waiting: false,
    broken: false,
    seek,
    pause: useCallback(() => setPlaying(false), []),
    play: useCallback(() => {
      if (at.current >= duration) seek(0)
      setPlaying(true)
    }, [duration, seek]),
    nextSpeed: () => setSpeed(after(speed)),
    retry: () => {},
  }
}

/** The clock of a recorded one: the `<video>` itself, whose events are the truth. */
export function useVideoClock(
  video: RefObject<HTMLVideoElement | null>,
  known: number,
  from: number,
  autoplay: boolean,
): Clock {
  const [position, setPosition] = useState(from)
  const [duration, setDuration] = useState(known)
  const [playing, setPlaying] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [broken, setBroken] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [muted, setMuted] = useState(false)
  const at = useRef(from)
  const end = useRef(known)
  /** Where to begin, until the file says how long it is and can be moved in. */
  const begin = useRef<{ at: number; play: boolean } | undefined>({
    at: from,
    play: autoplay,
  })

  const play = useCallback(() => {
    const node = video.current
    if (!node) return
    if (begin.current) {
      begin.current.play = true
      setWaiting(true)
      return
    }
    if (at.current >= end.current - 1 || node.ended) node.currentTime = 0
    // A browser may refuse to play what nobody pressed. It then stays stopped.
    node.play().catch(() => setWaiting(false))
  }, [video])

  useEffect(() => {
    const node = video.current
    if (!node) return
    const show = (to: number) => {
      at.current = to
      setPosition(to)
    }
    const now = () => !begin.current && show(node.currentTime * 1000)
    const ready = () => {
      if (Number.isFinite(node.duration)) {
        end.current = node.duration * 1000
        setDuration(end.current)
      }
      setBroken(false)
      const wanted = begin.current
      if (!wanted) return
      begin.current = undefined
      if (wanted.at > 0)
        node.currentTime = Math.min(wanted.at / 1000, node.duration)
      if (wanted.play) play()
    }
    const handlers: Record<string, () => void> = {
      loadedmetadata: ready,
      play: () => setPlaying(true),
      pause: () => {
        now()
        setPlaying(false)
      },
      ended: () => show(end.current),
      timeupdate: now,
      seeking: now,
      waiting: () => setWaiting(true),
      playing: () => setWaiting(false),
      seeked: () => setWaiting(false),
      canplay: () => setWaiting(false),
      volumechange: () => setMuted(node.muted || node.volume === 0),
      error: () => {
        // What was asked for is asked for again with the file.
        begin.current = { at: at.current, play: false }
        setBroken(true)
        setWaiting(false)
        setPlaying(false)
      },
    }
    for (const [name, handler] of Object.entries(handlers))
      node.addEventListener(name, handler)
    if (node.readyState >= 1) ready()
    return () => {
      for (const [name, handler] of Object.entries(handlers))
        node.removeEventListener(name, handler)
      node.pause()
    }
  }, [video, play])

  // The browser tells the time four times a second: the line moves between.
  useEffect(() => {
    if (!playing) return
    let frame = requestAnimationFrame(function tick() {
      const node = video.current
      if (node && !node.ended) {
        at.current = node.currentTime * 1000
        setPosition(at.current)
      }
      frame = requestAnimationFrame(tick)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, video])

  return {
    position,
    duration,
    playing,
    speed,
    at,
    waiting,
    broken,
    sound: {
      on: !muted,
      set: (on) => {
        const node = video.current
        if (!node) return
        node.muted = !on
        if (on && node.volume === 0) node.volume = 1
      },
    },
    play,
    pause: useCallback(() => {
      if (begin.current) begin.current.play = false
      setWaiting(false)
      video.current?.pause()
    }, [video]),
    seek: useCallback(
      (to: number) => {
        at.current = Math.min(Math.max(to, 0), end.current)
        setPosition(at.current)
        if (begin.current) begin.current.at = at.current
        else if (video.current) video.current.currentTime = at.current / 1000
      },
      [video],
    ),
    nextSpeed: () => {
      const next = after(speed)
      if (video.current) {
        video.current.playbackRate = next
        // Kept when the file is asked for again.
        video.current.defaultPlaybackRate = next
      }
      setSpeed(next)
    },
    retry: () => video.current?.load(),
  }
}
