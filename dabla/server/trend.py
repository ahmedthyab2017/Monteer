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

# كلمات صور مجرّبة ترجع صور حقيقية واضحة من مكتبات الصور الحرة. الكاتب يختار منها بس،
# لأن الكلمات الحرة رجّعت صور ما إلها علاقة (فاكهة، فئران مختبر، تماثيل).
PHOTO_WORDS = {
    "dental": ["dentist", "dental clinic", "dental chair", "toothbrush", "toothpaste", "smile", "woman smiling", "child smiling",
               "doctor", "salad", "water glass", "candy", "chocolate", "coffee", "soda", "milk", "vegetables", "family", "mirror", "clock"],
    "religious": ["mosque", "mosque interior", "minaret", "night sky", "stars", "crescent moon", "desert", "sand dunes", "sunrise", "sunset",
                  "clouds", "rain", "mountains", "ocean", "river", "forest", "lantern", "candle", "prayer beads", "dates fruit", "old book", "road"],
}
PHOTO_WORDS["general"] = sorted(set(PHOTO_WORDS["dental"] + PHOTO_WORDS["religious"] + ["city", "office", "laptop", "kitchen", "school", "books"]))
BAD_PHOTO = re.compile(r"\b(vintage|illustration|engraving|painting|drawing|poster|cartoon|diagram|chart|infographic|logo|sign|text|map|sculpture|statue|museum|mouse|mice|rat|x-ray|surgery|blood|building|exterior|facade|street|shop|store|billboard|banner|iphone|smartphone|lion|tiger|dog|cat|horse|shark|monkey|animal|wildlife|zoo|skull|halloween|zombie|vampire|wine|beer|alcohol|cocktail|whiskey|whisky|vodka|champagne|liquor|pub|bar|nightclub|party|bikini|swimsuit|lingerie|underwear|shirtless|kiss|beach|church|cathedral|cross|christmas|temple|buddha|cigarette|smoking)s?\b", re.I)
# عنوان مشهد يوصف المشهد بدل ما يقول الفكرة (مثل «سؤال جذاب») ما ينعرض
META_TITLE = re.compile(r"^\s*(سؤال|جذاب|خطاف|عنوان|نص قصير|فكرة|نصيحة|تحذير|معلومة|hook|title|\.\.\.)(\s+(جذاب|مهمة|مهم|قصير|سريعة))?\s*$|^\s*\.*\s*$", re.I)

