"""ScamShield Flask entry point. Never logs or stores raw user text."""
import os
import time
from flask import Flask, request, jsonify, send_from_directory
from agents import run_pipeline
import granite_client

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# static_folder=None: nothing in this folder (.env, *.py) can ever be served by accident.
app = Flask(__name__, static_folder=None)

# ── Rate limiting: per IP, in memory (run gunicorn with ONE worker so the count is shared) ──
_rate: dict[str, list[float]] = {}
WINDOW = 3600      # seconds
LIMIT = 10         # requests per IP per hour
MAX_CHARS = 800


def _client_ip() -> str:
    # Behind a proxy (Render) the LAST X-Forwarded-For entry is the one the proxy added;
    # the first entry can be faked by the caller.
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",")[-1].strip()
    return request.remote_addr or "unknown"


def _allowed(ip: str) -> bool:
    now = time.time()
    hits = [t for t in _rate.get(ip, []) if now - t < WINDOW]
    ok = len(hits) < LIMIT
    if ok:
        hits.append(now)
    _rate[ip] = hits
    if len(_rate) > 5000:                      # keep memory bounded
        for k in [k for k, v in _rate.items() if not v or now - v[-1] >= WINDOW]:
            _rate.pop(k, None)
    return ok


def _json(payload, status=200):
    resp = jsonify(payload)
    resp.status_code = status
    resp.headers["Cache-Control"] = "no-store"  # don't let browsers/proxies cache user results
    return resp


# ── Pages (explicit routes only) ────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(BASE_DIR, "Index.html")


@app.route("/Style.css")
def style():
    return send_from_directory(BASE_DIR, "Style.css")


# ── API ──────────────────────────────────────────────────────────────────────
@app.route("/api/health")
def health():
    return _json({"status": "ok"})


@app.route("/api/usage")
def usage():
    return _json(granite_client.stats())


@app.route("/api/analyze", methods=["POST"])
def analyze():
    if not _allowed(_client_ip()):
        resp = _json({"error": "Too many requests. The limit is 10 analyses per hour. Please try again later."}, 429)
        resp.headers["Retry-After"] = str(WINDOW)
        return resp

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return _json({"error": "Send a JSON body."}, 400)

    text = body.get("text")
    mode = body.get("mode", "check")
    lang = body.get("lang") or None

    if not isinstance(text, str) or not text.strip():
        return _json({"error": "No text provided."}, 400)
    text = text.strip()
    if len(text) > MAX_CHARS:
        return _json({"error": f"Input exceeds {MAX_CHARS} characters. Please shorten your message."}, 400)
    if mode not in ("check", "ask", "recover"):
        return _json({"error": "mode must be 'check', 'ask' or 'recover'."}, 400)
    if lang not in ("en", "hi", "gu", None):
        return _json({"error": "lang must be 'en', 'hi', 'gu' or null."}, 400)

    try:
        return _json(run_pipeline(text, mode=mode, lang_hint=lang))
    except Exception:                          # never echo the user's text in errors
        return _json({"error": "Something went wrong. Please try again."}, 500)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
