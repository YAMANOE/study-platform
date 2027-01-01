import { useQueryClient } from "@tanstack/react-query"
import { Fragment, memo, useEffect, useId, useRef, useState } from "react"

import { LockedPage } from "@/components/book/book-error"
import type { Asked } from "@/components/book/leaf-context"
import { imageAt, usePageImage } from "@/components/book/page-image"
import { TooFast } from "@/components/book/too-fast"
import { PageMark } from "@/components/book/watermark"
import { HelpClosed } from "@/components/exam/help-closed"
import {
  type Actions,
  Doors,
  EndKeys,
  GoesOn,
  GoneOn,
  Help,
  lookOf,
} from "@/components/reader/keys"
import { usePage } from "@/components/reader/use-page"
import { usePlaces } from "@/components/reader/use-places"
import { ApiError, type BookPage, type Box, imageWait } from "@/lib/api"
import { bookPageQuery, FIGURE_PARTS, spoken } from "@/lib/library"
import { stopOf } from "@/lib/notices"
import type { Places, Spot } from "@/lib/page-places"
import {
  type Line,
  onScreen,
  type PhonePage,
  phonePage,
} from "@/lib/phone-page"
import { lockOf } from "@/lib/plan"
import {
  type Example,
  isWithin,
  type ReaderPage,
  type Unit,
} from "@/lib/reader-page"
import { cn } from "@/lib/utils"
import { apiErrorMessage } from "@/lib/validation"

/** How a page is shown: two beside each other, one large, or on a phone. */
export type Form = "open" | "large" | "phone"

/** Examples studied alone: how many of their steps are uncovered, by their start. */
export type Covers = Record<string, number | undefined>

export type LeafProps = {
  bookId: string
  page: number
  /** What is printed on it, before the page itself has come. */
  number: string
  kind: string
  /** Across it, in pixels. */
  width: number
  /** Its height for its width, until its own is known. */
  ratio: number
  form: Form
  /** On a phone: larger than the screen is wide. */
  near: boolean
  /** In sight now. The others wait beneath for the next turn. */
  shown: boolean
  /** The one the address names. */
  main: boolean
  /** False where the book has not been prepared so far. */
  prepared: boolean
  /** What is open, or was pointed at: marked on the print. */
  marked: string
  asked?: { id: string; what: Asked }
  /** An exam began in another tab: hints and solutions are closed here too. */
  examRuns: boolean
  /** Where he stopped last time. */
  stay?: string
  /** Said there until he presses something. */
  staying: boolean
  covers: Covers
  /** What an answer of the assistant rests on, in fractions of the page. */
  cited?: Box
  /** The example whose line runs in the spine, over both pages. */
  joined?: string
  watermark?: string | null
  actions: Actions
  onReady: (page: number) => void
}

