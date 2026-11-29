"""Optional LLM fallback for utterances the rule-based NLU can't resolve
(heavy dialect, long rambling descriptions, names buried in a sentence).

Provider order: Claude (ANTHROPIC_API_KEY) -> Sarvam LLM (SARVAM_API_KEY, same key as
speech, free credit) -> none. It only *extracts* structured fields. It never computes
money or decides eligibility; that is rules.py. With no key, every call returns None.
"""
import json
import logging
import re

import httpx

from . import config

log = logging.getLogger("haq.llm")
_client = None

SYSTEM = (
    "You help HAQ, a voice helpline for rural workers in Chhatarpur, Madhya Pradesh, under India's "
    "VB-G RAM G rural job guarantee scheme. Callers speak Hindi, Bundeli, or Hindi mixed with English, "
    "transcribed by speech recognition that may contain errors. Extract only what the caller actually "
    "said; use null when a field was not said. Never invent numbers or names."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": ["string", "null"],
                   "enum": ["wages_unpaid", "work_not_given", "status_check", "other", None]},
        "yes_no": {"type": ["boolean", "null"]},
        "digits": {"type": ["string", "null"], "description": "Every digit spoken, concatenated"},
        "person_name": {"type": ["string", "null"], "description": "Name in Devanagari, no honorifics"},
        "days_ago": {"type": ["integer", "null"]},
        "english_gloss": {"type": "string", "description": "Short English translation of the utterance"},
    },
    "required": ["intent", "yes_no", "digits", "person_name", "days_ago", "english_gloss"],
    "additionalProperties": False,
}


def _get():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=12, max_retries=1)
    return _client


def _prompt(utterance: str, expecting: str) -> str:
    return (f"The helpline just asked the caller for: {expecting}.\n"
            f"Caller said (transcript): «{utterance}»")


def _parse_json(text: str) -> dict | None:
    """Lenient parse + normalise: LLMs answer "yes" for true, "20" for 20, add code fences, etc."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    d = json.loads(m.group(0))
    yn = d.get("yes_no")
    if isinstance(yn, str):
        yn = {"yes": True, "true": True, "haan": True, "no": False, "false": False, "nahi": False}.get(yn.strip().lower())
    ago = d.get("days_ago")
    try:
        ago = int(ago) if ago not in (None, "") else None
    except (TypeError, ValueError):
        ago = None
    digits = "".join(c for c in str(d.get("digits") or "") if c.isdigit()) or None
    intent = d.get("intent") if d.get("intent") in ("wages_unpaid", "work_not_given", "status_check", "other") else None
    name = d.get("person_name") if isinstance(d.get("person_name"), str) and d.get("person_name").strip() else None
    return {"intent": intent, "yes_no": yn if isinstance(yn, bool) else None, "digits": digits,
            "person_name": name, "days_ago": ago, "english_gloss": str(d.get("english_gloss") or "")}


def _extract_sarvam(utterance: str, expecting: str) -> dict | None:
    """Sarvam's Indian-language LLM via its OpenAI-style chat endpoint."""
    try:
        r = httpx.post(
            "https://api.sarvam.ai/v1/chat/completions",
            headers={"api-subscription-key": config.SARVAM_API_KEY},
            json={"model": config.SARVAM_LLM_MODEL, "temperature": 0.1, "max_tokens": 400,
                  "reasoning_effort": None,  # no thinking: ~0.3 s instead of ~15 s, fine for extraction
                  "messages": [
                      {"role": "system", "content": SYSTEM + " Reply with ONLY one JSON object with keys: "
                       + ", ".join(SCHEMA["properties"]) + ". intent is one of wages_unpaid, work_not_given, "
                       "status_check, other, or null."},
                      {"role": "user", "content": _prompt(utterance, expecting)}]},
            timeout=8,
        )
        r.raise_for_status()
        return _parse_json(r.json()["choices"][0]["message"]["content"])
    except Exception as e:
        log.warning("Sarvam LLM extract failed, using rules only: %s", e)
        return None


def extract(utterance: str, expecting: str) -> dict | None:
    if not utterance.strip():
        return None
    if not config.ANTHROPIC_API_KEY:
        from .speech import sarvam_available
        return _extract_sarvam(utterance, expecting) if sarvam_available(spend=True) else None
    try:
        resp = _get().beta.messages.create(
            model=config.HAQ_LLM_MODEL,
            max_tokens=1024,
            system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": _prompt(utterance, expecting)}],
        )
        if resp.stop_reason == "refusal":
            return None
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return json.loads(text) if text else None
    except Exception as e:
        log.warning("LLM extract failed, using rules only: %s", e)
        return None
