# نظام التصميم «سماء» — معتمد

هذا الملف يكفي لرسم شاشة جديدة بنفس الشكل. «سماء» اسم الاتجاه فقط، مش اسم المنتج.
**الفكرة:** سماء زرقاء خفيفة فوق، ورقة بيضاء للمحتوى، لون خفيف لكل مادة، ولوحة زرقاء على اليمين فيها أماكن المنصة.
**صفحات ما بعد الدخول:** القسم 7 (الإطار) والقسم 8 (الوضع الداكن) هما المرجع، وما خالفهما في الأقسام السابقة قديم.
لا تخترع لونًا جديدًا؛ المسموح فقط نسخة شفافة (`rgba`) من لون موجود.

## 1. الألوان

| token | hex | الاستخدام |
|---|---|---|
| `brand.primary` | `#146EE2` | اليوم المختار، نقاط الخط الزمني، الاختيار |
| `brand.link` | `#0F57B8` | الروابط، الأيقونة المختارة، وقت «الآن» |
| `brand.hover` / `pressed` | `#105DC2` / `#0C4A9C` | المرور / الضغط |
| `brand.on_primary` | `#FFFFFF` | النص فوق الأزرق |
| `brand.tint` | `#E3EFFD` | خلفية أيقونة أو حرف أو اختيار |
| `brand.logo_light` | `#BFDBFD` | خط الزمن القادم وحافة زر الإجابة العادي (مش نص) |
| `brand.logo_only` | `#087DFC` | غير مستخدم؛ لا نص فوقه |
| `neutral.background` / `surface` | `#FAFAFC` / `#FFFFFF` | الخلفية / الورقة |
| `neutral.border` / `grid` | `#E6E6EC` / `#EAEAEE` | فواصل / خطوط الشبكة |
| `neutral.border_control` | `#83838F` | حافة حقول الإدخال |
| `neutral.text_primary` / `text_secondary` | `#1F1E24` / `#5C5C66` | النص / النص الثانوي |
| `neutral.text_disabled` | `#A3A3AD` | معطّل فقط، ولا يحمل معلومة مهمة |

| المعنى | `strong` | `tint` |
|---|---|---|
| صحيح | `#26795F` | `#DDF6EC` |
| خطأ | `#C50220` | `#FDE7E7` |
| تنبيه | `#8A5700` | `#FFF1D0` |
| معلومة | `#0C62B8` | `#E1F0FE` |

`strong` للنص والأيقونة والحافة، و`tint` للخلفية.

| المادة | `tint` خلفية | `edge` أيقونة أو حافة | `text` نص |
|---|---|---|---|
| اللغة العربية | `#FEDEEC` | `#B71F7B` | `#5F1840` |
| الرياضيات | `#D9FAE4` | `#1D8F4E` | `#044421` |
| التربية الإسلامية | `#DEF0EE` | `#054742` | `#1D3F3B` |
| تاريخ الأردن | `#FCE7DD` | `#532305` | `#4F2F1F` |
| الفيزياء | `#D8E9FD` | `#0679F8` | `#09366F` |
| الكيمياء | `#FEE6D4` | `#CC5A06` | `#5C2502` |
| الإنجليزي | `#E9DFFD` | `#6116DF` | `#372A6C` |
| الأحياء | `#FCE3FB` | `#A862A9` | `#4E264F` |
| المهارات الرقمية | `#E8EBF9` | `#252B4C` | `#32364C` |
| مراجعة | `#FEF9D0` | `#674D00` | `#45360F` |

الأربعة الأولى مواد الجزء الأول المشتركة بين كل الطلاب، والإطلاق بكل مواد الصفين 11 و12.

**التدرجات: كل واحد إله وظيفة وحدة**

