"""Phase 10.30: Shopping collections, favourites, recently viewed, and side-by-side comparison."""

from __future__ import annotations

import json
import time
from pathlib import Path

from . import store


def _col_path(owner: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (owner or "local"))[:48] or "local"
    d = store.DATA / "owners" / safe
    d.mkdir(parents=True, exist_ok=True)
    return d / "collections.json"


def _load(owner: str) -> dict:
    p = _col_path(owner)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"favourites": [], "recent": []}


def _save(owner: str, data: dict) -> dict:
    _col_path(owner).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def get_collections(owner: str = "local") -> dict:
    return _load(owner)


def toggle_favourite(owner: str, uid: str) -> dict:
    data = _load(owner)
    favs = list(data.get("favourites", []))
    if uid in favs:
        favs.remove(uid)
    else:
        favs.insert(0, uid)
    data["favourites"] = favs[:50]
    return _save(owner, data)


def record_recent(owner: str, uid: str) -> dict:
    data = _load(owner)
    rec = [x for x in data.get("recent", []) if x.get("uid") != uid]
    rec.insert(0, {"uid": uid, "viewed_at": round(time.time(), 3)})
    data["recent"] = rec[:25]
    return _save(owner, data)


def compare_sarees(uids: list[str]) -> dict:
    items = []
    for uid in uids[:4]:
        try:
            doc = store.read(uid)
        except Exception:
            continue
        items.append({
            "id": doc.get("id", uid),
            "name": doc.get("name"),
            "colour": doc.get("colour"),
            "palette": doc.get("palette", {}),
            "fabric": doc.get("fabric"),
            "drape": doc.get("drape"),
            "layout": doc.get("layout"),
            "source_url": doc.get("source_url") or doc.get("url"),
            "product": doc.get("product"),
            "parts": list((doc.get("parts") or {}).keys()),
        })
    return {"count": len(items), "items": items}
