// A tiny recorded explanation for the tests, made here: coloured frames that
// the browser encodes, put into a WebM file by hand. Nothing of a real lesson.
import type { Page } from "@playwright/test"

const id = (hex: string) => Buffer.from(hex, "hex")
const size = (length: number) => {
  const bytes = Buffer.alloc(8)
  bytes.writeBigUInt64BE(BigInt(length) | (1n << 56n))
  return bytes
}
const box = (hex: string, ...inside: Buffer[]) => {
  const all = Buffer.concat(inside)
  return Buffer.concat([id(hex), size(all.length), all])
}
const number = (hex: string, value: number) => {
  const bytes = Buffer.alloc(4)
  bytes.writeUInt32BE(value)
  return box(hex, bytes)
}
const text = (hex: string, value: string) => box(hex, Buffer.from(value))

const [WIDTH, HEIGHT, EVERY] = [160, 90, 250]

/** So many seconds of film, which can be moved in from any frame. */
export async function makeFilm(page: Page, seconds: number) {
  const frames = await page.evaluate(
    async ([width, height, every, count]) => {
      const made: string[] = []
      const encoder = new VideoEncoder({
        output: (chunk) => {
          const bytes = new Uint8Array(chunk.byteLength)
          chunk.copyTo(bytes)
          made.push(btoa(String.fromCharCode(...bytes)))
        },
        error: (error) => {
          throw error
        },
      })
      encoder.configure({ codec: "vp8", width, height, bitrate: 100_000 })
      const canvas = new OffscreenCanvas(width, height)
      const context = canvas.getContext("2d")!
      for (let index = 0; index < count; index++) {
        context.fillStyle = `hsl(${index * 9} 70% 35%)`
        context.fillRect(0, 0, width, height)
        const frame = new VideoFrame(canvas, {
          timestamp: index * every * 1000,
        })
        encoder.encode(frame, { keyFrame: true })
        frame.close()
      }
      await encoder.flush()
      return made
    },
    [WIDTH, HEIGHT, EVERY, (seconds * 1000) / EVERY],
  )
  const info = box(
    "1549a966",
    number("2ad7b1", 1_000_000),
    (() => {
      const bytes = Buffer.alloc(8)
      bytes.writeDoubleBE(seconds * 1000)
      return box("4489", bytes)
    })(),
    text("4d80", "test"),
    text("5741", "test"),
  )
  const tracks = box(
    "1654ae6b",
    box(
      "ae",
      number("d7", 1),
      number("73c5", 1),
      number("83", 1),
      text("86", "V_VP8"),
      box("e0", number("b0", WIDTH), number("ba", HEIGHT)),
    ),
  )
  const clusters = frames.map((frame, index) =>
    box(
      "1f43b675",
      number("e7", index * EVERY),
      box("a3", Buffer.from([0x81, 0, 0, 0x80]), Buffer.from(frame, "base64")),
    ),
  )
  // Where each frame is, counted from the start of the segment.
  const cuesOf = (starts: number[]) =>
    box(
      "1c53bb6b",
      ...starts.map((start, index) =>
        box(
          "bb",
          number("b3", index * EVERY),
          box("b7", number("f7", 1), number("f1", start)),
        ),
      ),
    )
  let at = info.length + tracks.length + cuesOf(clusters.map(() => 0)).length
  const starts = clusters.map(({ length }) => {
    at += length
    return at - length
  })
  return Buffer.concat([
    box(
      "1a45dfa3",
      number("4286", 1),
      number("42f7", 1),
      number("42f2", 4),
      number("42f3", 8),
      text("4282", "webm"),
      number("4287", 2),
      number("4285", 2),
    ),
    box("18538067", info, tracks, cuesOf(starts), ...clusters),
  ])
}

/** Serves it as a server of films does: by the part that is asked for. */
export async function serveFilm(page: Page, url: string, film: Buffer) {
  const asked: string[] = []
  await page.route(url, (route) => {
    const range = route.request().headers().range ?? "bytes=0-"
    asked.push(range)
    const [, from, to] = /bytes=(\d+)-(\d*)/.exec(range) ?? []
    const start = Number(from ?? 0)
    const end = to ? Number(to) : film.length - 1
    return route.fulfill({
      status: 206,
      contentType: "video/webm",
      headers: {
        "Accept-Ranges": "bytes",
        "Content-Range": `bytes ${start}-${end}/${film.length}`,
      },
      body: film.subarray(start, end + 1),
    })
  })
  return asked
}