| token | CSS | مسموح | ممنوع |
|---|---|---|---|
| `app_background` | `linear-gradient(180deg, #CFE7FE 0%, #EAF4FE 40%, #FAFAFC 100%)` | خلفية الشاشة كاملة | البطاقات والأزرار |
| `hero` | `linear-gradient(180deg, #0997FE 0%, #5AB5FD 55%, #C9E4FC 100%)` | الترحيب وصفحة الهبوط، بنص `#1F1E24` فقط | شاشات الدراسة، والنص الأبيض |
| `progress` | `linear-gradient(270deg, #0C5CC9 0%, #1B82EE 100%)` | شريط أو حلقة التقدّم | الأزرار والخلفيات |
| `button` | `linear-gradient(180deg, #1A72E4 0%, #0F5FCB 100%)` | صفحات الدخول فقط | كل زر بعد الدخول: لونه مسطّح |

## 2. الخط

`IBM Plex Sans Arabic` بأوزان 400 و500 و600 و700. على العنصر الجذر دائمًا: `font-family: 'IBM Plex Sans Arabic', sans-serif; font-feature-settings: 'locl' 0;`

| الدور | حجم/سطر px | الوزن |
|---|---|---|
| معادلة السؤال | 34/52 | 600 |
| اسم المهمة الحالية | 28/40 | 700 |
| عنوان الشاشة | 24/36 | 700 |
| نص السؤال | 20/32 | 500 |
| معادلة الإجابة | 20/32 | 600 |
| عنوان قسم أو شريط علوي | 17/26 | 600 |
| اسم مادة في مهمة | 17/24 | 600 (المنجزة 500) |
| زر / نص المساعد | 17 | 600 / 500 |
| شرح قصير | 17/28 | 400 |
| نص فيه حركات | 17، سطر 1.9 | 400 |
| وقت، مدة، وصف، تبويب | 14/22 (الدرس داخل المهمة 14/20) | 400، المختار 700 |

- لا نص أصغر من 14px، و`letter-spacing` صفر.
- الأرقام 0–9 دائمًا، والوقت `16:00`. اكتب «الاثنين» بهذا الإملاء.
- قبل رقم آخر الجملة استخدم `&nbsp;` حتى لا ينزل لحاله: `وهي&nbsp;3.`
- الرياضيات من اليسار لليمين ومعزولة، والأس حجمه `0.6em` بالسؤال و`0.65em` بالإجابة:

```html
<bdi dir="ltr" style="white-space:nowrap;unicode-bidi:isolate">(3x + 1)<sup style="font-size:0.65em;line-height:0">4</sup></bdi>
```

## 3. المسافات والزوايا والظلال

- المسافات px: `4 · 6 · 8 · 10 · 12 · 14 · 16 · 20 · 36`. هامش الشاشة 20، داخل الورقة 16، بين المهام 12، بين الإجابات 16 (منها 4 للحافة)، بين أقسام السؤال 36.
- الزوايا px: الورقة 32 من فوق فقط · شريط المساعد 32 · المهمة الحالية 28 · الزر الرئيسي 20 · زر الإجابة 18 · المهمة العادية 16 · مربع الحرف 10 · الدوائر 50%.
- الظل للزجاج فقط: `inset 0 1px 0 #FFFFFF, 0 14px 34px rgba(12, 74, 156, 0.2)`. نسخته الصغيرة: `inset 0 1px 0 #FFFFFF, 0 8px 22px rgba(12, 74, 156, 0.12)`.
- زر الإجابة إله حافة صلبة `0 4px 0` بدون تمويه. المهام والورقة بلا ظل وبلا حدود.

## 4. المكوّنات (انسخها كما هي؛ `PRIMARY` = وصفة الزر الرئيسي)

### الشاشة والورقة البيضاء
```css
/* root 390×844, dir="rtl" */ width:390px;height:844px;box-sizing:border-box;position:relative;overflow:hidden;display:flex;flex-direction:column;font-family:'IBM Plex Sans Arabic', sans-serif;font-feature-settings:'locl' 0;color:#1F1E24;background:linear-gradient(180deg, #CFE7FE 0%, #EAF4FE 40%, #FAFAFC 100%);
/* sheet */ flex:1;background:#FFFFFF;border-radius:32px 32px 0 0;padding:18px 16px 0;display:flex;flex-direction:column;
```

