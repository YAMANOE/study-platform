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

صفحة الكتاب في `src/components/book` على المسار `/book/$bookId/$page`. و`?open=pr1.a` يفتح سؤالًا في مكانه، و`?open=f1` يفتح أجزاء رسمة بأسمائها، و`?video=ex1` يفتح شرح المثال، و`?mathlab=ex1` يفتح ورقته بملء الشاشة (D253).
«موادي» في `subjects.tsx`، والمادة بفهرس كل كتاب على `/subjects/$grade/$title`، وختام الدرس على `/book/$bookId/lesson/$first` حيث `$first` أول صفحة من الدرس.
الحفظ وقواعد التعارض في `src/lib/practice.ts`، وMathLab نفسها في `src/components/mathlab`.
اختباراتها على كتاب مصنوع في `tests/synthetic-book.mjs`. و`tests/whole-book.spec.ts` لما تجلبه الكتب الكاملة: الخرائط والجداول وخيارات الرسوم واختبار العمودين والملاحق. و`tests/book-mathlab.spec.ts` يعمل على نسخة تُبنى بـ`--mode double`، تحلّ فيها `tests/sheet-double.tsx` محل MathLab وتعرض ما وصلها.
لتشغيل اختبارين معًا أعطِ كلًّا منهما `WEB_PORT` و`STUB_PORT` و`TEST_DIST` و`TEST_MODE` خاصة به. لا تضع صفحة أو نصًا من كتاب حقيقي في المستودع.
