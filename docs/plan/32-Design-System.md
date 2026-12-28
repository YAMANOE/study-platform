# ٣٢ · نظام التصميم «سماء»

هذا الملف يكفي لرسم شاشة جديدة بنفس الشكل. «سماء» اسم الاتجاه فقط، مش اسم المنتج.
**الفكرة:** سماء زرقاء خفيفة فوق، ورقة بيضاء للمحتوى، لون خفيف لكل مادة، وشريط مساعد زجاجي واحد يطفو فوق الكل.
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
| `button` | `linear-gradient(180deg, #1A72E4 0%, #0F5FCB 100%)` | الزر الرئيسي الواحد | أي زر ثانٍ |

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

### الزر الرئيسي والرابط الهادئ
```css
/* primary;54px inside a task */ align-self:stretch;border:0;min-height:56px;padding:0 20px;border-radius:20px;background:linear-gradient(180deg, #1A72E4 0%, #0F5FCB 100%);color:#FFFFFF;font:inherit;font-size:17px;font-weight:600;
/* quiet link */ align-self:flex-start;min-height:44px;display:flex;align-items:center;color:#0F57B8;font-size:17px;line-height:26px;font-weight:600;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:6px;
```

عند المرور: خلفية `#105DC2`. عند الضغط: `#0C4A9C`.

### شريط المساعد الزجاجي
```html
<div style="position:absolute;right:16px;left:16px;bottom:84px;box-sizing:border-box;padding:6px;border-radius:32px;border:1px solid rgba(20, 110, 226, 0.22);background:rgba(255, 255, 255, 0.46);-webkit-backdrop-filter:blur(10px) saturate(1.7);backdrop-filter:blur(10px) saturate(1.7);box-shadow:inset 0 1px 0 #FFFFFF, 0 14px 34px rgba(12, 74, 156, 0.2);display:flex;align-items:center;gap:6px">
  <button type="button" style="flex:1;min-height:46px;border:0;background:none;padding:0 14px;font:inherit;font-size:17px;font-weight:500;color:#1F1E24;text-align:right">اسأل مساعدك</button>
  <button type="button" aria-label="تحدّث مع مساعدك" style="width:46px;height:46px;flex:none;border:0;padding:0;border-radius:50%;background:#E3EFFD;color:#0F57B8;display:grid;place-items:center"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 10.5v3M8 7v10M12 4v16M16 8v8M20 10.5v3"></path></svg></button>
</div>
```

داخل السؤال يصير زرًا صغيرًا فوق الزر الرئيسي: نفس الحد (border) والأيقونة (22px بلون `#0F57B8`) والنص، مع `min-height: 46px; padding: 0 16px; border-radius: 23px; gap: 10px; background: rgba(255, 255, 255, 0.58)`، وتمويه `blur(18px) saturate(1.7)`، والظل الصغير من القسم 3.

### شريط التبويب
```html
<nav aria-label="التنقّل" style="position:absolute;right:0;left:0;bottom:0;padding:6px 16px 10px;border-top:1px solid rgba(20, 110, 226, 0.14);background:rgba(255, 255, 255, 0.72);-webkit-backdrop-filter:blur(18px) saturate(1.7);backdrop-filter:blur(18px) saturate(1.7);display:grid;grid-template-columns:repeat(3, minmax(0, 1fr))">
  <a href="#" aria-current="page" style="min-height:54px;color:#0F57B8;text-decoration:none;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:14px;line-height:22px;font-weight:700"><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 4v16M14 6H5M14 12H8M14 18H5"></path></svg>خطتي</a>
</nav>
```

التبويب غير المختار: نفس الرابط بلا `aria-current`، لون `#5C5C66`، بلا `font-weight`، و`stroke-width="1.8"`، وبداخل نفس الـsvg:
```html
<!-- موادي --><path d="M12 7c-2-1.7-5-2-8-2v13c3 0 6 .3 8 2 2-1.700 5-2 8-2V5c-3 0-6 .3-8 2zM12 7v13"></path>
<!-- تقدّمي --><path d="M20 17l-5.500-6-4 4L4 7M4 12V7h5"></path>
```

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
2. الزجاج للأشرطة العائمة فقط (المساعد والتبويب)، أبدًا للمحتوى.
3. لون المادة دائمًا مع اسمها، والصح والخطأ دائمًا مع كلمة وأيقونة.
4. مساحة اللمس 44px أو أكثر. تباين النص 4.5:1 أو أكثر، و3:1 من حجم 24px.
5. RTL: سهم الرجوع لليمين، التقدّم يمتلئ من اليمين، الأحد على اليمين. لا تعكس الأرقام ولا الوقت ولا ✓.
6. لا اسم منتج ولا شعار بأي مكان؛ الاسم لسا ما تقرر.
7. لا emoji، ولا إحصائيات مخترعة. الأيقونات SVG بخط 1.8–2.2.