شاشة السؤال بلا ورقة: المحتوى على السماء مباشرة.

### شريط الأيام
سبعة أزرار، الأحد على اليمين. الحاوية:
```css
padding:12px 10px 14px;display:grid;grid-template-columns:repeat(7, minmax(0, 1fr));
```

```html
<button type="button" aria-label="الاثنين 14، اليوم" aria-current="date" style="border:0;background:none;padding:0;font:inherit;color:#0F57B8;display:flex;flex-direction:column;align-items:center;gap:4px"><span style="font-size:14px;line-height:22px;font-weight:700">الاثنين</span><span style="width:42px;height:42px;border-radius:50%;background:#146EE2;color:#FFFFFF;display:grid;place-items:center;font-size:17px;font-weight:700">14</span></button>
```

باقي الأيام: نفس الزر بلا دائرة، لون `#1F1E24` (الماضي `#5C5C66`)، الاسم 400 والرقم 500.

### الخط الزمني والمهمة
كل صف: وقت، خط، مهمة. **عادية:**
```html
<section style="display:grid;grid-template-columns:42px 20px minmax(0, 1fr);column-gap:8px">
  <time style="padding-top:19px;font-size:14px;line-height:22px;color:#5C5C66">17:30</time>
  <span aria-hidden="true" style="position:relative">
    <span style="position:absolute;top:0;bottom:0;right:9px;width:2px;background:#BFDBFD"></span>
    <span style="position:absolute;top:24px;right:4px;width:12px;height:12px;box-sizing:border-box;border:2px solid #146EE2;border-radius:50%;background:#FFFFFF"></span>
  </span>
  <a href="#" style="margin-bottom:12px;padding:8px 14px;border-radius:16px;background:#DEF0EE;color:#1D3F3B;text-decoration:none;display:flex;align-items:center;justify-content:space-between;gap:10px">
    <span style="display:flex;flex-direction:column"><span style="font-size:17px;line-height:24px;font-weight:600">التربية الإسلامية</span><span style="font-size:14px;line-height:20px">حلّ التمارين</span></span>
    <span style="font-size:14px;line-height:22px;white-space:nowrap">30 دقيقة</span>
  </a>
</section>
```

**منجزة:** نفس الصف، ونص «أنجزتها» مكان المدة، والاسم بوزن 500، وعمود الخط هكذا:
```html
<span aria-hidden="true" style="position:relative">
  <span style="position:absolute;top:30px;bottom:0;right:9px;width:2px;background:#146EE2"></span>
  <svg width="20" height="20" viewBox="0 0 20 20" fill="none" style="position:absolute;top:20px;right:0"><circle cx="10" cy="10" r="10" fill="#146EE2"></circle><path d="M6 10.3l2.7 2.7L14 7.6" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path></svg>
</span>
```

**الآن:** واحدة فقط، والزر الرئيسي داخلها. الوقت `padding-top: 18px` بوزن 700 ولون `#0F57B8`. عمود الخط والمهمة:
```html
<span aria-hidden="true" style="position:relative">
  <span style="position:absolute;top:0;height:20px;right:9px;width:2px;background:#146EE2"></span>
  <span style="position:absolute;top:38px;bottom:0;right:9px;width:2px;background:#BFDBFD"></span>
  <span style="position:absolute;top:19px;right:0;width:20px;height:20px;box-sizing:border-box;border:6px solid #146EE2;border-radius:50%;background:#FFFFFF;box-shadow:0 0 0 4px #E3EFFD"></span>
</span>
<div style="margin-bottom:12px;padding:8px;border-radius:28px;background:#D9FAE4;color:#044421;display:flex;flex-direction:column;gap:14px">
  <div style="padding:8px 10px 0;display:flex;flex-direction:column">
    <div style="display:flex;align-items:center;justify-content:space-between;font-size:14px;line-height:22px"><span style="font-weight:700">الآن</span><span>45 دقيقة</span></div>
    <h3 style="margin:4px 0 0;font-size:28px;line-height:40px;font-weight:700">الرياضيات</h3>
    <p style="margin:0;font-size:17px;line-height:26px">قاعدة السلسلة</p>
  </div>
  <button type="button" style="PRIMARY">ابدأ الرياضيات</button>
</div>
```

