"""ScamShield agent pipeline. Each agent is a small function; run_pipeline() returns the answer
plus an Agent Trace (what each agent did) for the UI. Only ONE Granite call per request."""
import re, time, unicodedata
import granite_client
from classifier import analyze
from kb_search import search, get_by_ids

LANG_NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati"}
DISCLAIMER = "Awareness guidance only. Not legal or financial advice."
RECOVER_IDS = ["debit-sms-not-you", "report-1930", "golden-hour", "report-not-fir", "zero-liability"]


def _trim_truncated(text):
    """If the model hit its length limit, drop the unfinished last line so the answer never ends mid-sentence."""
    lines = text.rstrip().split("\n")
    if len(lines) > 1:
        lines.pop()
    return "\n".join(lines).rstrip(" -:,") + " \u2026"


def _step(trace, agent, summary, t0):
    trace.append({"agent": agent, "summary": summary, "ms": int((time.perf_counter() - t0) * 1000)})


# ---- Agent 1: Intake -------------------------------------------------------------------------
def intake(text, mode, lang_hint=None):
    if lang_hint in LANG_NAMES:
        lang = lang_hint
    elif re.search(r"[\u0A80-\u0AFF]", text):
        lang = "gu"
    elif re.search(r"[\u0900-\u097F]", text):
        lang = "hi"
    else:
        lang = "en"
    return {"mode": mode, "lang": lang}


# ---- Agent 5: Checker (grounding check) ---------------------------------------------------------
def _ascii_digits(s):
    """Turn Gujarati/Hindi numerals (e.g. \u0aeb\u0ae6\u0ae6\u0ae6, \u096b\u0966\u0966\u0966) into 0-9 so '5000' written either way is the same number."""
    return "".join(str(unicodedata.decimal(c, "")) if unicodedata.decimal(c, None) is not None else c for c in s)


def checker(answer, allowed_text):
    """Reject answers that contain numbers (phone numbers, amounts, days) not found in the context."""
    answer, allowed_text = _ascii_digits(answer), _ascii_digits(allowed_text)
    answer = re.sub(r"(?m)^\s*\d+[.)]\s*", "", answer)          # ignore "1." list markers
    nums = set(re.findall(r"\d[\d,]*(?:\.\d+)?", answer))
    allowed = set(re.findall(r"\d[\d,]*(?:\.\d+)?", allowed_text))
    bad = sorted(n for n in nums if n not in allowed)
    return (len(bad) == 0 and len(answer.strip()) > 20), bad


# ---- Offline fallback answers (no Granite needed) -------------------------------------------------
def _fallback(mode, result, passages, lang):
    note = "" if lang == "en" else "(Offline mode: shown in English.)\n"
    if mode == "check":
        lines = [f"Risk level: {result['risk_level']} (score {result['risk_score']})."]
        if result["red_flags"]:
            lines += ["Warning signs found:"] + [f"- {f}" for f in result["red_flags"]]
        else:
            lines.append("No strong warning signs found, but stay careful.")
        lines.append("Do not click links or share OTP/PIN. Contact your bank using the number on your card or official app.")
        return note + "\n".join(lines)
    if not passages:
        return note + "I could not find this in my trusted sources. Please check your bank's official website, RBI or NPCI."
    return note + "\n".join(f"- {p['text']} (Source: {p['source_title']})" for p in passages)


def _context(passages):
    return "\n".join(f"[{p['id']}] {p['text']} (Source: {p['source_title']})" for p in passages)


