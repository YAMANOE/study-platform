# Why the account pages read as "vibe-coded", and the rules that fix it

Owner, 30 Dec 10:49, after seeing the account pages on the canvas: «بده كمان شغل من ناحيه design، مبين كثير انه vibe coding وهذا اخر اشي بدي ياه يبين، خاصه في انشاء حساب بدها تكون منظمه اكثر العمليه». He also said the verification code could arrive by email OR WhatsApp («خليها ببالك»).

## What the research says (30 Dec)
- An interface looks AI-made when it wears defaults and when each part is designed locally: every component is fine alone, but spacing, sizes, radii, shadows and alignment do not come from ONE system, so the whole reads as generated (dev.to "Why AI-generated UIs look off"; thefountaininstitute "7 signs a UI has been vibe coded": too many competing effects and colours, "average" look).
- Professional look = constrained scales: one spacing scale (4/8 base), a hand-picked type scale with few sizes, a small set of radii and shadows from one light source, a limited palette, the same animation for the same kind of event, textures that never compete with content (Refactoring UI; ui-audit visual-style checklist).
- Long forms: "one thing per page" (GOV.UK pattern, Smashing Magazine case study): each page asks about ONE topic, errors stay small, progress is clear. Multi-step forms read as more organised and less overwhelming than one long page (HubSpot).

## Measured on our own pages (real runtime, 1280×800)
| Page | text sizes | corner radii | tilted pieces | running animations | different right edges of text |
|---|---|---|---|---|---|
| J02 account | 15,16,17,24,56 | 9 | 7 | 8 | 14 |
| J02b code | 15,16,17,18,24,34,56 | 8 | 9 | 7 | 9 |
| J03 class | 15,16,17,18,21,24,34,52 | 9 | 10 | 7 | 13 |
| J04 recovery | 15,17,19,20,24,58 | 8 | 10 | 6 | 8 |
| J06 guardian link | 16,17,18.5,20,24,60 | 6 | 9 | 6 | 11 |
| J10 plans | 14,16,17,19,24,26,42,64,80 | 7 | 6 | 7 | 15 |

## The tells, named
1. No shared scale: the big title is 56, 52, 58, 60, 64/80 px on different pages; small text wanders between 14 and 21.
2. 6 to 9 different corner radii and up to 5 shadows per page.
3. 6 to 10 tilted pieces on every page (pages, strips, tickets): "playful tilt" everywhere.
4. Text sits on a busy moving wall of drawn pages; blue on blue; the form never gets a calm surface.
5. Every page has a new metaphor (waking page, paper strip, ticket, booklets, envelope, doors, shelf, staircase). One-off ideas instead of one product.
6. The layout skeleton changes from step to step: the title, the picture and the button are not in the same place; the top bar appears and disappears (J04, J06 have none).
7. The process is not organised: step 1 mixes account and contact (4 fields + 4 rule chips + 3 helper lines); the age question is a small tick inside step 3; the stepper says "4 of 4" and then two more guardian screens appear for most students (they are under 18).
8. Many kinds of helper text at once (rules with circles, hints, notes, errors) in different sizes.

## Rules for the next round (binding)
- ONE system written down before any screen: spacing scale 4, 8, 12, 16, 24, 32, 48, 64 only; at most 5 text sizes for the whole flow; 2 corner radii; 1 shadow; 1 surface for forms; 1 accent (primary blue) + the status colours.
- No rotation anywhere. No texture or moving picture behind text. Body text never on a gradient.
- ONE layout skeleton for every step: progress, title, fields and the main button are in the same place on every step, web and phone.
- One topic per step, at most 3 fields per step, one helper line per field, errors replace the helper line.
- The whole path is visible from the first step, including the guardian step for under 18.
- Motion only answers the hand (focus, valid, error, pressed, step change): one easing, 2 durations. At most ONE slow ambient thing per screen, never behind text.
- The approved brand stays: «سماء» colours, IBM Plex Sans Arabic, Western digits, the tactile main button, no emoji, no logo/name, no prices.
- The approved landing page stays as it is (the owner approved its liveliness). The account flow is where calm and order win.

## The organised process (coordinator's proposal, owner to confirm)
1. «من أنت»: first name, grade (11/12), field (grade 12 only), and age (18+ or under) asked clearly here, because it decides the path.
2. «حسابك»: username + password.
3. «التواصل»: family phone + personal email (both required; the phone is not the key; siblings may share it).
4. «التأكيد»: a 6-digit code; the student chooses where it goes: WhatsApp on the family number, or the email (owner's idea, to be confirmed).
5. «رمز الاستعادة»: shown once, kept outside the device.
6. Only if under 18, and announced from step 1: «موافقة ولي الأمر» (send the link, wait; trial lesson open meanwhile).

## Correction, 30 Dec 11:31 (owner)
The owner rejected the three calm sign-up directions built from these rules and keeps the lively account pages as they are; he likes their interaction. So the binding rules above do NOT apply to the account and payment pages. They remain the written system of the screens inside the app (`preview/app/SYSTEM.md`) until he says otherwise. My reading of his 10:49 remark was wider than he meant.
