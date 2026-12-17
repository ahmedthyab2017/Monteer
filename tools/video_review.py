# -*- coding: utf-8 -*-
"""فحص فيديو جاهز وقياس نقاط تحسينه — قراءة فقط، لا يغيّر الفيديو أبداً.

  python3 tools/video_review.py <video.mp4> [--style reel|calm] [--out مجلد] [--sheet 12] [--whisper]

يكتب في مجلد مستقل (الافتراضي review-out/<اسم الفيديو>/ داخل المستودع، وهو مستثنى من Git):
  report.json  ← كل الأرقام (للمقارنة بين نسختين)
  report.md    ← ملخص عربي: ما ينجح وما يحتاج تحسين
  sheet.jpg    ← لوحة لقطات موزعة على طول الفيديو مع وقت كل لقطة

يقيس بـ ffmpeg فقط (مجاني، بلا إنترنت):
  الأبعاد والمدة والإطارات · علو الصوت (LUFS) وأعلى ذروة · السكتات الطويلة ·
  الإطارات السوداء · الصورة المتجمدة · أماكن القطع ومتوسط طول اللقطة · هل يتحرك شيء بأول ثانية.
--whisper (اختياري): يكتب الكلام عبر Groq إن وُجد GROQ_API_KEY في البيئة، ويحسب سرعة الكلام.
الأهداف مأخوذة من docs/video-style.md. غيّرها هناك وهنا معاً.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# الأهداف (انظر docs/video-style.md)
TARGET = {
    "size": (1080, 1920),
    "lufs": (-15.0, -13.0),      # -14 LUFS ± 1
    "true_peak_max": -1.0,       # dBTP
    "silence_max": 1.2,          # ثانية سكوت داخل الفيديو
    "black_max": 0.3,            # ثانية سوداء (عدا آخر ثانية)
    "freeze_max": 2.5,           # ثانية صورة ثابتة تماماً
    "shot_avg": {"reel": (1.5, 4.5), "calm": (4.0, 12.0)},   # متوسط طول اللقطة حسب الأسلوب
    "first_change_max": 1.0,     # أول تغيّر مرئي خلال أول ثانية
}


def run(args):
    p = subprocess.run(args, capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout, p.stderr


def probe(path):
    code, out, err = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    if code:
        sys.exit("ffprobe فشل: " + err[-400:])
    j = json.loads(out)
    v = next((s for s in j["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in j["streams"] if s.get("codec_type") == "audio"), None)
    fps = None
    if v and v.get("avg_frame_rate", "0/0") != "0/0":
        n, d = v["avg_frame_rate"].split("/")
        fps = round(float(n) / float(d), 2) if float(d) else None
    return {
        "duration": round(float(j["format"].get("duration", 0)), 2),
        "width": v and v.get("width"), "height": v and v.get("height"), "fps": fps,
        "video_codec": v and v.get("codec_name"), "audio": bool(a),
        "audio_codec": a and a.get("codec_name"),
        "size_mb": round(int(j["format"].get("size", 0)) / 1e6, 2),
    }


def loudness(path):
    _, _, err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = err[err.rfind("Summary:"):] if "Summary:" in err else ""
    g = lambda pat: (float(m.group(1)) if (m := re.search(pat, tail)) else None)
    return {"lufs": g(r"I:\s+(-?[\d.]+) LUFS"), "lra": g(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak": g(r"Peak:\s+(-?[\d.]+) dBFS")}


def intervals(path, vf=None, af=None, key="black"):
    args = ["ffmpeg", "-hide_banner", "-nostats", "-i", path]
    args += (["-vf", vf, "-an"] if vf else ["-af", af, "-vn"]) + ["-f", "null", "-"]
    _, _, err = run(args)
    res = []
    if key == "black":
        for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", err):
            res.append((float(m.group(1)), float(m.group(2))))
    else:
        starts = [float(x) for x in re.findall(key + r"_start: ?([\d.]+)", err)]
        ends = [float(x) for x in re.findall(key + r"_end: ?([\d.]+)", err)]
        res = list(zip(starts, ends))
    return [(round(a, 2), round(b, 2), round(b - a, 2)) for a, b in res]


def cuts(path, thr=0.30):
    _, _, err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-an", "-vf",
                     f"select='gt(scene,{thr})',showinfo", "-f", "null", "-"])
    return [round(float(t), 2) for t in re.findall(r"pts_time:([\d.]+)", err)]


def soft_changes(path, thr=0.08, gap=1.5):
    """تغيّرات المشهد الناعمة (المزج والانتقال التدريجي) التي لا تلتقطها القطعة الحادة.
    يقارن لقطتين كل نصف ثانية، فيلتقط المزج البطيء أيضاً."""
    _, _, err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-an", "-vf",
                     "fps=2,scale=270:-2,select='gte(scene,0)',metadata=print:key=lavfi.scene_score",
                     "-f", "null", "-"])
    scores = [float(x) for x in re.findall(r"scene_score=([\d.]+)", err)]
    res = []
    for i, sc in enumerate(scores):
        t = round(i / 2, 2)
        if sc > thr and t >= 0.6 and (not res or t - res[-1] >= gap):
            res.append(t)
    return res


def first_change(path):
    """أول لحظة يتغيّر فيها شيء مرئي (حتى حركة خفيفة) خلال أول 3 ثوانٍ."""
    _, _, err = run(["ffmpeg", "-hide_banner", "-nostats", "-t", "3", "-i", path, "-an", "-vf",
                     "select='gt(scene,0.004)',showinfo", "-f", "null", "-"])
    t = re.findall(r"pts_time:([\d.]+)", err)
    return round(float(t[0]), 2) if t else None


def sheet(path, dur, n, out):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None
    cols, tw, th = 4, 270, 480
    rows = (n + cols - 1) // cols
    canvas = Image.new("RGB", (cols * tw, rows * th), (17, 17, 17))
    tmp = tempfile.mkdtemp(prefix="vr_")
    try:
        font = ImageFont.load_default(size=26)
    except TypeError:
        font = ImageFont.load_default()
    times = [round(dur * (i + 0.5) / n, 2) for i in range(n)]
    for i, t in enumerate(times):
        f = os.path.join(tmp, f"{i:02d}.jpg")
        run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
             f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:color=0x111111",
             "-y", f])
        if os.path.exists(f):
            im = Image.open(f)
            x, y = (i % cols) * tw, (i // cols) * th
            canvas.paste(im, (x, y))
            d = ImageDraw.Draw(canvas)
            d.rectangle([x, y, x + 110, y + 36], fill=(0, 0, 0))
            d.text((x + 8, y + 4), f"{t:.1f}s", fill=(255, 220, 60), font=font)
    canvas.save(out, quality=85)
    shutil.rmtree(tmp, ignore_errors=True)
    return times


def whisper(path, outdir):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return {"skipped": "GROQ_API_KEY غير موجود في البيئة"}
    try:
        import requests
    except ImportError:
        return {"skipped": "مكتبة requests غير مثبتة"}
    wav = os.path.join(outdir, "audio16k.mp3")
    run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", "-y", wav])
    with open(wav, "rb") as fh:
        r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                          headers={"Authorization": "Bearer " + key},
                          files={"file": ("a.mp3", fh, "audio/mpeg")},
                          data=[("model", "whisper-large-v3"), ("language", "ar"),
                                ("response_format", "verbose_json"), ("timestamp_granularities[]", "word")],
                          timeout=300)
    os.remove(wav)
    if r.status_code != 200:
        return {"error": f"Groq {r.status_code}"}
    j = r.json()
    words = j.get("words") or []
    with open(os.path.join(outdir, "transcript.txt"), "w", encoding="utf-8") as fh:
        fh.write(j.get("text", ""))
    speak = sum(max(0, w["end"] - w["start"]) for w in words) or 1
    return {"words": len(words), "words_per_min_spoken": round(len(words) / speak * 60, 1),
            "transcript": "transcript.txt"}


def verdicts(r):
    ok, fix = [], []
    p, L = r["probe"], r["loudness"]
    if (p["width"], p["height"]) == TARGET["size"]:
        ok.append(f"الأبعاد {p['width']}×{p['height']} مناسبة للريل")
    else:
        fix.append(f"الأبعاد {p['width']}×{p['height']} والمطلوب 1080×1920")
    if not p["audio"]:
        fix.append("لا يوجد صوت في الملف")
    elif L["lufs"] is not None and L["lufs"] < -50:
        fix.append(f"الصوت صامت تقريباً ({L['lufs']} LUFS)")
    elif L["lufs"] is not None:
        lo, hi = TARGET["lufs"]
        (ok if lo <= L["lufs"] <= hi else fix).append(
            f"علو الصوت {L['lufs']} LUFS (الهدف -14 ± 1)")
        if L["true_peak"] is not None:
            (ok if L["true_peak"] <= TARGET["true_peak_max"] else fix).append(
                f"أعلى ذروة {L['true_peak']} dBFS (الحد -1)")
    end = p["duration"] - 1.0
    black = [b for b in r["black"] if b[2] > TARGET["black_max"] and b[0] < end]
    if black:
        fix.append("إطارات سوداء: " + "، ".join(f"{a}–{b} ث" for a, b, _ in black))
    sil = [s for s in r["silence"] if s[2] > TARGET["silence_max"] and s[0] > 0.3 and s[1] < p["duration"] - 0.3]
    if sil:
        fix.append("سكوت طويل: " + "، ".join(f"{a}–{b} ث" for a, b, _ in sil))
    frz = [f for f in r["freeze"] if f[2] > TARGET["freeze_max"]]
    if frz:
        fix.append("صورة ثابتة تماماً: " + "، ".join(f"{a}–{b} ث" for a, b, _ in frz))
    if r["shot_avg"] is not None:
        lo, hi = TARGET["shot_avg"][r["style"]]
        label = "للريل" if r["style"] == "reel" else "للأسلوب الهادئ"
        (ok if lo <= r["shot_avg"] <= hi else fix).append(
            f"متوسط طول المشهد {r['shot_avg']} ث ({len(r['cuts'])} قطع حادة و{len(r['changes'])} تغيّر مشهد؛ المناسب {label} {lo}–{hi} ث)")
    fc = r["first_change"]
    if fc is None or fc > TARGET["first_change_max"]:
        fix.append(f"لا يتحرك شيء في أول ثانية (أول تغيّر عند {fc} ث)")
    else:
        ok.append(f"يتحرك شيء عند {fc} ث من البداية")
    return ok, fix


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out")
    ap.add_argument("--sheet", type=int, default=12)
    ap.add_argument("--whisper", action="store_true")
    ap.add_argument("--style", choices=["reel", "calm"], default="reel",
                    help="reel للريل السريع، calm للتلاوة والمحتوى الهادئ")
    a = ap.parse_args()
    src = os.path.abspath(a.video)
    if not os.path.isfile(src):
        sys.exit("الملف غير موجود: " + src)
    name = os.path.splitext(os.path.basename(src))[0]
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.abspath(a.out or os.path.join(repo, "review-out", name))
    if os.path.dirname(src) == out:
        sys.exit("مجلد التقرير لازم يختلف عن مجلد الفيديو الأصلي")
    os.makedirs(out, exist_ok=True)

    r = {"video": src, "style": a.style, "probe": probe(src)}
    dur = r["probe"]["duration"]
    r["loudness"] = loudness(src) if r["probe"]["audio"] else {}
    r["silence"] = intervals(src, af="silencedetect=n=-40dB:d=0.6", key="silence") if r["probe"]["audio"] else []
    r["black"] = intervals(src, vf="blackdetect=d=0.2:pix_th=0.10", key="black")
    r["freeze"] = intervals(src, vf="freezedetect=n=0.003:d=1.5", key="freeze")
    r["cuts"] = cuts(src)
    r["changes"] = soft_changes(src)
    n = len(sorted(set(r["cuts"]) | set(r["changes"])))
    r["shot_avg"] = round(dur / (n + 1), 2) if dur else None
    r["first_change"] = first_change(src)
    r["sheet_times"] = sheet(src, dur, a.sheet, os.path.join(out, "sheet.jpg"))
    if a.whisper:
        r["speech"] = whisper(src, out)
    ok, fix = verdicts(r)
    r["ok"], r["fix"] = ok, fix
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(r, fh, ensure_ascii=False, indent=1)
    p = r["probe"]
    md = [f"# مراجعة: {os.path.basename(src)}", "",
          f"- المدة {dur} ث · {p['width']}×{p['height']} · {p['fps']} إطار/ث · {p['size_mb']} ميغا", ""]
    md += ["## يحتاج تحسين"] + [f"- {x}" for x in fix] + ([] if fix else ["- لا شيء"]) + [""]
    md += ["## سليم"] + [f"- {x}" for x in ok] + [""]
    if "speech" in r:
        md += ["## الكلام", f"- {json.dumps(r['speech'], ensure_ascii=False)}", ""]
    md += ["لوحة اللقطات: sheet.jpg (اقرأها قبل الحكم على الصورة)."]
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    print("\n".join(md))
    print("\nالتقرير في:", out)


if __name__ == "__main__":
    main()