## 6. الكمبيوتر (1280px)

- نفس خلفية السماء، وورقة بيضاء كبيرة بزاوية 32 وهامش 24.
- يمين: عمود 300px فيه مهام اليوم بنفس الخط الزمني، والزر الرئيسي داخل «الآن».
- الوسط: شبكة الأسبوع، 7 أعمدة والأحد يمين، خطوطها `#EAEAEE`، والمهام بنفس ألوان المواد وزاوية 16.
- التبويبات الثلاثة تنتقل لأعلى الصفحة كنص مع أيقونة.
- شريط المساعد يطفو أسفل الوسط بعرض أقصاه 560px وبنفس وصفة الزجاج.
- السؤال: عمود واحد بعرض أقصاه 640px. أحجام الخط نفسها.

## 7. الشاشات المرسومة

كلها على لوحة التصميم: [اتجاهات الواجهة](https://claude.ai/artifact/JNd8mSs86j5avRWu7zUrup). الصفحة الأولى فيها الاتجاهات الثلاثة التي عُرضت، والثانية فيها باقي شاشات الاتجاه المعتمد.

| الشاشة | المقاس | ما تعرضه |
|---|---|---|
| خطتي | هاتف 390×844 | شريط الأيام وخط زمني لمهام اليوم |
| سؤال تدريب | هاتف | أزرار الإجابة الملموسة وحالتا الصح والخطأ |
| موادي | هاتف | كل مادة بكتابيها ومكان توقّف الطالب |
| الكتاب التفاعلي | هاتف | تحديد خطوة من الحل وجواب «شو هاي؟» |
| امتحان موقّت | هاتف | ورقة «ضع دائرة» وشريط الأسئلة، بلا مساعد |
| تقدّمي | هاتف | فكرة للإصلاح، دفتر أخطائي، الجاهزية بعدد الأفكار |
| خطتي للحاسوب | 1280×820 | شبكة الأسبوع ومهام اليوم وشريط المساعد |

مكوّنات رسمها البنّاؤون وليست في القسم 4 بعد، وتُضاف وصفاتها عند أول بناء: بطاقة الكتاب ذات الكعب الملوّن، شريط خانة لكل فكرة، تبويبا الكتابين، مقبضا التحديد، دائرة القلم، شريط ورقة التظليل.

## 8. ما اختُبر وما لم يُختبر

| الاختبار | النتيجة |
|---|---|
| ثمانية خطوط عربية رُسمت على Chrome | الأفضل IBM Plex Sans Arabic، ثم Noto Sans Arabic، ثم Vazirmatn |
| تباين نصوص لوحة «سماء» | ٦٣ من ٦٣ ناجحة عند 4.5:1 |
| عناصر الواجهة | ٣٧ من ٣٧ ناجحة عند 3:1 |
| تمييز ألوان المواد مع محاكاة عمى الألوان | ١٣ من ١٣، وأقرب لونين الرياضيات والكيمياء |
| الشاشات | رُسمت على Chrome وروجعت بالصور، ثم روجعت على اللوحة نفسها |
| شاشة الحاسوب عند عرض ضيّق | مهام اليوم تنزل أولًا وشبكة الأسبوع تُمرَّر جانبيًا |

لم يُختبر: هواتف حقيقية، Safari على iPhone، الوضع الداكن، طلاب حقيقيون، تحميل خط IBM Plex Sans Arabic داخل اللوحة، الحركة والضغط الفعلي، قارئ الشاشة.

نقاط مفتوحة من الرسم: هل لكل مادة كتاب تمارين (D14)، شكل القفل لميزات Plus في «تقدّمي» (D251)، مسوّدة السؤال في الامتحان (D132)، وشكل سحب المهمة في خطة الحاسوب.

## 9. مراجعة الشاشات وصفحة الكتاب التجريبية · 28 كانون الأول 2026

**ما جرى.** قُرئت ملفات الخطة كلها وحُصرت شاشات المنصة وحالاتها: 357 شاشة وحالة، منها 301 للطالب و56 لباقي الأدوار. ثم روجعت الرسمات العشرون الواردة في القسم 7 مقابل القرارات.

**نتيجة المراجعة.** 5 رسمات مطابقة، 5 مطابقة جزئيًا، 10 مخالفة للقرارات. أهم المخالفات: غياب صفحة الكتاب الأصلية (D45، D179)، غياب فيديو الشرح بمدرّس المادة (D180، D182)، غياب ورقة الحل (D104، D105)، كلمات غير كلمات الخطة، وكشف الجواب بعد أول خطأ (D84). الرسمات العشر المخالفة لا تُعتمد وتُعاد بعد اعتماد صفحة الكتاب.

**صفحة الكتاب التجريبية.** شاشة واحدة للموبايل (390×844) وأخرى للويب (1280×820)، كل موضع فيها يُكبس فعلًا:

| الموضع | ما يحدث عند الكبس |
|---|---|
| المثال | يفتح تحته في مكانه «الشرح التفاعلي» و«فيديو الشرح» كخيارين منفصلين |
| سؤال التوقف داخل الشرح | «بشو لازم نضرب بعد ما ننزّل الأس؟» بثلاثة خيارات، وهو اختياري |
| تمرين من «تدرّب» | يفتح في مكانه، والحل تحته مغبّش، ويظهر بـ«إظهار الحل» فقط |
| التلميح | دعوة واحدة («ساعدني» / «بجرّب لحالي»)، ثم «التلميح»، ثم «التلميح الثاني والأخير» |
| «ورقة الحل» | ورقة مربّعات مع «خلصت، صحّحلي» |
| جزء من الرسمة | يتلوّن الجزء ويظهر «شو هاي؟» مع معناه |

صفحة الكتاب نفسها تجريبية ومكتوب عليها ذلك، وتحلّ محلها صفحة الكتاب الأصلية عند توفّرها. العلامة المائية برمز الحساب ظاهرة (D123).

**ما اختُبر.** الكبس الفعلي في Chrome على الملفين، وفحص آلي أن الحل مغبّش قبل «إظهار الحل» وواضح بعده. ثم الكبس داخل لوحة التصميم في وضع Play على المثال والتمرين الثاني و«إظهار الحل» وجزء المماس، وكلها عملت. الألوان كلها من ألوان «سماء» المعتمدة. حلول الأمثلة روجعت حسابيًا.

**ما لم يُختبر.** هاتف حقيقي، Safari وiOS، الوضع الداكن، طلاب حقيقيون، تحميل خط IBM Plex Sans Arabic داخل لوحة التصميم. الصفحة تعتمد على `:has()` و`<details name>` وهما غير مدعومين في المتصفحات القديمة.

**ما ليس حقيقيًا في النموذج.** القلم والرسم والتراجع، الفيديو (مكانه فقط)، المساعد، التصوير، التنقل بين الصفحات والكتابين، وتصحيح «خلصت، صحّحلي».

**اختيارات غير واردة في الخطة وتحتاج قرار المالك.** لون السبورة (فاتحة في نسخة الموبايل، خضراء داكنة في نسخة الويب)، كلمات «تخطّي» و«متابعة الدرس» و«حلّيته»، نصوص التلميحين، إخفاء دعوة التلميح بعد إظهار الحل، وظهور دعوة التلميح عند فتح التمرين الثاني اختصارًا للعرض مع أن D94 يشترط تكرار التعثر.

## القرارات المرتبطة

**D188** · تبدأ مراجعة رحلة الطالب بالهاتف. تُجرى مراجعة مستقلة لجميع مسارات الطالب بعد التخطيط وقبل التصميم والبرمجة.

**D252** · اعتمد يمان اتجاه الواجهة «سماء» في ٢٨ كانون الأول ٢٠٢٦: سماء زرقاء خفيفة وورقة بيضاء ولون لكل مادة وشريط مساعد زجاجي عائم، مع أزرار إجابة ملموسة في التدريب. الخط IBM Plex Sans Arabic والأرقام الغربية في كل الشاشات. لا يُرسم اسم المنتج أو شعاره قبل اعتماد الاسم. التفصيل في ملف ٣٢.