/** One page: its real picture (D255), and the keys in its blank paper. */
export const Leaf = memo(function Leaf(props: LeafProps) {
  const { bookId, page: sheet, prepared, width, form, shown, number } = props
  const { kind, ratio, onReady } = props
  const queryClient = useQueryClient()
  const { data, error, failureReason, reading, model, refetch } = usePage(
    bookId,
    sheet,
    prepared,
  )
  const tall = width * (data ? data.height / data.width : ratio)
  const lock = lockOf(error)
  const open = data && !lock && !stopOf(error)
  const [image, setImage] = useState<HTMLImageElement>()
  const found = usePlaces(
    open ? data : undefined,
    model,
    image,
    form === "phone"
      ? "phone"
      : form === "large" && width >= 850
        ? "large"
        : "open",
    props.stay,
    shown,
  )
  const settled = !prepared || !!error || !!found
  useEffect(() => {
    if (settled) onReady(sheet)
  }, [settled, onReady, sheet])

  const opened =
    form === "phone" && open && found && model
      ? phonePage(
          model,
          data.layout?.rows ?? [],
          found.over,
          width,
          data.height / data.width,
        )
      : undefined

  const alt = `صفحة ${number}${kind && ` من ${kind}`}`
  return (
    // biome-ignore lint/a11y/useSemanticElements: a page of a book, and no form.
    <div
      role="group"
      aria-label={`صفحة ${number}`}
      data-page={sheet}
      data-leaf={
        props.main
          ? form === "open"
            ? "wide"
            : props.near || form === "large"
              ? "larger"
              : "whole"
          : undefined
      }
      data-settled={settled || undefined}
      className={cn("rd-leaf app-paper", `rd-${form}`, props.near && "rd-near")}
      onPointerOver={pointAt}
      onPointerLeave={pointAt}
      onFocus={pointAt}
      onBlur={pointAt}
      style={{ width, height: opened ? opened.height : tall }}
    >
      {!prepared ? (
        <p className="rd-blank">صفحة {number} غير مجهّزة بعد.</p>
      ) : !open ? (
        <div className="rd-blank">
          {lock ? (
            <LockedPage lock={lock} bookId={bookId} page={sheet} />
          ) : error ? (
            <div role="alert" className="grid justify-items-center gap-2">
              <p>{apiErrorMessage(error)}</p>
              <button
                type="button"
                className="app-key"
                onClick={() => {
                  queryClient.resetQueries(bookPageQuery(bookId, sheet))
                }}
              >
                حاول مرة ثانية
              </button>
            </div>
          ) : (
            <>
              <p role={shown ? "status" : undefined}>جارٍ التحميل…</p>
              {failureReason instanceof ApiError &&
                failureReason.status === 429 && <TooFast />}
            </>
          )}
        </div>
      ) : (
        <>
          <Picture
            page={data}
            alt={alt}
            width={width}
            height={tall}
            opened={opened}
            phone={form === "phone"}
            onImage={setImage}
            onFailed={refetch}
          />
          {model && reading && found && (
            <>
              <Marks {...props} model={model} opened={opened} />
              {!data.help_closed && (
                <Figures
                  {...props}
                  reading={reading}
                  opened={opened}
                  printed={data}
                />
              )}
              {opened ? (
                <PhoneKeys {...props} opened={opened} />
              ) : (
                found.places && (
                  <WideKeys {...props} model={model} places={found.places} />
                )
              )}
            </>
          )}
          {data.help_closed && props.main && (
            <div className="rd-closed">
              <HelpClosed exam={data.help_closed} />
            </div>
          )}
          {props.watermark && <PageMark code={props.watermark} />}
        </>
      )}
    </div>
  )
})

/** The keys under the mouse, or the focus, show which question is theirs. */
function pointAt({ type, target, currentTarget }: React.SyntheticEvent) {
  const own =
    type === "pointerleave" || type === "blur"
      ? undefined
      : (target as Element).closest<HTMLElement>("[data-question]")
  for (const zone of currentTarget.querySelectorAll<HTMLElement>("[data-zone]"))
    zone.toggleAttribute(
      "data-pointed",
      zone.dataset.zone === own?.dataset.question,
    )
}

const percent = (share: number) => `${+(100 * share).toFixed(3)}%`
const near = (left: number, top: number, width: number, height: number) => ({
  left,
  top,
  width,
  height,
})

/**
 * On a phone many pieces show one picture, and a browser may ask the server
 * again for some of them. So it is fetched here once, and all take it from there.
 */
