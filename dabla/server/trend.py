"""دَبْلَة · من الترند إلى فيديو أصلي.
القنّاص يرسل وصف فيديو منتشر (العنوان، الوصف، الأرقام، أبرز التعليقات). هنا:
1) نحلل ليش انتشر (Groq، مجاني).
2) نكتب سيناريو جديد بكلامنا وزاويتنا، ما ننقل جمل أو عنوان الفيديو الأصلي.
3) نراجع السيناريو مراجعة ثانية (طبية أو دينية) ونصحح الأخطاء.
4) نجيب لكل مشهد صورة حقيقية حرة الاستعمال من Openverse (CC0 / ملكية عامة / CC BY مع ذكر المصدر).
5) نرسله لخط الإنتاج العادي (صوت ElevenLabs، مشاهد، مؤثرات، MP4).
ما نستعمل أي مقطع أو صوت أو صورة من الفيديو الأصلي."""
import json, os, re, subprocess, urllib.parse, urllib.request
from . import llm

UA = {"User-Agent": "Monteer/1.0 (Dar Al-Ibdaa video studio)"}

KIND_RULES = {
    "dental": """- موضوع طب أسنان: معلومات صحيحة ومتفق عليها علمياً فقط. لا تشخيص، لا أسماء أدوية بجرعات، لا أسماء شركات أو منتجات، لا أسعار.
- إذا ذكرت أعراض أو مشكلة، انصح بمراجعة طبيب الأسنان بدون تخويف.
- لا تبالغ ولا تعد بنتائج.""",
    "religious": """- موضوع ديني: لا تكتب نص أي آية قرآنية أو حديث نبوي حرفياً أبداً (حتى ما يطلع خطأ بالنص)، تكلم عن المعنى بأسلوب «ربنا يذكّرنا…» أو «النبي ﷺ علّمنا…» فقط إذا المعنى مشهور وثابت.
- لا فتاوى ولا أحكام فقهية خلافية، لا طائفية، لا تكفير، لا قصص مكذوبة أو إسرائيليات. احترام كامل.
- خلي الكلام تذكير لطيف يرفع المعنويات ويقرّب للخير.""",
    "general": "- معلومات صحيحة فقط، بدون مبالغة ولا وعود ولا أرقام مخترعة.",
}

ANALYZE = """أنت محلل محتوى فيديوهات قصيرة. هذا فيديو منتشر على يوتيوب (بياناته بالأسفل).
حلّل ليش انتشر، بدون ما تنقل كلامه. أرجع JSON فقط:
{"idea":"فكرة الفيديو بجملة وحدة","format":"طريقة العرض (مثلاً: سؤال وجواب، قائمة نصائح، قصة، خرافة وتصحيحها)",
 "hook":"نوع الخطّاف بأول ثانيتين (وصف عام، مو نص منقول)","why":["سبب 1","سبب 2","سبب 3"],
 "angle":"زاوية جديدة نعمل بيها فيديو أصلي أحسن على نفس الفكرة","audience":"الجمهور"}
اكتب بالعربي البسيط. لا تخترع أرقام. استند للعنوان والوصف والأرقام والتعليقات فقط."""

SCRIPT = """أنت كاتب سيناريو محترف لفيديوهات شورتس عمودية بـ {dialect}.
عندك تحليل فيديو منتشر. اكتب فيديو أصلي جديد بالكامل على نفس الفكرة بالزاوية الجديدة: لا تنقل العنوان ولا أي جملة من الفيديو الأصلي.
أرجع JSON فقط بهذا الشكل:
{{"title":"عنوان يوتيوب جذاب أقل من 70 حرف","description":"وصف من سطرين أو ثلاثة يشرح الفائدة",
 "hashtags":["#وسم",...],"lines":[{{"text":"جملة التعليق الصوتي","hot":["كلمة مهمة من الجملة"],"img":"English stock photo search, 2-4 words","scene":{{...}}}}]}}
قواعد صارمة:
- عدد الجمل {n} بالضبط. كل جملة 7-15 كلمة وأقل من 160 حرف، فكرة وحدة، الأرقام تنكتب حروف، بدون رموز أو إيموجي داخل النص.
- الجملة الأولى خطّاف قوي بأول ثانيتين (سؤال يحيّر أو معلومة مفاجئة صحيحة). الأخيرة دعوة لطيفة للمتابعة أو التعليق.
{rules}
- hot: كلمة أو كلمتين موجودة حرفياً بالجملة.
- img: كلمات إنجليزية بسيطة لصورة حقيقية تعبّر عن الجملة (مثلاً "dentist checkup", "toothbrush", "mosque sunrise", "family dinner", "desert stars"). بدون أسماء أشخاص. للديني: مساجد، طبيعة، سماء، مصاحف مغلقة، أيدي تدعو، بدون وجوه.
- hashtags: 3 إلى 5 بالعربي، وآخرها #Shorts.
- scene لكل جملة واحد من الأنواع التالية، ونوّع ولا تكرر نفس النوع مرتين ورا بعض:
 {{"type":"hook","emoji":"🤔","title":"نص قصير"}}
 {{"type":"icons","items":[{{"emoji":"☕","label":"كلمة"}}]}}   (2-4 عناصر)
 {{"type":"number","value":3,"unit":"وحدة","label":"وصف"}}   (فقط إذا الرقم صحيح ومؤكد)
 {{"type":"compare","left":{{"emoji":"❌","label":"..."}},"right":{{"emoji":"✅","label":"..."}}}}
 {{"type":"list","items":[{{"text":"...","ok":true}}]}}   (2-4 عناصر. ok=false فقط للشي الغلط أو اللي لازم نتجنبه. إذا القائمة أسباب أو نصائح فكلها ok=true)
 {{"type":"steps","items":["...","..."]}}   (2-4)
 {{"type":"warning","emoji":"⚠️","title":"..."}}
 {{"type":"fact","emoji":"💡","title":"..."}}
 {{"type":"cta","emoji":"👇","title":"...","sub":"..."}}
- النصوص داخل المشاهد قصيرة جداً (1-4 كلمات للعناصر، حتى 6 كلمات للعناوين)، ولازم تتفق مع الجملة. اختر إيموجي يعبّر فعلاً عن المعنى."""

