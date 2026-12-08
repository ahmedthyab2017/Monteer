"""القص بالكلام: كشف التأتأة والتكرار، وتنفيذ أوامر مثل «احذف كلامي عن المخاطر» على مستوى الكلمة.
- الكشف (بدون إنترنت): كلمة مكررة، بداية كلمة مقطوعة ثم الكلمة كاملة، أصوات تردد (امم، ااا)، جملتين مكررتين.
- الأوامر الحرة: Groq (نفس المفتاح المجاني للكتابة) يختار أرقام الجمل والكلمات، ونتحقق منها قبل التطبيق.
- القص: نحسب زمن كل كلمة محذوفة مع السكتة حولها، ونطرحه من مقاطع cut.json.
"""
import json, os, re

import requests

GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"
MODELS = [os.environ.get("MONTEER_LLM_MODEL", "openai/gpt-oss-120b"), "openai/gpt-oss-20b", "llama-3.3-70b-versatile"]

_DIAC = re.compile(r"[ً-ْـٰ]")
_PUNCT = re.compile(r"[\s،؛؟.,!?:;\"'«»()\[\]…\-]+")
# تكرار مقصود في الكلام العراقي — لا نعلّمه
REDUP = {"شوي", "شويه", "زين", "هواي", "يوم", "واحد", "خطوه", "حبه", "سنه", "قليل", "بالراحه", "مره", "اكثر"}
CONJ = {"و", "ب", "ل", "ف", "ك"}
KIND_LABEL = {"filler": "صوت تردد", "repeat": "كلمة مكررة", "partial": "كلمة مقطوعة", "long": "كلمة ممطوطة — اسمعها"}
STUTTER_WORDS = re.compile(r"تا?تا|تأتأ|تاتأ|تلعثم|تكرار|مكرر|تعيد|اعيد|أعيد|حشو|امم|اممم|تردد|تهتهة|تهته|لعثم|الأخطاء الصوتية")


def nrm(w):
    w = _DIAC.sub("", _PUNCT.sub("", w or ""))
    w = re.sub("[أإآٱ]", "ا", w).replace("ة", "ه").replace("ى", "ي")
    return w


def _filler(raw, n):
    if raw.strip() in ("أم", "ام") and len(n) == 2:     # «أم» بمعنى «أو» — مو تردد
        return False
    return bool(re.fullmatch(r"[اءئ]*م{2,}|[اءئ]{2,}م*|[اءئ]+ه{1,}|[اءئ]?ه{2,}|ا?مم+", n))


def suspects(words):
    """words: [[كلمة, بداية, نهاية], ...] لجملة واحدة → [[رقم الكلمة, النوع], ...]"""
    N = [nrm(w[0]) for w in words]
    out = {}
    for j, n in enumerate(N):
        if not n:
            continue
        if _filler(words[j][0], n):
            out[j] = "filler"
            continue
        if j + 1 < len(N) and N[j + 1]:
            m = N[j + 1]
            if n == m and n not in REDUP:
                out[j] = "repeat"
                continue
            if n not in CONJ and len(n) <= 4 and len(n) < len(m):
                bases = {m} | {m[len(p):] for p in ("ال", "وال", "بال", "لل", "و", "ب") if m.startswith(p) and len(m) - len(p) > len(n)}
                if any(b.startswith(n) for b in bases):
                    out[j] = "partial"
                    continue
        if j + 3 < len(N) and N[j] and N[j + 1] and (N[j], N[j + 1]) == (N[j + 2], N[j + 3]):
            out.setdefault(j, "repeat")
            out.setdefault(j + 1, "repeat")
    for j, w in enumerate(words):     # كلمة طويلة جداً بالنسبة لحروفها: غالباً فيها «ااا» أو مد ما انكتب
        if j not in out and N[j]:
            dur = w[2] - w[1]
            if dur > 1.0 and dur > 0.35 + 0.11 * len(N[j]):
                out[j] = "long"
    return [[j, k] for j, k in sorted(out.items())]


def n_words(n):
    return "كلمة وحدة" if n == 1 else "كلمتين" if n == 2 else f"{n} كلمات" if n <= 10 else f"{n} كلمة"


def stutter_plan(sents):
    """كل الكلمات المشكوك فيها (عدا الممطوطة) من الجمل غير المحذوفة."""
    cut = {}
    for i, s in enumerate(sents):
        if s.get("drop"):
            continue
        js = [j for j, k in s.get("sus", []) if k != "long"]
        if js:
            cut[i] = js
    return cut


# ---------------- الأوامر الحرة ----------------
SYS = """أنت مساعد مونتاج لفيديو طبيب يتكلم للكاميرا باللهجة العراقية. عندك الكلام مكتوباً جملاً مرقمة، وكل كلمة لها رقم داخل جملتها بالشكل رقم:كلمة.
المستخدم يعطيك أمراً عن ما يريد حذفه من الفيديو. قرر بدقة أي جمل كاملة وأي كلمات تُحذف.
أرجع JSON فقط بهذا الشكل:
{"drop_sentences":[أرقام جمل تُحذف كاملة],"cut_words":[{"s":رقم الجملة,"w":[أرقام الكلمات]}],"say":"جملة قصيرة بالعراقي تقول شنو حذفت"}
قواعد:
- احذف فقط ما يطلبه الأمر، لا تحذف شيئاً آخر ولا تعيد الصياغة.
- إذا طلب حذف حديث عن موضوع: احذف الجمل التي تتكلم عنه كاملة؛ وإذا كان الموضوع جزءاً من جملة فقط فاحذف كلمات ذلك الجزء متصلة.
- التأتأة والتكرار: احذف النسخة المقطوعة أو المكررة واترك الكلمة الكاملة الأخيرة.
- كلمات الحشو (يعني، امم، ااا، هوّ، شلون أكلك): احذفها فقط إذا جاءت حشواً لا معنى لها.
- إذا الأمر عن «أول جملة» أو «آخر جملة» فاعتمد ترتيب الجمل الظاهرة.
- إذا لم تجد ما يطابق الأمر أرجع قوائم فارغة واشرح ذلك في say.
- لا تحذف كل الكلام أبداً. استعمل الأرقام الموجودة فقط."""


