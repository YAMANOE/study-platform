# What the payment screens ask from the backend

Written by the designers of the payment screens on 30 Dec 2026, from the owner's plan (26-Finance.md, D196, D197, D198, D247). Items marked OPEN are not decided. Screens are on the journey canvas, pages 19 to 25.

---

# What the paying screens need from the server (J10, J11, J12)

Plain list for wiring. Sources: `REQUIREMENTS-PAY.md` (PL-80, PL-82, PL-83), `26-Finance.md` (D196, D197, D198, D245, D247), `Student-Plans-AR.md`.
**OPEN** = the documents do not decide it. **MINE** = the designer chose it for the drawing; accept or change.

Rules for all three
- One order number per order, sample `JO-48-3192`. It is the same number on the order, the CliQ note, the receipt and the JoFotara invoice. Each payment attempt has its own separate reference.
- The server sends every amount, already calculated, in dinars with tax included. The page never calculates money.
- The page says "recorded", "reported" or "active" only after the server answers.
- Pressing a button twice, or on two devices, must give one result.
- The server checks everything again: age and consent, coupon, price, order state. A closed button on the page is not protection.

## J10 Plans

| The page asks for | Fields it needs back |
|---|---|
| The plans on sale | For each plan: key (basic, plus, pro), name, monthly price in dinars with tax, number of features, short feature lines, position in the ladder |
| Is selling open? | yes / no. It must stay closed until D195 is measured and the owners set prices (D245) |
| Is there a free period? | yes / no, end date and time (D234) |
| The student | username, grade and field, current coverage (plan, end) if any |

| The page sends | Fields | What comes back |
|---|---|---|
| Start an order | plan key, one month | order number, then J11 opens. An unpaid order for the same student: reuse it and change its plan (**OPEN**; MINE: reuse) |

| State | What the student sees | Drawn? |
|---|---|---|
| On sale | the staircase, one plan chosen | yes |
| Free period | message with the end date, all plans lit, prices hidden, «ابدأ الدراسة» | yes. The button has no target yet: the study home is not drawn |
| Selling closed | no text decided | **OPEN**, not drawn |
| Student already has a plan | upgrade / downgrade / renew are other rules (D196) | not drawn here; belongs to «اشتراكي» |
| Plans could not load | no text decided | **OPEN**, not drawn |

**OPEN**: prices; size of each monthly quota; whether one plan is recommended. MINE: nothing is recommended, the lowest plan is the one chosen on arrival.

## J11 Order

| The page asks for | Fields it needs back |
|---|---|
| The order, by number | order number, state, plan name, price, coupon (code, discount amount, first month only or repeating), net, start, end with time, renews by itself (yes / no), renewal price |
| May this student pay? | yes, or "guardian's consent is missing" (under 18, D246) |

| The page sends | Fields | Answers the page can show |
|---|---|---|
| Apply a coupon | order number, code | valid + the new order / valid and net is zero / not found / expired / used up / not for this plan (+ which plan it is for) |
| Remove the coupon | order number | the new order |
| Make a «ادفع عني» link | order number | link, end of life. Works for this order only, opens no account, shows no marks |
| Record a free order | order number | recorded once, no charge. A second press returns the same result |
| Go on to payment | nothing new | J12 opens with the same order |

| State | What the student sees | Drawn? |
|---|---|---|
| Open order | the sheet, coupon strip, who pays | yes |
| Checking a coupon | the strip shows it is working; typing cancels | yes |
| Coupon: valid, not found, expired, used up, other plan | the strip lands on the sheet, or stays with its reason | yes |
| Net is zero | «سجّل الطلب المجاني», no payment choice | yes |
| Free order recorded | stamp «طلب مجاني», on to J15 | yes. If activation is late, use J14 instead |
| Consent is missing | band, payment closed, on to J06 | yes |
| Order already paid, cancelled or too old | no text decided | **OPEN**, not drawn |
| Coupon answer or free order did not arrive (connection) | no text decided | **OPEN**, not drawn |

Coupon use is reserved when payment starts, fixed on success and released on confirmed failure (D197). So a coupon that was valid here can be refused at J12: the page must go back to J11 with "used up".

**OPEN**: how long an order stays valid; how long the pay link lives; whether a new link closes the old one; when the month starts for CliQ. The rule in D196 (start at payment confirmation) is written for a renewal after a gap; the sentence «إذا تأخر تأكيد الدفع، يبدأ شهرك من يوم التأكيد» extends it to a first purchase (MINE). The end hour 16:00 is the sample of the brief.
MINE: `SAMA10` is drawn as a first-month discount; `SAMA100` is my own sample for a net of zero.

## J12 Pay

| The page asks for | Fields it needs back |
|---|---|
| The order, by number | order number, net amount, state, plan |
| Which ways are open? | card yes / no, gateway name, does the gateway support auto-renew; CliQ yes / no, the company's CliQ alias |
| Is there an attempt or a report already? | none / card attempt being verified (send the student to J14, never offer to pay again) / transfer reported (show the waiting state with its reference) |

