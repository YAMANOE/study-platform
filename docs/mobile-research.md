# How the app reaches the phone

Researched and tested 29 Dec 2026. The lab is outside the repository, in `/home/claude/work/mobile-lab/`, on a copy of `web/`. Nothing in the product was changed. **No phone, no Android SDK and no Xcode were available, so no app was built or installed.** "Ran" below means it ran here. Everything else is from the source code of the packages or from the linked page.

## Comparison

| | 1. Capacitor 9.2.1 | 2. PWA (and TWA for Google Play) | 3. Expo SDK 58 (React Native) | Tauri 2 |
|---|---|---|---|---|
| What it is | our web app packed inside a real app | our website, added to the home screen | a second app with native screens | our web app packed in a Rust app |
| Licence | MIT | MIT (`vite-plugin-pwa`), Apache-2.0 (Bubblewrap) | MIT | MIT or Apache-2.0 |
| Our code reused | all screens. Sign-in must change (below) | all | about 2,800 of 7,100 lines: `lib` and MathLab, MathLab in a webview. Book, routes and UI are rewritten | all screens |
| In the App Store / Google Play | yes / yes | **no** / yes, as a TWA | yes / yes | yes / yes |
| Oldest system | iOS 16, Android 8 | iOS 16.4 for notifications | iOS 16.4, Android 7 (generated project) | not checked |
| Pen pressure | web Pointer Events, iOS 13+, Android webview 55+ | the same | the same, in a webview | the same |
| Camera | native plugin, or the web file field | web file field | native module | not checked |
| Push | native plugin on both | Android yes. iPhone only after "Add to Home Screen" | native module on both | community plugins only |
| Device identity | native id, plus the iPhone keychain | cookie only | the same native ids | not checked |
| Blocks screenshots | Android yes. iPhone by an unofficial trick | no | the same as Capacitor | not checked |
| Arabic, right to left | our page as it is | our page as it is | must be redone and tested on native screens | our page as it is |
| Updates | web part can update without the store, within limits | at once | JavaScript part can update without the store, within limits | through the store |
| Size measured here | 3.1 MB of web files inside the app | 2.2 MB saved on first visit | 1.5 MB per system + 1.0 MB for the MathLab webview | not built |
| Fixed cost | Apple $99 a year, Google $25 once | 0, or Google $25 | the same as Capacitor | the same |
| Upkeep for one engineer with agents | one code base + two small native projects, a major version about once a year | one code base | **two user interfaces**, every screen twice | one code base, Rust, fewer mobile plugins |

