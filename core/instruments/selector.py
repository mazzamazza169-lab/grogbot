"""Автовыбор ликвидных инструментов Мосбиржи. Фьючерсы не берём: там плечо."""

from dataclasses import dataclass
from typing import Iterable, List

from config.settings import TradingSettings
from core.broker.client import BrokerClient

SHARE_PRIORITY = {
    "SBER", "GAZP", "LKOH", "GMKN", "NVTK", "ROSN", "MGNT",
    "YDEX", "T", "VTBR", "ALRS", "CHMF", "MOEX", "PLZL", "SNGS",
}
ETF_PRIORITY = {"TMOS", "SBMX", "EQMX", "GOLD", "TRUR"}
BOND_CLASSES = {"TQOB", "TQCB"}
CURRENCY_PRIORITY = {"USD000UTSTOM", "EUR_RUB__TOM"}


@dataclass
class Instrument:
    figi: str
    ticker: str
    name: str
    lot: int
    currency: str
    class_code: str
    kind: str = "share"
    min_price_increment: float = 0.01


def _step(raw) -> float:
    if not raw or not raw.min_price_increment:
        return 0.01
    q = raw.min_price_increment
    return float(q.units) + float(q.nano) / 1e9


def _usable(raw, class_codes: set[str], currency: str | None) -> bool:
    if raw.class_code not in class_codes:
        return False
    if raw.api_trade_available_flag is False:
        return False
    if raw.buy_available_flag is False or raw.sell_available_flag is False:
        return False
    if currency and raw.currency != currency:
        return False
    return True


def _pack(raw, kind: str) -> Instrument:
    return Instrument(
        figi=raw.figi,
        ticker=raw.ticker,
        name=raw.name,
        lot=raw.lot or 1,
        currency=raw.currency,
        class_code=raw.class_code,
        kind=kind,
        min_price_increment=_step(raw),
    )


def _pick(items: Iterable[Instrument], priority: set[str], limit: int) -> List[Instrument]:
    first = [i for i in items if i.ticker in priority]
    rest = [i for i in items if i.ticker not in priority]
    return (first + rest)[:limit]


def select_instruments(client: BrokerClient, settings: TradingSettings, max_count: int = 15) -> List[Instrument]:
    print("[*] Получаю акции, фонды, облигации и валюту. Фьючерсы пропускаю.")
    shares = [_pack(s, "share") for s in client.api.instruments.shares(instrument_status=1).instruments if _usable(s, {"TQBR"}, "rub")]
    etfs = [_pack(s, "etf") for s in client.api.instruments.etfs(instrument_status=1).instruments if _usable(s, {"TQTF"}, "rub")]
    bonds = [_pack(s, "bond") for s in client.api.instruments.bonds(instrument_status=1).instruments if _usable(s, BOND_CLASSES, "rub")]
    currencies = []
    try:
        currencies = [_pack(s, "currency") for s in client.api.instruments.currencies(instrument_status=1).instruments if _usable(s, {"CETS"}, None)]
    except Exception:
        currencies = []

    bond_slots = 1 if max_count >= 4 else 0
    etf_slots = 1 if max_count >= 3 else 0
    fx_slots = 1 if max_count >= 5 else 0
    share_slots = max(1, max_count - bond_slots - etf_slots - fx_slots)
    selected = []
    selected.extend(_pick(shares, SHARE_PRIORITY, share_slots))
    selected.extend(_pick(etfs, ETF_PRIORITY, etf_slots))
    selected.extend(_pick(bonds, set(), bond_slots))
    selected.extend(_pick(currencies, CURRENCY_PRIORITY, fx_slots))
    selected = selected[:max_count]
    print(f"[OK] Выбрано инструментов: {len(selected)}")
    for item in selected:
        print(f"    {item.kind:8} | {item.ticker:12} | {item.name}")
    return selected


def select_liquid_shares(client: BrokerClient, settings: TradingSettings, max_count: int = 15) -> List[Instrument]:
    return select_instruments(client, settings, max_count)
