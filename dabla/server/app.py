"""دَبْلَة · الخادم (FastAPI): السيناريو، الصوت، الإنتاج، الملفات."""
import json, os, queue, re, shutil, subprocess, threading, time, traceback, uuid
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import hmac
from . import llm, media, pipeline, seal, trend, tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("DABLA_DATA", os.path.join(ROOT, "data"))
os.environ["DABLA_DATA"] = DATA
JOBS = os.path.join(DATA, "jobs")
UPL = os.path.join(DATA, "uploads")
MEDIA = os.path.join(DATA, "media")
for d in (JOBS, UPL, MEDIA, os.path.join(DATA, "voices")):
    os.makedirs(d, exist_ok=True)
PASSWORD = os.environ.get("DABLA_PASSWORD", "")
# مفتاح ربط القنّاص (خادم لخادم). منفصل عن كلمة مرور التطبيق حتى يتغيّر واحد بدون الثاني.
LINK_KEY = os.environ.get("MONTEER_LINK_KEY", "")
TREND_KEEP_DAYS = float(os.environ.get("DABLA_TREND_KEEP_DAYS", "10"))
KEEP_DAYS = float(os.environ.get("DABLA_KEEP_DAYS", "3"))

app = FastAPI(title="Dabla")


@app.middleware("http")
async def auth(request: Request, call_next):
    p = request.url.path
    if p.startswith("/dabla/"):        # مركّبة داخل مونتير على /dabla
        p = p[len("/dabla"):]
    if PASSWORD and p.startswith("/api/") and p not in ("/api/ping",):
        k = request.headers.get("x-key") or request.query_params.get("k")
        lk = request.headers.get("x-link-key") or ""
        linked = bool(LINK_KEY) and len(LINK_KEY) >= 24 and hmac.compare_digest(lk.encode(), LINK_KEY.encode())
        if k != PASSWORD and not linked:
            return JSONResponse({"error": "كلمة السر غير صحيحة"}, status_code=401)
    return await call_next(request)


class Job:
    def __init__(self, jid):
        self.id = jid
        self.dir = os.path.join(JOBS, jid)
        self.f = os.path.join(self.dir, "job.json")

    def get(self):
        try:
            return json.load(open(self.f, encoding="utf-8"))
        except Exception:
            return None

    def set(self, **kw):
        d = self.get() or {"id": self.id}
        d.update(kw, updated=time.time())
        tmp = self.f + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, self.f)


Q = queue.Queue()


def worker():
    while True:
        jid, project, opts = Q.get()
        try:
            job = Job(jid)
            if not os.path.isdir(job.dir):  # انحذف قبل ما يبدأ
                continue
            try:
                job.set(stage="start", pct=2, msg="بدأ الإنتاج…", started=time.time())
                if project.get("mode") == "media":
                    pipeline.produce_media(job, project, opts)
                elif project.get("mode") == "trend":
                    trend.produce_trend(job, project, opts, pipeline, tts)
                else:
                    pipeline.produce(job, project, opts)
            except Exception as e:
                traceback.print_exc()
                if os.path.isdir(job.dir):
                    job.set(stage="error", msg=str(e)[:700])
            finally:
                for f in (os.listdir(job.dir) if os.path.isdir(job.dir) else []):  # تنظيف الملفات الوسيطة الكبيرة
                    if f.startswith(("vo_", "video.mp4", "sfx.raw")):
                        try:
                            os.remove(os.path.join(job.dir, f))
                        except OSError:
                            pass
        except Exception:  # العامل ما لازم يموت أبداً
            traceback.print_exc()


def cleaner():
    while True:
        cut = time.time() - KEEP_DAYS * 86400
        for d in [os.path.join(JOBS, x) for x in os.listdir(JOBS)] + [os.path.join(MEDIA, x) for x in os.listdir(MEDIA)]:
            p = d
            c = cut
            if os.path.exists(os.path.join(p, "trend")):  # فيديوهات القنّاص تنتظر مراجعة صاحبها
                c = time.time() - TREND_KEEP_DAYS * 86400
            if os.path.isdir(p) and os.path.getmtime(p) < c:
                shutil.rmtree(p, ignore_errors=True)
        time.sleep(3600)


threading.Thread(target=worker, daemon=True).start()
threading.Thread(target=cleaner, daemon=True).start()


@app.get("/api/ping")
def ping():
    return {"ok": True, "auth": bool(PASSWORD)}


