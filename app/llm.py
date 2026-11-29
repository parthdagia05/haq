"""Optional Claude fallback for utterances the rule-based NLU can't resolve
(heavy dialect, long rambling descriptions, names buried in a sentence).

It only *extracts* structured fields. It never computes money or decides eligibility;
that is rules.py. If ANTHROPIC_API_KEY is unset, every function returns None.
"""
import json
import logging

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


def extract(utterance: str, expecting: str) -> dict | None:
    if not config.ANTHROPIC_API_KEY or not utterance.strip():
        return None
    try:
        resp = _get().beta.messages.create(
            model=config.HAQ_LLM_MODEL,
            max_tokens=1024,
            system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content":
                       f"The helpline just asked the caller for: {expecting}.\n"
                       f"Caller said (transcript): «{utterance}»"}],
        )
        if resp.stop_reason == "refusal":
            return None
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return json.loads(text) if text else None
    except Exception as e:
        log.warning("LLM extract failed, using rules only: %s", e)
        return None
