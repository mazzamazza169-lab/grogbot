"""Стоп и тейк заявками в Т-Банке. Если биржа заявку не приняла, остаётся программный контроль."""


def _quotation(value: float):
    from t_tech.invest import Quotation

    units = int(value)
    nano = int(round((value - units) * 1_000_000_000))
    return Quotation(units=units, nano=nano)


def _post(api, account_id: str, figi: str, lots: int, price: float, take: bool) -> str:
    from t_tech.invest import StopOrderDirection, StopOrderExpirationType, StopOrderType

    kind = StopOrderType.STOP_ORDER_TYPE_TAKE_PROFIT if take else StopOrderType.STOP_ORDER_TYPE_STOP_LOSS
    response = api.stop_orders.post_stop_order(
        instrument_id=figi,
        quantity=int(lots),
        stop_price=_quotation(price),
        direction=StopOrderDirection.STOP_ORDER_DIRECTION_SELL,
        account_id=account_id,
        expiration_type=StopOrderExpirationType.STOP_ORDER_EXPIRATION_TYPE_GOOD_TILL_CANCEL,
        stop_order_type=kind,
    )
    return response.stop_order_id


def place_exits(api, account_id: str, figi: str, lots: int, stop: float, take: float) -> dict:
    result = {}
    try:
        result["stop_id"] = _post(api, account_id, figi, lots, stop, take=False)
    except Exception as exc:
        result["stop_error"] = str(exc)
    try:
        result["take_id"] = _post(api, account_id, figi, lots, take, take=True)
    except Exception as exc:
        result["take_error"] = str(exc)
    return result


def cancel(api, account_id: str, order_id: str | None) -> None:
    if not order_id:
        return
    try:
        api.stop_orders.cancel_stop_order(account_id=account_id, stop_order_id=order_id)
    except Exception:
        pass


def replace_stop(api, account_id: str, figi: str, lots: int, price: float, old_id: str | None) -> str | None:
    cancel(api, account_id, old_id)
    try:
        return _post(api, account_id, figi, lots, price, take=False)
    except Exception:
        return None
