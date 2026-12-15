"""دَبْلَة · خط الإنتاج: صوت → توقيت → رندر المشاهد → مؤثرات → مزج → MP4 جاهز للريلز/تيك توك/شورتس."""
import json, os, subprocess, time
import numpy as np
from . import tts

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SR = 48000
GAP = 0.35  # سكتة بين الجمل


def _run(cmd, log, **kw):
    with open(log, "a", encoding="utf-8") as lg:
        lg.write("\n$ " + " ".join(map(str, cmd))[:400] + "\n")
        lg.flush()
        r = subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT, **kw)
    if r.returncode:
        tail = open(log, encoding="utf-8", errors="ignore").read()[-600:]
        raise RuntimeError(f"فشل: {os.path.basename(str(cmd[1] if len(cmd) > 1 else cmd[0]))}\n{tail}")


def _reveal(s, e, i, n):  # نفس دالة reveal بصفحة المشاهد — حتى المؤثرات تطلع ويّا العناصر
    d = max(.8, e - s)
    return s + .25 + i * max(.35, (d - .6) / max(1, n))


def _sfx_track(scenes, total, vo, path):
    z = np.load(os.path.join(ROOT, "assets", "bank.npz"))
    ix = json.loads(bytes(z["_index"]).decode())
    bank = {k: [z[x["n"]].astype(np.float64) / 32767 for x in v] for k, v in ix.items()}
    rng = np.random.RandomState(7)
    ev = []
    for k, sc in enumerate(scenes):
        if k:
            ev.append((sc["s"] - .3, "swish", .05))
        n = sc["n"]
        if sc["type"] in ("icons", "list", "steps", "compare"):
            n = n or 2
            for i in range(n):
                ev.append((_reveal(sc["s"], sc["e"], i, n) - .1, "capin", .10))
        elif sc["type"] in ("hook", "fact", "warning", "number"):
            ev.append((sc["s"] + .05, "pop", .06))
        elif sc["type"] == "cta":
            ev.append((sc["s"] + .1, "ding", .07))
    ev.append((total - 2.6 + .1, "swish", .08))
    N = int(total * SR)
    buf = np.zeros(N)
    last = {}
    for t, k, g in ev:
        v = bank.get(k) or bank["pop"]
        j = rng.randint(len(v))
        if len(v) > 1 and j == last.get(k):
            j = (j + 1) % len(v)
        last[k] = j
        x = v[j] / (np.max(np.abs(v[j])) + 1e-9)
        r = rng.uniform(.96, 1.04)
        x = np.interp(np.arange(0, len(x) - 1, r), np.arange(len(x)), x)
        a = max(0, int((t - (.08 if k == "swish" else 0)) * SR))
        b = min(N, a + len(x))
        if b > a:
            buf[a:b] += x[: b - a] * g * 3
    # خفض المؤثرات تحت الكلام
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", vo, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    v = np.abs(np.frombuffer(raw, np.float32)).astype(float)
    hop = 480
    m = len(v) // hop
    if m:
        e = np.sqrt(np.mean(v[: m * hop].reshape(m, hop) ** 2, axis=1))
        act = np.convolve(np.clip((20 * np.log10(e + 1e-9) + 45) / 12, 0, 1), np.ones(7) / 7, "same")
        gs = np.repeat(1 - .45 * act, hop)
        gs = np.pad(gs, (0, max(0, N - len(gs))), constant_values=1)[:N]
        buf *= gs
    open(path, "wb").write((np.clip(buf, -.95, .95) * 32767).astype("<i2").tobytes())


