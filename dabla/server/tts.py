"""دَبْلَة · محركات الصوت + فحص الجودة + توقيت الكلمات.
المحركات:
  groq        — Orpheus Arabic (لهجة سعودية/خليجية) — رجالي: fahad/sultan/abdullah · نسائي: noura/lulwa/aisha
                مجاني ضمن الحصة المجانية لـ Groq (يحتاج قبول الشروط مرة وحدة من حساب Groq)؛ بالحساب المدفوع ≈ 0.04$ لكل 1000 حرف.
  chatterbox  — استنساخ صوت حقيقي من عينة (عراقي فعلي إذا العينة عراقية). MIT، مجاني، يحتاج ~5GB رام:
                إمّا TTS_URL (خدمة tts_worker.py على جهاز/خادم ثاني) أو TTS_LOCAL=1 بنفس الحاوية.
  elevenlabs  — ElevenLabs (eleven_multilingual_v2) بأصوات عراقية/عربية. الخطة المجانية ≈ 10 آلاف حرف بالشهر.
                يحتاج ELEVENLABS_API_KEY بإعدادات الاستضافة فقط (لا يُكتب بالكود). إذا خلص الرصيد أو المفتاح غلط
                ينتقل الإنتاج تلقائياً للمحرك المجاني التالي (استنساخ ← Orpheus ← بدون صوت).
  silent      — بدون تعليق صوتي (موسيقى مؤثرات + كابشن) بتوقيت تقديري.
"""
import base64, difflib, io, json, os, re, subprocess, threading, time, urllib.error, urllib.request, uuid, wave

SR = 48000
GROQ_VOICES = {"male": ["fahad", "sultan", "abdullah"], "female": ["noura", "lulwa", "aisha"]}
DATA = os.environ.get("DABLA_DATA", "/app/data")
VOICES_DIR = os.path.join(DATA, "voices")
_state = {"groq_tts": None, "groq_checked": 0, "el": None, "el_checked": 0}

# ElevenLabs: أصوات عراقية أولاً، وبعدها صوت جاهز (premade) يشتغل بكل الخطط ومنها المجانية.
# الأرقام مأخوذة من قائمة أصوات ElevenLabs. يمكن تغييرها بـ ELEVENLABS_VOICE_MALE / ELEVENLABS_VOICE_FEMALE.
EL_VOICES = {
    "male": [("YTHtiyF06gEdK0vQiiyd", "محمد البياتي · عراقي"), ("9FHjCdVXgA4tYxIYHTcZ", "سفيان · عراقي"),
             ("27t8HdkwF7812XrcB2Ua", "مؤمل العباس · عراقي"), ("JBFqnCBsd6RMkjVDRZzb", "George · احتياطي")],
    "female": [("mvheSqGjRoX5vNxBnjge", "زهراء نزار · عراقية"), ("M7ScG7ysSmXKnFTwvrS9", "نانوشة · عراقية"),
               ("EXAVITQu4vr4xnSDxMaL", "Sarah · احتياطي")],
}


class VoiceUnavailable(RuntimeError):
    """المحرك ما يگدر يكمل (رصيد خلص، مفتاح غلط، أو كل الأصوات مرفوضة) — نروح للمحرك الاحتياطي."""
_cb = {"model": None}
_lock = threading.Lock()


def _key():
    return os.environ.get("GROQ_API_KEY", "")


EL_KEY_FILE = os.path.join(DATA, "secrets", "elevenlabs.key")


def _el_key():
    """المفتاح المحفوظ من إعدادات التطبيق أولاً، وإلا متغير البيئة ELEVENLABS_API_KEY."""
    try:
        k = open(EL_KEY_FILE, encoding="utf-8").read().strip()
        if k:
            return k
    except OSError:
        pass
    return os.environ.get("ELEVENLABS_API_KEY", "").strip()


def el_key_source():
    if os.path.exists(EL_KEY_FILE):
        return "app"
    return "env" if os.environ.get("ELEVENLABS_API_KEY", "").strip() else None


