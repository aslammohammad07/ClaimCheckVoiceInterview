"""Phase 2: speech-to-text and delivery metrics.

transcribe()      sends recorded audio to a Whisper endpoint and returns text + timings
speech_metrics()  turns the word timings into pace and pause numbers

Uses plain HTTP (httpx) against any OpenAI-compatible
/audio/transcriptions endpoint, so it works with Groq out of the box.
"""
import os
import re

import httpx
from dotenv import load_dotenv

load_dotenv()

MAX_AUDIO_BYTES = 20 * 1024 * 1024  # provider limit is 25 MB; stay under it
LONG_PAUSE = 1.5       # seconds of silence between words that counts as a long pause
SLOW_START = 6.0       # seconds before the first word that counts as a slow start
MIN_WORDS_FOR_PACE = 8  # pace is meaningless for a 3-word answer


def _settings() -> tuple[str, str, str, str]:
    """STT can use its own provider, or fall back to the LLM settings."""
    key = os.getenv("STT_API_KEY") or os.getenv("LLM_API_KEY")
    base = (os.getenv("STT_BASE_URL") or os.getenv("LLM_BASE_URL") or "").rstrip("/")
    model = os.getenv("STT_MODEL") or "whisper-large-v3-turbo"
    lang = os.getenv("STT_LANGUAGE") or "en"
    return key, base, model, lang


# ---------- metrics (pure Python) ----------

def speech_metrics(words: list[dict], duration: float, text: str) -> dict:
    """words = [{"word": str, "start": float, "end": float}, ...] from Whisper."""
    count = len(re.findall(r"[A-Za-z0-9']+", text))
    out = {
        "duration": round(duration, 1), "words": count, "wpm": None,
        "first_word_delay": None, "long_pauses": 0, "longest_pause": 0.0,
    }
    timed = [w for w in words if "start" in w and "end" in w]
    if not timed:
        return out

    first, last = timed[0]["start"], timed[-1]["end"]
    out["first_word_delay"] = round(first, 1)
    span = last - first
    if count >= MIN_WORDS_FOR_PACE and span > 1:
        out["wpm"] = round(count / span * 60)

    gaps = [timed[i + 1]["start"] - timed[i]["end"] for i in range(len(timed) - 1)]
    long_gaps = [g for g in gaps if g >= LONG_PAUSE]
    out["long_pauses"] = len(long_gaps)
    out["longest_pause"] = round(max(gaps), 1) if gaps else 0.0
    return out


def is_hesitant(speech: dict | None) -> bool:
    """Used by the engine: did the candidate sound unsure?"""
    if not speech:
        return False
    delay = speech.get("first_word_delay")
    return bool((delay is not None and delay >= SLOW_START)
                or speech.get("long_pauses", 0) >= 3)


def pace_label(wpm: int | None) -> str | None:
    if wpm is None:
        return None
    if wpm > 180:
        return "fast"
    if wpm < 100:
        return "slow"
    return "good"


# ---------- Whisper call ----------

def transcribe(audio: bytes, filename: str, content_type: str,
               hint: str = "") -> dict:
    """Return {"text", "duration", "words", "metrics"}. Raises RuntimeError with a
    plain-English message for any provider problem."""
    if os.getenv("MOCK_LLM") == "1":
        words = []
        t = 1.2  # pretend there was a short pause before speaking
        for w in ("I built the project with React and Express and I think "
                  "it handled login using JSON web tokens").split():
            words.append({"word": w, "start": round(t, 2), "end": round(t + 0.28, 2)})
            t += 0.38
        text = " ".join(w["word"] for w in words)
        return {"text": text, "duration": round(t + 0.5, 1), "words": words,
                "metrics": speech_metrics(words, t + 0.5, text)}

    key, base, model, lang = _settings()
    if not key or not base:
        raise RuntimeError(
            "Speech-to-text needs LLM_API_KEY and LLM_BASE_URL (or STT_API_KEY and "
            "STT_BASE_URL) in backend/.env."
        )

    data = {
        "model": model,
        "response_format": "verbose_json",
        "timestamp_granularities[]": ["word", "segment"],
        "language": lang,
        "temperature": "0",
    }
    if hint.strip():
        data["prompt"] = hint.strip()[:400]  # vocabulary hint, provider cap is ~224 tokens

    try:
        resp = httpx.post(
            f"{base}/audio/transcriptions",
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (filename or "answer.webm", audio, content_type or "audio/webm")},
            data=data,
            timeout=60.0,
        )
    except httpx.HTTPError:
        raise RuntimeError(
            "Could not reach the speech-to-text provider. Check your internet connection "
            "and LLM_BASE_URL in backend/.env."
        )

    if resp.status_code != 200:
        _raise_for_status(resp, model)

    try:
        body = resp.json()
    except ValueError:
        raise RuntimeError("The speech-to-text provider sent back something unreadable.")

    text = (body.get("text") or "").strip()
    words = body.get("words") or []
    duration = body.get("duration")
    if duration is None:
        duration = words[-1]["end"] if words else 0.0
    return {"text": text, "duration": float(duration), "words": words,
            "metrics": speech_metrics(words, float(duration), text)}


def _raise_for_status(resp: httpx.Response, model: str) -> None:
    code = resp.status_code
    try:
        detail = resp.json().get("error", {}).get("message") or ""
    except ValueError:
        detail = ""
    if code == 401:
        raise RuntimeError("The API key was rejected. Check LLM_API_KEY in backend/.env.")
    if code == 404:
        other = "whisper-large-v3" if "turbo" in model else "whisper-large-v3-turbo"
        raise RuntimeError(
            f"The speech model '{model}' was not found for your key. Set STT_MODEL in "
            f"backend/.env to a Whisper model your account can use (for example {other})."
        )
    if code == 413:
        raise RuntimeError("The recording is too large. Record a shorter answer.")
    if code == 429:
        raise RuntimeError("Rate limit reached. Wait a minute and try again.")
    raise RuntimeError(f"The speech-to-text provider returned an error ({code}). {detail}".strip())
