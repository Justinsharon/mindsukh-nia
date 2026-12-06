"""Kintsugi DAM in shadow mode (research). Only for people who opted in to voice research.

About 30 s of the person's speech goes, in memory, to the private mindsukh-voice service; nothing is stored but the
result. Results live in their own collection, voiceResearch/{sessionId}, which only counsellors can read. They are
never shown to the employee or HR, never feed the HR aggregates, and "forget me" deletes them.
DAM is English-trained and unvalidated for Hindi and Hinglish: a research signal for clinicians, not a diagnosis."""
from __future__ import annotations
import logging
from . import config, store

log = logging.getLogger("mindsukh.voice_research")
CLIP_SECONDS = 32


def enabled_for(uid: str) -> bool:
    if not (config.VOICE_RESEARCH and config.VOICE_RESEARCH_URL):
        return False
    return bool(((store.get(f"users/{uid}") or {}).get("consent") or {}).get("voiceResearch"))


def score(pcm16k: bytes) -> dict | None:
    """Calls the IAM-protected service with this app's own identity (ID token from the metadata server)."""
    try:
        import requests
        import google.auth.transport.requests
        from google.oauth2 import id_token
        tok = id_token.fetch_id_token(google.auth.transport.requests.Request(), config.VOICE_RESEARCH_URL)
        r = requests.post(config.VOICE_RESEARCH_URL.rstrip("/") + "/score", data=pcm16k, timeout=180,
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/octet-stream"})
        if r.status_code != 200:
            log.warning("voice research service returned %s: %s", r.status_code, r.text[:200])
            return None
        return r.json()
    except Exception as e:  # noqa: BLE001  research must never affect the call
        log.warning("voice research call failed: %r", e)
        return None


def save(uid: str, sid: str, result: dict, language: str) -> None:
    store.set(f"voiceResearch/{sid}", {"uid": uid, "sessionId": sid, "language": language, "at": store.now(), **result},
              merge=False)


def for_sessions(sids: list[str]) -> dict | None:
    """Most recent result among an alert's sessions, for the counsellor console."""
    found = [d for d in (store.get(f"voiceResearch/{s}") for s in sids if s) if d]
    return max(found, key=lambda d: d.get("at", 0)) if found else None


def forget(uid: str) -> int:
    n = 0
    for d in store.list_docs("voiceResearch", 5000):
        if d.get("uid") == uid:
            store.delete(f"voiceResearch/{d['id']}"); n += 1
    return n
