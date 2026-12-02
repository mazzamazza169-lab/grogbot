def _load_saved() -> tuple[dict, float]:
    if not STATE_FILE.exists():
        return {}, 0.0
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}, 0.0
    return data.get("positions") or {}, float(data.get("daily_pnl") or 0)
