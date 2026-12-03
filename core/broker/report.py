"""Сводка счёта: бумаги отдельно, деньги отдельно."""

from datetime import datetime, timedelta, timezone


def _money(value) -> float:
    if value is None:
        return 0.0
    return float(getattr(value, "units", 0)) + float(getattr(value, "nano", 0)) / 1e9


def account_report(broker, account_id: str) -> dict:
    portfolio = broker.api.operations.get_portfolio(account_id=account_id)
    rows = []
    cash = 0.0
    for position in portfolio.positions:
        qty = _money(position.quantity)
        if abs(qty) < 1e-9:
            continue
        price = _money(getattr(position, "current_price", None))
        average = _money(getattr(position, "average_position_price", None))
        ticker = getattr(position, "ticker", "") or position.figi
        kind = str(getattr(position, "instrument_type", ""))
        if "CURRENCY" in kind or ticker.startswith("RUB"):
            cash += qty if price <= 1.5 else price * qty
            continue
        value = price * qty
        profit = (price - average) * qty if average else _money(getattr(position, "expected_yield", None))
        rows.append({
            "ticker": ticker,
            "qty": qty,
            "price": price,
            "average": average,
            "value": value,
            "profit": profit,
        })
    rows.sort(key=lambda row: row["value"], reverse=True)

    now = datetime.now(timezone.utc)
    commission = 0.0
    try:
        from t_tech.invest import OperationState

        operations = broker.api.operations.get_operations(
            account_id=account_id,
            from_=now - timedelta(days=1),
            to=now,
            state=OperationState.OPERATION_STATE_EXECUTED,
        ).operations
        for operation in operations:
            kind = str(getattr(operation, "operation_type", ""))
            payment = _money(getattr(operation, "payment", None))
            commission += abs(_money(getattr(operation, "commission", None)))
            if "FEE" in kind or "COMMISSION" in kind:
                commission += abs(payment)
    except Exception:
        pass

    return {
        "total": _money(portfolio.total_amount_portfolio),
        "cash": cash,
        "positions": rows,
        "open_profit": sum(row["profit"] for row in rows),
        "commission": commission,
    }
