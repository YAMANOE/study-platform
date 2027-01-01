# MathLab: which ink surface and which maths field

Measured 29 Dec 2026 with Playwright 1.63 in Chromium, on a minimal Vite 8 + React 19 page (`lang="ar" dir="rtl"`, 390x844, 2x pixels). The lab is outside the repository, in `/home/claude/work/mathlab-lab/`.

## Ink surface: numbers

Latency is the time from the input event to the end of the frame that shows it, median / 95th percentile in ms. "Slow" is the same with the CPU throttled 4 times. Each number is the median of 3 runs. The machine has 2 cores, no GPU, and other work was running, so differences under about 10 ms mean nothing.

| | canvas + perfect-freehand 1.2.3 | react-sketch-canvas 8.0.0 | Excalidraw 0.18.1 | konva 10.14 + react-konva | fabric 7.4.0 | tldraw 5.7.0 |
|---|---|---|---|---|---|---|
| Licence | MIT | MIT | MIT | MIT | MIT | own licence, paid key |
| Added, gzip | 3 kB | 7 kB | 366 kB | 98 kB | 85 kB | 593 kB |
| 2,000-point stroke | 11 / 18 | 8 / 16 | 10 / 18 | 12 / 20 | 10 / 17 | 11 / 19 |
| the same, slow | 18 / 46 | 11 / 19 | 20 / 40 | 19 / 39 | 14 / 22 | 23 / 75 |
| 300 strokes on the sheet | 11 / 18 | 9 / 17 | 11 / 17 | 20 / 69 | 10 / 17 | 14 / 20 |
| the same, slow | 22 / 112 | 12 / 20 | 16 / 47 | **180 / 406** | 16 / 47 | 56 / 164 |
| Longest frame, 300 strokes, slow | 35 | 24 | 110 | 125 | 45 | 91 |
| Pen, mouse, one finger draw | yes | yes | yes | yes | yes | yes |
| Pen pressure kept | yes | **no** | yes | read, not drawn | **no** | yes |
| Page still while drawing | yes | yes | yes | yes | yes | yes |
| Two fingers | scroll, no stray line (our code) | **stray line** | no stray line, page does not scroll | **stray line** | **stray line** | no stray line, page does not scroll |
| Undo, redo, clear from code | yes | yes | clear only | our code | our code | yes |
| Eraser | our code | yes | whole strokes | our code | none in v7 core | whole strokes |
| `SheetStroke` out and in, largest error | 0 | 0, pressure lost | 0 | 0 | 0, pressure lost | 0.0001 |
| After turning the phone | same shares | **keeps old pixels** | **keeps old pixels** | same shares | same shares | **keeps old pixels** |
| Toolbar on an Arabic page | our own | none | Arabic, mirrored correctly, its own look | none | none | blank: icons, fonts and Arabic come from cdn.tldraw.com (36 requests) |

"Our code" means the test page did it in a few lines and the library does not. The turning row is the default behaviour: strokes can be reloaded at the new size by hand.

The built sheet, measured the same way: 11 / 18, slow 17 / 30; with 300 strokes 10 / 18, slow 15 / 31.

## Best three

1. **Canvas + perfect-freehand (picked).** Smallest, keeps pressure, stores exactly our stroke shape, and the toolbar is ours, so «سماء» applies as is. Against: undo, eraser, scrolling and the resting hand are our code to maintain, and it was not the fastest in the throttled runs.
2. **react-sketch-canvas.** Fastest, with undo and a real eraser ready. Against: it drops pressure, a second finger leaves a stray line, and writing does not scale when the phone turns.
3. **Excalidraw.** The most complete, MIT, Arabic interface, ignores fingers after a pen. Against: 366 kB, an endless board with its own tools and look instead of a sheet, and no undo from code.

Out: **tldraw** by licence. Production needs a [commercial licence with no public price](https://tldraw.dev/pricing); [without a key the editor stops after five seconds](https://tldraw.dev/sdk-features/license-key), and the free hobby licence is non-commercial with a watermark. **konva** slows down with a full sheet. **fabric** has neither pressure nor an eraser.

## Typed maths

| | MathLive 0.112.1 | MathQuill (@digabi 0.10.12) | KaTeX with a LaTeX field |
|---|---|---|---|
| Licence | MIT | MPL-2.0 (changes to its files must be published) | MIT, in the project |
| Added, gzip | 222 kB | 85 kB with jQuery | 0 |
| On an Arabic page | correct | **scrambled until forced left to right** | correct |
| The student types | `sqrt(x`, `3x^2` | `\sqrt x`, `3x^2` | full LaTeX, `\frac{3x^2+1}{\sqrt{x}}` |
| Name for screen readers | takes `aria-label` | none of its own | plain field |

**Pick: MathLive**, loaded only when the student opens a typed line. A student cannot be asked to write LaTeX. Its own on-screen keyboard is off: it attaches to the page body, which a full-screen dialog covers, and its look is not «سماء». Our keys are ordinary buttons. Its fonts are KaTeX's, already on the page, so it fetches nothing.

## Reading handwriting (for the later correction, D180 point 5). Nothing integrated

| | Cost | Terms |
|---|---|---|
| Mathpix, strokes | [$0.002 a request, $19.99 once](https://mathpix.com/pricing/api) | paid cloud service; the student's writing leaves the platform |
| MyScript iink | [2,000 requests a month free, then $10 for 1,000](https://developer-support.myscript.com/support/discussions/topics/16000031825); an old forum answer (over 4 years), to be confirmed | paid cloud, or on the device by quote; the web client `iink-ts` is Apache-2.0 |
| PosFormer (open weights) | own server | [weights CC BY-NC-SA](https://huggingface.co/cstr/posformer-crohme-GGUF): non-commercial. The page says apps may use it, but a lawyer should decide. 60.5% of test formulas fully right |
| Training our own on MathWriting | training | [the data is CC BY-NC-SA 4.0](https://arxiv.org/html/2404.10690v2): non-commercial |

No open model found here is clearly free for a closed commercial product. General vision models were not looked at.

## The free board (D268): numbers

Our own canvas again, now one board instead of lines. A pen stroke of 1,500 points, four points a frame, with 300 strokes already on the board; frame time in ms. Headless Chromium drawing in software, on a 2-core machine that another job was loading, so read these as a worst case and measure again on a quiet one.

| | middle | 95% | longest | frames over 34 ms |
|---|---|---|---|---|
| Any size, full speed | 16.7 | 16.8 | 16.8 | 0 |
| Desktop 1280, CPU 4 times slower | 16.7 | 16.8 | 50 | 2 |
| Tablet 1024, CPU 4 times slower | 16.7 | 33.3 | 66.7 | 2 |
| Phone 390, CPU 4 times slower | 16.7 | 33.3 | 83.3 | 1 |
| Tablet, one stroke of 6,000 points, 4 times slower | 33.4 | 66.7 | 166.6 | not counted |

Lifting the pen costs 90 to 280 ms at 4 times slower: the stroke is then drawn once more in its final shape and kept. The page is not laid out again while the pen moves (`tests/mathlab.spec.ts` checks it).

## Not tested

A real stylus and its delay, a real palm, iOS Safari, Android Chrome on a phone, Firefox, a screen reader, students. Pen, touch and pressure above are browser-generated events. Accessibility was checked only for our own tools (names, 44px, keyboard) and the typed fields; the toolbars of Excalidraw and tldraw were looked at, not audited. Drawing by hand has no keyboard equivalent; the typed line is the way in without a pointer.
