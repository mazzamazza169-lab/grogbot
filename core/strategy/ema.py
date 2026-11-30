"""Сигнал по пересечению двух средних. Первая версия, не гарантия прибыли."""


def ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    current = values[0]
    out = []
    for value in values:
        current = value * k + current * (1 - k)
        out.append(current)
    return out


def signal(closes: list[float], fast: int = 9, slow: int = 21) -> str:
    if len(closes) < slow + 1:
        return "wait"
    fast_line = ema(closes, fast)
    slow_line = ema(closes, slow)
    if fast_line[-2] <= slow_line[-2] and fast_line[-1] > slow_line[-1]:
        return "buy"
    if fast_line[-2] >= slow_line[-2] and fast_line[-1] < slow_line[-1]:
        return "sell"
    return "hold"


def move_stop(entry: float, price: float, stop: float, take: float, peak: float, settings) -> tuple[float, float, str | None]:
    """Возвращает (новый стоп, новый пик, причина закрытия или None)."""
    peak = max(peak, price)
    new_stop = stop
    gain_pct = (price - entry) / entry * 100 if entry else 0
    if settings.trailing_stop and gain_pct >= settings.trailing_stop_activation_pct:
        trailed = price * (1 - settings.trailing_stop_distance_pct / 100)
        if trailed > new_stop:
            new_stop = trailed
    if price <= new_stop:
        return new_stop, peak, "stop"
    if price >= take:
        return new_stop, peak, "take"
    return new_stop, peak, None
