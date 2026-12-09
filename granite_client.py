"""Safe Granite wrapper: mock mode, kill switch, daily cap, cache, tiny outputs, graceful failure.
Returns None whenever Granite is unavailable so the app can fall back to the offline answer."""
import os, time, hashlib
import requests
from dotenv import load_dotenv

load_dotenv()

def _flag(name, default):
    return os.getenv(name, default).strip().lower() == "true"

API_KEY = os.getenv("WATSONX_APIKEY", "")
PROJECT_ID = os.getenv("WATSONX_PROJECT_ID", "")
BASE_URL = os.getenv("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")
MODEL_ID = os.getenv("GRANITE_MODEL_ID", "ibm/granite-4-h-small")
MOCK = _flag("MOCK_MODE", "true")
ENABLED = _flag("USE_GRANITE", "true")                  # kill switch
DAILY_CAP = int(os.getenv("GRANITE_DAILY_CAP", "150"))  # max Granite calls per day
MAX_TOKENS = int(os.getenv("GRANITE_MAX_TOKENS", "300"))
TOKEN_CAP = int(os.getenv("GRANITE_DAILY_TOKEN_CAP", "25000"))   # max tokens spent per day

_cache: dict[str, tuple] = {}
_usage = {"day": time.strftime("%Y-%m-%d"), "calls": 0, "tokens": 0}
_token = {"value": None, "exp": 0.0}
_last = {"err": ""}


def last_error() -> str:
    """Short, safe reason the last Granite call returned nothing (shown in the Agent Trace)."""
    return _last["err"] or "unknown"


def stats() -> dict:
    return {**_usage, "cap": DAILY_CAP, "token_cap": TOKEN_CAP, "mock": MOCK, "enabled": ENABLED, "model": MODEL_ID}


def _iam_token() -> str:
    if _token["value"] and time.time() < _token["exp"]:
        return _token["value"]
    r = requests.post("https://iam.cloud.ibm.com/identity/token",
                      headers={"Content-Type": "application/x-www-form-urlencoded"},
                      data={"grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": API_KEY},
                      timeout=30)
    r.raise_for_status()
    j = r.json()
    _token.update(value=j["access_token"], exp=time.time() + int(j.get("expires_in", 3600)) - 120)
    return _token["value"]


def ask(system: str, user: str, mock_reply: str = "[MOCK] Granite reply.", max_tokens: int | None = None) -> dict | None:
    """Returns {"text":..., "tokens":..., "cached":bool, "source":"granite|mock|cache"} or None."""
    _last["err"] = ""
    if not ENABLED:
        _last["err"] = "Granite switched off"
        return None
    key = hashlib.sha256((system + "\x00" + user).encode()).hexdigest()
    if key in _cache:
        text, trunc = _cache[key]
        return {"text": text, "tokens": 0, "cached": True, "source": "cache", "truncated": trunc}
    today = time.strftime("%Y-%m-%d")
    if _usage["day"] != today:
        _usage.update(day=today, calls=0, tokens=0)
    if MOCK:
        _cache[key] = (mock_reply, False)
        return {"text": mock_reply, "tokens": 0, "cached": False, "source": "mock", "truncated": False}
    if _usage["calls"] >= DAILY_CAP:
        _last["err"] = "daily call cap reached"
        return None
    if _usage["tokens"] >= TOKEN_CAP:
        _last["err"] = "daily token cap reached"
        return None
    if not API_KEY or not PROJECT_ID:
        _last["err"] = "credentials missing"
        return None
    try:
        r = requests.post(
            f"{BASE_URL}/ml/v1/text/chat?version=2025-02-11",
            headers={"Authorization": f"Bearer {_iam_token()}", "Content-Type": "application/json"},
            json={"model_id": MODEL_ID, "project_id": PROJECT_ID, "max_tokens": max_tokens or MAX_TOKENS,
                  "temperature": 0.2,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}]},
            timeout=45)
        if r.status_code != 200:
            _last["err"] = f"IBM returned HTTP {r.status_code}"
            return None
        j = r.json()
        text = j["choices"][0]["message"]["content"].strip()
        truncated = j["choices"][0].get("finish_reason") == "length"
        used = j.get("usage", {}).get("total_tokens", 0)
        _usage["calls"] += 1
        _usage["tokens"] += used
        _cache[key] = (text, truncated)
        return {"text": text, "tokens": used, "cached": False, "source": "granite", "truncated": truncated}
    except requests.exceptions.Timeout:
        _last["err"] = "request timed out"
        return None
    except Exception as e:
        _last["err"] = f"error ({type(e).__name__})"
        return None