REVIEW = """أنت مراجع {who} دقيق. هذا سيناريو فيديو قصير بالـJSON. صحّح أي معلومة غلط أو مبالغة أو ناقصة بشكل يضلل،
وتأكد إن عناصر القوائم (ok) منطقية مع الجملة، وإن نص المشهد يتفق مع الجملة.
{rules}
لا تغيّر الشكل ولا عدد الجمل ولا الحقل img. خلي اللهجة نفسها. أرجع نفس JSON كامل بعد التصحيح، مع حقل إضافي
"review":"جملة وحدة بالعربي: شنو صححت (أو: ما احتاج تصحيح)"."""


def _first_json(model_fn, messages, temperature):
    last = None
    for model in dict.fromkeys(llm.FALLBACK_MODELS):
        try:
            return llm._groq(messages, temperature=temperature, model=model), model
        except Exception as e:  # noqa
            last = e
    raise RuntimeError(f"كاتب السيناريو ما رد: {last}")


def analyze(source, topic):
    src = {k: source.get(k) for k in ("title", "description", "channelTitle", "views", "likes", "comments", "durationSec", "publishedAt", "topComments")}
    src["description"] = str(src.get("description") or "")[:1200]
    j, _ = _first_json(None, [{"role": "system", "content": ANALYZE},
                              {"role": "user", "content": f"الموضوع: {topic.get('name', '')}\n" + json.dumps(src, ensure_ascii=False)}], .4)
    why = [str(w)[:160] for w in (j.get("why") or []) if str(w).strip()][:4]
    return {k: str(j.get(k) or "")[:300] for k in ("idea", "format", "hook", "angle", "audience")} | {"why": why}


def write_script(analysis, topic, duration=45, voice="عراقي رجالي"):
    n = llm.N_BY_DURATION.get(int(duration), 8)
    kind = topic.get("kind") if topic.get("kind") in KIND_RULES else "general"
    sysmsg = SCRIPT.format(dialect=llm.DIALECT.get(voice, llm.DIALECT["عراقي رجالي"]), n=n, rules=KIND_RULES[kind])
    j, model = _first_json(None, [{"role": "system", "content": sysmsg},
                                  {"role": "user", "content": "التحليل: " + json.dumps(analysis, ensure_ascii=False) + f"\nالموضوع: {topic.get('name', '')}"}], .7)
    # المراجعة الثانية: طبيب أسنان أو مراجع شرعي حسب الموضوع
    who = {"dental": "طبي (طبيب أسنان)", "religious": "شرعي معتدل"}.get(kind, "علمي")
    try:
        r, _ = _first_json(None, [{"role": "system", "content": REVIEW.format(who=who, rules=KIND_RULES[kind])},
                                  {"role": "user", "content": json.dumps(j, ensure_ascii=False)}], .2)
        if len(r.get("lines") or []) >= max(3, n - 2):
            for a, b in zip(r["lines"], j.get("lines") or []):  # الصورة من الكاتب إذا المراجع حذفها
                if not a.get("img") and b.get("img"):
                    a["img"] = b["img"]
            j = r
    except Exception:  # noqa — المراجعة تحسين، مو شرط
        j["review"] = "ما تمت المراجعة الثانية"
    out = llm._clean(j, n)
    imgs = [str((ln or {}).get("img") or "") for ln in (j.get("lines") or [])]
    for ln, q in zip(out["lines"], imgs):
        ln["img"] = re.sub(r"[^A-Za-z0-9 \-]", "", q)[:60].strip()
    tags = [t if t.startswith("#") else "#" + t for t in (str(x).strip().replace(" ", "_") for x in (j.get("hashtags") or [])) if len(t) > 1][:5]
    if "#Shorts" not in tags:
        tags.append("#Shorts")
    out.update(title=str(j.get("title") or out["title"])[:90], description=str(j.get("description") or "")[:900], hashtags=tags,
               review=str(j.get("review") or "")[:300], model=model)
    if len(out["lines"]) < 3:
        raise RuntimeError("السيناريو طلع ناقص، أعد المحاولة")
    return out


