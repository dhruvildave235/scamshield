"""PII redaction: runs BEFORE any text is sent to Granite or shown in the trace.
Pattern-based, so it REDUCES (not eliminates) the risk of leaking personal data."""
import re

# Order matters: more specific patterns first.
_PATTERNS = [
    ("EMAIL",   re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("UPI",     re.compile(r"\b[\w.\-]{2,}@(?:ok\w+|ybl|ibl|axl|paytm|apl|upi|sbi|hdfcbank|icici|axisbank|oksbi|okhdfcbank|okicici|okaxis)\b", re.I)),
    ("PAN",     re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}\b")),
    ("CARD",    re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("PHONE",   re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")),
    ("ACCOUNT", re.compile(r"\b\d{9,18}\b")),
]
_OTP_CTX = re.compile(r"(?i)(otp|code|pin|cvv|password|passcode)(\D{0,15})(\d{3,8})")
_NAME_CTX = re.compile(
    r"\b((?i:dear|hi|hello|mr\.?|mrs\.?|ms\.?|shri|smt))\s+"
    r"(?!(?i:customer|user|sir|madam|team|all|friend|valued|sir/madam)\b)"
    r"([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)")


def redact(text: str) -> str:
    """Return text with personal data replaced by placeholders like [PHONE]."""
    out = _OTP_CTX.sub(lambda m: f"{m.group(1)}{m.group(2)}[OTP]", text)
    out = _NAME_CTX.sub(lambda m: f"{m.group(1)} [NAME]", out)
    for label, pat in _PATTERNS:
        out = pat.sub(f"[{label}]", out)
    return out


if __name__ == "__main__":
    demo = ("Dear Rahul Shah, A/c 123456789012 debited Rs 5000. Your OTP is 482913. "
            "Call 9876543210 or pay to rahul@oksbi. Click http://sbi-kyc-update.xyz/login")
    print(redact(demo))