function useOnce(
  address: string,
  pieces: boolean,
  /** Asked again each time this changes. */
  attempt: number,
  onFailed: () => void,
) {
  const [kept, setKept] = useState<{ url: string }>()
  const failed = useRef(onFailed)
  failed.current = onFailed
  // biome-ignore lint/correctness/useExhaustiveDependencies: another attempt is another request.
  useEffect(() => {
    if (!pieces) return
    let left = false
    fetch(address, { credentials: "include" })
      .then(async (answer) => {
        if (!answer.ok) throw new Error(String(answer.status))
        const url = URL.createObjectURL(await answer.blob())
        if (left) URL.revokeObjectURL(url)
        else setKept({ url })
      })
      .catch(() => !left && failed.current())
    return () => {
      left = true
    }
  }, [address, pieces, attempt])
  useEffect(
    () => () => {
      if (kept) URL.revokeObjectURL(kept.url)
    },
    [kept],
  )
  // The softer print stays until the sharper one is here.
  return pieces ? kept?.url : address
}

/** The picture once. A phone shows it in pieces, each a view of the one. */
function Picture({
  page,
  alt,
  width,
  height,
  opened,
  phone,
  onImage,
  onFailed,
}: {
  page: BookPage
  alt: string
  width: number
  height: number
  opened?: PhonePage
  phone: boolean
  onImage: (image: HTMLImageElement) => void
  onFailed: () => void
}) {
  const id = useId()
  const [widest, setWidest] = useState(width)
  if (width > widest) setWidest(width)
  const whole = usePageImage(page, phone ? 0 : width)
  const address = phone ? imageAt(page, Math.max(width, widest)) : whole
  const [attempt, setAttempt] = useState(0)
  const [failed, setFailed] = useState(false)
  const [refused, setRefused] = useState(false)
  const kept = useRef<{ again?: boolean; timer?: number }>({})
  useEffect(() => {
    const { current } = kept
    return () => clearTimeout(current.timer)
  }, [])

  const imageFailed = async () => {
    const { current } = kept
    const wait = await imageWait(address)
    if (wait === undefined || (wait === 0 && current.again)) {
      setFailed(true)
      // The page may have been closed to the student since it was read.
      onFailed()
      return
    }
    current.again = true
    setRefused(wait > 0)
    clearTimeout(current.timer)
    current.timer = window.setTimeout(() => {
      setRefused(false)
      setAttempt((count) => count + 1)
    }, wait * 1000)
  }

  const src = useOnce(address, phone, attempt, () => imageFailed())
  if (failed)
    return (
      <div role="alert" className="rd-blank">
        <p>لم تصل صورة الصفحة. تأكّد من اتصالك بالإنترنت.</p>
        <button
          type="button"
          onClick={() => {
            setFailed(false)
            setAttempt(attempt + 1)
          }}
          className="app-key"
        >
          حاول مرة ثانية
        </button>
      </div>
    )
  return (
    <>
      {refused && (
        <div className="rd-blank">
          <TooFast />
        </div>
      )}
      <img
        key={attempt}
        data-page-image
        src={src}
        alt={alt}
        draggable={false}
        decoding="async"
        // On a phone it is only the source of the pieces, and what is read out.
        className={phone ? "rd-source" : "rd-picture"}
        style={phone ? undefined : { width, height }}
        onLoad={({ currentTarget: image }) => {
          kept.current.again = false
          // Ready to be drawn before anything waits for it.
          image
            .decode()
            .catch(() => {})
            .then(() => onImage(image))
        }}
        onError={imageFailed}
      />
      {opened && (
        <>
          <svg
            aria-hidden="true"
            className="bk-source"
            width="1"
            height="1"
            focusable="false"
          >
            <defs>
              <image
                id={id}
                href={src}
                width={width}
                height={height}
                preserveAspectRatio="none"
              />
            </defs>
          </svg>
          {opened.slices.map(({ side, from, to, ...place }) => (
            <svg
              key={`${side.left} ${from}`}
              aria-hidden="true"
              className="rd-slice"
              viewBox={`${side.left * width} ${from * height} ${(side.right - side.left) * width} ${(to - from) * height}`}
              preserveAspectRatio="none"
              style={near(
                place.left,
                place.top,
                place.width,
                // A hair over the next, or the paper between them would show.
                place.height + 0.5,
              )}
            >
              <use href={`#${id}`} />
            </svg>
          ))}
          {opened.openings.map(
            ({ side, row, left, top, width: own, height: h }) => (
              <svg
                key={`${side.left} ${top}`}
                aria-hidden="true"
                className="rd-slice"
                viewBox={`${side.left * width} ${row * height} ${(side.right - side.left) * width} 0.4`}
                preserveAspectRatio="none"
                style={near(left, top, own, h + 0.5)}
              >
                <use href={`#${id}`} />
              </svg>
            ),
          )}
        </>
      )}
    </>
  )
}

