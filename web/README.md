# واجهة الطالب

React 19 وVite وTailwind CSS 4 بنظام التصميم «سماء» (`docs/DESIGN.md`). عقد الدخول في `docs/api-auth.md`، وعقد الكتب في `docs/api-library.md`.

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

صفحة الكتاب في `src/components/book` على المسار `/book/$bookId/$page`، و`?open=ex1.q1` يفتح موضعًا بعينه.
اختباراتها على كتاب مصنوع في `tests/synthetic-book.mjs`. لا تضع صفحة أو نصًا من كتاب حقيقي في المستودع.
