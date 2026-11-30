"""دَبْلَة · كاتب السيناريو: فكرة → نص صوتي + مشهد بصري لكل جملة.
يستخدم Groq (حصة مجانية) إذا GROQ_API_KEY موجود، وإلا قوالب محلية بسيطة (ويخبر الواجهة بمصدر النص)."""
import json, os, re, urllib.request

MODEL = os.environ.get("DABLA_LLM_MODEL", "openai/gpt-oss-120b")
TYPES = {"hook", "icons", "number", "compare", "list", "steps", "warning", "fact", "cta"}
N_BY_DURATION = {30: 6, 45: 8, 60: 10, 90: 14}

DIALECT = {
    "عراقي رجالي": "اللهجة العراقية البيضاء المفهومة لكل العراقيين (شنو، هواية، خلّي، ويّا، هسه)",
    "عراقية نسائية": "اللهجة العراقية البيضاء المفهومة لكل العراقيين (شنو، هواية، خلّي، ويّا، هسه)، بصيغة متكلمة أنثى",
    "عربي فصيح": "العربية الفصحى المبسطة السهلة",
}

SYS = """أنت كاتب سيناريو محترف لفيديوهات قصيرة عمودية (ريلز/تيك توك/شورتس) بـ {dialect}.
نوع المحتوى: {kind}. أرجع JSON فقط بهذا الشكل:
{{"title":"عنوان قصير","caption":"كابشن للمنشور مع 3-5 هاشتاگات","lines":[{{"text":"جملة التعليق الصوتي","hot":["كلمة مهمة من الجملة"],"scene":{{...}}}}]}}
قواعد صارمة:
- عدد الجمل {n} بالضبط. كل جملة 6-14 كلمة وأقل من 150 حرف، فكرة وحدة، اكتب الأرقام حروفاً، بدون رموز أو إيموجي داخل النص.
- الجملة الأولى خطّاف قوي (سؤال أو معلومة مفاجئة). الأخيرة دعوة للتفاعل أو المتابعة.
- لا تخترع إحصائيات أو نسب أو أرقام غير موجودة بالفكرة. لا معلومات طبية قاطعة، لا وعود بنتائج، لا أسعار.
- hot: كلمة أو كلمتين موجودة حرفياً بالجملة.
- scene لكل جملة واحد من الأنواع التالية، ونوّع ولا تكرر نفس النوع مرتين ورا بعض:
 {{"type":"hook","emoji":"🤔","title":"نص قصير"}}
 {{"type":"icons","items":[{{"emoji":"☕","label":"كلمة"}}]}}   (2-4 عناصر)
 {{"type":"number","value":3,"unit":"وحدة","label":"وصف"}}   (فقط إذا الرقم مذكور بالفكرة أو معروف ومؤكد)
 {{"type":"compare","left":{{"emoji":"❌","label":"..."}},"right":{{"emoji":"✅","label":"..."}}}}
 {{"type":"list","items":[{{"text":"...","ok":true}}]}}   (2-4، ok=false للخطأ)
 {{"type":"steps","items":["...","..."]}}   (2-4)
 {{"type":"warning","emoji":"⚠️","title":"..."}}
 {{"type":"fact","emoji":"💡","title":"..."}}
 {{"type":"cta","emoji":"👇","title":"...","sub":"..."}}
- النصوص داخل المشاهد قصيرة جداً (1-4 كلمات للعناصر، حتى 6 كلمات للعناوين). اختر إيموجي يعبّر فعلاً عن معنى الجملة نفسها (مو إيموجي الأمثلة)."""


FALLBACK_MODELS = [MODEL, "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]


def _groq(messages, temperature=0.6, model=MODEL, extra=None):
    key = os.environ.get("GROQ_API_KEY", "")
    body = {"model": model, "messages": messages, "response_format": {"type": "json_object"}, "temperature": temperature}
    body.update(extra or {})
    req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "dabla/1.0"})
    d = json.load(urllib.request.urlopen(req, timeout=150))
    return json.loads(d["choices"][0]["message"]["content"])


