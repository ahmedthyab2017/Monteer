"""دَبْلَة · خادم استنساخ الصوت (Chatterbox Multilingual — MIT).
يحتاج ~6GB رام. شغّله على أي جهاز/خادم (مثلاً Hugging Face Space من نوع Docker، CPU مجاني 16GB)،
وحط رابطه بمتغير TTS_URL ومفتاحه بـ TTS_KEY بتطبيق دَبْلَة.
POST /tts  {"text": "...", "seed": 100, "ref_b64": "<wav base64>"}  → audio/wav"""
import base64, io, os, tempfile, threading
import torch, torchaudio as ta
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

KEY = os.environ.get("TTS_KEY", "")
torch.set_num_threads(max(1, os.cpu_count() or 2))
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


@app.post("/tts")
async def tts(req: Request):
    if KEY and req.headers.get("x-key") != KEY:
        raise HTTPException(401)
    b = await req.json()
    text = (b.get("text") or "").strip()[:300]
    if not text or not b.get("ref_b64"):
        raise HTTPException(400, "text + ref_b64")
    with tempfile.NamedTemporaryFile(suffix=".wav") as ref, _lock:
        ref.write(base64.b64decode(b["ref_b64"])); ref.flush()
        m = model()
        torch.manual_seed(int(b.get("seed", 100)))
        w = m.generate(text, language_id="ar", audio_prompt_path=ref.name, exaggeration=0.45, cfg_weight=0.5, temperature=0.75)
        buf = io.BytesIO(); ta.save(buf, w, m.sr, format="wav")
    return Response(buf.getvalue(), media_type="audio/wav")
