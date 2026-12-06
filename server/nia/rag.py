"""Knowledge retrieval: Vertex AI RAG Engine (Gemini Embedding 2) with the local keyword search as fallback.
The corpus is built once by scripts/build_rag.py from server/kb (M02, M03, M04, M07)."""
from __future__ import annotations
import logging
from . import config, kb

log = logging.getLogger("mindsukh.rag")
_session = None


def _authed():
    global _session
    if _session is None:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        _session = AuthorizedSession(creds)
    return _session


def search(query: str, k: int = 3) -> tuple[list[dict], str]:
    """Returns (results, engine). engine is "rag_engine" or "keyword"."""
    if config.RAG_CORPUS and not config.OFFLINE:
        try:
            loc = config.RAG_CORPUS.split("/locations/")[1].split("/")[0]
            parent = config.RAG_CORPUS.split("/ragCorpora/")[0]
            r = _authed().post(f"https://{loc}-aiplatform.googleapis.com/v1/{parent}:retrieveContexts", json={
                "vertex_rag_store": {"rag_resources": [{"rag_corpus": config.RAG_CORPUS}]},
                "query": {"text": query, "rag_retrieval_config": {"top_k": k}}}, timeout=8)
            r.raise_for_status()
            ctx = (r.json().get("contexts") or {}).get("contexts", [])
            if ctx:
                return [{"source": c.get("sourceDisplayName") or c.get("sourceUri", "KB"), "guidance": c.get("text", "")[:2500]}
                        for c in ctx], "rag_engine"
        except Exception as e:  # noqa: BLE001
            log.warning("RAG Engine retrieval failed, using keyword search: %r", e)
    return kb.search(query, k=min(k, 2)), "keyword"