Fees: [Apple](https://developer.apple.com/programs/whats-included/), [Google](https://support.google.com/googleplay/android-developer/answer/6112435). A cloud builder avoids buying a Mac: [Capgo from $12 a month](https://capgo.app/pricing/), or [Expo, free up to 15 builds per system, then from $19 a month](https://expo.dev/pricing.md). The final download size of a store app was not measured in any option.

## What was run here

| Test | Result |
|---|---|
| PWA: the existing Playwright suite on the PWA build | 120 of 120, phone and desktop. This includes MathLab with mouse, touch and pen |
| PWA: can Chromium 159 install it? | yes, no errors. The same check on the plain build reports `no-manifest`, so the check works. (The headless shell reports no errors for any page; do not trust it.) |
| PWA: the no-offline rule (D122, D123) | the saved cache holds 63 files of the app shell and **no** `/api` address. Offline, the app opens, shows the connection message, no page picture and no spots, and the picture request is refused |
| Capacitor: `init`, `add android`, `add ios`, `sync` | both projects generated with six plugins. It refuses Node 22 and needs Node 24 |
| Capacitor: sign-in as it is today | **fails.** Page and API are then two different sites, and the cookies are `SameSite=Lax`. Login answers 200, the next call 401, and the student is back at the login page. Imitated in Chromium with `localhost` and `127.0.0.1` |
| The same with page and API on one site | works, once the API allows the page's origin (CORS) |
| Expo: type check, `expo export`, `expo prebuild` | pass. Bundles for both systems, both native projects generated |
| Expo: our `ink-surface.tsx`, unchanged, and KaTeX in a DOM component | works in Chromium from the web export: one pen stroke, last pressure 0.8, fonts loaded |
| Expo: KaTeX's own CSS file | **fails** ("Importing local resources in CSS is not supported yet"). Putting the fonts inside the CSS fixes it |

## What each phone need really gets

**Handwriting.** Options 1, 2 and 3 all use the web's Pointer Events for our sheet. Pressure works in the Android webview since 55 and in iOS webviews since 13. The extra points between two frames (`getCoalescedEvents`) exist on Android since 58 but on iOS only since **18.2** ([MDN data 8.1.14](https://www.npmjs.com/package/@mdn/browser-compat-data), [caniuse](https://caniuse.com/mdn-api_pointerevent_getcoalescedevents)). Our code works without them, with fewer points. One developer reports [straight segments with Apple Pencil Pro in Safari](https://developer.apple.com/forums/thread/776468), with no answer. **This is the first thing to try on a real iPad.** If it is bad, only native ink (option 3, or a native plugin in option 1) fixes it.

**Video.** Capacitor on Android cancels the browser's own full-screen mode (`BridgeWebChromeClient.java`). Our player does not use it: it fills the page itself, so it is not affected.

**Camera.** All can open the phone camera from a web file field; the web support is old on both systems. The QR route in D110 works in a normal browser in every option.

**Notifications.** The plan asks for email and "platform notifications" with quiet hours (D147). It does not say phone push in words. On iPhone a website may send push only [from iOS 16.4 and only after the student adds it to the home screen](https://webkit.org/?p=13878), and [iPhone shows no install prompt](https://firt.dev/notes/pwa-ios/). Webviews have no web push, so Capacitor and Expo use the native service: Firebase on Android, Apple's on iPhone.

**Three devices (D160).** Today a device is a cookie.

| | Survives closing | Survives deleting the app |
|---|---|---|
| Cookie (PWA) | yes | no, or when browser data is cleared. On iPhone the installed app [does not share storage with Safari](https://firt.dev/notes/pwa-ios/), so one phone can use two of the three places. A TWA [shares it with Chrome](https://web.dev/articles/using-a-pwa-in-your-android-app) |
| Android id | yes | expected, but Google's page does not say it directly. It [can change after a factory reset or a new signing key](https://developer.android.com/reference/android/provider/Settings.Secure) |
| iPhone vendor id | yes | [no, if it was our only app](https://developer.apple.com/documentation/uikit/uidevice/identifierforvendor.md) |
| Random id in the iPhone keychain | yes | usually. [Expo's page says not to rely on it](https://docs.expo.dev/versions/v58.0.0/sdk/securestore/) |

No option gives a permanent identity. The student still needs "remove an old device", which exists.

**Screenshots.** The plan asks for a watermark (D123); I found no rule about screenshots. Android has an official block (`FLAG_SECURE`), used by both the Capacitor and Expo plugins. On iPhone [Apple staff say no public way exists](https://developer.apple.com/forums/thread/824922). The Expo module and Capgo's Capacitor plugin hide the window inside a password field. Apple staff call that an undocumented side effect that can stop working, and would not say whether review accepts it. A second phone can always photograph the screen. The watermark stays the real protection.

## Store rules and payment outside the app

The rules are the same for options 1 and 3. A PWA on iPhone never meets Apple's review.

- **Apple** ([guidelines, updated 16 Oct 2026](https://developer.apple.com/app-store/review/guidelines/)). Rule 3.1.3(b) lets students use a subscription bought on our website, "provided those items are also available as in-app purchases within the app." So the iPhone app would also have to sell the subscription through Apple, who [take 15%](https://developer.apple.com/app-store/small-business-program/) from small developers who enrol. Rule 3.1.1(a) forbids buttons or links to other payment outside listed storefronts; the open exception is the United States. The "reader" exception (3.1.3(a)) covers books, audio and video. We also sell practice and an assistant, so I doubt we fit. That is my reading; only Apple decides. A developer reports [a rejection for exactly this](https://developer.apple.com/forums/thread/828238): the reviewer's account had a plan bought on the web.
- **Google** ([explanation](https://support.google.com/googleplay/android-developer/answer/10281818?hl=en)). An app may sell nothing and only open what was paid for elsewhere. It may tell students to go to the website, without a payment link. This fits CliQ. Outside billing inside the app is [open in the US, UK and EEA](https://android-developers.googleblog.com/2026/06/play-expanded-billing.html?hl=en); Jordan is not named.
- **Review risk.** Apple rule 4.2 refuses a repackaged website, and [an app with push, location and sharing was still refused](https://developer.apple.com/forums/thread/835422). Handwriting, camera and the book help us, but approval is not certain. Google's rule concerns [a webview of a site without its owner's permission](https://support.google.com/googleplay/android-developer/answer/9899034), which is not our case.
- **Google account.** A new personal account needs [12 testers for 14 days](https://support.google.com/googleplay/android-developer/answer/14151465) before release.
- **Updates outside the store.** Google [allows JavaScript in a webview](https://support.google.com/googleplay/android-developer/answer/9888379). Apple rule 2.5.2 forbids downloading code that changes features. Use it for fixes only.

## Best three

### 1. Capacitor (picked)
**For.** One code base. Both stores. Native camera, push, device id and Android screenshot blocking. Everything already tested in `web/` is kept. If one screen is too slow, that screen alone can become native.

**Who did it.** [Logseq](https://raw.githubusercontent.com/logseq/logseq/master/package.json) lists Capacitor 8, its camera plugin and KaTeX (a notes app). [MedStudy](https://cdn.featuredcustomers.com/CustomerCaseStudy.document/MedStudy_Case_Studypdf.pdf), medical learning with video, uses Ionic with custom Capacitor plugins. The [Moodle app](https://raw.githubusercontent.com/moodlehq/moodleapp/main/package.json) has the same design with MathJax, but on Cordova, the older tool. I found no Capacitor app with handwriting, maths and video together.

**Against.** Sign-in and book pictures need work before anything runs: a token session kept in the app, or a setup where page and API count as one site. On iPhone the app's page address is not a web address, so the second way may not work there; not tried. Apple review is a real risk. Ionic [stopped selling its paid products](https://ionic.io/blog/?p=6282); it says Capacitor stays free and maintained. Major versions came [11 to 12 months apart](https://capacitorjs.com/docs/main/reference/support-policy) lately.

### 2. PWA, with a TWA for Google Play
**For.** Almost ready: the lab added a manifest, icons and one plugin. No review on iPhone, no Apple commission, updates at once. In November 2026 [77% of phones in Jordan were Android](https://gs.statcounter.com/os-market-share/mobile/jordan), where Chrome can offer the installation itself.

**Who did it.** [Codecademy](https://chromeos.dev/en/stories/codecademy) put its site on Google Play for ChromeOS this way in under a month. [SATHEE](https://sathee.iitk.ac.in/pyqs/mobile-app/pwa-capabilities), exam preparation in India, offers a PWA.

**Against.** Not in the App Store. iPhone students must find "Add to Home Screen" themselves, and get no push without it. No screenshot blocking. Weakest device identity.

### 3. Expo with native screens, MathLab in a webview
**For.** The best feel, and native ink is possible later. The strongest record in learning apps: [Khan Academy](https://blog.khanacademy.org/our-transition-to-react-native/) on React Native, [Lingvano](https://expo.dev/blog/scaling-sign-language-education-to-4-million-learners-with-expo) on Expo with video lessons, and [Samio](https://expo.dev/blog/samio-learning-solo-developer-expo-case-study), built by one developer, with finger tracing.

**Against.** Book, player, forms and design are written a second time and kept equal for ever. Khan Academy needed about three years with about six mobile engineers to leave its two older apps. MathLab and KaTeX stay in a webview anyway, so the hardest parts gain nothing at first. Expo itself [advises native views where possible](https://docs.expo.dev/guides/dom-components/).

**Out: Tauri 2.** Its makers said at the 2.0 release that [mobile is behind desktop and not all plugins support it](https://v2.tauri.app/blog/tauri-20/), and the push plugins found are by the community. It gives nothing here that Capacitor lacks.

## Pick

**Capacitor**, because it is the only one that gives both stores without writing the screens twice. Do the PWA manifest first: it is the same code, costs almost nothing, and serves students while Apple decides. Before building further, spend the first step on two doubts: the Apple Pencil on a real iPad, and sign-in inside the app. If the pencil is bad and native ink is needed on most screens, option 3 becomes the better choice.

If selling through Apple is not acceptable, use Capacitor for Google Play and the PWA for iPhone.

## Not tested

- Any real phone, tablet, stylus, camera, push message or screenshot. Pen events were made by the browser.
- Building an APK or an iPhone app; the Gradle and Xcode steps were not started. iOS Safari and the iOS webview.
- Sign-in inside a real Capacitor app, on either system, and any of its fixes. The real backend was not used, only the project's stub.
- The TWA: Bubblewrap was not run. Tauri: read about, not installed.
- Expo on a phone, right to left in its native screens, and its online version check (the host is blocked here; versions came from the list inside the package).
- Speed on a mid-range Android phone.
- Whether Google Play sells subscriptions to buyers in Jordan. How Apple would treat this app.

## Other sources

[Capacitor 9 requirements](https://capacitorjs.com/docs/updating/9-0) (Xcode 27, Node 24) · [Capacitor and cookies](https://capacitorjs.com/docs/apis/cookies) · [WebKit storage limits](https://webkit.org/?p=10865) · [Expo screen capture](https://docs.expo.dev/versions/v58.0.0/sdk/screen-capture/) · package versions from npm on 29 Dec 2026. Some pages were read from copies saved days or weeks earlier; check the store rules again before submitting.

Lab files: `web-pwa/`, `web-cap/`, `expo/lab/`, `pwa.spec.ts`, `install-check.mjs`, `origin.mjs`.
