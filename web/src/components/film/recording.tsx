import { type RefObject, useEffect, useState } from "react"

/**
 * The recorded explanation. The player's own keys drive it, so it has none of
 * its own, except on an iPhone in full screen: there only the `<video>` itself
 * can fill the screen, and the system draws its keys.
 */
export function Recording({
  video,
  src,
  captions,
  label,
}: {
  video: RefObject<HTMLVideoElement | null>
  src: string
  captions?: string | null
  label: string
}) {
  return (
    // biome-ignore lint/a11y/useMediaCaption: a file without its own has the words of its steps (useSaid).
    <video
      ref={video}
      src={src}
      aria-label={label}
      playsInline
      preload="metadata"
      // D122: nothing is taken out of the platform.
      controlsList="nodownload noremoteplayback"
      disablePictureInPicture
      onContextMenu={(event) => event.preventDefault()}
      className="vf-video"
    >
      {captions && (
        <track kind="captions" srcLang="ar" label="العربية" src={captions} />
      )}
    </video>
  )
}

/**
 * The words being said now, from the file's own captions. They are drawn by the
 * player, clear of its keys; the browser draws them only where it has the whole
 * screen to itself. Undefined where the file brings none.
 */
export function useSaid(
  video: RefObject<HTMLVideoElement | null>,
  captions: string | null | undefined,
  wanted: boolean,
) {
  const [said, setSaid] = useState<string>()
  const [itself, setItself] = useState(false)
  useEffect(() => {
    const node = video.current
    if (!node) return
    const enter = () => setItself(true)
    const leave = () => setItself(false)
    node.addEventListener("webkitbeginfullscreen", enter)
    node.addEventListener("webkitendfullscreen", leave)
    return () => {
      node.removeEventListener("webkitbeginfullscreen", enter)
      node.removeEventListener("webkitendfullscreen", leave)
    }
  }, [video])
  useEffect(() => {
    const track = captions ? video.current?.textTracks[0] : undefined
    if (!track) return
    track.mode = !wanted ? "disabled" : itself ? "showing" : "hidden"
    const read = () =>
      setSaid(
        [...(track.activeCues ?? [])]
          .map((cue) => (cue as VTTCue).text.replace(/<[^>]*>/g, ""))
          .join("\n"),
      )
    read()
    track.addEventListener("cuechange", read)
    return () => track.removeEventListener("cuechange", read)
  }, [video, captions, wanted, itself])
  return captions ? (said ?? "") : undefined
}
