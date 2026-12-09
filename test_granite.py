"""ScamShield - one-call Granite test. Safe by default (MOCK_MODE=true).
Run:  python test_granite.py
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("WATSONX_APIKEY", "")
PROJECT_ID = os.getenv("WATSONX_PROJECT_ID", "")
BASE_URL = os.getenv("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")
MODEL_ID = os.getenv("GRANITE_MODEL_ID", "ibm/granite-3-3-8b-instruct")
MOCK = os.getenv("MOCK_MODE", "true").strip().lower() == "true"

MAX_TOKENS = 60  # keep tiny: protects your free quota


def get_iam_token() -> str:
    r = requests.post(
        "https://iam.cloud.ibm.com/identity/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": API_KEY},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def ask_granite(prompt: str) -> dict:
    if MOCK:
        return {"text": "[MOCK] A phishing SMS is a fake message that tricks you into sharing money or details.",
                "tokens": 0}
    if not API_KEY or not PROJECT_ID:
        raise SystemExit("Missing WATSONX_APIKEY or WATSONX_PROJECT_ID in .env")
    r = requests.post(
        f"{BASE_URL}/ml/v1/text/chat?version=2025-02-11",
        headers={"Authorization": f"Bearer {get_iam_token()}",
                 "Content-Type": "application/json"},
        json={"model_id": MODEL_ID, "project_id": PROJECT_ID,
              "messages": [{"role": "user", "content": prompt}],
              "max_tokens": MAX_TOKENS},
        timeout=60,
    )
    if r.status_code != 200:
        raise SystemExit(f"Granite call failed ({r.status_code}): {r.text[:400]}")
    data = r.json()
    return {"text": data["choices"][0]["message"]["content"],
            "tokens": data.get("usage", {}).get("total_tokens", "?")}


if __name__ == "__main__":
    print(f"Mode: {'MOCK (no quota used)' if MOCK else 'REAL (uses quota)'} | Model: {MODEL_ID}")
    out = ask_granite("Explain what a phishing SMS is in one sentence.")
    print("Reply :", out["text"])
    print("Tokens:", out["tokens"])
