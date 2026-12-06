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
        from google.genai import types as _t  # a hung request must never hold a worker for minutes
        _client = genai.Client(vertexai=True, project=config.PROJECT or None, location=config.LOCATION,
                               http_options=_t.HttpOptions(timeout=45_000))
    return _client


def thinking(level: str):
    """ThinkingConfig for a level name, or None to use the model's default."""
    if not level:
        return None
    from google.genai import types
    return types.ThinkingConfig(thinking_level=getattr(types.ThinkingLevel, level.upper()))


def _generate(model: str, contents, **cfg):
    """generate_content with short thinking; retries once without it if a model doesn't accept the setting."""
    from google.genai import types
    th = thinking(config.FAST_THINKING)
    try:
        return client().models.generate_content(model=model, contents=contents,
                                                config=types.GenerateContentConfig(**cfg, **({"thinking_config": th} if th else {})))
    except Exception as e:  # noqa: BLE001
        if th is None or "think" not in str(e).lower():
            raise
        log.warning("model %s rejected thinking_config; retrying without it", model)
        return client().models.generate_content(model=model, contents=contents, config=types.GenerateContentConfig(**cfg))


def json_call(model: str, prompt: str, schema: dict | None = None, parts: list | None = None, temperature: float = 0.2):
    """Ask Gemini for JSON. Returns the parsed object, or None on any failure (callers fall back)."""
    if config.OFFLINE:
        return None
    try:
        r = _generate(model, [*(parts or []), prompt], temperature=temperature, response_mime_type="application/json",
                      **({"response_schema": schema} if schema else {}))
        return json.loads(r.text)
    except Exception as e:  # noqa: BLE001
        log.warning("gemini json_call failed: %r", e)
        return None


def text_call(model: str, prompt: str, temperature: float = 0.3) -> str | None:
    if config.OFFLINE:
        return None
    try:
        r = _generate(model, prompt, temperature=temperature)
        return (r.text or "").strip() or None
    except Exception as e:  # noqa: BLE001
        log.warning("gemini text_call failed: %r", e)
        return None


def pcm_to_wav(pcm: bytes, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return buf.getvalue()
