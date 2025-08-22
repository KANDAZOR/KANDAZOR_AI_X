from __future__ import annotations

import json
from pathlib import Path
from typing import List

DATA_DIR = Path("data")
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_FILE = DATA_DIR / "subscribers.json"


def _load() -> dict:
    if not DB_FILE.exists():
        return {"subscribers": []}
    try:
        with DB_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"subscribers": []}


def _save(d: dict) -> None:
    tmp = DB_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    tmp.replace(DB_FILE)


def list_subs() -> List[int]:
    d = _load()
    subs = d.get("subscribers", [])
    # normaliza para int
    out = []
    for s in subs:
        try:
            out.append(int(s))
        except Exception:
            continue
    return sorted(set(out))


def is_subscribed(chat_id: int) -> bool:
    return chat_id in set(list_subs())


def add_sub(chat_id: int) -> bool:
    subs = list_subs()
    if chat_id in subs:
        return False
    subs.append(chat_id)
    _save({"subscribers": subs})
    return True


def remove_sub(chat_id: int) -> bool:
    subs = list_subs()
    if chat_id not in subs:
        return False
    subs = [s for s in subs if s != chat_id]
    _save({"subscribers": subs})
    return True
