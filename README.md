# منصة التعلّم · الصفان 11 و12

هيكل أول للكود. الاسم مؤقت لأن اسم المنصة لم يُحسم.

## ما في المستودع

| المجلد | ما فيه |
|---|---|
| `backend/` | برنامج واحد (FastAPI) فيه ست عشرة وحدة S01 إلى S16، لكل وحدة مخطط مستقل في PostgreSQL. الكود الفعلي الآن في S01 فقط: حساب الطالب ودخوله وأجهزته |
| `web/` | واجهة الويب (React وTailwind) بالعربية من اليمين لليسار وبتصميم «سماء»: دخول، تسجيل، وهيكل «خطتي» و«موادي» و«تقدّمي» |
| `docs/plan/` | مستندات الخطة كاملة. ابدأ من `README-AR.md` وافتح `index.html` للبحث |
| `docs/api-auth.md` | عقد الدخول والتسجيل بين الواجهة والخلفية |
| `docs/DESIGN.md` | نظام التصميم «سماء» |
| `compose.yml` و`.env.example` | تشغيل الكل بـ Docker |

## التشغيل بـ Docker

```
cp .env.example .env
# اكتب قيمة لـ POSTGRES_PASSWORD و SECRET_KEY داخل .env  (openssl rand -hex 32)
docker compose up --build
```

الواجهة على http://localhost:8080 والخلفية على http://localhost:8000. ملفات Docker كُتبت وفُحص تركيبها، ولم تُبنَ صورها ولم تُشغَّل بعد.

## التشغيل بدون Docker

الخلفية في `backend/README.md` والواجهة في `web/README.md`.

## ما اختُبر وما لم يُختبر

في `docs/plan/31-Validation.md`، قسم «الهيكل الأول للكود». ترتيب البناء وما يوقف كل خطوة في `docs/plan/33-Build-Plan.md`.
