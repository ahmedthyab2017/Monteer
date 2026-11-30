"""دَبْلَة · وضع «من صوت أو فيديو»: نرفع تسجيلاً، نفرّغه بتوقيت كل كلمة، نقسّمه إلى بطاقات
نصية مصحّحة، ثم نرسم أنميشن على نفس الصوت الأصلي.
التفريغ: Groq Whisper (مجاني ضمن الحصة). التقسيم والتصحيح: نموذج لغوي على Groq، وإلا تقسيم آلي بسيط."""
import difflib, json, os, re, subprocess, time, urllib.error, uuid
from . import llm, tts

MAX_SEC = 6 * 60
THEMES = ("islamic", "medical", "edu", "dabla")
HALLU = re.compile(r"اشتركوا في القناة|اشترك في القناة|ترجمة نانسي|شكرا للمشاهدة|شكراً للمشاهدة|لا تنسوا الاشتراك|تفعيل الجرس")

SYS = """أنت محرر فيديو عربي دقيق. أمامك مقطع من تفريغ آلي لتسجيل صوتي، فيه أخطاء سمعية.
حوّله إلى بطاقات نصية تظهر على الشاشة بالتزامن مع الصوت. أرجع JSON فقط:
{"title":"عنوان قصير","caption":"كابشن للمنشور مع 3-5 هاشتاگات","theme":"islamic|medical|edu|dabla",
 "cards":[{"label":"عنوان صغير للبطاقة (1-4 كلمات)","kind":"quote|talk|list","count":"","lines":["سطر","سطر"]}]}
قواعد صارمة:
- غطِّ المقطع كاملاً بالترتيب. لا تتخطَّ أي جملة مفهومة. كل بطاقة 1-4 أسطر، وكل سطر 3-9 كلمات.
- صحّح فقط الكلمات التي أخطأ التفريغ في سماعها، وصحّح الإملاء. لا تضف كلاماً لم يُنطق، ولا تختصر، ولا تعيد الصياغة، ولا تكمل جملة مقطوعة.
- الآيات والأذكار والأحاديث: اكتب ما نطقه المتكلم بنصه الصحيح المعروف حرفياً (مثلاً «ومداد كلماته» لا «ومن ذا كلماته»)، ولا تستبدل ذكراً بذكر آخر. kind="quote" لها. الأقواس ﴿ ﴾ للآيات القرآنية فقط.
- عدد التكرار (ثلاث مرات، مئة مرة…) لا تكتبه داخل الأسطر؛ ضعه في count بالأرقام العربية مثل "٣ مرات".
- kind="list" عندما يعدّد المتكلم عناصر قصيرة متتالية (كل عنصر سطر، ويمكن أن ينتهي بـ " — ٣ مرات").
- kind="talk" لبقية الكلام.
- احذف الحشو والكلمات غير المفهومة.
- theme: islamic للديني، medical للصحي، edu للتعليمي والأطفال، dabla لغير ذلك."""
MODELS = ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def _ff(*a):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *a], capture_output=True)


def duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def prepare(src, d):
    """يستخرج الصوت من أي ملف صوت/فيديو."""
    wav = os.path.join(d, "audio.wav")
    r = _ff("-i", src, "-vn", "-ac", "1", "-ar", "48000", "-t", str(MAX_SEC), wav)
    if r.returncode or not os.path.exists(wav):
        raise RuntimeError("ما گدرت أستخرج الصوت من الملف")
    small = os.path.join(d, "asr.mp3")  # حد Groq 25MB
    _ff("-i", wav, "-ac", "1", "-ar", "16000", "-b:a", "40k", small)
    return wav, small, duration(wav)


def transcribe(path):
    bnd = uuid.uuid4().hex
    data = open(path, "rb").read()
    parts = []
    for k, v in (("model", "whisper-large-v3"), ("language", "ar"), ("response_format", "verbose_json"),
                 ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")):
        parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="file"; filename="a.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{bnd}--\r\n".encode())
    d = json.load(tts._http("https://api.groq.com/openai/v1/audio/transcriptions", b"".join(parts),
                            {"Authorization": "Bearer " + tts._key(), "Content-Type": f"multipart/form-data; boundary={bnd}"}, 180))
    words = [{"w": w["word"].strip(), "s": round(float(w["start"]), 2), "e": round(float(w["end"]), 2)} for w in d.get("words") or [] if w.get("word", "").strip()]
    segs = [{"text": s["text"].strip(), "s": float(s["start"]), "e": float(s["end"])} for s in d.get("segments") or []]
    # هلوسات Whisper المعروفة بنهاية التسجيلات أو بالسكوت
    bad = [sg for sg in segs if HALLU.search(sg["text"])]
    for sg in bad:
        words = [w for w in words if not (sg["s"] - .05 <= w["s"] <= sg["e"] + .05)]
    segs = [sg for sg in segs if sg not in bad]
    return d.get("text", ""), words, segs


