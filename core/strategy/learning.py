"""Память последних сделок. Бумагу с тремя убытками подряд бот временно пропускает."""

import json

from config.settings import STORAGE_DIR

MEMORY = STORAGE_DIR / "learning.json"


def _load() -> dict:
    if not MEMORY.exists():
        return {}
    try:
        return json.loads(MEMORY.read_text(encoding="utf-8"))
    except Exception:
        return {}


def remember(ticker: str, pnl: float) -> None:
    data = _load()
    rows = data.get(ticker) or []
    rows.append(round(pnl, 2))
    data[ticker] = rows[-10:]
    MEMORY.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def blocked(ticker: str) -> bool:
    rows = (_load().get(ticker) or [])[-3:]
    return len(rows) == 3 and all(item < 0 for item in rows)