def produce(job, project, opts):
    W = job.dir
    log = os.path.join(W, "log.txt")
    T = {}
    lines = [ln for ln in project.get("lines", []) if (ln.get("text") or "").strip()]
    if not lines:
        raise RuntimeError("ما أكو جمل بالسيناريو")
    engine = opts.get("engine", "groq")
    gender = "female" if opts.get("gender") == "female" else "male"
    voice_name = opts.get("voiceName") or ""
    if engine == "groq" and voice_name not in tts.GROQ_VOICES["male"] + tts.GROQ_VOICES["female"]:
        voice_name = tts.GROQ_VOICES[gender][0]
    if engine == "elevenlabs" and voice_name not in [i for g in ("male", "female") for i, _ in tts.el_voices(g)]:
        voice_name = ""

    # 1) الصوت
    t0 = time.time()
    job.set(stage="voice", pct=5, msg="أولّد التعليق الصوتي جملة جملة…")
    prog = lambda i, n: job.set(pct=5 + int(40 * i / n), msg=f"الصوت: جملة {i} من {n}")
    try:
        clips = tts.synth_lines(lines, engine, gender, voice_name, W, prog)
    except tts.VoiceUnavailable as e:
        # ElevenLabs ما يگدر يكمل (رصيد/مفتاح) — نعيد الصوت كامل بمحرك مجاني حتى ما يختلط صوتين بنفس الفيديو
        eng = tts.engines()
        engine = next((k for k in ("chatterbox", "groq", "silent") if eng.get(k, {}).get("ok")), "silent")
        voice_name = tts.GROQ_VOICES[gender][0]
        job.set(msg=f"{e} — أكمل بمحرك مجاني بديل…", fallback=engine)
        open(log, "a").write(f"voice fallback: {e} -> {engine}\n")
        clips = tts.synth_lines(lines, engine, gender, voice_name, W, prog)
    T["voice"] = round(time.time() - t0, 1)

    # 2) الخط الزمني (نفس منطق الصفحة)
    cur = .3
    concat = os.path.join(W, "vo_list.txt")
    gapf = os.path.join(W, "gap.wav")
    tts.silence(gapf, GAP)
    lead = os.path.join(W, "lead.wav")
    tts.silence(lead, .3)
    L = ["file 'lead.wav'"]
    for ln, c in zip(lines, clips):
        ln["t"] = {"s": round(cur, 3), "e": round(cur + c["dur"], 3), "words": [{"s": round(cur + w["s"], 3), "e": round(cur + w["e"], 3)} for w in c["words"]]}
        ln["score"] = c["score"]
        if c.get("heard") is not None:
            ln["heard"] = c["heard"]
        L += [f"file '{os.path.basename(c['file'])}'", "file 'gap.wav'"]
        cur += c["dur"] + GAP
    open(concat, "w").write("\n".join(L) + "\n")
    vo = os.path.join(W, "vo.wav")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", vo], log)

    rp = {"title": project.get("title", ""), "style": project.get("style", "رسوم توضيحية"), "lines": lines,
          "handle": project.get("handle") or "صُنع بـ دَبْلَة", "brand": project.get("brand") or ""}
    bg = project.get("bgFile")
    if bg and os.path.exists(bg):
        rp["bg"] = "file://" + bg
    pjf = os.path.join(W, "render.json")
    json.dump(rp, open(pjf, "w"), ensure_ascii=False)
    json.dump({"lines": lines}, open(os.path.join(W, "timed.json"), "w"), ensure_ascii=False)

    # 3) رندر المشاهد
    t0 = time.time()
    job.set(stage="render", pct=46, msg="أرسم المشاهد المتحركة…")
    video = os.path.join(W, "video.mp4")
    with open(log, "a", encoding="utf-8") as lg:
        p = subprocess.Popen(["node", os.path.join(HERE, "render.js"), pjf, video], stdout=subprocess.PIPE, stderr=lg, text=True)
        total = None
        for line in p.stdout:
            lg.write(line)
            if line.startswith("TOTAL"):
                total = float(line.split()[1])
            elif line.startswith("FRAME"):
                _, i, n = line.split()
                job.set(pct=46 + int(40 * int(i) / max(1, int(n))), msg=f"المشاهد: {int(int(i) / max(1, int(n)) * 100)}٪")
        p.wait()
    if p.returncode or not os.path.exists(video):
        raise RuntimeError("فشل رسم المشاهد — شوف السجل")
    T["render"] = round(time.time() - t0, 1)

    # 4) مؤثرات + مزج + ترميز نهائي
    t0 = time.time()
    job.set(stage="mix", pct=88, msg="أدمج الصوت والمؤثرات وأصدّر MP4…")
    scenes = [{"s": ln["t"]["s"], "e": ln["t"]["e"], "type": ln["scene"].get("type", "fact"), "n": len(ln["scene"].get("items") or [])} for ln in lines]
    sfx = os.path.join(W, "sfx.raw")
    _sfx_track(scenes, total, vo, sfx)
    music = opts.get("sfx", True)
    out = os.path.join(W, "final.mp4")
    fade = max(0, total - .8)
    af = (f"[1:a]aresample={SR},apad[v];" + (f"[v][2:a]amix=inputs=2:duration=longest:normalize=0[m];[m]" if music else "[v]") +
          f"atrim=0:{total:.3f},afade=t=out:st={fade:.3f}:d=0.8" + (",loudnorm=I=-14:TP=-1.5:LRA=11" if engine != "silent" else ",volume=4dB") + f",aresample={SR}[a]")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", video, "-i", vo]
    if music:
        cmd += ["-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", sfx]
    cmd += ["-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
            "-movflags", "+faststart", "-t", f"{total:.3f}", out]
    _run(cmd, log)
    # تمريرة ثانية للصوت: loudnorm بتمريرة وحدة يطلع أوطى من الهدف بالمقاطع القصيرة
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", out, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    import re as _re
    m = _re.findall(r"I:\s+(-?[\d.]+) LUFS", meas)
    if engine != "silent" and m and abs(float(m[-1]) + 14) > 0.7:
        fixed = out + ".fix.mp4"
        _run(["ffmpeg", "-v", "error", "-y", "-i", out, "-c:v", "copy", "-af", f"volume={-14 - float(m[-1]):.2f}dB,alimiter=limit=0.89",
              "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", fixed], log)
        os.replace(fixed, out)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.2", "-i", out, "-frames:v", "1", "-vf", "scale=360:-2", os.path.join(W, "thumb.jpg")])
    T["mix"] = round(time.time() - t0, 1)
    scores = [c["score"] for c in clips if c["score"] is not None]
    job.set(stage="done", pct=100, msg="جاهز ✓", duration=round(total, 1), timings=T,
            voice_quality=round(sum(scores) / len(scores), 2) if scores else None, engine=engine, voice=voice_name if engine in ("groq", "elevenlabs") and voice_name else gender)


