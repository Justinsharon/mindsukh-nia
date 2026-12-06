"""Kintsugi DAM in shadow mode (research). Only for people who opted in to voice research.

Runs in every voice conversation with Nia: onboarding, daily voice check-ins and calls. Every ~32 s of the person's
speech goes, in memory, to the private mindsukh-voice service; nothing is stored but the
result. Results live in their own collection, voiceResearch/{sessionId}, which only counsellors can read. They are
never shown to the employee or HR, never feed the HR aggregates, and "forget me" deletes them.
DAM is English-trained and unvalidated for Hindi and Hinglish: a research signal for clinicians, not a diagnosis."""
from __future__ import annotations
import logging
from . import config, store

log = logging.getLogger("mindsukh.voice_research")
CLIP_SECONDS = 32          # one score per ~32 s of the person's audio, all through the conversation
MIN_TAIL_SECONDS = 20      # at the end of a call, a shorter remainder is still scored if it has at least this much
MAX_CLIPS = 12             # per conversation (~6 minutes of speech), so one long call can't run up the bill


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


def save(uid: str, sid: str, result: dict, language: str, mode: str = "call", idx: int = 0) -> None:
    """One document per scored clip: voiceResearch/{sessionId}-{n}. Mode says where it came from:
    onboarding, checkin or call (Nia conversations)."""
    store.set(f"voiceResearch/{sid}-{idx}", {"uid": uid, "sessionId": sid, "mode": mode, "clip": idx, "language": language,
                                              "at": store.now(), **result}, merge=False)


def for_person(uid: str, sids: list[str] | None = None, limit: int = 20) -> dict | None:
    """For the counsellor console: the latest result (preferring this alert's conversations), each conversation's
    highest band, and the person's history across onboarding, check-ins and calls, newest first."""
    rows = sorted([d for d in store.list_docs("voiceResearch", 5000) if d.get("uid") == uid], key=lambda d: d.get("at", 0))
    if not rows:
        return None
    here = [d for d in rows if sids and d.get("sessionId") in sids]
    latest = (here or rows)[-1]
    by_conv: dict[str, dict] = {}
    for d in rows:
        c = by_conv.setdefault(d["sessionId"], {"sessionId": d["sessionId"], "mode": d.get("mode", "call"), "at": d.get("at", 0),
                                               "clips": 0, "depression": 0, "anxiety": 0})
        c["clips"] += 1; c["at"] = max(c["at"], d.get("at", 0))
        c["depression"] = max(c["depression"], int(d.get("depression", 0))); c["anxiety"] = max(c["anxiety"], int(d.get("anxiety", 0)))
    history = sorted(by_conv.values(), key=lambda c: -c["at"])[:limit]
    return {**latest, "history": history, "language": latest.get("language")}


def for_sessions(sids: list[str]) -> dict | None:
    """Back-compat: the latest result among these conversations."""
    found = [d for d in store.list_docs("voiceResearch", 5000) if d.get("sessionId") in set(s for s in sids if s)]
    return max(found, key=lambda d: d.get("at", 0)) if found else None


def forget(uid: str) -> int:
    n = 0
    for d in store.list_docs("voiceResearch", 5000):
        if d.get("uid") == uid:
            store.delete(f"voiceResearch/{d['id']}"); n += 1
    return n
