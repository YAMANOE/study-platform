# Request limits at the edge (D282)

Status: written, not applied. There is no Cloudflare account yet, and opening one is the owner's step. Terraform files with the tunnel, Access and the other rules come with the branch `security-1` (`deploy/edge/`), and take their numbers from here.

**Not checked today:** which plan has how many rules, and their longest periods, are from memory (October 2026). Read [the table of plans](https://developers.cloudflare.com/waf/rate-limiting-rules/) before paying, and [the parameters](https://developers.cloudflare.com/waf/rate-limiting-rules/parameters/index.md) before the first `apply`.

## What counts where

| | Edge | Backend |
|---|---|---|
| Knows | an address | the student, the account, the device |
| Stops | a flood, before it costs a password check | guessing, and reading past the day |
| Sign-in | the rule «doors» | 3 tries for a device, 30 for an account, 200 places for an address (`docs/api-auth.md`) |
| Book pages | the rule «pages» | 240 a minute and 600 different pages a day for a student (`docs/api-library.md`) |

An address is no person: a whole school stands behind one, and so do many phones of one network. Every number here is therefore far above a class. A rule that catches one pupil catches the school.

## The rules

All are in the phase `http_ratelimit`, count by `ip.src` with `cf.colo.id`, and answer with `block`, which is a 429.

| Order | Name | Requests | Period | Wait | Plan |
|---|---|---|---|---|---|
| 1 | doors | 100 | 10 s | 10 s | the free one has room for this rule alone |
| 2 | pages | 3000 | 60 s | 60 s | a paid one |
| 3 | assistant | 300 | 60 s | 60 s | a paid one with room for a third; without it the backend's own allowance is what there is |

**1, doors.** Whatever checks a password or a code:

```
(http.request.method eq "POST") and (http.request.uri.path in {
  "/api/v1/auth/login" "/api/v1/auth/password/reset-request" "/api/v1/auth/password/reset-confirm"
  "/api/v1/admin/session" "/api/v1/admin/session/code"
  "/api/v1/signups/" "/api/v1/signups/code" "/api/v1/signups/confirm"
  "/api/v1/recovery/code" "/api/v1/recovery/requests" "/api/v1/recovery/requests/complete"
  "/api/v1/consents/" "/api/v1/consents/open" "/api/v1/activation-codes/use"
})
```

Our test machine checked about 7 passwords a second, so 100 in 10 seconds is more than it can answer and the rest would only wait. Three classes that sign in together pass. A fourth waits 10 seconds. Measure the real server and set the number a little above what it does in 10 seconds.

**2, pages.** The pages, their pictures and the explanations, which print the same words:

```
(http.request.method eq "GET") and (
  (starts_with(http.request.uri.path, "/api/v1/library/books/") and http.request.uri.path contains "/pages/")
  or http.request.uri.path eq "/api/v1/library/explanation"
)
```

A page is two requests, and a lesson's strip of small pages about ten more. 200 pupils who each open a page in the same minute make some 2,400. This rule does not protect the book: one student copying it stays far below. The day's limit, the code in the picture and the record of devices do that.

**3, assistant.**

```
starts_with(http.request.uri.path, "/api/v1/assistant/")
```

## Conditions

- Nothing of `/api/` is kept in Cloudflare's cache. A kept page would reach another student with the first one's code, and uncounted.
- The server answers only through the tunnel. Whoever finds its own address otherwise walks around every rule here. `EDGE=cloudflare` and `TRUSTED_PROXY_HOPS=2` go together, or the backend counts Cloudflare as one visitor and refuses everybody after 200 wrong passwords.
- Cloudflare's 429 is a page of its own and no JSON. The web app has to read the status and `Retry-After` and not the body.
- The limiter's Redis keeps its data on disk (`compose.yml`), or a restart gives everybody a new day.

## On the day

1. Apply the rules with the action `log` where the plan has it, and look at Security Events for two school days. No school's address may be in them.
2. Switch to `block`.
3. From one address: 101 wrong sign-ins in 10 seconds are stopped at the edge. The same for the server's own address: no answer at all.
4. 30 sign-ins with the right password in the same second all pass.