@app.get("/api/config")
def config():
    return {"llm": bool(os.environ.get("GROQ_API_KEY")), "llm_cost": "مجاني ضمن حصة Groq المجانية", "engines": tts.engines()}


# ── إعداد مفتاح ElevenLabs من داخل التطبيق (المفتاح ما يرجع للمتصفح أبداً بعد الحفظ) ──
def _el_info(force=False):
    st = tts.elevenlabs_status(force=force)
    k = tts._el_key()
    return {"source": tts.el_key_source(), "last4": k[-4:] if len(k) >= 12 else "", "status": st["status"],
            "left": st.get("left"), "limit": st.get("limit")}


@app.get("/api/settings/elevenlabs")
def el_get():
    return _el_info()


@app.post("/api/settings/elevenlabs")
async def el_save(req: Request):
    key = ((await req.json()) or {}).get("key", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", key):
        raise HTTPException(400, "هذا ما يشبه مفتاح ElevenLabs — انسخه كامل من صفحة API Keys")
    st = tts.elevenlabs_status(key=key)
    if st["status"] == "bad_key":
        raise HTTPException(400, "ElevenLabs رفض هذا المفتاح — تأكد إنك نسخته كامل")
    tts.save_el_key(key)
    # نسخة مشفّرة يحتفظ بها جهازك: إذا انمسح قرص الخادم بعد نشر جديد، التطبيق يرجّع المفتاح وحده
    return dict(_el_info(force=True), sealed=seal.seal(key))


@app.post("/api/settings/elevenlabs/restore")
async def el_restore(req: Request):
    if tts.el_key_source() == "app":
        return dict(_el_info(), restored=False)
    key = seal.unseal(((await req.json()) or {}).get("sealed", ""))
    if not key or not re.fullmatch(r"[A-Za-z0-9_\-]{20,200}", key):
        return dict(_el_info(), restored=False, invalid=True)
    tts.save_el_key(key)
    return dict(_el_info(force=True), restored=True)


@app.get("/api/settings/elevenlabs/sealed")
def el_sealed():
    """نسخة مشفّرة من المفتاح يحتفظ بيها القنّاص (ما يگدر يفتحها) ويرجّعها بعد كل نشر جديد لمونتير."""
    k = tts._el_key()
    return {"sealed": seal.seal(k) if k else None}


@app.post("/api/settings/elevenlabs/test")
def el_test():
    return _el_info(force=True)


@app.delete("/api/settings/elevenlabs")
def el_delete():
    tts.clear_el_key()
    return _el_info(force=True)


@app.post("/api/script")
async def script(req: Request):
    b = await req.json()
    idea = (b.get("idea") or "").strip()
    if not idea:
        raise HTTPException(400, "اكتب الفكرة")
    return llm.make_script(idea, b.get("kind", "شرح مبسط"), int(b.get("duration", 30)), b.get("voice", "عراقي رجالي"))


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(400, "الخلفية لازم تكون صورة")
    uid = uuid.uuid4().hex[:12]
    raw = os.path.join(UPL, uid + ".src")
    with open(raw, "wb") as o:
        shutil.copyfileobj(file.file, o)
    out = os.path.join(UPL, uid + ".jpg")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-vf", "scale='min(1440,iw)':-2", "-q:v", "3", out])
    os.remove(raw)
    if r.returncode:
        raise HTTPException(400, "ما گدرت أقرا الصورة")
    return {"id": uid}


@app.post("/api/voice-sample")
async def voice_sample(slot: str = Form(...), consent: str = Form(""), file: UploadFile = File(...)):
    if slot not in ("male", "female"):
        raise HTTPException(400, "slot")
    if consent != "yes":
        raise HTTPException(400, "لازم تأكيد إن صاحب الصوت موافق")
    raw = os.path.join(DATA, "voices", slot + ".upload")
    with open(raw, "wb") as o:
        shutil.copyfileobj(file.file, o)
    out = os.path.join(DATA, "voices", slot + ".wav")
    # 12 ثانية من الكلام الصافي تكفي للاستنساخ
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "highpass=f=70,silenceremove=start_periods=1:start_threshold=-40dB",
                        "-t", "14", "-ac", "1", "-ar", "24000", out])
    os.remove(raw)
    if r.returncode:
        raise HTTPException(400, "ما گدرت أقرا الملف الصوتي")
    return {"ok": True}


