"""ختم (تشفير + توقيع) نص صغير بمفتاح سري من بيئة الخادم — بالمكتبة القياسية فقط.
نستخدمه لنسخة احتياطية من مفتاح ElevenLabs تُحفظ على جهاز صاحب التطبيق: الجهاز يحمل نسخة مشفّرة
ما يگدر يقراها، والخادم وحده يفكها إذا انمسح قرصه بعد نشر جديد."""
import base64, hashlib, hmac, os


def _secret():
    s = os.environ.get("MONTEER_SEAL_KEY") or os.environ.get("DABLA_PASSWORD") or os.environ.get("MONTEER_PASSWORD") or ""
    return hashlib.sha256(("monteer-seal|" + s).encode()).digest() if s else None


def _stream(k, nonce, n):
    out = b"".join(hashlib.sha256(k + b"enc" + nonce + c.to_bytes(8, "big")).digest() for c in range(n // 32 + 1))
    return out[:n]


def seal(text):
    k = _secret()
    if not k:
        return None
    nonce = os.urandom(16)
    data = text.encode()
    ct = bytes(a ^ b for a, b in zip(data, _stream(k, nonce, len(data))))
    tag = hmac.new(k + b"mac", nonce + ct, hashlib.sha256).digest()
    return "v1." + base64.urlsafe_b64encode(nonce + tag + ct).decode()


def unseal(blob):
    k = _secret()
    if not k or not isinstance(blob, str) or not blob.startswith("v1."):
        return None
    try:
        raw = base64.urlsafe_b64decode(blob[3:].encode())
    except Exception:
        return None
    if len(raw) < 49:
        return None
    nonce, tag, ct = raw[:16], raw[16:48], raw[48:]
    if not hmac.compare_digest(tag, hmac.new(k + b"mac", nonce + ct, hashlib.sha256).digest()):
        return None
    return bytes(a ^ b for a, b in zip(ct, _stream(k, nonce, len(ct)))).decode("utf-8", "ignore")
