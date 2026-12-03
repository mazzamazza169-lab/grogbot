"""Локальный прогноз по последним ценам. Это не обещание прибыли."""


def forecast(closes: list[float]) -> dict:
    if len(closes) < 22:
        return {"side": "wait", "score": 0.0}
    recent = sum(closes[-5:]) / 5
    previous = sum(closes[-10:-5]) / 5
    score = (recent - previous) / previous * 100 if previous else 0.0
    if score > 0.05:
        side = "up"
    elif score < -0.05:
        side = "down"
    else:
        side = "flat"
    return {"side": side, "score": round(score, 3)}
