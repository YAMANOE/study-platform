# واجهة الطالب

React 19 وVite وTailwind CSS 4 بنظام التصميم «سماء» (`docs/DESIGN.md`). عقد الدخول في `docs/api-auth.md`، وعقد الكتب في `docs/api-library.md`، وعقد الشرح وMathLab في `docs/api-practice.md`.

```bash
bun install
bun run dev      # http://localhost:5173 ويحوّل /api إلى http://localhost:8000
```

بلا backend: شغّل `bun run stub` في نافذة ثانية (بديل صغير للـAPI في الذاكرة، للتطوير فقط).

| الأمر            | ما يفعله                                                              |
| --------------- | --------------------------------------------------------------------- |
| `bun run build` | فحص TypeScript ثم البناء إلى `dist`                                   |
| `bun run lint`  | فحص Biome                                                             |
| `bun run test`  | اختبارات Playwright على النسخة المبنية، ويكتب الصور في `.screenshots` |

كل الألوان والأحجام والزوايا في `src/index.css`. الأصناف خارجها لا تعمل عن قصد (D252).
الإعدادات في `.env.example`.

شاشات الدخول (`/` للزائر، و`/signup` بخطواتها الأربع، و`/login`) في `src/components/entry` و`src/styles/entry.css`، منقولة عن اللوحات المعتمدة. أقسام ملف الأنماط داخل `:where()` فلا تصل إلى باقي الشاشات. ما كُتب في الخطوات يبقى في `sessionStorage` حتى يُنشأ الحساب (`src/lib/signup.ts`)، وكلمة المرور في الذاكرة فقط. روابط الصفحات التي لم تُبنَ تفتح `/soon/$door`. اختبارها `tests/entry.spec.ts`، والاختبارات الأخرى تنشئ الحساب بـ`makeAccount` من `tests/student.ts`.
صفحة الكتاب على المسار `/book/$bookId/$page`: `Leaf` في `src/components/book/leaf.tsx` تقصّ صورة الصفحة عند أسطرها الفارغة (`layout` من الخادم، `docs/api-library.md`) وتضع الأزرار في الفتحات (D257)، وحساب الأماكن في `src/lib/page-layout.ts`. و`?open=pr1.a` يفتح سؤالًا في مكانه (`pr1.a,pr1.b` لفرعين معًا)، و`?open=f1` يفتح أجزاء رسمة بأسمائها، و`?view=larger` العرض المكبّر على الهاتف، و`?video=ex1` يفتح شرح المثال، و`?mathlab=ex1` يفتح ورقته بملء الشاشة (D253).
فهرس الكتاب المطبوع على `/book/$bookId`، في `src/components/book/contents.tsx`.
صفحة الكتاب وفهرسه في إطار النظام الهادئ (`src/components/app` و`src/styles/app-system.css`)، وباقي الشاشات في الإطار القديم حتى يأتي دورها.
«موادي» في `subjects.tsx`، والمادة بكتابيها على `/subjects/$grade/$title`، وختام الدرس على `/book/$bookId/lesson/$first` حيث `$first` أول صفحة من الدرس، وتحته `/summary` (قوانين الدرس مقصوصة من صفحاتها، و`?view=map` للخريطة) و`/test` («اختبر نفسك»: صناديق «أتحقَّق من فهمي» على صفحاتها بمكوّن `Leaf` نفسه، تفتح عند أسئلتها فقط بحساب `src/lib/box-layout.ts`). هذه الشاشات الخمس في الإطار الهادئ أيضًا، ومكوّناتها وأنماطها في `src/components/subjects`، واختبارها `tests/subjects.spec.ts`.
صورة الصفحة تُطلب بالعرض الذي تتّسع له الشاشة (`usePageImage` في `src/components/book/page-image.tsx`)، واختبارها مع حدّ الطلبات في `tests/page-images.spec.ts`.
«فيديو الشرح» وMathLab وجهان لمكان واحد فوق صفحة الكتاب (`src/components/book/full-screen.tsx`).

- **المشغّل (D269، اللوحة J54):** `src/components/book/player.tsx` وأجزاؤه في `src/components/film`، وشكله في `src/styles/film.css`. لا يعرف إلا ساعة واحدة (`clock.ts`): إن وُجد `video_url` فالساعة هي عنصر `<video>`، وإن لم يوجد (كل شرح اليوم) تُكتب خطوات الكتاب داخل الصورة نفسها في أوقاتها. ما يحدث عند الإيقاف كلمة واحدة في `src/lib/film.ts`: ‏`ON_PAUSE` ‏`offer` أو `jump`. اختباره `tests/player.spec.ts`، ويصنع فيلمًا صغيرًا بنفسه (`tests/film.ts`).
- **MathLab (D268، اللوحة J97):** `src/components/mathlab`. ما تحت القلم في `surface.ts` خارج React، والشكل في `src/styles/mathlab.css`. السؤال يُكتب بالخط (`question.tsx`) إلا ما لا يجوز أو لا يُوثق به فيُقص من الصفحة. `ink-surface.tsx` و`paper.ts` هما الورقة القديمة، وتستعملها مسوّدة الامتحان وحدها.

السؤال المقصوص من صورة الصفحة في `src/components/explain/cut-out.tsx`، وما يشتركان فيه في `src/styles/explain.css`، ودوال اختبارهما في `tests/explain.ts`.
الحفظ وقواعد التعارض في `src/lib/practice.ts`، وMathLab نفسها في `src/components/mathlab`.
«تقدّمي» على `/progress`، ومادة واحدة على `/progress/{الصف}/{المادة}`، و«دفتر أخطائي» على `/progress/mistakes`، ومنطقها في `src/lib/progress.ts`، وعقدها في `docs/api-progress.md`.
«خطتي» على `/` و`/week`، وما تركه الطالب في كتاب على `/left/{الكتاب}`. المهمة على `/task/{المهمة}`، وإنشاء الخطة ومعاينتها على `/arrange`. منطقها في `src/lib/planner.ts`، وعقدها في `docs/api-planner.md`، وشكلها في `src/styles/plan.css` و`src/styles/planner.css`.
شاشات الامتحانات (اللوحات J70 إلى J74) في الإطار الهادئ وأنماطها في `src/styles/exams.css`، ويقرّر `src/components/exam/place.ts` أي صفحاتها داخله. الامتحان على `/exam/$attemptId` خارج إطار باقي الصفحات عن قصد، ومنطقه في `src/lib/exam.ts` وشاشاته في `src/components/exam`، وعقده في `docs/api-exams.md`. اختباره `tests/exams.spec.ts` يوقف ساعة الخادم وساعة الصفحة ويحرّكهما، فلا ينتظر دقائق حقيقية.
اختباراتها على كتاب مصنوع في `tests/synthetic-book.mjs`، ومواضع فتح صفحاته في `tests/synthetic-layouts.json` يكتبها `tests/make-layouts.py` بحساب الخادم نفسه: شغّله بعد تغيير صفحة منه. و`tests/whole-book.spec.ts` لما تجلبه الكتب الكاملة: الخرائط والجداول وخيارات الرسوم واختبار العمودين والملاحق. و`tests/book-mathlab.spec.ts` يعمل على نسخة تُبنى بـ`--mode double`، تحلّ فيها `tests/sheet-double.tsx` محل MathLab وتعرض ما وصلها.
لتشغيل اختبارين معًا أعطِ كلًّا منهما `WEB_PORT` و`STUB_PORT` و`TEST_DIST` و`TEST_MODE` خاصة به. لا تضع صفحة أو نصًا من كتاب حقيقي في المستودع.