آخر صف: الخط يقف عند النقطة (`top: 0; height: 25px`)، وأسفل المهمة `padding-bottom: 48px` حتى تمر تحت الزجاج ونصها ظاهر.

### الأزرار: عائلة «صافٍ»
لا تكتب وصفة بيدك: استعمل الأصناف الموجودة في `web/src/styles/app-system.css`.

| الصنف | متى |
|---|---|
| `.app-key .app-key-main` | الزر الأزرق، وواحد فقط في كل شاشة |
| `.app-key` | الزر الثاني، أزرق شفاف خفيف |
| `.app-quiet` | رابط هادئ بلا خلفية وبلا خط تحته |
| `.app-two` | اختيار بين اثنين أو ثلاثة، قطعة واحدة |
| `.app-square` | زر أيقونة وحدها، ومعه `aria-label` |

- الارتفاع 40 بالفأرة و44 باللمس أو على الهاتف. العرض بعرض الكلمات. اللون مسطّح بلا تدرّج ولا حافة سفلية.
- الأزرق `#146EE2`، عند المرور `#105DC2`، عند الضغط `#0C4A9C`.
- صفحات الهبوط والدخول وإنشاء الحساب والدفع لها أزرارها في `entry.css` ولا تتغيّر.

### الشريط العلوي والتقدّم
```html
<header style="padding:14px 20px 0;display:flex;flex-direction:column;gap:8px">
  <div style="display:flex;align-items:center;gap:4px">
    <button type="button" aria-label="رجوع" style="width:44px;height:44px;margin-right:-12px;flex:none;border:0;padding:0;background:none;color:#1F1E24;display:grid;place-items:center"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h16M14 6l6 6-6 6"></path></svg></button>
    <h1 style="margin:0;font-size:17px;line-height:26px;font-weight:600">الرياضيات · قاعدة السلسلة</h1>
  </div>
  <div style="display:flex;align-items:center;gap:12px">
    <span style="font-size:14px;line-height:22px;white-space:nowrap">السؤال 4 من 20</span>
    <div role="progressbar" aria-label="تقدّمك في الأسئلة" aria-valuemin="0" aria-valuemax="20" aria-valuenow="4" style="flex:1;height:6px;border-radius:3px;background:#FFFFFF;overflow:hidden"><div style="width:20%;height:6px;border-radius:3px;background:linear-gradient(270deg, #0C5CC9 0%, #1B82EE 100%)"></div></div>
  </div>
</header>
```

### زر الإجابة الملموس (جديد)
```css
/* button */ width:100%;box-sizing:border-box;min-height:60px;margin:0;padding:10px 14px;border:2px solid EDGE;border-radius:18px;background:FILL;box-shadow:0 4px 0 EDGE;display:flex;align-items:center;gap:12px;font:inherit;color:#1F1E24;text-align:right;
/* letter */ width:32px;height:32px;flex:none;border-radius:10px;background:CHIP;color:LETTER;display:grid;place-items:center;font-size:17px;line-height:26px;font-weight:700;
```

| الحالة | `EDGE` | `FILL` | `CHIP` | `LETTER` | الكلمة والأيقونة |
|---|---|---|---|---|---|
| عادي idle | `#BFDBFD` | `#FFFFFF` | `#E3EFFD` | `#0F57B8` | — |
| مختار selected | `#146EE2` | `#E3EFFD` | `#146EE2` | `#FFFFFF` | `aria-pressed="true"` |
| صحيح correct | `#26795F` | `#DDF6EC` | `#26795F` | `#FFFFFF` | ✓ + «الإجابة الصحيحة» |
| خطأ wrong | `#C50220` | `#FDE7E7` | `#C50220` | `#FFFFFF` | ✕ + «إجابتك» |