@app.post("/api/render")
async def render(req: Request):
    b = await req.json()
    project = b.get("project") or {}
    lines = [ln for ln in project.get("lines", []) if (ln.get("text") or "").strip()]
    if not lines:
        raise HTTPException(400, "ما أكو مشاهد")
    if len(lines) > 20 or any(len(ln["text"]) > 199 for ln in lines):
        raise HTTPException(400, "كل جملة لازم أقل من 200 حرف، والحد 20 جملة")
    bg = project.get("bg")
    project["bgFile"] = os.path.join(UPL, bg + ".jpg") if bg and re.fullmatch(r"[0-9a-f]{12}", bg) else None
    opts = b.get("opts") or {}
    eng = tts.engines()
    e = opts.get("engine", "groq")
    if e == "elevenlabs" and not eng[e]["ok"]:
        # مفتاح ElevenLabs ناقص أو الرصيد خلص: نكمل بأول محرك مجاني جاهز بدل ما نوقف
        e = next((k for k in ("chatterbox", "groq", "silent") if eng[k]["ok"]), "silent")
        opts["engine"] = e
    if e not in eng or not eng[e]["ok"]:
        raise HTTPException(400, f"محرك الصوت «{e}» غير جاهز")
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    job = Job(jid)
    os.makedirs(job.dir)
    job.set(stage="queued", pct=0, msg="بالطابور…", created=time.time(), title=project.get("title", ""), caption=project.get("caption", ""))
    Q.put((jid, project, opts))
    return {"id": jid}


# ── من الترند (القنّاص) ─────────────────────────────────
@app.post("/api/trend-job")
async def trend_job(req: Request):
    b = await req.json()
    src, topic = b.get("source") or {}, b.get("topic") or {}
    if not str(src.get("title") or "").strip():
        raise HTTPException(400, "ناقص عنوان الفيديو المنتشر")
    if not os.environ.get("GROQ_API_KEY"):
        raise HTTPException(400, "التحليل يحتاج GROQ_API_KEY")
    clean_src = {
        "title": str(src.get("title"))[:300], "description": str(src.get("description") or "")[:1500],
        "channelTitle": str(src.get("channelTitle") or "")[:120], "views": int(src.get("views") or 0), "likes": int(src.get("likes") or 0),
        "comments": int(src.get("comments") or 0), "durationSec": src.get("durationSec"), "publishedAt": str(src.get("publishedAt") or "")[:40],
        "topComments": [str(c)[:200] for c in (src.get("topComments") or [])][:12],
    }
    project = {"mode": "trend", "source": clean_src,
               "topic": {"name": str(topic.get("name") or "")[:40], "kind": topic.get("kind") if topic.get("kind") in ("dental", "religious", "general") else "general"},
               "handle": str(b.get("handle") or "")[:60], "duration": 45 if int(b.get("duration") or 45) not in (30, 45, 60) else int(b.get("duration") or 45)}
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    job = Job(jid)
    os.makedirs(job.dir)
    open(os.path.join(job.dir, "trend"), "w").close()
    job.set(stage="queued", pct=0, msg="بالطابور…", created=time.time(), title="", source_title=clean_src["title"], trend=True)
    Q.put((jid, project, {}))
    return {"id": jid}


