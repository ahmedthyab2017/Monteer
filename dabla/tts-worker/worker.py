"""دَبْلَة · خادم استنساخ الصوت (Chatterbox Multilingual — MIT).
يحتاج ~6GB رام. شغّله على أي جهاز/خادم (مثلاً Hugging Face Space من نوع Docker، CPU مجاني 16GB)،
وحط رابطه بمتغير TTS_URL ومفتاحه بـ TTS_KEY بتطبيق دَبْلَة.
POST /tts  {"text": "...", "seed": 100, "ref_b64": "<wav base64>"}  → audio/wav"""
import base64, io, os, tempfile, threading, time, uuid
import torch, torchaudio as ta
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

KEY = os.environ.get("TTS_KEY", "")
def _cpus():
    """عدد الأنوية الفعلي داخل الحاوية (cgroup) — os.cpu_count يرجّع أنوية الخادم كله فيخنق الحاوية."""
    try:
        q, p = open("/sys/fs/cgroup/cpu.max").read().split()
        if q != "max":
            return max(1, int(int(q) / int(p)))
    except Exception:
        pass
    return min(4, os.cpu_count() or 2)


torch.set_num_threads(int(os.environ.get("TORCH_THREADS", 0)) or _cpus())
torch.set_num_interop_threads(1)
app = FastAPI()
_m = {"model": None}
_lock = threading.Lock()


def model():
    if _m["model"] is None:
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        _m["model"] = ChatterboxMultilingualTTS.from_pretrained(device="cuda" if torch.cuda.is_available() else "cpu")
    return _m["model"]


@app.on_event("startup")
def warm():
    # تحميل النموذج بالخلفية أول ما يشتغل الخادم، حتى أول طلب ما ينتظر
    threading.Thread(target=lambda: (_lock.acquire(), model(), _lock.release()), daemon=True).start()


@app.get("/")
def health():
    return {"ok": True, "loaded": _m["model"] is not None}


JOBS = {}  # id → {"state": queued|running|done|error, "wav": bytes, "err": str, "t": time}


def _gen(jid, text, seed, ref):
    j = JOBS[jid]
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav") as f, _lock:
            j["state"] = "running"
            f.write(ref); f.flush()
            m = model()
            torch.manual_seed(seed)
            w = m.generate(text, language_id="ar", audio_prompt_path=f.name, exaggeration=0.45, cfg_weight=0.5, temperature=0.75)
            buf = io.BytesIO(); ta.save(buf, w, m.sr, format="wav")
        j.update(state="done", wav=buf.getvalue())
    except Exception as e:  # noqa
        j.update(state="error", err=str(e)[:300])
    for k in [k for k, v in JOBS.items() if time.time() - v["t"] > 3600]:
        JOBS.pop(k, None)


# بوابة الاستضافة تقطع الطلب بعد ~60 ثانية، والجملة تاخذ أكثر على CPU،
# فالتوليد صار على مرحلتين: POST /tts يرجّع رقم المهمة فوراً، و GET /tts/{id} يرجّع الصوت لمن يخلص.
@app.post("/tts")
async def tts(req: Request):
    if KEY and req.headers.get("x-key") != KEY:
        raise HTTPException(401)
    b = await req.json()
    text = (b.get("text") or "").strip()[:300]
    if not text or not b.get("ref_b64"):
        raise HTTPException(400, "text + ref_b64")
    jid = uuid.uuid4().hex
    JOBS[jid] = {"state": "queued", "t": time.time()}
    threading.Thread(target=_gen, args=(jid, text, int(b.get("seed", 100)), base64.b64decode(b["ref_b64"])), daemon=True).start()
    return {"id": jid}


@app.get("/tts/{jid}")
def tts_get(jid: str, req: Request):
    if KEY and req.headers.get("x-key") != KEY:
        raise HTTPException(401)
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404)
    if j["state"] == "done":
        JOBS.pop(jid, None)
        return Response(j["wav"], media_type="audio/wav")
    if j["state"] == "error":
        raise HTTPException(500, j["err"])
    return Response(status_code=202, content=j["state"])