/** Where a part of the page is: as printed, or where a phone has moved it. */
const placeOf = (
  [x0, y0, x1, y1]: readonly number[],
  opened: PhonePage | undefined,
  width: number,
): React.CSSProperties => {
  if (!opened)
    return {
      left: percent(x0),
      width: percent(x1 - x0),
      top: percent(y0),
      height: percent(y1 - y0),
    }
  const x = (x0 + x1) / 2
  const top = onScreen(opened, x, y0)
  return near(
    x0 * width,
    top,
    (x1 - x0) * width,
    Math.max(0, onScreen(opened, x, y1, true) - top),
  )
}

/** What is marked on the print: a question that is open, the line of an example, the covers. */
function Marks({
  model,
  opened,
  width,
  marked,
  covers,
  cited,
  joined,
  actions,
}: LeafProps & { model: ReaderPage; opened?: PhonePage }) {
  const lit = marked.split(",")
  return (
    <>
      {cited && (
        <i
          aria-hidden="true"
          data-cited
          className="rd-cited"
          style={placeOf(
            [
              Math.max(0, cited[0] - 0.008),
              cited[1] - 0.005,
              Math.min(1, cited[2] + 0.008),
              cited[3] + 0.005,
            ],
            opened,
            width,
          )}
        />
      )}
      {model.units
        .filter(({ tail }) => !tail)
        .map(({ id, box, example, steps }) => (
          <i
            key={id}
            aria-hidden="true"
            data-zone={id}
            data-on={lit.includes(id) || undefined}
            className="rd-zone"
            style={placeOf(
              [
                Math.max(0, box[0] - 0.008),
                box[1] - 0.004,
                Math.min(0.99, box[2] + 0.008),
                ((example && steps[0]?.[1]) || box[3]) + 0.003,
              ],
              opened,
              width,
            )}
          />
        ))}
      {model.examples.map((example) => {
        const { id, root, units, from, to, before } = example
        const top = Math.min(...units.map(({ box }) => box[1]))
        const bottom = Math.max(...units.map(({ box }) => box[3]))
        const open = covers[root]
        let index = before
        return (
          <Fragment key={id}>
            {joined !== root && (
              <i
                aria-hidden="true"
                data-line={root}
                data-on={lit.includes(root) || undefined}
                className={cn(
                  "rd-line",
                  from && "rd-line-from",
                  to && "rd-line-to",
                )}
                style={{
                  ...placeOf(
                    [
                      0.036,
                      from ? top - 0.02 : top,
                      0.036,
                      to ? bottom + 0.02 : bottom,
                    ],
                    opened,
                    width,
                  ),
                  width: 2,
                }}
              />
            )}
            {open !== undefined &&
              units
                .flatMap(({ steps }) => steps)
                .map((step) => {
                  const at = index
                  index += 1
                  const next = at === open
                  return (
                    <button
                      key={step.join()}
                      type="button"
                      data-covered={at}
                      data-next={next || undefined}
                      data-off={at < open || undefined}
                      tabIndex={next ? 0 : -1}
                      aria-hidden={at < open || undefined}
                      aria-label="اكشف الخطوة"
                      onClick={() => next && actions.onUncover(root)}
                      className="rd-cover"
                      style={placeOf(step, opened, width)}
                    >
                      <span>اكشف الخطوة</span>
                    </button>
                  )
                })}
          </Fragment>
        )
      })}
    </>
  )
}

