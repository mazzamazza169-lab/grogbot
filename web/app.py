"""Панель бота. Запуск: python -m streamlit run web/app.py"""

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import pandas as pd
import streamlit as st

from config.settings import CANDLES_DIR, CONFIG_FILE, LOGS_DIR, STATE_FILE, STOP_FILE, STORAGE_DIR
from core.broker.token_manager import load_token
from core.updater import check_once, local_version

MSK = ZoneInfo("Europe/Moscow")
PID_FILE = STORAGE_DIR / "trade.pid"

st.set_page_config(page_title="Бот MOEX", layout="wide")


def money(value) -> str:
    number = float(value or 0)
    text = f"{abs(number):,.2f}".replace(",", " ").replace(".", ",")
    if number < 0:
        return "−" + text
    return text


def signed(value) -> str:
    number = float(value or 0)
    if number > 0:
        return "+" + money(number)
    return money(number)


def qty(value) -> str:
    number = float(value or 0)
    if abs(number - round(number)) < 0.001:
        return f"{int(round(number)):,}".replace(",", " ")
    return money(number)


st.markdown(
    """
    <style>
    .block-container {padding-top: 1.2rem; max-width: 1180px;}
    h1 {font-size: 1.6rem; margin-bottom: 0.2rem;}
    .cards {display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin: 12px 0 18px;}
    .card {background: #1c212b; border: 1px solid #2c3442; border-radius: 10px; padding: 12px 14px;}
    .card span {display: block; color: #9aa6b8; font-size: 13px; margin-bottom: 4px;}
    .card b {font-size: 22px; font-variant-numeric: tabular-nums;}
    .up {color: #3dd68c;} .down {color: #ff6b6b;} .flat {color: #e8edf5;}
    table.book {width: 100%; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums;}
    table.book th {text-align: right; color: #9aa6b8; font-weight: 500; padding: 8px 10px; border-bottom: 1px solid #2c3442;}
    table.book th:first-child, table.book td:first-child {text-align: left;}
    table.book td {text-align: right; padding: 9px 10px; border-bottom: 1px solid #232a36;}
    </style>
    """,
    unsafe_allow_html=True,
)

if "checked_update" not in st.session_state:
    st.session_state.checked_update = True
    try:
        if check_once():
            st.warning("Скачал новую версию. Обнови страницу.")
    except Exception as exc:
        st.caption(f"Автообновление сейчас недоступно: {exc}")

token = load_token()
config = {}
if CONFIG_FILE.exists():
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
state = {}
if STATE_FILE.exists():
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        state = {}

alive = False
updated = state.get("updated")
if updated:
    try:
        moment = datetime.fromisoformat(updated)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=MSK)
        alive = (datetime.now(MSK) - moment).total_seconds() < 90
    except Exception:
        alive = False

st.title("Автоматический бот MOEX")
mode = "Песочница" if config.get("is_sandbox") else "Боевой счёт выключен"
market = "биржа открыта" if state.get("session_open") else "биржа закрыта"
run_label = "бот запущен" if alive else "бот остановлен"
st.caption(f"{mode} · {market} · {run_label} · версия {local_version()}")

report = None
report_error = ""
if token and config.get("account_id"):
    try:
        from core.broker.client import BrokerClient
        from core.broker.report import account_report
        with BrokerClient(token, is_sandbox=bool(config.get("is_sandbox"))) as broker:
            report = account_report(broker, config["account_id"])
    except Exception as exc:
        report_error = str(exc)

positions = (report or {}).get("positions") or []
open_profit = (report or {}).get("open_profit", 0)
closed = float(state.get("daily_pnl") or 0)
profit_class = "up" if open_profit > 0 else "down" if open_profit < 0 else "flat"
closed_class = "up" if closed > 0 else "down" if closed < 0 else "flat"
cards = (
    "<div class='cards'>"
    f"<div class='card'><span>Портфель</span><b class='flat'>{money(report['total']) if report else '—'}</b></div>"
    f"<div class='card'><span>Деньги</span><b class='flat'>{money(report['cash']) if report else '—'}</b></div>"
    f"<div class='card'><span>Прибыль по бумагам</span><b class='{profit_class}'>{signed(open_profit) if report else '—'}</b></div>"
    f"<div class='card'><span>Комиссия за сутки</span><b class='flat'>{money(report['commission']) if report else '—'}</b></div>"
    f"<div class='card'><span>Закрытые сделки</span><b class='{closed_class}'>{signed(closed)}</b></div>"
    "</div>"
)
st.markdown(cards, unsafe_allow_html=True)
if report_error:
    st.warning(f"Счёт не прочитался: {report_error}")

