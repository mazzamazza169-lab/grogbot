"""Жёсткие лимиты. Бот не может их обойти."""

from config.settings import RiskLimits


def choose_lots(price: float, lot_size: int, stop_pct: float, limits: RiskLimits) -> int:
    loss_per_lot = price * max(1, lot_size) * stop_pct / 100
    if loss_per_lot <= 0:
        return 1
    budget = max(limits.max_daily_loss_rub * limits.max_position_risk_pct / 100, loss_per_lot)
    lots = int(budget / loss_per_lot)
    return max(1, min(lots, limits.max_lots_per_instrument))


def can_open(open_count: int, lots: int, daily_pnl: float, limits: RiskLimits) -> tuple[bool, str]:
    if limits.allow_leverage:
        return False, "плечо запрещено"
    if lots < 1:
        return False, "лотов меньше 1"
    if lots > limits.max_lots_per_instrument:
        return False, f"лотов {lots} больше лимита {limits.max_lots_per_instrument}"
    if open_count >= limits.max_open_positions:
        return False, f"уже открыто {open_count}, лимит {limits.max_open_positions}"
    if daily_pnl <= -abs(limits.max_daily_loss_rub):
        return False, f"дневной убыток {daily_pnl:.0f} руб, лимит {limits.max_daily_loss_rub:.0f}"
    return True, "ok"
