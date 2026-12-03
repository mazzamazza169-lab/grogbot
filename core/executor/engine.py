"""Торговый цикл песочницы: рыночные заявки, стоп и тейк в процентах."""

import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from config.settings import STATE_FILE, STOP_FILE, BotConfig
from core.broker.client import BrokerClient
from core.broker.stops import cancel, place_exits, replace_stop
from core.instruments.selector import Instrument, select_liquid_shares
from core.risk.manager import can_open, choose_lots
from core.strategy.ema import move_stop, signal
from core.strategy.forecast import forecast
from core.strategy.learning import blocked, remember

MSK = ZoneInfo("Europe/Moscow")


def quotation(q) -> float:
    if q is None:
        return 0.0
    return float(q.units) + float(q.nano) / 1e9


def session_open(extended: bool, now: datetime | None = None) -> bool:
    now = now or datetime.now(MSK)
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    main = 10 * 60 <= minutes <= 18 * 60 + 50
    evening = 19 * 60 + 5 <= minutes <= 23 * 60 + 50
    return main or (extended and evening)


def post_market(api, account_id: str, figi: str, lots: int, buy: bool):
    from t_tech.invest import OrderDirection, OrderType

    direction = OrderDirection.ORDER_DIRECTION_BUY if buy else OrderDirection.ORDER_DIRECTION_SELL
    return api.orders.post_order(
        instrument_id=figi,
        quantity=int(lots),
        direction=direction,
        account_id=account_id,
        order_type=OrderType.ORDER_TYPE_MARKET,
    )


def last_price(api, figi: str) -> float:
    resp = api.market_data.get_last_prices(instrument_id=[figi])
    prices = resp.last_prices
    if not prices:
        raise RuntimeError(f"нет цены {figi}")
    return quotation(prices[0].price)


def seed_closes(api, figi: str) -> list[float]:
    from datetime import timedelta, timezone

    from t_tech.invest import CandleInterval

    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=8)
    try:
        candles = api.market_data.get_candles(
            instrument_id=figi,
            from_=start,
            to=end,
            interval=CandleInterval.CANDLE_INTERVAL_1_MIN,
        )
    except Exception:
        return []
    return [quotation(c.close) for c in candles.candles if c.close]


def _load_saved() -> tuple[dict, float]:
    if not STATE_FILE.exists():
        return {}, 0.0
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}, 0.0
    positions = data.get("positions") or {}
    return positions, float(data.get("daily_pnl") or 0)


def save_state(payload: dict) -> None:
    payload["updated"] = datetime.now(MSK).isoformat(timespec="seconds")
    STATE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run(broker: BrokerClient, config: BotConfig, pause_sec: int = 30) -> None:
    if not config.is_sandbox and not config.allow_real:
        raise RuntimeError("Боевой счёт выключен. Сначала песочница.")
    if not config.account_id:
        raise RuntimeError("Нет account_id. Сначала запусти bootstrap.py")

    instruments = select_liquid_shares(broker, config.trading, max_count=min(5, config.trading.max_instruments))
    closes = {item.figi: seed_closes(broker.api, item.figi) for item in instruments}
    positions, daily_pnl = _load_saved()
    log: list[str] = []
    forecasts: dict[str, dict] = {}

    def note(text: str) -> None:
        print(text)
        log.append(text)
        del log[:-30]

    note(f"старт, бумаг: {len(instruments)}, счёт {config.account_id}")
    while True:
        if STOP_FILE.exists():
            note("найден файл STOP, выхожу")
            save_state({"running": False, "daily_pnl": daily_pnl, "positions": positions, "log": log})
            return

        open_now = session_open(config.trading.work_extended_hours)
        for item in instruments:
            daily_pnl += _step(broker, config, item, closes, positions, daily_pnl, open_now, note, forecasts)
        save_state({
            "running": True,
            "session_open": open_now,
            "daily_pnl": round(daily_pnl, 2),
            "positions": positions,
            "forecast": forecasts,
            "log": log,
        })
        time.sleep(pause_sec)


def _step(broker, config, item: Instrument, closes, positions, daily_pnl, open_now, note, forecasts) -> float:
    try:
        price = last_price(broker.api, item.figi)
    except Exception as exc:
        note(f"{item.ticker}: цена недоступна ({exc})")
        return 0.0
    series = closes.setdefault(item.figi, [])
    series.append(price)
    del series[:-200]
    view = forecast(series)
    forecasts[item.ticker] = view
    pos = positions.get(item.ticker)

    if pos:
        stop, peak, reason = move_stop(
            pos["entry"], price, pos["stop"], pos["take"], pos["peak"], config.trading
        )
        pos["stop"] = round(stop, 4)
        pos["peak"] = peak
        pos["price"] = price
        if pos.get("stop_id") and abs(stop - float(pos.get("broker_stop") or stop)) >= item.min_price_increment:
            new_id = replace_stop(broker.api, config.account_id, item.figi, pos["lots"], stop, pos.get("stop_id"))
            if new_id:
                pos["stop_id"] = new_id
                pos["broker_stop"] = stop
        if reason or signal(series) == "sell":
            why = reason or "signal"
            return _close(broker, config, item, pos, price, why, note, positions)
        return 0.0

    if not open_now or signal(series) != "buy" or view["side"] != "up":
        return 0.0
    if blocked(item.ticker):
        note(f"{item.ticker}: пропуск, три убытка подряд")
        return 0.0
    lots = choose_lots(price, item.lot, config.trading.default_stop_loss_pct, config.risk)
    allowed, why = can_open(len(positions), lots, daily_pnl, config.risk)
    if not allowed:
        note(f"{item.ticker}: покупка запрещена, {why}")
        return 0.0
    try:
        post_market(broker.api, config.account_id, item.figi, lots, buy=True)
    except Exception as exc:
        note(f"{item.ticker}: заявка не прошла ({exc})")
        return 0.0
    sl = config.trading.default_stop_loss_pct
    tp = config.trading.default_take_profit_pct
    positions[item.ticker] = {
        "figi": item.figi,
        "lots": lots,
        "lot_size": item.lot,
        "entry": price,
        "stop": round(price * (1 - sl / 100), 4),
        "take": round(price * (1 + tp / 100), 4),
        "peak": price,
        "price": price,
    }
    exits = place_exits(broker.api, config.account_id, item.figi, lots, positions[item.ticker]["stop"], positions[item.ticker]["take"])
    positions[item.ticker].update(exits)
    positions[item.ticker]["broker_stop"] = positions[item.ticker]["stop"]
    if exits.get("stop_error") or exits.get("take_error"):
        note(f"{item.ticker}: биржевой стоп не встал, держу программно")
    note(f"{item.ticker}: купил {lots} лот по {price}, прогноз {view['score']}")
    return 0.0


def _close(broker, config, item, pos, price, why, note, positions) -> float:
    cancel(broker.api, config.account_id, pos.get("stop_id"))
    cancel(broker.api, config.account_id, pos.get("take_id"))
    try:
        post_market(broker.api, config.account_id, item.figi, pos["lots"], buy=False)
    except Exception as exc:
        note(f"{item.ticker}: не закрыл ({exc})")
        return 0.0
    pnl = (price - pos["entry"]) * pos["lots"] * pos.get("lot_size", 1)
    remember(item.ticker, pnl)
    note(f"{item.ticker}: закрыл {why} по {price}, pnl {pnl:.0f} руб")
    positions.pop(item.ticker, None)
    return pnl