| The page sends | Fields | Answers the page can show |
|---|---|---|
| Start a card payment | order number, auto-renew yes / no with the exact text and price agreed to | address of the gateway's own page / could not open |
| Report a transfer | order number, transfer reference | recorded, waiting for matching / reference already on another order / not received |
| Correct the reference | order number, new reference | same as above. Closed once the owner has matched it (**OPEN**) |

Card data never goes through the platform: no field for it exists on the page.
Coming back from the gateway is not proof. The return address is J14, which asks the server; the server trusts only the provider's confirmation matched on order, amount and currency.

| State | What the student sees | Drawn? |
|---|---|---|
| Card chosen | the order slip in the gateway's slot, auto-renew OFF | yes |
| Handing over | «ننقلك إلى صفحة الدفع الآمنة…» | yes |
| Gateway page | not ours; a dashed preview note stands for it | note only |
| Gateway did not open | message, may try again | yes |
| CliQ chosen | alias, amount, order number, each with copy; reference field | yes |
| Reference empty, too short, wrong letters, is the order number | reason beside the field | yes |
| Reference already used on another order | reason beside the field | yes |
| Report did not arrive | reason, may press again | yes |
| Waiting for matching | «بلّغتنا، ننتظر مطابقة التحويل», the empty ticket, «معي الرمز» to J20 | yes. Must be shown again whenever the student comes back |
| Amount or note does not match | nothing decided for the student | **OPEN**, not drawn |
| Card or CliQ closed | nothing decided | **OPEN**, not drawn |

After matching, the owner issues a one-time activation code (J17) and the student enters it on J20.

**OPEN**: the CliQ alias; how the code reaches the student («[طريقة وصول الرمز]»); how long matching takes (nothing is promised on the page); format of the bank's reference (MINE: 6 to 35 English letters, digits, `-` or `/`, spaces removed); the gateway and its name; whether it supports auto-renew; whether a person who is not the student can report a transfer; payment rules of the app stores.

---

# What the four payment screens need from the server

Order number in the samples: `JO-48-3192`. **[OPEN]** = the documents do not decide it; the owner must.
Sources: D196, D197, D198, D199, D234, D245, D246, D247, D153, D174 (file 26 and the decision log).

Rules for every call here
- The page never decides that something is paid. It shows what the server says. Coming back from the gateway is not proof (D197).
- Every call that changes something carries one operation id. Sending it twice has one effect.
- One order number, many payment attempts. Each attempt has its own reference (D197).
- The server grants the subscription only after a trusted confirmation from the provider that matches order, amount and currency (D197).
- Times come from the server, in Jordan time. The page formats them (`16:00`).
- No card data ever reaches the platform.

## J14 · payment status (student)

| When | Page asks / sends | Fields back |
|---|---|---|
| Page opens, and on «حدّث الحالة» / «تحقّق من دفعتي» | **Get order status**: order number | state, plan, months, total, last check time, last activation attempt time, follow-up number if any, end of an earlier subscription if any |
| While open | The same call repeated, or a push from the server | same. Interval **[OPEN]** |
| «ادفع من جديد» | **Can this order be paid again?**: order number. Then J12 | yes / no, and the current state if no |

| State shown | Server means | Page may offer |
|---|---|---|
| `wait` «قيد التحقق» | attempt sent, no final answer from the provider | refresh only. Never "pay" |
| `cut` «انقطع الاتصال» | the page could not reach the server, or does not know the last attempt | check first. "Pay" appears only after a confirmed failure |
| `fail` «لم يتم الدفع» | provider confirmed the failure; coupon use released | pay again, same order, new attempt |
| `late` «دفعك مؤكّد» | paid, but activation failed. The server retries by itself, no new charge | refresh only |
| `twice` «وصلت دفعتان» | two separate charges confirmed; right granted once; a follow-up is open for the extra one | open the subscription; follow-up number |
| `on` «وصل التأكيد» | paid and active | open J15 |

- Two notices about ONE charge are not a double payment and open no refund (D198).
- "Refunded" is shown only after the provider confirms it (D197).
- **[OPEN]** how long «قيد التحقق» lasts before support is told; how the student is notified (in the app, email, message); who sees the follow-up number; whether the earlier subscription's date should be shown when a payment fails.

## J15 · subscription is on (student)

| When | Page asks / sends | Fields back |
|---|---|---|
| Page opens | **Get activation**: order number or activation id | plan, start, end (date and time), source (card, CliQ code, school code, paid by someone else), school name |
| Page opens | **Get my books** | subjects of his grade and field, order, first page of each |
| Page opens, only if he paid | **Get receipt**: order number | order number, payment date, method, net, tax, total, discount |
| Same | **Get invoice state**: order number | `pending` or `issued`, and the JoFotara reference when issued |
| «احفظ الإيصال» | **Download receipt**: order number | a file. Format **[OPEN]** |
| Main button | **Open subject**: subject | the place to start |