الترتيب من اليمين: الحرف (أ ب ج د)، الكلمة مع أيقونتها، ثم المعادلة على اليسار بـ`margin-right: auto`.
لحظة الضغط: `transform: translateY(3px); box-shadow: 0 1px 0 EDGE;` لمدة 80ms، وبلا حركة مع `prefers-reduced-motion`.
بعد الإجابة: كل الأزرار `aria-disabled="true"` وتبقى مقروءة.

### الصح والخطأ
الشرح تحت إجابة الطالب مباشرة، بنفس الحاوية:
```css
/* li around the wrong button + explanation */ border-radius:20px;background:#FDE7E7;display:flex;flex-direction:column;
/* explanation */ padding:12px 16px 2px;display:flex;flex-direction:column;
```

```html
<svg aria-hidden="true" width="22" height="22" viewBox="0 0 22 22" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="11" fill="#26795F" stroke="none"></circle><path d="M6.500 11.400l3 3 6-6.300"></path></svg>
<!-- wrong:role="img" aria-label="خطأ" fill="#C50220" --><path d="M7.500 7.500l7 7M14.500 7.500l-7 7"></path>
```

## 5. قواعد ثابتة

1. زر رئيسي واحد بكل شاشة.
2. لا زجاج على المحتوى أبدًا.
3. لون المادة دائمًا مع اسمها، والصح والخطأ دائمًا مع كلمة وأيقونة.
4. مساحة اللمس 44px أو أكثر. تباين النص 4.5:1 أو أكثر، و3:1 من حجم 24px.
5. RTL: سهم الرجوع لليمين، التقدّم يمتلئ من اليمين، الأحد على اليمين. لا تعكس الأرقام ولا الوقت ولا ✓.
6. لا اسم منتج ولا شعار بأي مكان؛ الاسم لسا ما تقرر.
7. لا emoji، ولا إحصائيات مخترعة. الأيقونات SVG بخط 1.8–2.2.

## 6. الكمبيوتر

الشاشات كما هي مبنية: الإطار في القسم 7، وورقة بيضاء بزاوية 18 (`.app-sheet`) بعرض أقصاه 1312. السؤال عمود واحد بعرض أقصاه 640px.

## 7. الإطار بعد الدخول

الكود: `web/src/components/app/frame.tsx` و `web/src/styles/frame.css`. لا ترسم شريطًا علويًا ولا تبويبات فوق الصفحة.

