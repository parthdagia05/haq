"""Speech adapters. Sarvam AI (Indian-language STT/TTS) when SARVAM_API_KEY is set;
otherwise the browser's own Web Speech engine is used client-side and these return None."""
import base64
import logging

import httpx

from . import config

log = logging.getLogger("haq.speech")
SARVAM = "https://api.sarvam.ai"


async def transcribe(wav: bytes, language: str = "unknown") -> dict | None:
    """-> {"text", "language", "confidence"} or None if Sarvam isn't configured / fails."""
    if not config.SARVAM_API_KEY or not wav:
        return None
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(
                f"{SARVAM}/speech-to-text",
                headers={"api-subscription-key": config.SARVAM_API_KEY},
                files={"file": ("turn.wav", wav, "audio/wav")},
                data={"model": config.SARVAM_STT_MODEL, "language_code": language, "mode": "codemix"},
            )
            if r.status_code == 400 and "mode" in r.text:  # older models don't take `mode`
                r = await c.post(
                    f"{SARVAM}/speech-to-text",
                    headers={"api-subscription-key": config.SARVAM_API_KEY},
                    files={"file": ("turn.wav", wav, "audio/wav")},
                    data={"model": config.SARVAM_STT_MODEL, "language_code": language},
                )
            r.raise_for_status()
            j = r.json()
            return {
                "text": j.get("transcript", ""),
                "language": j.get("language_code") or language,
                "confidence": j.get("language_probability"),
            }
    except Exception as e:  # network, auth, quota: caller falls back to asking again / keypad
        log.warning("Sarvam STT failed: %s", e)
        return None


async def synthesize(text: str, language: str = "hi-IN") -> bytes | None:
    if not config.SARVAM_API_KEY or not text.strip():
        return None
    body = {
        "text": text[:2500],
        "language_code": language,
        "target_language_code": language,  # older API versions name the field this way
        "model": config.SARVAM_TTS_MODEL,
        "speaker": config.SARVAM_TTS_SPEAKER,
        "pace": 0.85,  # slower than default: rural listeners, amounts and numbers
        "speech_sample_rate": 22050,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{SARVAM}/text-to-speech", json=body,
                             headers={"api-subscription-key": config.SARVAM_API_KEY})
            if r.status_code in (400, 422):
                body.pop("target_language_code", None)
                r = await c.post(f"{SARVAM}/text-to-speech", json=body,
                                 headers={"api-subscription-key": config.SARVAM_API_KEY})
            r.raise_for_status()
            audios = r.json().get("audios") or []
            return base64.b64decode(audios[0]) if audios else None
    except Exception as e:
        log.warning("Sarvam TTS failed: %s", e)
        return None