# ── من صوت أو فيديو ─────────────────────────────────────
def _mstate(mid, **kw):
    f = os.path.join(MEDIA, mid, "state.json")
    d = {}
    try:
        d = json.load(open(f, encoding="utf-8"))
    except Exception:
        pass
    if kw:
        d.update(kw, updated=time.time())
        json.dump(d, open(f + ".tmp", "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(f + ".tmp", f)
    return d


@app.post("/api/media")
async def media_upload(file: UploadFile = File(...)):
    ct = file.content_type or ""
    if not (ct.startswith("audio/") or ct.startswith("video/") or ct in ("application/octet-stream", "")):
        raise HTTPException(400, "ارفع ملف صوت أو فيديو")
    if not tts._key():
        raise HTTPException(400, "التفريغ يحتاج GROQ_API_KEY")
    mid = uuid.uuid4().hex[:12]
    d = os.path.join(MEDIA, mid)
    os.makedirs(d)
    src = os.path.join(d, "src")
    size = 0
    with open(src, "wb") as o:
        while True:
            ch = await file.read(1 << 20)
            if not ch:
                break
            size += len(ch)
            if size > 300 * (1 << 20):
                o.close()
                shutil.rmtree(d, ignore_errors=True)
                raise HTTPException(400, "الملف أكبر من 300 ميگا")
            o.write(ch)
    _mstate(mid, stage="queued", msg="استلمت الملف…", name=file.filename or "")

    def run():
        try:
            media.analyze(d, src, lambda **kw: _mstate(mid, **kw))
        except Exception as e:
            traceback.print_exc()
            _mstate(mid, stage="error", msg=str(e)[:400])
    threading.Thread(target=run, daemon=True).start()
    return {"id": mid}


@app.get("/api/media/{mid}")
def media_get(mid: str):
    if not re.fullmatch(r"[0-9a-f]{12}", mid) or not os.path.isdir(os.path.join(MEDIA, mid)):
        raise HTTPException(404)
    return _mstate(mid)


@app.get("/api/media/{mid}/audio")
def media_audio(mid: str):
    p = os.path.join(MEDIA, mid, "asr.mp3")
    if not re.fullmatch(r"[0-9a-f]{12}", mid) or not os.path.exists(p):
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/mpeg")


@app.post("/api/render-media")
async def render_media(req: Request):
    b = await req.json()
    mid = str(b.get("media") or "")
    d = os.path.join(MEDIA, mid)
    if not re.fullmatch(r"[0-9a-f]{12}", mid) or not os.path.exists(os.path.join(d, "audio.wav")):
        raise HTTPException(400, "الملف الصوتي انتهت صلاحيته، ارفعه من جديد")
    st = _mstate(mid)
    cards = []
    for c in b.get("cards") or []:
        lines = [{"text": str(ln.get("text", ""))[:160], "s": float(ln.get("s", 0))} for ln in c.get("lines") or [] if str(ln.get("text", "")).strip()]
        if lines:
            cards.append({"label": str(c.get("label", ""))[:40], "kind": c.get("kind") if c.get("kind") in ("quote", "talk", "list") else "talk",
                          "count": str(c.get("count", ""))[:20], "lines": lines[:6]})
    if not cards:
        raise HTTPException(400, "ما أكو بطاقات")
    project = {"mode": "media", "audio": os.path.join(d, "audio.wav"), "cards": cards, "end": float(b.get("end") or st.get("end") or 0),
               "theme": b.get("theme") if b.get("theme") in media.THEMES else "dabla", "title": str(b.get("title", ""))[:80],
               "credit": str(b.get("credit", ""))[:80], "outro": str(b.get("outro", ""))[:60], "outroSub": str(b.get("outroSub", ""))[:60],
               "visuals": b.get("visuals", True) is not False, "words": []}
    try:
        project["words"] = [{"w": w["w"], "s": w["s"]} for w in json.load(open(os.path.join(d, "asr.json"), encoding="utf-8"))["words"]]
    except Exception:
        pass
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    job = Job(jid)
    os.makedirs(job.dir)
    job.set(stage="queued", pct=0, msg="بالطابور…", created=time.time(), title=project["title"] or "من تسجيل", caption=str(b.get("caption", "")))
    Q.put((jid, project, {}))
    return {"id": jid}


@app.get("/api/jobs")
def jobs():
    out = []
    for d in sorted(os.listdir(JOBS), reverse=True)[:30]:
        j = Job(d).get()
        if j:
            out.append({k: j.get(k) for k in ("id", "stage", "pct", "msg", "title", "duration", "created")})
    return out


@app.get("/api/jobs/{jid}")
def job(jid: str):
    if not re.fullmatch(r"[\w-]+", jid):
        raise HTTPException(404)
    j = Job(jid).get()
    if not j:
        raise HTTPException(404)
    return j


@app.get("/api/jobs/{jid}/{name}")
def job_file(jid: str, name: str):
    if not re.fullmatch(r"[\w-]+", jid) or name not in ("final.mp4", "thumb.jpg", "timed.json"):
        raise HTTPException(404)
    p = os.path.join(JOBS, jid, name)
    if not os.path.exists(p):
        raise HTTPException(404)
    fn = "dabla-" + jid + ".mp4" if name == "final.mp4" else name
    return FileResponse(p, filename=fn if name == "final.mp4" else None)


@app.delete("/api/jobs/{jid}")
def job_del(jid: str):
    if re.fullmatch(r"[\w-]+", jid):
        shutil.rmtree(os.path.join(JOBS, jid), ignore_errors=True)
    return {"ok": True}


app.mount("/", StaticFiles(directory=os.path.join(ROOT, "web"), html=True), name="web")