- **اللوحة اليمنى:** زرقاء غامقة وخلفها خطوط تتحرّك ببطء (تقف مع «تقليل الحركة»). فيها لوحتي، خطتي، موادي، تقدّمي، وفي أسفلها الطالب و«الإعدادات» وزر المظهر.
- **تصغيرها:** مقبض دائري على الحد بين الأزرق والصفحة، بارتفاع عنوان الصفحة. ظاهره 28px ومساحة ضغطه 44px، وسهمه يشير إلى حيث تتحرّك اللوحة. لا زر فوق «لوحتي». المصغّرة أيقونات، واسم كل واحدة يظهر عند الوقوف عليها. الاختيار محفوظ على الجهاز.
- **تحت 1120px:** اللوحة مصغّرة، والمقبض نفسه يفتحها فوق الصفحة.
- **الهاتف (860px فأقل):** شريط سفلي بالأماكن الأربعة و«لوحتي» أولًا، والإعدادات ترس في أعلى الصفحة.
- **المساعد:** زر واحد في كل صفحة. على الكمبيوتر دائرة 56px يسار الأسفل، وعلى الهاتف عنصر في الشريط السفلي اسمه «مساعدك»، ولا شيء يطفو فوق المحتوى. علامته الحيّة «موج» في `web/src/components/app/mark.tsx`، ولتبديلها غيّر `AssistantMark` وحده. تتوقف إذا أُخفيت الصفحة أو خرجت من النظر أو غطّاها شيء، وتبقى صورة ثابتة مع «تقليل الحركة». لا يظهر في «اختبر نفسك» ولا قبل بدء الامتحان. نافذته غير مبنية.
- **بلا لوحة:** المشغّل، MathLab، الامتحان الجاري وتسليمه، والكتاب المفتوح.
- **الكتاب المفتوح** (`web/src/components/reader/`، الأصناف `rd-` في `web/src/styles/reader.css`): سطر واحد رفيع والكتاب تحته. الأزرار فوق الورق `.app-key .bk-key .rd-key`، ومكانها يحسبه `web/src/lib/page-places.ts` من صورة الصفحة حتى لا تقع على كلام مطبوع. على الهاتف زر المساعد داخل السطر السفلي (`Assistant where="line"`).
- **المشغّل (`vf-` في `web/src/styles/film.css`):** السطر العلوي يتبع الفاتح والداكن، والصورة وما حولها داكنة في الوضعين. أزرار المشغّل وخط الزمن من اليسار لليمين.
- **لوح MathLab (`ml-` في `web/src/styles/mathlab.css`):** ورقة منقّطة بيضاء، وزرقاء غامقة في الداكن. نص السؤال وحده بخط `Amiri`. كتابة الشرح بلون الطباعة، وحبر الطالب أزرق أو أخضر أو بنفسجي أو زهري، فلا يختلطان.
- **قاعدة:** لا بطاقة معلومات ضيقة في عمود وحدها بين اللوحة والمحتوى (D271).
- **رأس الصفحة:** `Page` و`PageTop` و`Card` في `web/src/components/app/page.tsx` (`pg-` في `web/src/styles/page.css`): الاسم، تحته سطر هادئ واحد (`lead` هي الكلمة القوية الوحيدة فيه)، والزر الأزرق في السطر نفسه، ثم بطاقات بعرض الصفحة. على الهاتف ينزل الزر تحت السطر. على الكمبيوتر يبقى يسار الصفحة 88px لزر المساعد.
- **السطر العلوي في شاشات الكتاب (`Solo` و`Title` في `web/src/components/subjects/title.tsx`):** الاسم، تحته سطر حقائق هادئ واحد (`facts`)، وفي آخره زر الصفحة الأزرق (`tool`)؛ والملاحظة سطر نحيف `.sj-slim`. المحتوى يبدأ من حد اللوحة.
- **ملاحظة:** `PageTop` و`Solo` يؤديان الدور نفسه وبُنيا في فرعين متوازيين. يُوحَّدان في مكوّن واحد لاحقًا.
- **صفحات يفتحها وليّ الأمر برابط (`Daylight` في `web/src/components/entry/guardian.tsx`):** سماء نهارية، عنوان كبير، ما يُقرأ في جهة، والقسيمة والعلامة والجواب في الجهة الثانية. الاسم الأول فقط.

## 8. الوضع الداكن

- ثلاثة اختيارات: فاتح، داكن، حسب الجهاز (وهو البداية). الاختيار محفوظ على الجهاز، ويُقرأ قبل أول رسم حتى لا تومض الصفحة.
- يعمل بعد الدخول فقط. الهبوط والدخول وإنشاء الحساب والدفع فاتحة دائمًا.
- القيم كلها في `web/src/styles/dark.css` تحت `html[data-theme="dark"]`. استعمل أسماء الألوان (`--face`، `--ink`، `--link`…) ولا تكتب hex في شاشة.
- **الورق يبقى ورقًا:** صفحة الكتاب، الغلاف وقصاصة السؤال بيضاء في الوضعين. إذا وضعت لون مادة على ورق فاكتب `subjectStyle` على عنصر الورق نفسه.
- التباين نفسه في الوضعين: 4.5:1 للنص و3:1 لحدود الحقول. `web/tests/look.spec.ts` يفحص كل الصفحات.