def _fallback(words, segs):
    """بدون نموذج لغوي: كل مقطع من Whisper سطر، وكل سطرين بطاقة."""
    cards = []
    for i in range(0, len(segs), 2):
        lines = [{"text": s["text"], "s": round(s["s"], 2)} for s in segs[i:i + 2] if s["text"]]
        if lines:
            cards.append({"label": "", "kind": "talk", "count": "", "lines": lines})
    return cards


_AR = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})


def _norm(w):
    w = re.sub(r"[\u064B-\u0652\u0640\u0670]", "", w)
    w = re.sub(r"[^\w]", "", w).translate(_AR)
    return w[2:] if w.startswith("وال") and len(w) > 4 else w


def _llm_chunk(text):
    """qwen أدق بالتصحيح هنا؛ عند حد الدقيقة (429) ننتظر ونعيد بدل ما ننزل لنموذج أضعف."""
    last = None
    for model in MODELS:
        tries = 4 if model == MODELS[0] else 2
        for _ in range(tries):
            try:
                extra = {"max_completion_tokens": 5000}
                if "gpt-oss" in model:
                    extra["reasoning_effort"] = "medium"
                j = llm._groq([{"role": "system", "content": SYS}, {"role": "user", "content": text}], temperature=0.2, model=model, extra=extra)
                if j.get("cards"):
                    return j, model
            except urllib.error.HTTPError as e:
                last = e
                wait = 3.0
                if e.code == 429:
                    try:
                        wait = min(25.0, float(e.headers.get("retry-after") or 8) + 1)
                    except ValueError:
                        wait = 10.0
                time.sleep(wait)
            except Exception as e:  # noqa
                last = e
                time.sleep(3)
    raise RuntimeError(str(last) if last else "رد فارغ")


def _chunks(segs, size=40.0):
    out, cur = [], []
    for sg in segs:
        cur.append(sg)
        if sg["e"] - cur[0]["s"] >= size:
            out.append(cur)
            cur = []
    if cur:
        if out and cur[-1]["e"] - cur[0]["s"] < 12:
            out[-1] += cur
        else:
            out.append(cur)
    return out


def _align(cards, words):
    """يربط كل سطر مصحّح بتوقيت أول كلمة منطوقة له. السطر اللي ما ينطابق (اختلاق) ينحذف،
    والكلام المسموع اللي ما غطّته البطاقات يرجع كبطاقة بنص التفريغ للمراجعة."""
    toks, own, pos = [], [], []
    for ci, c in enumerate(cards):
        for li, ln in enumerate(c["lines"]):
            for wi, w in enumerate(ln["text"].split(" — ")[0].split()):
                n = _norm(w)
                if n:
                    toks.append(n)
                    own.append((ci, li))
                    pos.append(wi)
    wn = [_norm(w["w"]) for w in words]
    sm = difflib.SequenceMatcher(None, toks, wn, autojunk=False)
    hit, used, extra = {}, [False] * len(words), set()
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "delete":  # كلمات كتبها النموذج وما انقالت
            extra.update(range(i1, i2))
        if op in ("equal", "replace"):
            for k in range(i2 - i1):
                j = j1 + min(k, j2 - j1 - 1) if j2 > j1 else None
                if j is None:
                    continue
                hit.setdefault(own[i1 + k], []).append((j, op == "equal"))
                used[j] = True
    out = []
    for ci, c in enumerate(cards):
        lines = []
        for li, ln in enumerate(c["lines"]):
            h = hit.get((ci, li)) or []
            n = max(1, len(ln["text"].split(" — ")[0].split()))
            if not h or sum(1 for _, eq in h if eq) < max(1, round(n * .25)):
                continue
            j0 = min(j for j, _ in h)
            text = ln["text"]
            # نشيل الإضافات اللي بآخر السطر (كلمتين أو أكثر ما انقالت)
            mine = [k for k in range(len(own)) if own[k] == (ci, li)]
            tail = 0
            for k in reversed(mine):
                if k in extra:
                    tail += 1
                else:
                    break
            if tail >= 2 and " — " not in text:
                ws = text.split()
                cut = pos[mine[-tail]]
                if cut >= 2:
                    text = " ".join(ws[:cut])
            lines.append({"text": text, "s": words[j0]["s"]})
        if lines:
            out.append(dict(c, lines=lines))
    # فجوات مسموعة غير مغطاة
    i = 0
    while i < len(words):
        if used[i]:
            i += 1
            continue
        j = i
        while j < len(words) and not used[j]:
            j += 1
        if j - i >= 4 and words[j - 1]["e"] - words[i]["s"] > 2.0:
            out.append({"label": "", "kind": "talk", "count": "", "review": True, "gap": [i, j],
                        "lines": [{"text": " ".join(w["w"] for w in words[k:k + 8]), "s": words[k]["s"]} for k in range(i, j, 8)]})
        i = j
    out.sort(key=lambda c: c["lines"][0]["s"])
    for c in out:
        c["lines"].sort(key=lambda l: l["s"])
    return out