def _ask(cmd, listing):
    key = os.environ.get("GROQ_API_KEY", "")
    last = None
    for model in MODELS:
        body = {"model": model, "temperature": 0.1, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": SYS},
                             {"role": "user", "content": "الكلام:\n" + listing + "\n\nالأمر: " + cmd}]}
        if model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "medium"
        try:
            r = requests.post(GROQ_CHAT, json=body, timeout=120,
                              headers={"Authorization": "Bearer " + key})
            if r.status_code in (400, 404, 413, 429, 500, 502, 503):
                last = f"{model}: {r.status_code}"
                continue
            r.raise_for_status()
            return json.loads(r.json()["choices"][0]["message"]["content"])
        except (requests.RequestException, ValueError, KeyError) as e:
            last = f"{model}: {e}"
    raise RuntimeError("تعذّر الوصول لمساعد الأوامر (" + str(last)[:120] + ")")


def command(cmd, sents):
    """sents: جمل المراجعة كما في الواجهة: [{w:[[كلمة,ب,ن]], cut:[...], drop:bool, sus:[...]}]
    يرجّع {"drop":[i], "cut":{i:[j]}, "say":"..."} — اقتراحات فقط، والواجهة تعرضها قبل الإنتاج."""
    cmd = " ".join((cmd or "").split())[:400]
    if not cmd:
        raise ValueError("اكتب الأمر")
    drop, cut, say = set(), {}, []
    stutter = bool(STUTTER_WORDS.search(cmd))
    if stutter:
        for i, js in stutter_plan(sents).items():
            cut.setdefault(i, set()).update(js)
    if os.environ.get("GROQ_API_KEY"):
        lines, live = [], []
        for i, s in enumerate(sents):
            if s.get("drop"):
                continue
            gone = set(s.get("cut", []))
            ws = [f"{j}:{w[0].strip()}" for j, w in enumerate(s["w"]) if j not in gone]
            if ws:
                lines.append(f"جملة {i}| " + " ".join(ws))
                live.append(i)
        ans = _ask(cmd, "\n".join(lines))
        for i in ans.get("drop_sentences") or []:
            if isinstance(i, int) and i in live:
                drop.add(i)
        for c in ans.get("cut_words") or []:
            try:
                i = int(c.get("s"))
                js = [int(j) for j in c.get("w") or []]
            except (TypeError, ValueError, AttributeError):
                continue
            if i in live:
                ok = [j for j in js if 0 <= j < len(sents[i]["w"])]
                if ok:
                    cut.setdefault(i, set()).update(ok)
        if ans.get("say"):
            say.append(str(ans["say"])[:300])
        if live and set(live) <= drop:
            raise ValueError("الأمر يحذف كل الكلام — اكتبه بشكل أوضح")
    elif not stutter:
        raise ValueError("الأوامر الحرة تحتاج مفتاح Groq المجاني على الخادم. زر «نظّف التأتأة» يشتغل بدونه.")
    # كلمات جملة صارت كلها محذوفة = حذف الجملة
    for i, js in list(cut.items()):
        if len(set(js) | set(sents[i].get("cut", []))) >= len(sents[i]["w"]):
            drop.add(i)
            cut.pop(i)
    for i in drop:
        cut.pop(i, None)
    n_w = sum(len(v) for v in cut.values())
    if not say:
        parts = ([n_words(n_w)] if n_w else []) + ([f"{len(drop)} جملة" if len(drop) > 2 else ("جملة" if len(drop) == 1 else "جملتين")] if drop else [])
        say.append("حذفت " + " و".join(parts) if parts else "ما لقيت شي يطابق الأمر")
    return {"drop": sorted(drop), "cut": {str(i): sorted(v) for i, v in cut.items()}, "say": say[0], "words": n_w}


# ---------------- القص ----------------
def word_ranges(words, cut, prev_end=None, next_start=None):
    """words: [{"start","end"}] للجملة الأصلية، cut: أرقام الكلمات المحذوفة.
    كل كلمة محذوفة تنشال مع السكتة اللي قبلها (حتى نهاية الكلمة السابقة) حتى يلتصق الكلام بلا فراغ."""
    out = []
    for j in sorted(set(cut)):
        if not 0 <= j < len(words):
            continue
        w = words[j]
        pe = words[j - 1]["end"] if j > 0 else prev_end
        ns = words[j + 1]["start"] if j + 1 < len(words) else next_start
        a = max(pe, w["start"] - 0.25) if pe is not None else w["start"] - 0.06
        z = min(ns, w["end"] + 0.04) if ns is not None else w["end"] + 0.06
        a, z = min(a, w["start"]), max(z, w["end"])
        if out and a <= out[-1][1] + 0.01:
            out[-1][1] = max(out[-1][1], z)
        else:
            out.append([a, z])
    return out


def subtract(keep, ranges, min_piece=0.2):
    """يطرح الفترات من مقاطع القص. القطعة الباقية الأقصر من min_piece تنشال (غالباً نفَس أو بقايا كلمة)."""
    for a, z in sorted(ranges):
        nk = []
        for k0, k1 in keep:
            if k1 <= a or k0 >= z:
                nk.append([k0, k1])
                continue
            if a - k0 >= min_piece:
                nk.append([k0, a])
            if k1 - z >= min_piece:
                nk.append([z, k1])
        keep = nk
    return keep