def _get(url, timeout=30, limit=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(limit) if limit else r.read()


def find_photo(query, dest, used, kind):
    """صورة حقيقية حرة الاستعمال لمشهد واحد. ترجع بيانات الترخيص أو None."""
    if not query:
        return None
    if kind == "religious":
        query = re.sub(r"\b(prophet|allah|god|jesus|muhammad)\b", "", query, flags=re.I).strip() or "mosque"
    params = {"q": query, "license": "cc0,pdm,by", "license_type": "commercial,modification", "page_size": 12, "mature": "false"}
    try:
        res = json.loads(_get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(params))).get("results") or []
    except Exception:
        return None
    for x in res:
        url, w, h = x.get("url") or "", x.get("width") or 0, x.get("height") or 0
        if not url.startswith("https://") or x.get("id") in used or (w and w < 700) or (h and h < 700):
            continue
        try:
            data = _get(url, timeout=40, limit=25 * 1024 * 1024)
            raw = dest + ".src"
            open(raw, "wb").write(data)
            # قص عمودي 1080×1920 من الوسط مع حدّة خفيفة
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-frames:v", "1", "-vf",
                                "scale=1188:2112:force_original_aspect_ratio=increase,crop=1188:2112,unsharp=5:5:0.4", "-q:v", "3", dest])
            os.remove(raw)
            if r.returncode or not os.path.exists(dest):
                continue
            used.add(x.get("id"))
            lic = (x.get("license") or "").lower()
            return {"id": x.get("id"), "license": lic, "version": x.get("license_version") or "", "creator": (x.get("creator") or "")[:60],
                    "provider": x.get("source") or x.get("provider") or "", "title": (x.get("title") or "")[:80], "page": x.get("foreign_landing_url") or ""}
        except Exception:
            continue
    return None


def credits_text(photos):
    lines = []
    for p in photos:
        if p and p["license"] == "by":
            who = p["creator"] or "مصوّر غير مذكور"
            lines.append(f"• {who} (CC BY {p['version']}) عبر {p['provider']}")
    return ("\n\nمصادر الصور:\n" + "\n".join(dict.fromkeys(lines))) if lines else ""


def produce_trend(job, project, opts, pipeline, tts):
    """تحليل ← سيناريو ← مراجعة ← صور ← إنتاج."""
    topic, source = project.get("topic") or {}, project.get("source") or {}
    job.set(stage="analyze", pct=2, msg="أحلل ليش انتشر الفيديو…")
    a = analyze(source, topic)
    job.set(analysis=a, stage="script", pct=5, msg="أكتب سيناريو جديد وأراجعه…")
    sc = write_script(a, topic, project.get("duration", 45), project.get("voice", "عراقي رجالي"))
    job.set(stage="photos", pct=8, msg="أجيب صور حقيقية للمشاهد…", title=sc["title"], lines=sc["lines"], review=sc.get("review"))
    used, photos = set(), []
    for i, ln in enumerate(sc["lines"]):
        p = find_photo(ln.get("img"), os.path.join(job.dir, f"photo_{i}.jpg"), used, topic.get("kind"))
        photos.append(p)
        if p:
            ln["photo"] = "file://" + os.path.join(job.dir, f"photo_{i}.jpg")
    desc = (sc["description"] + "\n\n" + " ".join(sc["hashtags"])).strip() + credits_text(photos)
    job.set(description=desc[:4800], caption=desc[:4800], photos=[p and {k: p[k] for k in ("license", "creator", "provider", "page")} for p in photos])
    eng = tts.engines()
    engine = "elevenlabs" if eng.get("elevenlabs", {}).get("ok") else next((k for k in ("chatterbox", "groq", "silent") if eng.get(k, {}).get("ok")), "silent")
    render_project = {"title": sc["title"], "style": "صور حقيقية", "lines": sc["lines"],
                      "handle": project.get("handle") or "", "brand": project.get("handle") or ""}
    pipeline.produce(job, render_project, {"engine": engine, "gender": "male", "sfx": True})
    if engine != "elevenlabs":
        job.set(fallback=engine)