def save_el_key(key):
    os.makedirs(os.path.dirname(EL_KEY_FILE), mode=0o700, exist_ok=True)
    tmp = EL_KEY_FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key.strip())
    os.replace(tmp, EL_KEY_FILE)
    _state.update(el=None, el_checked=0, el_bad={})


def clear_el_key():
    try:
        os.remove(EL_KEY_FILE)
    except OSError:
        pass
    _state.update(el=None, el_checked=0, el_bad={})


def _el_base():
    return os.environ.get("ELEVENLABS_BASE_URL", "https://api.elevenlabs.io").rstrip("/")


def _el_model():
    return os.environ.get("ELEVENLABS_MODEL", "eleven_multilingual_v2")


def el_voices(gender):
    v = list(EL_VOICES[gender])
    own = os.environ.get("ELEVENLABS_VOICE_" + gender.upper(), "").strip()
    if own:
        v.insert(0, (own, "صوتك المختار"))
    return v


def _http(url, data=None, headers=None, timeout=120):
    h = {"User-Agent": "dabla/1.0"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    return urllib.request.urlopen(req, timeout=timeout)


# ── التوفّر ─────────────────────────────────────────────
def groq_tts_status(force=False):
    """يفحص مرة كل 10 دقايق إذا نموذج الصوت مفعّل بحساب Groq."""
    if not _key():
        return "no_key"
    if not force and _state["groq_tts"] and time.time() - _state["groq_checked"] < 600:
        return _state["groq_tts"]
    try:
        body = json.dumps({"model": "canopylabs/orpheus-arabic-saudi", "input": "هلا", "voice": "fahad", "response_format": "wav"}).encode()
        _http("https://api.groq.com/openai/v1/audio/speech", body, {"Authorization": "Bearer " + _key(), "Content-Type": "application/json"}, 30).read()
        st = "ok"
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")
        st = "terms" if "terms" in msg else ("rate" if e.code == 429 else "error")
    except Exception:
        st = "error"
    _state.update(groq_tts=st, groq_checked=time.time())
    return st


def elevenlabs_status(force=False, key=None):
    """no_key / ok / quota (الرصيد خلص) / bad_key / error — يُفحص مرة كل 10 دقايق بدون صرف أي رصيد.
    key: لفحص مفتاح جديد قبل حفظه (ما يغيّر الحالة المخزنة)."""
    k = key or _el_key()
    if not k:
        return {"status": "no_key"}
    if key is None and not force and _state["el"] and time.time() - _state["el_checked"] < 600:
        return _state["el"]
    st = {"status": "ok"}
    try:
        d = json.load(_http(_el_base() + "/v1/user/subscription", None, {"xi-api-key": k}, 20))
        used, lim = d.get("character_count"), d.get("character_limit")
        if isinstance(used, int) and isinstance(lim, int):
            st.update(left=max(0, lim - used), limit=lim, tier=d.get("tier"))
            if lim - used < 50:
                st["status"] = "quota"
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        if e.code == 401 and "missing_permissions" in body:
            st = {"status": "ok"}  # المفتاح شغّال بس ما عنده صلاحية قراءة الرصيد — نكمل عادي
        elif e.code == 401:
            st = {"status": "bad_key"}
        else:
            st = {"status": "error"}
    except Exception:
        st = {"status": "error"}
    if key is None:
        _state.update(el=st, el_checked=time.time())
    return st


def voice_sample(slot):
    p = os.path.join(VOICES_DIR, f"{slot}.wav")
    if os.path.exists(p):
        return p
    b64 = os.environ.get(f"VOICE_{slot.upper()}_B64", "")
    enc = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "voices", f"{slot}.ogg.enc")
    data = base64.b64decode(b64) if b64 else None
    if data is None and os.environ.get("VOICE_KEY") and os.path.exists(enc):
        # عينة مشفّرة بالمستودع العام؛ المفتاح بمتغير بيئة فقط — بدون المفتاح الملف ما يفيد أحد
        blob = open(enc, "rb").read()
        nonce, body = blob[:16], blob[16:]
        import hashlib
        k = (os.environ["VOICE_KEY"] + nonce.hex()).encode()
        stream = b"".join(hashlib.sha256(k + c.to_bytes(8, "big")).digest() for c in range(len(body) // 32 + 1))
        data = bytes(a ^ b for a, b in zip(body, stream))
    if data:
        os.makedirs(VOICES_DIR, exist_ok=True)
        raw = os.path.join(VOICES_DIR, f"{slot}.src")
        open(raw, "wb").write(data)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-ac", "1", "-ar", "24000", p], check=True)
        return p
    return None


def chatterbox_mode():
    if os.environ.get("TTS_URL"):
        return "remote"
    if os.environ.get("TTS_LOCAL") == "1":
        return "local"
    return None


def worker_status():
    """حالة خادم الصوت البعيد: ok / loading / down (تُخزَّن 30 ثانية)."""
    if chatterbox_mode() != "remote":
        return None
    if time.time() - _state.get("w_checked", 0) < 30:
        return _state.get("w")
    try:
        d = json.load(_http(os.environ["TTS_URL"].rstrip("/") + "/", timeout=6))
        st = "ok" if d.get("loaded") else "loading"
    except Exception:
        st = "down"
    _state.update(w=st, w_checked=time.time())
    return st


def engines():
    g = groq_tts_status()
    cb = chatterbox_mode()
    ws = worker_status()
    el = elevenlabs_status()
    return {
        "elevenlabs": {"ok": el["status"] == "ok", "status": el["status"], "left": el.get("left"), "limit": el.get("limit"),
                       "label": "ElevenLabs (أصوات عراقية)", "cost": "مجاني ضمن خطة ElevenLabs المجانية (≈ 10 آلاف حرف بالشهر)",
                       "voices": {g_: [{"id": i, "name": n} for i, n in el_voices(g_)] for g_ in ("male", "female")}},
        "groq": {"ok": g == "ok", "status": g, "label": "Orpheus عربي (لهجة خليجية)", "cost": "مجاني ضمن حصة Groq المجانية",
                 "voices": {"male": GROQ_VOICES["male"], "female": GROQ_VOICES["female"]}},
        "chatterbox": {"ok": bool(cb) and ws != "down" and any(voice_sample(s) for s in ("male", "female")), "mode": cb, "worker": ws,
                       "samples": {s: bool(voice_sample(s)) for s in ("male", "female")},
                       "label": "استنساخ صوت (عراقي حقيقي من عينة)", "cost": "مجاني (مفتوح المصدر MIT)"},
        "silent": {"ok": True, "label": "بدون تعليق صوتي", "cost": "مجاني"},
    }


# ── أدوات صوت ────────────────────────────────────────────
def to_wav48(src_bytes_or_path, out, trim_start=True):
    """يحوّل لأي صيغة → WAV 48k أحادي، ويقص الصمت من البداية (اختياري) والنهاية."""
    inp = src_bytes_or_path if isinstance(src_bytes_or_path, str) else "pipe:0"
    af = "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse"
    if trim_start:
        af = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04," + af
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", inp, "-af", af, "-ac", "1", "-ar", str(SR), out],
                   input=None if isinstance(src_bytes_or_path, str) else src_bytes_or_path, check=True)
    with wave.open(out) as w:
        return w.getnframes() / w.getframerate()


def silence(out, dur):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", f"{dur:.3f}", out], check=True)
    return dur


def _norm(s):
    s = re.sub(r"[ً-ْـ]", "", s)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي"), ("ؤ", "و"), ("ئ", "ي"), ("چ", "ج"), ("گ", "ك")):
        s = s.replace(a, b)
    return re.findall(r"\w+", s)


def transcribe(path):
    """Groq Whisper مع توقيت كل كلمة. يرجع (النص، الكلمات) أو (None، None)."""
    if not _key():
        return None, None
    bnd = uuid.uuid4().hex
    data = open(path, "rb").read()
    parts = []
    for k, v in (("model", "whisper-large-v3-turbo"), ("language", "ar"), ("response_format", "verbose_json"), ("timestamp_granularities[]", "word")):
        parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{bnd}--\r\n".encode())
    try:
        d = json.load(_http("https://api.groq.com/openai/v1/audio/transcriptions", b"".join(parts),
                            {"Authorization": "Bearer " + _key(), "Content-Type": f"multipart/form-data; boundary={bnd}"}, 120))
        return d.get("text", ""), d.get("words") or []
    except Exception:
        return None, None


def align(text, words, dur):
    """توقيت لكل كلمة من النص الأصلي: من Whisper إن وجد، وإلا توزيع حسب طول الكلمة."""
    toks = text.split()
    t = [None] * len(toks)
    if words:
        a = [("".join(_norm(x)) or x) for x in toks]
        b = [("".join(_norm(w.get("word", ""))) or "_") for w in words]
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for k in range(i2 - i1):
                    t[i1 + k] = (words[j1 + k]["start"], words[j1 + k]["end"])
            elif op == "replace" and i2 > i1 and j2 > j1:
                s0, e0 = words[j1]["start"], words[j2 - 1]["end"]
                for k in range(i2 - i1):
                    t[i1 + k] = (s0 + (e0 - s0) * k / (i2 - i1), s0 + (e0 - s0) * (k + 1) / (i2 - i1))
    if not any(t):
        L = [len(x) + 1 for x in toks]
        tot = sum(L)
        acc = 0.0
        for i, l in enumerate(L):
            t[i] = (dur * acc / tot, dur * (acc + l) / tot)
            acc += l
    for i in range(len(t)):
        if t[i] is None:
            p = next((t[j][1] for j in range(i - 1, -1, -1) if t[j]), 0.0)
            q = next((t[j][0] for j in range(i + 1, len(t)) if t[j]), min(dur, p + .3))
            t[i] = (p, max(p + .05, q))
    return [{"s": round(s, 3), "e": round(e, 3)} for s, e in t]


# ── اللفظ ────────────────────────────────────────────────
# كلمات يقراها ElevenLabs غلط بدون تشكيل (مثلاً «تبييض» تطلع «تبيض»). نشكّلها بنص الصوت بس؛
# الكابشن يبقى بدون تشكيل. نفس عدد الكلمات، فتوقيت الكلمات يبقى مضبوط.
SAY_FIX = [
    (r"تبييض", "تَبْيِيض"), (r"تجن+ّ?ب", "تَجَنَّب"), (r"أطعمة", "أَطْعِمَة"), (r"ملونة", "مُلَوَّنَة"), (r"ملون", "مُلَوَّن"),
    (r"فرشاة", "فُرْشَاة"), (r"المينا\b", "المِينَا"), (r"مينا\b", "مِينَا"), (r"تصب+ّ?غات", "تَصَبُّغَات"), (r"تصب+ّ?غ", "تَصَبُّغ"),
    (r"تسوس", "تَسَوُّس"), (r"اللثة", "اللِّثَة"), (r"لثة", "لِثَة"), (r"تقويم", "تَقْوِيم"), (r"حشوة", "حَشْوَة"), (r"حشوات", "حَشْوَات"),
    (r"زراعة", "زِرَاعَة"), (r"ضرس", "ضِرْس"), (r"أضراس", "أَضْرَاس"), (r"خيط", "خَيْط"), (r"السجائر", "السَّجَائِر"),
    (r"أشهر", "أَشْهُر"), (r"شهور", "شُهُور"), (r"حساسية", "حَسَّاسِيَّة"), (r"نزيف", "نَزِيف"), (r"العصب", "العَصَب"),
    (r"ﷺ", "صَلَّى اللهُ عَلَيْهِ وَسَلَّم"), (r"رضي الله عنه", "رَضِيَ اللهُ عَنْه"), (r"سبحانه", "سُبْحَانَه"),
]
_SAY_RE = [(re.compile(a), b) for a, b in SAY_FIX]


def speakable(text):
    """نص الصوت: نفس الجملة مع تشكيل الكلمات اللي ينقرا لفظها غلط."""
    out = []
    for w in text.split():
        for rx, rep in _SAY_RE:
            if rx.search(w):
                w = rx.sub(rep, w, count=1)
                break
        out.append(w)
    return " ".join(out)


def say_text(ln):
    """الحقل say (إذا موجود ومطابق للجملة بعد حذف التشكيل) وإلا تشكيل تلقائي."""
    text = ln["text"]
    say = str(ln.get("say") or "").strip()
    if say and _norm(say) == _norm(text):
        return say
    return speakable(text)


# ── المحركات ─────────────────────────────────────────────
def _groq_tts(text, voice):
    body = json.dumps({"model": "canopylabs/orpheus-arabic-saudi", "input": text[:199], "voice": voice, "response_format": "wav"}).encode()
    for attempt in range(4):
        try:
            return _http("https://api.groq.com/openai/v1/audio/speech", body, {"Authorization": "Bearer " + _key(), "Content-Type": "application/json"}, 90).read()
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(float(e.headers.get("retry-after") or 8))
                continue
            raise RuntimeError("Groq TTS: " + e.read().decode("utf-8", "ignore")[:200])


def _el_words(al):
    """توقيت الحروف من ElevenLabs → كلمات بنفس شكل Whisper [{word,start,end}]."""
    if not al:
        return None
    ch, st, en = al.get("characters") or [], al.get("character_start_times_seconds") or [], al.get("character_end_times_seconds") or []
    words, cur = [], None
    for c, s0, e0 in zip(ch, st, en):
        if c.isspace():
            if cur:
                words.append(cur)
            cur = None
        elif cur is None:
            cur = {"word": c, "start": s0, "end": e0}
        else:
            cur["word"] += c
            cur["end"] = e0
    if cur:
        words.append(cur)
    return words or None


def _elevenlabs(text, gender, voice_id=None):
    """يرجع (صوت mp3، كلمات بتوقيتها). يجرب الصوت المختار ثم البقية؛ يرمي VoiceUnavailable إذا ماكو طريق."""
    if not _el_key():
        raise VoiceUnavailable("ما أكو مفتاح ElevenLabs")
    ids = [i for i, _ in el_voices(gender)]
    if voice_id:
        ids = [voice_id] + [i for i in ids if i != voice_id]
    bad = _state.setdefault("el_bad", {})  # أصوات رفضتها الخطة الحالية: ما نعيد تجربتها ساعة
    ids = [i for i in ids if time.time() - bad.get(i, 0) > 3600] or ids
    body = json.dumps({"text": text, "model_id": _el_model(), "language_code": "ar",
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": True}}).encode()
    last = ""
    for vid in ids:
        for attempt in range(3):
            try:
                url = f"{_el_base()}/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
                d = json.load(_http(url, body, {"xi-api-key": _el_key(), "Content-Type": "application/json"}, 120))
                return base64.b64decode(d["audio_base64"]), _el_words(d.get("alignment"))
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "ignore")
                last = f"{e.code} {msg[:160]}"
                if e.code == 429 and attempt < 2:  # ضغط مؤقت: ننتظر ونعيد
                    time.sleep(float(e.headers.get("retry-after") or 5))
                    continue
                if "quota_exceeded" in msg or e.code == 401:
                    _state.update(el={"status": "quota" if "quota" in msg else "bad_key"}, el_checked=time.time())
                    raise VoiceUnavailable("ElevenLabs: " + ("خلص الرصيد الشهري" if "quota" in msg else "المفتاح مرفوض"))
                bad[vid] = time.time()
                break  # هذا الصوت مرفوض بهذه الخطة (مثلاً صوت من المكتبة بالخطة المجانية) — نجرب الصوت التالي
    raise VoiceUnavailable("ElevenLabs رفض كل الأصوات: " + last)


def _chatterbox(text, slot, seed):
    ref = voice_sample(slot)
    if not ref:
        raise RuntimeError("ما أكو عينة صوت " + ("رجالي" if slot == "male" else "نسائي") + " — ارفع عينة من الإعدادات")
    if chatterbox_mode() == "remote":
        base = os.environ["TTS_URL"].rstrip("/")
        hk = {"X-Key": os.environ.get("TTS_KEY", "")}
        body = json.dumps({"text": text, "seed": seed, "ref_b64": base64.b64encode(open(ref, "rb").read()).decode()}).encode()
        jid = json.load(_http(base + "/tts", body, dict(hk, **{"Content-Type": "application/json"}), 120))["id"]
        t0 = time.time()
        while time.time() - t0 < 900:  # مهمة على الخادم البعيد: نسأل كل 3 ثواني، ونتحمّل بطء الرد وقت التوليد
            time.sleep(3)
            try:
                r = _http(base + "/tts/" + jid, None, hk, 60)
            except urllib.error.HTTPError:
                raise
            except Exception:
                continue
            if r.status == 200:
                return r.read()
        raise RuntimeError("خادم الصوت تأخر أكثر من 15 دقيقة على جملة وحدة")
    import torch, torchaudio as ta  # noqa
    with _lock:
        if _cb["model"] is None:
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS
            torch.set_num_threads(max(1, (os.cpu_count() or 2)))
            _cb["model"] = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
        m = _cb["model"]
        torch.manual_seed(seed)
        w = m.generate(text, language_id="ar", audio_prompt_path=ref, exaggeration=0.45, cfg_weight=0.5, temperature=0.75)
        buf = io.BytesIO()
        ta.save(buf, w, m.sr, format="wav")
        return buf.getvalue()


def synth_lines(lines, engine, gender, voice_name, workdir, progress=lambda p, m: None):
    """يولّد كل جملة بملف، يفحصها، ويرجع [{file, dur, words, score}]."""
    out = []
    n = len(lines)
    for i, ln in enumerate(lines):
        text = ln["text"]
        f = os.path.join(workdir, f"vo_{i:02d}.wav")
        if engine == "silent":
            dur = silence(f, max(1.6, len(text.split()) / 2.6))
            out.append({"file": f, "dur": dur, "words": align(text, None, dur), "score": None})
            progress(i + 1, n)
            continue
        if engine == "elevenlabs":
            # جملة وحدة بدون إعادة توليد — حتى ما نصرف الرصيد المجاني مرتين
            say = say_text(ln)
            raw, words = _elevenlabs(say, gender, voice_name)
            dur = to_wav48(raw, f, trim_start=False)
            # فحص اللفظ مجاناً (Groq Whisper): نسمع الجملة ونقارنها بالنص
            heard, hw = transcribe(f)
            score = difflib.SequenceMatcher(None, _norm(text), _norm(heard)).ratio() if heard is not None else None
            if score is not None and score < 0.6:
                # لفظ خربان فعلاً: نعيدها مرة وحدة بس، بتشكيل كامل للكلمات المعروفة
                raw2, words2 = _elevenlabs(speakable(say), gender, voice_name)
                f2 = f + ".2.wav"
                dur2 = to_wav48(raw2, f2, trim_start=False)
                heard2, hw2 = transcribe(f2)
                s2 = difflib.SequenceMatcher(None, _norm(text), _norm(heard2)).ratio() if heard2 is not None else 0
                if s2 > score:
                    os.replace(f2, f)
                    raw, words, dur, heard, hw, score = raw2, words2, dur2, heard2, hw2, s2
            out.append({"file": f, "dur": dur, "words": align(text, words or hw, dur), "score": score, "heard": heard})
            progress(i + 1, n)
            continue
        slow = engine == "chatterbox" and chatterbox_mode() == "remote"
        tries = 3 if engine == "chatterbox" else 2
        best = None
        for att in range(tries):
            raw = _groq_tts(text, voice_name) if engine == "groq" else _chatterbox(text, gender, 100 + 17 * att + i)
            tmp = f + f".{att}.wav"
            dur = to_wav48(raw, tmp)
            heard, words = transcribe(tmp)
            score = difflib.SequenceMatcher(None, _norm(text), _norm(heard)).ratio() if heard is not None else None
            cand = {"file": tmp, "dur": dur, "words": align(text, words, dur), "score": score}
            if best is None or (score or 0) > (best["score"] or 0):
                best = cand
            # على خادم بطيء نعيد الجملة فقط إذا النطق خربان فعلاً (أقل من 60٪) حتى ما يطول الانتظار
            if score is None or score >= (0.6 if slow else 0.82):
                break
        os.replace(best["file"], f)
        best["file"] = f
        out.append(best)
        progress(i + 1, n)
    return out