/** A figure whose parts have names is pressed for them, as it stands. */
function Figures({
  printed,
  reading,
  opened,
  width,
  actions,
  marked,
}: LeafProps & {
  printed: BookPage
  reading: NonNullable<ReturnType<typeof usePage>["reading"]>
  opened?: PhonePage
}) {
  return printed.layout?.figures.map(({ id }) => {
    const element = reading.get(id)?.element
    if (!element) return null
    return (
      <button
        key={id}
        type="button"
        data-spot={id}
        aria-label={spoken(
          [FIGURE_PARTS, element.title].filter(Boolean).join("، "),
        )}
        aria-expanded={marked.split(",").some((one) => one.startsWith(id))}
        onClick={() => actions.onFigure(id)}
        className="rd-figure"
        style={placeOf(element.bbox, opened, width)}
      />
    )
  })
}

const askedOf = ({ asked, examRuns }: LeafProps, unit: Unit) =>
  examRuns ? "closed" : asked?.id === unit.id ? asked.what : undefined

/** On a computer: each group where the page has no print. */
function WideKeys({
  model,
  places,
  ...props
}: LeafProps & { model: ReaderPage; places: Places }) {
  const { actions, covers } = props
  const group = (
    spot: Spot | undefined,
    children: React.ReactNode,
    more?: React.HTMLAttributes<HTMLElement> & Record<`data-${string}`, string>,
  ) =>
    spot && (
      <div
        className={cn("rd-keys", `rd-as-${spot.form}`)}
        {...more}
        style={{
          left: percent(spot.x),
          top: percent(spot.y),
          width: percent(spot.w),
        }}
      >
        {children}
      </div>
    )
  const named = (text: string) => ({
    role: "group",
    "aria-label": spoken(text),
  })
  const ofExample = (example: Example) => {
    const { id, label, root, units } = example
    return (
      <Fragment key={id}>
        {group(
          places.goneOn[id],
          <GoneOn
            {...{ example, actions }}
            short={places.goneOn[id]?.form === "short"}
          />,
          { "data-gone-on": id },
        )}
        {group(
          places.start[id],
          <Doors
            unit={units[0]}
            look={lookOf(places.start[id]?.form ?? "words")}
            actions={actions}
          />,
          { "data-starts": id, ...named(`بداية ${label}`) },
        )}
        {units.map((unit) => (
          <Fragment key={unit.id}>
            {group(
              places.units[unit.id]?.[0],
              <Doors unit={unit} look="icons" actions={actions} />,
              named(unit.name),
            )}
          </Fragment>
        ))}
        {group(places.goesOn[id], <GoesOn {...{ example, actions }} />)}
        {places.end[id]?.map((spot, part, { length }) => (
          <Fragment key={`${spot.x} ${spot.y}`}>
            {group(
              spot,
              <EndKeys
                {...{ example, actions }}
                covered={covers[root] !== undefined}
                part={length > 1 ? part : undefined}
              />,
              { "data-ends": id, ...named(`نهاية ${label}`) },
            )}
          </Fragment>
        ))}
      </Fragment>
    )
  }
  const seen = new Set<string>()
  // In the order the page is read, which is the order of the keyboard.
  return (
    <>
      {model.rows.flat().map((unit) => {
        if (unit.example) {
          if (seen.has(unit.example)) return null
          seen.add(unit.example)
          const example = model.examples.find(({ id }) => id === unit.example)
          return example && ofExample(example)
        }
        return places.units[unit.id]?.map((spot, part, { length }) => (
          <Fragment key={`${unit.id} ${part}`}>
            {group(
              spot,
              <>
                {spot.named && <b>{unit.number ?? unit.turn}</b>}
                {part === 0 && (
                  <Doors
                    unit={unit}
                    look={lookOf(spot.form)}
                    actions={actions}
                  />
                )}
                {part === length - 1 && (
                  <Help
                    unit={unit}
                    look={lookOf(spot.form)}
                    actions={actions}
                    asked={askedOf(props, unit)}
                  />
                )}
              </>,
              {
                "data-question": unit.id,
                ...(unit.rtl ? {} : { dir: "ltr" }),
                ...named(unit.name),
              },
            )}
          </Fragment>
        ))
      })}
      {props.staying && group(places.stay, <Stay />)}
    </>
  )
}

