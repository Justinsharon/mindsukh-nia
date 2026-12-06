"""Shared Gemini helpers (Vertex / Gemini Enterprise Agent Platform). Every caller has a non-AI fallback."""
from __future__ import annotations
import io, json, logging, wave
from . import config

log = logging.getLogger("mindsukh.ai")
_client = None


def client():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(vertexai=True, project=config.PROJECT or None, location=config.LOCATION)
    return _client


def json_call(model: str, prompt: str, schema: dict | None = None, parts: list | None = None, temperature: float = 0.2):
    """Ask Gemini for JSON. Returns the parsed object, or None on any failure (callers fall back)."""
    if config.OFFLINE:
        return None
    try:
        from google.genai import types
        cfg = types.GenerateContentConfig(temperature=temperature, response_mime_type="application/json",
                                          **({"response_schema": schema} if schema else {}))
        r = client().models.generate_content(model=model, contents=[*(parts or []), prompt], config=cfg)
        return json.loads(r.text)
    except Exception as e:  # noqa: BLE001
        log.warning("gemini json_call failed: %r", e)
        return None


def text_call(model: str, prompt: str, temperature: float = 0.3) -> str | None:
    if config.OFFLINE:
        return None
    try:
        from google.genai import types
        r = client().models.generate_content(model=model, contents=prompt,
                                             config=types.GenerateContentConfig(temperature=temperature))
        return (r.text or "").strip() or None
    except Exception as e:  # noqa: BLE001
        log.warning("gemini text_call failed: %r", e)
        return None


def pcm_to_wav(pcm: bytes, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return buf.getvalue()