KIND_RULES = {
    "dental": """- موضوع طب أسنان: معلومات صحيحة ومتفق عليها علمياً فقط. لا تشخيص، لا أسماء أدوية بجرعات، لا أسماء شركات أو منتجات، لا أسعار.
- إذا ذكرت أعراض أو مشكلة، انصح بمراجعة طبيب الأسنان بدون تخويف.
- لا تبالغ ولا تعد بنتائج.
- السؤال بأول جملة لازم جوابه الصحيح علمياً يكون واضح من الفيديو، ولا تطرح معلومة غلط حتى بصيغة سؤال.
- لا تنصح بوصفات بيتية للتبييض أو العلاج (بيكنج صودا، ليمون، فحم، خل، زيوت)، لأنها ممكن تضر المينا. التبييض والعلاج عند طبيب الأسنان.""",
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
- ممنوع تماماً الإحصائيات والنسب والأرقام مثل «ثلاثة من كل عشرة» أو «تسعين بالمية»، لأنها تحتاج مصدر.
- القناة لجمهور عربي محافظ: لا كحول ولا نبيذ ولا تدخين كشي عادي، ولا إيموجي مشروبات كحولية.
- اللغة: كل جملة كاملة وواضحة ومفهومة لو انسمعت لوحدها، بدون كلمة ناقصة (مثلاً «يزيلون التصبغات السطحية» مو «يزيلون السطحية»).
- كلام سليم وطبيعي مثل ما يحچي طبيب عراقي مع مراجعينه، بدون ترجمة حرفية ولا تراكيب ركيكة. الأعداد بصيغتها الصحيحة («ستة أشهر» مو «ست شهور»).
- استعمل الكلمة الصحيحة: «التبييض» (مو «تبيض»)، «تجنّب»، «الأطعمة الملوّنة»، «مينا الأسنان».
{rules}
- hot: كلمة أو كلمتين موجودة حرفياً بالجملة.
- img: صورة الخلفية لهذه الجملة. اختر حرفياً كلمة وحدة من هذه القائمة فقط: {words}. نوّع ولا تكرر نفس الكلمة لأكثر من جملتين.
- hashtags: 3 إلى 5 بالعربي، وآخرها #Shorts.
- scene لكل جملة واحد من الأنواع التالية، ونوّع ولا تكرر نفس النوع مرتين ورا بعض:
 {{"type":"hook","emoji":"🤔","title":"الفكرة نفسها بكلمات قليلة"}}
 {{"type":"icons","items":[{{"emoji":"☕","label":"كلمة"}}]}}   (2-4 عناصر)
 {{"type":"compare","left":{{"emoji":"❌","label":"..."}},"right":{{"emoji":"✅","label":"..."}}}}
 {{"type":"list","items":[{{"text":"...","ok":true}}]}}   (2-4 عناصر. ok=false فقط للشي الغلط أو اللي لازم نتجنبه. إذا القائمة أسباب أو نصائح فكلها ok=true)
 {{"type":"steps","items":["...","..."]}}   (2-4)
 {{"type":"warning","emoji":"⚠️","title":"..."}}
 {{"type":"fact","emoji":"💡","title":"..."}}
 {{"type":"cta","emoji":"👇","title":"...","sub":"..."}}
- title بأي مشهد هو المعنى نفسه من الجملة (مثل «ابتسامة أحلى؟» أو «القهوة تصبغ الأسنان»)، وممنوع يكون وصف للمشهد مثل «سؤال جذاب» أو «نصيحة» أو «عنوان».
- النصوص داخل المشاهد قصيرة جداً (1-4 كلمات للعناصر، حتى 6 كلمات للعناوين)، ولازم تتفق مع الجملة. اختر إيموجي يعبّر فعلاً عن المعنى."""

REVIEW = """أنت مراجع {who} دقيق. هذا سيناريو فيديو قصير بالـJSON. صحّح أي معلومة غلط أو مبالغة أو ناقصة بشكل يضلل،
وتأكد إن عناصر القوائم (ok) منطقية مع الجملة، وإن نص المشهد يتفق مع الجملة.
وصحّح اللغة: أي جملة ناقصة أو ركيكة أو كلمة مكتوبة غلط، خليها جملة كاملة سليمة بنفس اللهجة وبنفس المعنى.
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
    if isinstance(j, list):
        j = next((x for x in j if isinstance(x, dict)), {})
    why = [str(w)[:160] for w in (j.get("why") or []) if str(w).strip()][:4]
    return {k: str(j.get(k) or "")[:300] for k in ("idea", "format", "hook", "angle", "audience")} | {"why": why}


def write_script(analysis, topic, duration=45, voice="عراقي رجالي"):
    n = llm.N_BY_DURATION.get(int(duration), 8)
    kind = topic.get("kind") if topic.get("kind") in KIND_RULES else "general"
    sysmsg = SCRIPT.format(dialect=llm.DIALECT.get(voice, llm.DIALECT["عراقي رجالي"]), n=n, rules=KIND_RULES[kind],
                           words="، ".join(f'"{w}"' for w in PHOTO_WORDS[kind]))
    j, model = _first_json(None, [{"role": "system", "content": sysmsg},
                                  {"role": "user", "content": "التحليل: " + json.dumps(analysis, ensure_ascii=False) + f"\nالموضوع: {topic.get('name', '')}"}], .7)
    if isinstance(j, list):  # أحياناً النموذج يرجّع مصفوفة بدل كائن
        j = next((x for x in j if isinstance(x, dict)), {})
    # المراجعة الثانية: طبيب أسنان أو مراجع شرعي حسب الموضوع
    who = {"dental": "طبي (طبيب أسنان)", "religious": "شرعي معتدل"}.get(kind, "علمي")
    try:
        r, _ = _first_json(None, [{"role": "system", "content": REVIEW.format(who=who, rules=KIND_RULES[kind])},
                                  {"role": "user", "content": json.dumps(j, ensure_ascii=False)}], .2)
        if isinstance(r, list):
            r = next((x for x in r if isinstance(x, dict)), {})
        r["lines"] = [x for x in (r.get("lines") or []) if isinstance(x, dict)]
        if len(r.get("lines") or []) >= max(3, n - 2):
            for a, b in zip(r["lines"], [x for x in (j.get("lines") or []) if isinstance(x, dict)]):  # الصورة من الكاتب إذا المراجع حذفها
                if not a.get("img") and b.get("img"):
                    a["img"] = b["img"]
            j = r
    except Exception:  # noqa — المراجعة تحسين، مو شرط
        j["review"] = "ما تمت المراجعة الثانية"
    # بدون أرقام بالمشاهد (الإحصائيات ممنوعة) وبدون إيموجي داخل نص التعليق الصوتي
    j["lines"] = [x for x in (j.get("lines") or []) if isinstance(x, dict)]
    for ln in j["lines"]:
        if True:
            ln["text"] = EMOJI.sub("", str(ln.get("text", ""))).strip()
            if isinstance(ln.get("scene"), dict) and ln["scene"].get("type") == "number":
                ln["scene"] = {"type": "fact", "emoji": "💡", "title": ln["scene"].get("label") or ""}
            _clean_scene(ln)
            sc_ = ln.get("scene") if isinstance(ln.get("scene"), dict) else None
            if sc_ is not None and "title" in sc_ and META_TITLE.search(str(sc_.get("title") or "")):
                hot = [h for h in (ln.get("hot") or []) if isinstance(h, str) and h.strip()]
                sc_["title"] = hot[0] if hot else " ".join(ln["text"].split()[:4])
    out = llm._clean(j, n)
    imgs = [str(ln.get("img") or "").strip().lower() for ln in j["lines"]]
    allowed = PHOTO_WORDS[kind]
    for i, (ln, q) in enumerate(zip(out["lines"], imgs)):
        ln["img"] = q if q in allowed else allowed[i % len(allowed)]
    tags = [t if t.startswith("#") else "#" + t for t in (str(x).strip().replace(" ", "_") for x in (j.get("hashtags") or [])) if len(t) > 1][:5]
    if "#Shorts" not in tags:
        tags.append("#Shorts")
    out.update(title=str(j.get("title") or out["title"])[:90], description=str(j.get("description") or "")[:900], hashtags=tags,
               review=str(j.get("review") or "")[:300], model=model)
    if len(out["lines"]) < 3:
        raise RuntimeError("السيناريو طلع ناقص، أعد المحاولة")
    return out


HARAM = re.compile("[\U0001F377\U0001F37A\U0001F37B\U0001F942\U0001F378\U0001F379\U0001F943\U0001F37E]|نبيذ|خمر|خمور|بيرة|كحول|ويسكي|فودكا|شمبانيا")


def _clean_scene(ln):
    """نشيل أي عنصر مشهد بيه كحول (إيموجي أو كلمة)، ونشيله من نص الجملة."""
    sc = ln.get("scene")
    if not isinstance(sc, dict):
        return
    for key in ("items",):
        if isinstance(sc.get(key), list):
            sc[key] = [it for it in sc[key] if not HARAM.search(json.dumps(it, ensure_ascii=False))]
            if not sc[key]:
                ln["scene"] = {"type": "fact", "emoji": "💡", "title": " ".join(ln.get("text", "").split()[:4])}
                return
    for key in ("emoji", "title", "sub"):
        if isinstance(sc.get(key), str) and HARAM.search(sc[key]):
            sc[key] = "💡" if key == "emoji" else ""
    for side in ("left", "right"):
        if isinstance(sc.get(side), dict) and HARAM.search(json.dumps(sc[side], ensure_ascii=False)):
            ln["scene"] = {"type": "fact", "emoji": "💡", "title": " ".join(ln.get("text", "").split()[:4])}
            return


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")


def _get(url, timeout=30, limit=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(limit) if limit else r.read()


# كلمات احتياط تجيب نتائج نظيفة دائماً (جرّبناها)، حتى ما يبقى مشهد بلا صورة
FALLBACK_PHOTO = {"dental": ["dentist", "toothbrush", "smile"], "religious": ["night sky", "stars", "clouds"],
                  "general": ["smile", "night sky", "clouds"]}


def _saturation(path):
    """متوسط تشبّع الألوان (0-255). الصور الرمادية تطلع قريبة من الصفر."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", path, "-vf", "scale=200:-2,signalstats,metadata=print:key=lavfi.signalstats.SATAVG",
                            "-f", "null", "-"], capture_output=True, text=True, timeout=30)
        m = re.findall(r"SATAVG=([\d.]+)", r.stderr + r.stdout)
        return float(m[-1]) if m else 255.0
    except Exception:
        return 255.0


def find_photo(query, dest, used, kind):
    """صورة حقيقية حرة الاستعمال (CC0 أو ملكية عامة) لمشهد واحد. ترجع بياناتها أو None.
    نقبل الصورة بس إذا عنوانها أو وسومها فيها كلمة البحث، ومو رسم قديم أو صورة بيها كتابة."""
    if not query:
        return None
    res = []
    for src in ("stocksnap,rawpixel", "wikimedia"):  # صور الستوك النظيفة أول، وويكيميديا احتياط
        params = {"q": query, "license": "cc0,pdm", "source": src, "page_size": 20, "mature": "false"}
        try:
            res += json.loads(_get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(params))).get("results") or []
        except Exception:
            pass
    words = [w for w in query.lower().split() if len(w) > 2]
    for x in res:
        url, w, h = x.get("url") or "", x.get("width") or 0, x.get("height") or 0
        meta = ((x.get("title") or "") + " " + " ".join(t.get("name", "") for t in (x.get("tags") or []))).lower()
        if not url.startswith("https://") or x.get("id") in used or (w and w < 900) or (h and h < 700):
            continue
        if not all(wd in meta for wd in words) or BAD_PHOTO.search(meta):
            continue
        try:
            data = _get(url, timeout=40, limit=25 * 1024 * 1024)
            raw = dest + ".src"
            open(raw, "wb").write(data)
            # قص عمودي من الوسط مع حدّة خفيفة
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-frames:v", "1", "-vf",
                                "scale=1188:2112:force_original_aspect_ratio=increase,crop=1188:2112,unsharp=5:5:0.4", "-q:v", "3", dest])
            os.remove(raw)
            if r.returncode or not os.path.exists(dest):
                continue
            if _saturation(dest) < 9:  # صورة أبيض وأسود أو أرشيفية قديمة: ما تناسب فيديو حديث
                os.remove(dest)
                continue
            used.add(x.get("id"))
            return {"id": x.get("id"), "license": (x.get("license") or "").lower(), "version": x.get("license_version") or "", "creator": (x.get("creator") or "")[:60],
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
    for attempt in range(3):  # النموذج أحياناً يرجّع شكل غلط، نعيد بدل ما يفشل الفيديو
        try:
            sc = write_script(a, topic, project.get("duration", 45), project.get("voice", "عراقي رجالي"))
            break
        except Exception:
            if attempt == 2:
                raise
    job.set(stage="photos", pct=8, msg="أجيب صور حقيقية للمشاهد…", title=sc["title"], lines=sc["lines"], review=sc.get("review"))
    used, photos = set(), []
    for i, ln in enumerate(sc["lines"]):
        dest = os.path.join(job.dir, f"photo_{i}.jpg")
        p = None
        for q in [ln.get("img")] + [w for w in FALLBACK_PHOTO.get(topic.get("kind"), FALLBACK_PHOTO["general"]) if w != ln.get("img")]:
            p = find_photo(q, dest, used, topic.get("kind"))
            if p:
                break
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
