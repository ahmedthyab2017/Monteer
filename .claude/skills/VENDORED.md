# مصادر المهارات المنسوخة

نُسخت ملفات نصية فقط في 17 ديسمبر 2026، من نسخ محددة، مع رخصها. لا يوجد هنا ما يعمل تلقائياً: لا hooks ولا خوادم MCP ولا سكربتات تثبيت.

| المجلد | المصدر | النسخة (commit) | الرخصة | التصنيف | ما حُذف |
|---|---|---|---|---|---|
| gsap-core، gsap-timeline، gsap-utils، gsap-performance | github.com/greensock/gsap-skills | aed9cfd | MIT (`gsap-core/LICENSE`) | رسمية من GreenSock | مهارات ScrollTrigger وReact والأطر الأخرى (لا تخص الفيديو) |
| animation-principles، motion-art-direction، lower-thirds | github.com/iart-ai/motion-skills | eaa7341 | MIT (`animation-principles/LICENSE`) | مشروع شركة iArt (مجتمع) | مجلدات `scripts/` كلها، ومنها `lower-thirds/scripts/render.mjs` |
| design-quality/reference | github.com/pbakaus/impeccable | 476a2f7 | Apache-2.0 (`design-quality/LICENSE` و`NOTICE.md`) | مشروع Paul Bakaus (مجتمع) | المهارة الكاملة وhooks الإضافة وسكربتاتها. أُخذت 7 ملفات مرجعية فقط |
| video-review | كُتبت لهذا المستودع | — | ملك المستودع | — | — |

## تحديث مهارة منسوخة

1. استنسخ المصدر في مجلد مؤقت فارغ واقرأ الفرق عن النسخة المسجلة أعلاه.
2. انسخ الملفات النصية فقط، ولا تشغّل أي سكربت أو أمر `npx` من المصدر.
3. حدّث رقم النسخة في هذا الجدول.

## لم تُثبَّت (وسبب ذلك)

- **claude-video-vision** (jordanrendric، MIT): يحتاج Node 24، ويشغّل آخر نسخة من npm في كل مرة دون رقم ثابت. البديل: `tools/video_review.py` ومهارة `video-review`.
- **claude-mem** (thedotmack، Apache-2.0): خدمة خلفية (Bun وuv وChroma) تستهلك رصيد Claude، وخدمتها المستضافة مدفوعة. البديل: `docs/video-style.md` و`CLAUDE.md`.