def _dedupe(cards):
    seen, out = set(), []
    for c in cards:
        k = tuple((l["text"], l["s"]) for l in c["lines"])
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def _clean_cards(j):
    cards = []
    for c in j.get("cards") or []:
        lines = []
        for ln in c.get("lines") or []:
            t = ln.get("text") if isinstance(ln, dict) else ln
            t = re.sub(r"\s+", " ", str(t or "")).strip()
            if t:
                lines.append({"text": t[:140]})
        if lines:
            kind = c.get("kind") if c.get("kind") in ("quote", "talk", "list") else "talk"
            cards.append({"label": str(c.get("label") or "")[:40], "kind": kind, "count": str(c.get("count") or "")[:20], "lines": lines[:6]})
    return cards


def plan(words, segs, progress=None):
    if not words:
        raise RuntimeError("ما سمعت كلام بالتسجيل")
    if not tts._key():
        return {"title": "", "caption": "", "theme": "dabla", "cards": _fallback(words, segs), "source": "local"}
    cards, meta, models, err = [], {}, set(), None
    chs = _chunks(segs) or [[{"text": " ".join(w["w"] for w in words)}]]
    for k, ch in enumerate(chs):
        if progress:
            progress(k + 1, len(chs))
        try:
            j, m = _llm_chunk(" ".join(sg["text"] for sg in ch))
            models.add(m)
            cards += _clean_cards(j)
            if not meta:
                meta = j
        except Exception as e:  # noqa
            err = str(e)
            cards += [{"label": "", "kind": "talk", "count": "", "lines": [{"text": sg["text"]}]} for sg in ch if sg["text"]]
    out = _align(cards, words)
    # تمريرة ثانية على المقاطع اللي النموذج تخطّاها
    fixed = []
    for c in out:
        if not c.get("review"):
            fixed.append(c)
            continue
        g0, g1 = c.pop("gap")
        sub = words[g0:g1]
        try:
            j, m = _llm_chunk(" ".join(w["w"] for w in sub))
            models.add(m)
            again = [x for x in _align(_clean_cards(j), sub) if not x.get("review")]
            for x in again:
                x.pop("gap", None)
        except Exception:  # noqa
            again = []
        if not again:
            c.pop("gap", None)
        fixed += again or [c]
    out, prev = [], None
    for c in _dedupe(sorted(fixed, key=lambda c: c["lines"][0]["s"])):
        if prev and c["lines"][-1]["s"] <= prev["lines"][-1]["s"]:
            continue  # بطاقة متداخلة داخل اللي قبلها (تكرار من التمريرة الثانية)
        out.append(c)
        prev = c
    if not out:
        out = _fallback(words, segs)
    th = meta.get("theme") if meta.get("theme") in THEMES else "dabla"
    return {"title": str(meta.get("title") or "")[:80], "caption": str(meta.get("caption") or ""), "theme": th, "cards": out,
            "source": "llm" if models else "local", "model": ", ".join(sorted(models)), "error": err}


def analyze(d, src, set_state):
    t0 = time.time()
    set_state(stage="audio", msg="أستخرج الصوت…")
    wav, small, dur = prepare(src, d)
    set_state(stage="asr", msg="أفرّغ الكلام بتوقيت كل كلمة…", duration=round(dur, 2))
    text, words, segs = transcribe(small)
    json.dump({"text": text, "words": words, "segments": segs}, open(os.path.join(d, "asr.json"), "w"), ensure_ascii=False)
    set_state(stage="plan", msg="أقسّم الكلام لبطاقات وأصحّح النص…")
    p = plan(words, segs, lambda k, n: set_state(msg=f"أصحّح النص وأقسّمه لبطاقات… ({k}/{n})"))
    end = min(dur, (words[-1]["e"] + 0.6) if words else dur)
    set_state(stage="ready", msg="جاهز للمراجعة", plan=p, words=[{"w": w["w"], "s": w["s"]} for w in words], end=round(end, 2), secs=round(time.time() - t0, 1))
    try:
        os.remove(src)
    except OSError:
        pass