if positions:
    securities = sum(row["value"] for row in positions)
    listed = ", ".join(row["ticker"] for row in positions)
    closed_market = " Биржа сейчас закрыта, новых сделок не будет." if not state.get("session_open") else ""
    st.write(f"Бумаг {len(positions)} на {money(securities)} ₽: {listed}.{closed_market} Прибыль — текущая цена минус цена покупки.")

st.subheader(f"Открытые бумаги · {len(positions)}")
if positions:
    body = []
    for row in positions:
        css = "up" if row["profit"] > 0 else "down" if row["profit"] < 0 else "flat"
        body.append(
            "<tr>"
            f"<td>{row['ticker']}</td><td>{qty(row['qty'])}</td><td>{money(row['price'])}</td>"
            f"<td>{money(row['average'])}</td><td>{money(row['value'])}</td>"
            f"<td class='{css}'>{signed(row['profit'])}</td></tr>"
        )
    st.markdown(
        "<table class='book'><thead><tr>"
        "<th>Бумага</th><th>Штук</th><th>Цена</th><th>Покупка</th><th>Сумма, ₽</th><th>Прибыль, ₽</th>"
        "</tr></thead><tbody>" + "".join(body) + "</tbody></table>",
        unsafe_allow_html=True,
    )
elif report:
    st.info("Открытых бумаг нет. Деньги показаны отдельно сверху.")
else:
    st.info("Список бумаг появится, когда счёт прочитается.")

left, right = st.columns(2)
with left:
    if st.button("Старт", disabled=alive, use_container_width=True):
        if STOP_FILE.exists():
            STOP_FILE.unlink()
        handle = open(LOGS_DIR / "trade.log", "a", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen([sys.executable, str(BASE_DIR / "trade.py")], cwd=str(BASE_DIR), stdout=handle, stderr=handle, creationflags=flags)
        PID_FILE.write_text(str(proc.pid), encoding="utf-8")
        st.success("Запустил. Обнови страницу через полминуты.")
with right:
    if st.button("Стоп", use_container_width=True):
        STOP_FILE.write_text("stop", encoding="utf-8")
        st.warning("Остановка запрошена.")

with st.expander("Журнал"):
    st.code("\n".join(state.get("log") or []) or "пусто")

with st.expander("Настройки"):
    st.caption("Плечо выключено. Новые лимиты применятся после Стоп и Старт.")
    risk = config.get("risk") or {}
    trading = config.get("trading") or {}
    with st.form("limits"):
        a, b, c = st.columns(3)
        max_lots = a.number_input("Макс. лотов", min_value=1, max_value=100, value=int(risk.get("max_lots_per_instrument") or 10))
        max_pos = b.number_input("Макс. позиций", min_value=1, max_value=20, value=int(risk.get("max_open_positions") or 5))
        max_loss = c.number_input("Убыток за день, ₽", min_value=100.0, value=float(risk.get("max_daily_loss_rub") or 5000))
        d, e, f = st.columns(3)
        sl = d.number_input("Стоп, %", min_value=0.1, value=float(trading.get("default_stop_loss_pct") or 1.5))
        tp = e.number_input("Тейк, %", min_value=0.1, value=float(trading.get("default_take_profit_pct") or 3.0))
        evening = f.checkbox("Вечерняя сессия", value=bool(trading.get("work_extended_hours", True)))
        if st.form_submit_button("Сохранить"):
            config.setdefault("risk", {})
            config.setdefault("trading", {})
            config["risk"]["max_lots_per_instrument"] = int(max_lots)
            config["risk"]["max_open_positions"] = int(max_pos)
            config["risk"]["max_daily_loss_rub"] = float(max_loss)
            config["risk"]["allow_leverage"] = False
            config["trading"]["default_stop_loss_pct"] = float(sl)
            config["trading"]["default_take_profit_pct"] = float(tp)
            config["trading"]["work_extended_hours"] = bool(evening)
            CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            st.success("Сохранено")

with st.expander("График"):
    files = list(CANDLES_DIR.glob("*.parquet")) if CANDLES_DIR.exists() else []
    if not files:
        st.info("Свечей пока нет.")
    else:
        names = sorted(f.stem.replace("_1min", "") for f in files)
        selected = st.selectbox("Бумага", names)
        frame = pd.read_parquet(CANDLES_DIR / f"{selected}_1min.parquet")
        if "close" in frame.columns and len(frame):
            last = float(frame["close"].iloc[-1])
            st.write(f"Последняя цена {selected}: {money(last)} ₽")
            chart = frame.tail(120)
            st.line_chart(chart.set_index("time")["close"] if "time" in chart.columns else chart["close"])