def _clean_scene(sc, text):
    """يتحقق من المشهد ويصلحه بدل ما يكسر الرندر."""
    if not isinstance(sc, dict) or sc.get("type") not in TYPES:
        return {"type": "fact", "emoji": "💡", "title": " ".join(text.split()[:5])}
    t = sc["type"]
    if t == "number":
        v = re.sub(r"[^\d.]", "", str(sc.get("value", "")))
        if not v:
            return {"type": "fact", "emoji": sc.get("emoji") or "💡", "title": sc.get("label") or " ".join(text.split()[:5])}
        sc["value"] = float(v) if "." in v else int(v)
    if t in ("icons", "list", "steps"):
        items = sc.get("items") or []
        if not isinstance(items, list) or not items:
            return {"type": "fact", "emoji": "💡", "title": " ".join(text.split()[:5])}
        sc["items"] = items[:4]
    if t == "compare" and not (isinstance(sc.get("left"), dict) and isinstance(sc.get("right"), dict)):
        return {"type": "fact", "emoji": "💡", "title": " ".join(text.split()[:5])}
    return sc


def _clean(j, n):
    lines = []
    for ln in (j.get("lines") or [])[: n + 2]:
        text = re.sub(r"\s+", " ", str(ln.get("text", ""))).strip()
        if not text:
            continue
        hot = [h for h in (ln.get("hot") or []) if isinstance(h, str) and h and h in text][:2]
        lines.append({"text": text, "hot": hot, "scene": _clean_scene(ln.get("scene"), text)})
    return {"title": str(j.get("title") or "")[:80], "caption": str(j.get("caption") or ""), "lines": lines}


def local_script(idea, kind, n):
    """بديل بدون إنترنت/مفتاح: هيكل ثابت. يُعلَّم source=local حتى الواجهة توضح."""
    base = [
        {"text": f"تعرف شنو أهم شي بموضوع {idea}؟", "scene": {"type": "hook", "emoji": "🤔", "title": idea[:40]}},
        {"text": "خلّينا نبسّطها بثلاث نقاط واضحة.", "scene": {"type": "steps", "items": ["نفهم الأساس", "نعرف الخيارات", "نختار الأنسب"]}},
        {"text": "أولاً نفهم الأساس قبل أي قرار.", "scene": {"type": "fact", "emoji": "🧠", "title": "افهم الأساس"}},
        {"text": "ثانياً نقارن الخيارات بهدوء وبدون تسرّع.", "scene": {"type": "compare", "left": {"emoji": "❌", "label": "تسرّع"}, "right": {"emoji": "✅", "label": "مقارنة"}}},
        {"text": "وثالثاً نختار حسب الحاجة مو حسب الكلام.", "scene": {"type": "list", "items": [{"text": "حسب حاجتك", "ok": True}, {"text": "حسب الإشاعة", "ok": False}]}},
        {"text": "وانتبه، المعلومة لازم تكون من مصدر موثوق.", "scene": {"type": "warning", "emoji": "⚠️", "title": "تأكد من المصدر"}},
    ]
    lines = base[: max(2, n - 1)] + [{"text": "إذا استفدت، تابعنا وشاركها ويّا غيرك.", "scene": {"type": "cta", "emoji": "👇", "title": "تابعنا", "sub": "للمزيد"}}]
    for ln in lines:
        ln["hot"] = []
    return {"title": idea[:60], "caption": idea, "lines": lines, "source": "local"}


def make_script(idea, kind="شرح مبسط", duration=30, voice="عراقي رجالي"):
    n = N_BY_DURATION.get(int(duration), 6)
    if not os.environ.get("GROQ_API_KEY"):
        return local_script(idea, kind, n)
    sys_prompt = SYS.format(dialect=DIALECT.get(voice, DIALECT["عراقي رجالي"]), kind=kind, n=n)
    last = None
    # الحصة المجانية لها حد بالدقيقة: إذا رجع 429 ننتقل لنموذج أخف بدل ما نوقف
    for model in dict.fromkeys(FALLBACK_MODELS):
        try:
            j = _clean(_groq([{"role": "system", "content": sys_prompt}, {"role": "user", "content": f"الفكرة: {idea}"}], model=model), n)
            if len(j["lines"]) >= max(3, n - 2):
                j["source"] = "llm"
                j["model"] = model
                return j
        except Exception as e:  # noqa
            last = e
    out = local_script(idea, kind, n)
    out["error"] = str(last) if last else "رد غير مكتمل من النموذج"
    return out
