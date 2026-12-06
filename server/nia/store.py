"""Firestore access. With OFFLINE=true an in-memory store stands in, for local tests."""
from __future__ import annotations
import time, uuid, copy
from typing import Any
from . import config

_db = None
_mem: dict[str, dict[str, Any]] = {}


def db():
    global _db
    if _db is None and not config.OFFLINE:
        from google.cloud import firestore
        _db = firestore.Client(project=config.PROJECT or None)
    return _db


def now() -> float:
    return time.time()


def get(path: str) -> dict | None:
    if config.OFFLINE:
        d = _mem.get(path)
        return copy.deepcopy(d) if d else None
    snap = db().document(path).get()
    return snap.to_dict() if snap.exists else None


def set(path: str, data: dict, merge: bool = True) -> None:
    if config.OFFLINE:
        cur = _mem.get(path, {}) if merge else {}
        cur.update(copy.deepcopy(data))
        _mem[path] = cur
        return
    db().document(path).set(data, merge=merge)


def add(collection: str, data: dict) -> str:
    doc_id = uuid.uuid4().hex[:20]
    set(f"{collection}/{doc_id}", data, merge=False)
    return doc_id


def list_docs(collection: str, limit: int = 50) -> list[dict]:
    if config.OFFLINE:
        pre = collection + "/"
        out = [dict(v, id=k[len(pre):]) for k, v in _mem.items() if k.startswith(pre) and "/" not in k[len(pre):]]
        return out[-limit:]
    return [dict(s.to_dict(), id=s.id) for s in db().collection(collection).limit(limit).stream()]


def where(collection: str, field: str, value, limit: int = 2000) -> list[dict]:
    """Documents in a collection whose field equals value: one indexed query instead of reading the whole collection."""
    if config.OFFLINE:
        return [d for d in list_docs(collection, 100000) if d.get(field) == value][-limit:]
    from google.cloud.firestore_v1.base_query import FieldFilter
    q = db().collection(collection).where(filter=FieldFilter(field, "==", value)).limit(limit)
    return [dict(s.to_dict(), id=s.id) for s in q.stream()]


def delete(path: str) -> None:
    if config.OFFLINE:
        _mem.pop(path, None); return
    db().document(path).delete()


def watch(path: str, callback) -> Any:
    """Calls callback(dict) whenever the document changes. Returns an object with .unsubscribe()."""
    if config.OFFLINE:
        class _N:
            def unsubscribe(self): pass
        return _N()
    def _on(snaps, changes, read_time):
        for s in snaps:
            if s.exists:
                callback(s.to_dict())
    return db().document(path).on_snapshot(_on)