const Stay = () => (
  <span data-stay className="rd-stay">
    توقفت هنا
  </span>
)

/** On a phone: each line in its opening. */
function PhoneKeys({ opened, ...props }: LeafProps & { opened: PhonePage }) {
  return opened.openings.map(({ lines, left, top, width, from, to, side }) =>
    lines.length === 0 ? null : (
      <div
        key={`${side.left} ${top}`}
        className="rd-opening"
        style={{ left, top, width }}
      >
        {lines.map(({ line, top: at, height }, index) => (
          <div key={index} className="rd-row" style={{ top: at - top, height }}>
            <PhoneLine
              {...props}
              line={line}
              from={from}
              to={to}
              across={width}
            />
          </div>
        ))}
      </div>
    ),
  )
}

function PhoneLine({
  line,
  from,
  to,
  across,
  ...props
}: LeafProps & { line: Line; from: number; to: number; across: number }) {
  const { actions, covers, staying, near } = props
  const stopped = (unit: Unit) =>
    staying && !!props.stay && isWithin(unit.id, props.stay)
  const edge = { left: from, right: near ? undefined : across - to }
  const own = (
    children: React.ReactNode,
    more?: React.HTMLAttributes<HTMLElement> & Record<`data-${string}`, string>,
    className = "",
  ) => (
    <div className={cn("rd-across", className)} style={edge} {...more}>
      {children}
    </div>
  )
  switch (line.kind) {
    case "start":
      return own(
        <>
          <Doors
            unit={line.example.units[0]}
            look={line.icons ? "icons" : "words"}
            actions={actions}
          />
          {stopped(line.example.units[0]) && <Stay />}
        </>,
        { "data-starts": line.example.id },
      )
    case "goneOn":
      return own(<GoneOn example={line.example} actions={actions} />)
    case "goesOn":
      return own(<GoesOn example={line.example} actions={actions} />)
    case "end":
      return own(
        <EndKeys
          example={line.example}
          actions={actions}
          covered={covers[line.example.root] !== undefined}
        />,
        { "data-ends": line.example.id },
        "rd-across-end",
      )
    case "row":
      return line.cells.map(({ unit, left, width }) => (
        <div key={unit.id} className="rd-cell" style={{ left, width }}>
          {line.what === "doors" ? (
            <Doors unit={unit} look="icons" actions={actions} />
          ) : (
            <Help
              unit={unit}
              look="short"
              actions={actions}
              asked={askedOf(props, unit)}
            />
          )}
        </div>
      ))
    default: {
      const { unit, named } = line
      const look =
        line.kind === "all" ? (line.short ? "short" : "words") : "short"
      return own(
        <>
          {named && <b>{numberOf(unit)}</b>}
          {line.kind !== "help" && (
            <Doors
              unit={unit}
              look={line.kind === "doors" ? "icons" : look}
              actions={actions}
            />
          )}
          {line.kind !== "doors" && (
            <Help
              unit={unit}
              look={look}
              actions={actions}
              asked={askedOf(props, unit)}
            />
          )}
          {stopped(unit) && !unit.solved && <Stay />}
        </>,
        { "data-question": unit.id },
        !unit.rtl && !named && !unit.example ? "rd-across-ltr" : "",
      )
    }
  }
}

/** What to call one of several that share an opening. */
const numberOf = ({ number, turn }: Unit) =>
  number
    ? `${/^\d/.test(number) ? "السؤال" : "الفرع"} ${number}`
    : `البند ${turn}`
