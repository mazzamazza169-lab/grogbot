"""Сводка счёта: бумаги, сумма, прибыль и комиссия."""

from datetime import datetime, timedelta, timezone


def _money(value) -> float:
    if value is None:
        return 0.0
    return float(value.units) + float(value.nano) / 1e9


def account_report(broker, account_id: str) -> dict:
    portfolio = broker.api.operations.get_portfolio(account_id=account_id)
    rows = []
    for position in portfolio.positions:
        qty = _money(position.quantity)
        if abs(qty) < 1e-9:
            continue
        price = _money(getattr(position, "current_price", None))
        average = _money(getattr(position, "average_position_price", None))
        profit = _money(getattr(position, "expected_yield", None))
        ticker = getattr(position, "ticker", "") or position.figi
        rows.append({
            "тикер": ticker,
            "штук": round(qty, 2),
            "цена": round(price, 2),
            "средняя": round(average, 2),
            "сумма, руб": round(price * qty, 2),
            "прибыль, руб": round(profit, 2),
        })

    now = datetime.now(timezone.utc)
    start = now - timedelta(days=1)
    commission = 0.0
    try:
        from t_tech.invest import OperationState

        operations = broker.api.operations.get_operations(
            account_id=account_id,
            from_=start,
            to=now,
            state=OperationState.OPERATION_STATE_EXECUTED,
        ).operations
        for operation in operations:
            kind = str(getattr(operation, "operation_type", ""))
            payment = _money(getattr(operation, "payment", None))
            fee = _money(getattr(operation, "commission", None))
            commission += abs(fee)
            if "FEE" in kind or "COMMISSION" in kind:
                commission += abs(payment)
    except Exception:
        pass

    return {
        "total": round(_money(portfolio.total_amount_portfolio), 2),
        "positions": rows,
        "open_profit": round(sum(row["прибыль, руб"] for row in rows), 2),
        "commission": round(commission, 2),
    }