def run_pipeline(text, mode="check", lang_hint=None):
    trace, t0 = [], time.perf_counter()
    text = (text or "").strip()[:800]                       # input limit protects quota
    if not text:
        return {"answer": "Please enter some text.", "trace": [], "sources": [], "risk": None}

    t = time.perf_counter(); ctx = intake(text, mode, lang_hint); lang = ctx["lang"]
    _step(trace, "Intake Agent", f"mode={mode}, language={LANG_NAMES[lang]}", t)

    t = time.perf_counter(); result = analyze(text); redacted = result["redacted_text"]
    _step(trace, "Privacy Filter", f"personal data masked -> \"{redacted[:90]}\"", t)

    result_view = None
    if mode == "check":
        t = time.perf_counter()
        _step(trace, "Scam Analyzer (ML + rules)",
              f"risk={result['risk_level']} ({result['risk_score']}), ml={result['ml_probability']}, flags={len(result['red_flags'])}", t)
        result_view = {k: result[k] for k in ("risk_level", "risk_score", "red_flags", "ml_probability")}
        query = " ".join(result["red_flags"]) + " " + redacted
        passages = search(query, 2) if (result["red_flags"] or result["risk_level"] != "LOW") else []
        if result["risk_level"] == "HIGH":                   # let the answer mention 1930 / cybercrime.gov.in truthfully
            have = {p["id"] for p in passages}
            passages = passages + [p for p in get_by_ids(["report-1930"]) if p["id"] not in have]
    elif mode == "recover":
        passages = get_by_ids(RECOVER_IDS)
    else:  # ask
        passages = search(redacted, 3)
        if passages and passages[0]["score"] < 0.15:          # weak match -> say "not found"
            passages = []
    t = time.perf_counter()
    _step(trace, "Retriever (RAG)", "found: " + (", ".join(p["id"] for p in passages) or "nothing"), t)

    context = _context(passages)
    sources, seen = [], set()
    for p in passages:                                       # one link per source
        if p["source_url"] not in seen:
            seen.add(p["source_url"])
            sources.append({"title": p["source_title"], "url": p["source_url"]})

    if mode in ("ask", "check") and not passages:            # nothing to ground on -> offline answer, no model call
        answer = _fallback(mode, result, passages, lang)
        _step(trace, "Response Agent", "no warning signs / no trusted source matched -> offline answer, no model call", time.perf_counter())
        return {"answer": answer + "\n\n" + DISCLAIMER, "trace": trace, "sources": [], "redacted": redacted, "risk": result_view}

    system = (f"You are ScamShield, a digital financial safety assistant for Indian users. "
              f"Use ONLY the facts in CONTEXT. Never invent phone numbers, amounts, rules or links. Do not write any number (minutes, days, amounts, phone numbers) that is not in CONTEXT or MESSAGE. "
              f"Reply in {LANG_NAMES[lang]}, simple words, under {90 if lang != 'en' else 130} words. Start directly with the answer, with no title. "
              + {"check": "Format: one-line verdict, 3 short bullets on why, 2 short bullets on what to do now.",
                 "ask": "Answer the question directly, then one safety tip.",
                 "recover": "Give a numbered action plan, most urgent first, max 6 steps."}[mode])
    user = f"CONTEXT:\n{context}\n\n"
    if mode == "check":
        user += f"MESSAGE (personal data masked): {redacted}\nRISK: {result['risk_level']} ({result['risk_score']})\nWARNING SIGNS: {'; '.join(result['red_flags']) or 'none found'}"
    elif mode == "recover":
        user += f"WHAT HAPPENED (personal data masked): {redacted}"
    else:
        user += f"QUESTION: {redacted}"

    t = time.perf_counter()
    g = granite_client.ask(system, user, mock_reply=_fallback(mode, result, passages, "en").replace("(Offline mode: shown in English.)\n", "[MOCK Granite] "), max_tokens=(520 if lang in ("hi", "gu") else 300))
    if g is None:
        _step(trace, "Explainer (Granite)", f"Granite unavailable ({granite_client.last_error()}) -> offline fallback used", t)
        answer, grounded = _fallback(mode, result, passages, lang), True
    else:
        text_out = _trim_truncated(g["text"]) if g.get("truncated") else g["text"]
        _step(trace, "Explainer (Granite)", f"source={g['source']}, tokens={g['tokens']}"
              + (", output trimmed (hit length limit)" if g.get("truncated") else ""), t)
        t = time.perf_counter()
        ok, bad = checker(text_out, context + " " + redacted + " " + (str(result["risk_score"]) + " " + str(result["ml_probability"]) if mode == "check" else ""))
        _step(trace, "Checker", "grounded in sources" if ok else f"rejected, unsupported numbers {bad} -> offline fallback", t)
        answer = text_out if ok else _fallback(mode, result, passages, lang)

    return {"answer": answer + "\n\n" + DISCLAIMER, "trace": trace, "sources": sources, "redacted": redacted,
            "risk": result_view, "total_ms": int((time.perf_counter() - t0) * 1000)}