| State shown | Server means |
|---|---|
| `soon` | active; the invoice is not issued yet. Activation never waits for it (D247) |
| `issued` | active; invoice issued with the same order number |
| `other` | active; paid from an «ادفع عني» link. The receipt belongs to the payer |
| `code` | active from a school code; no payment by the student |

- An invoice that fails stays in a daily matching list (D247). The student still sees «قيد الإصدار».
- **[OPEN]** does the student see anything of a receipt that someone else paid; the receipt of a CliQ transfer activated by code; what is shown if JoFotara refuses for good; what "one month" is (the drawing uses the same date of the next month, 2 to 2, at the same hour).

## J16 · «اشتراكي» (student)

| When | Page asks / sends | Fields back |
|---|---|---|
| Page opens | **Get my coverage** | server time now, plan, source (`personal`, `school`, `free`), start, end, next month (`none`, `paid` with dates, `automatic` with price and date), what comes after this coverage |
| Page opens | **Get what is left** | per service: name, left, size of the quota, unit; per extra balance: service, left, its own end |
| Page opens | **Get my payments** | per operation: date, order number, what was bought, method, total, receipt link |
| «أوقف التجديد التلقائي» | **Stop automatic renewal**: subscription id, operation id | stopped at. The paid period stays until its end (D196) |
| «مشكلة في الدفع» | **Open a payment problem**: order number, reason | follow-up number. The form is not drawn |

| State shown | Server means | The one main action |
|---|---|---|
| `active` | personal, next month not paid | renew for the next month → J10 |
| `next` | next month already paid. Must not be charged again | study |
| `auto` | the payer agreed to automatic renewal | study (stopping is a small button) |
| `soon` | near the end. How near **[OPEN]**; the drawing shows one day | renew → J10 |
| `over` | ended. No new paid activity; a running exam may finish (D199); progress, drafts and extra balance are kept | renew → J10 |
| `school` | covered by the school | study |
| `free` | a free period opened by the owners (D234) | see the plans → J10 |

- Early renewal starts when the current period ends; quotas do not renew early. After a gap the new period starts at the new confirmation (D196).
- The clock of an extra balance does not stop when the subscription ends, and it needs an active subscription to be used (D196).
- **[OPEN]** quota sizes and units; which Plus services have a quota (the drawing uses assistant replies and solution review); the order when two coverages overlap; what stays readable after the end; the notice times before the end; whether the student may stop a renewal that a parent agreed to.

## J18 · the payer's page (public, opened by a link)

| When | Page asks / sends | Fields back |
|---|---|---|
| Page opens | **Open payment link**: secret in the link | link state, student's first name only, order number, plan, months, discount, net, tax, total, renewal terms, link end, is consent needed |
| «أوافق» | **Record consent**: link secret, version of the text shown, tick, operation id | recorded at, one-time withdrawal link |
| «لا أوافق» | **Record refusal** (optional) **[OPEN]** | nothing |
| «تابع إلى صفحة الدفع» | **Start a payment attempt**: link secret, operation id | the gateway's address, or `busy` if another device has started, or `consent needed` |
| Comes back, or «حدّث الحالة» | **Get attempt status**: link secret and this browser's attempt reference | one of the states below |
| After paid | **Get receipt** and **Get invoice state**: order, attempt reference | as in J15 |
| «احفظ الإيصال» | **Download receipt** | a file. Format **[OPEN]** |
| «مشكلة في الدفع» | **Open a payment problem as payer** | identity check, then a follow-up number. Not drawn |

| State shown | Server means |
|---|---|
| `minor` | under 18 and no consent yet. The server must refuse a payment attempt here, not only the page |
| `no` | he refused. No attempt is possible until he agrees |
| `order` | link valid, nothing paid |
| `wait` | attempt sent, no final answer |
| `fail` | provider confirmed the failure |
| `paid` | confirmed, and THIS browser made the attempt. The receipt is shown only here |
| `already` | order paid by someone else, or from another browser. No receipt, no names |
| `two` | another device has an open attempt. No second attempt until it ends |
| `old` | link expired. Nothing about the order beyond number and plan |

- One link = one order, short life, no way into the account, no marks, no chats, no lessons (D197). Do not send study data to this page at all, not even hidden.
- If two devices still manage to pay, the right is given once and the extra charge is followed for refund.
- The receipt goes to the payer; the activation notice goes to the student.
- **[OPEN]** life of the link; how the receipt reaches the payer besides this page (the drawing asks for no phone or email); how he finds the receipt again on another device; how long another device's attempt blocks the link; the identity check for a refund; automatic renewal for a payer (needs his own consent and a gateway that supports it; not drawn on J18); CliQ alias, who gets the code after his transfer; how we know the reader really is the guardian; the legal text (a Jordanian lawyer).
