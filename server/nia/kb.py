"""Knowledge base: M00 + M01 go in Nia's system prompt; pathway modules are searched by a tool."""
from __future__ import annotations
import pathlib, re

_HERE = pathlib.Path(__file__).resolve().parent
KB_DIR = _HERE / "kb" if (_HERE / "kb").is_dir() else _HERE.parent / "kb"  # packaged (Agent Engine) or repo layout


def _read(name: str) -> str:
    for p in KB_DIR.glob(f"{name}*.md"):
        return p.read_text(encoding="utf-8")
    return ""


def core_prompt() -> str:
    return _read("M00") + "\n\n" + _read("M01")


_SECTIONS: list[tuple[str, str]] = []


def _load_sections() -> None:
    for mod in ("M02", "M03", "M04", "M07"):
        text = _read(mod)
        title = text.splitlines()[0].lstrip("# ") if text else mod
        for chunk in re.split(r"\n(?=## )", text):
            if len(chunk.strip()) > 80:
                _SECTIONS.append((f"{title} :: {chunk.splitlines()[0].lstrip('# ')}", chunk.strip()))


def search(query: str, k: int = 2) -> list[dict]:
    """Small keyword search over the pathway modules (swap for Vertex AI RAG Engine via RAG_CORPUS)."""
    if not _SECTIONS:
        _load_sections()
    words = [w for w in re.findall(r"[a-z]+", query.lower()) if len(w) > 2]
    scored = []
    for title, body in _SECTIONS:
        low = body.lower()
        score = sum(low.count(w) for w in words) + 3 * sum(w in title.lower() for w in words)
        if score:
            scored.append((score, title, body))
    scored.sort(reverse=True)
    return [{"source": t, "guidance": b[:2500]} for _, t, b in scored[:k]]