def produce_media(job, project, opts):
    """وضع «من صوت أو فيديو»: بطاقات نصية متحركة على الصوت الأصلي كما هو."""
    W = job.dir
    log = os.path.join(W, "log.txt")
    T = {}
    rp = {k: project.get(k) for k in ("cards", "end", "theme", "title", "credit", "outro", "outroSub", "visuals", "words")}
    rp["page"] = "cards.html"
    pjf = os.path.join(W, "render.json")
    json.dump(rp, open(pjf, "w"), ensure_ascii=False)
    t0 = time.time()
    job.set(stage="render", pct=5, msg="أرسم البطاقات المتحركة…")
    video = os.path.join(W, "video.mp4")
    total = None
    with open(log, "a", encoding="utf-8") as lg:
        p = subprocess.Popen(["node", os.path.join(HERE, "render.js"), pjf, video], stdout=subprocess.PIPE, stderr=lg, text=True)
        for line in p.stdout:
            lg.write(line)
            if line.startswith("TOTAL"):
                total = float(line.split()[1])
            elif line.startswith("FRAME"):
                _, i, n = line.split()
                job.set(pct=5 + int(85 * int(i) / max(1, int(n))), msg=f"البطاقات: {int(int(i) / max(1, int(n)) * 100)}٪")
        p.wait()
    if p.returncode or not os.path.exists(video) or not total:
        raise RuntimeError("فشل رسم البطاقات — شوف السجل")
    T["render"] = round(time.time() - t0, 1)
    t0 = time.time()
    job.set(stage="mix", pct=92, msg="أركّب الصوت الأصلي وأصدّر MP4…")
    out = os.path.join(W, "final.mp4")
    fade = max(0, total - 1.2)
    af = f"[1:a]aresample={SR},highpass=f=60,apad,atrim=0:{total:.3f},afade=t=out:st={fade:.3f}:d=1.2,loudnorm=I=-14:TP=-1.5:LRA=11,aresample={SR}[a]"
    _run(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", project["audio"], "-filter_complex", af, "-map", "0:v", "-map", "[a]",
          "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", "-t", f"{total:.3f}", out], log)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", out, "-frames:v", "1", "-vf", "scale=360:-2", os.path.join(W, "thumb.jpg")])
    T["mix"] = round(time.time() - t0, 1)
    job.set(stage="done", pct=100, msg="جاهز ✓", duration=round(total, 1), timings=T, engine="original")
