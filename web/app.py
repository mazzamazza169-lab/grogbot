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

st.set_page_config(page_title="MOEX Auto Bot", layout="wide")
st.title("Автоматический бот MOEX")

if "checked_update" not in st.session_state:
    st.session_state.checked_update = True
    try:
        if check_once():
            st.warning("Скачал новую версию с GitHub. Обнови страницу и перезапусти торговлю.")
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

c1, c2, c3, c4 = st.columns(4)
c1.metric("Режим", "Песочница" if config.get("is_sandbox") else "Боевой выключен")
c2.metric("Торговля", "идёт" if alive else "остановлена")
c3.metric("Сессия", "открыта" if state.get("session_open") else "закрыта")
c4.metric("Версия", local_version())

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

watched = state.get("instruments") or []
m1, m2, m3, m4 = st.columns(4)
m1.metric("Бумаг в работе", len(watched) or "—")
m2.metric("Стоимость портфеля, руб", report["total"] if report else "—")
m3.metric("Прибыль по открытым, руб", report["open_profit"] if report else "—")
m4.metric("Комиссия за сутки, руб", report["commission"] if report else "—")
st.metric("Закрытые сделки бота за сегодня, руб", state.get("daily_pnl", 0))
if report_error:
    st.warning(f"Счёт сейчас не прочитался: {report_error}")

st.subheader("Что бот смотрит")
if watched:
    st.write(", ".join(f"{item['ticker']} ({item.get('kind', 'share')})" for item in watched))
else:
    st.info("Имена бумаг появятся после нажатия Стоп и потом Старт.")

st.subheader("Открытые бумаги")
if report and report["positions"]:
    st.dataframe(report["positions"], use_container_width=True)
    st.caption("Сумма — сколько стоят бумаги сейчас. Прибыль — разница с ценой покупки.")
elif report:
    st.info("На счёте нет открытых бумаг.")
else:
    st.info("Счёт пока не прочитан.")

left, right = st.columns(2)
with left:
    if st.button("Старт", disabled=alive):
        if STOP_FILE.exists():
            STOP_FILE.unlink()
        log_path = LOGS_DIR / "trade.log"
        handle = open(log_path, "a", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen([sys.executable, str(BASE_DIR / "trade.py")], cwd=str(BASE_DIR), stdout=handle, stderr=handle, creationflags=flags)
        PID_FILE.write_text(str(proc.pid), encoding="utf-8")
        st.success("Запустил. Через полминуты обнови страницу.")
with right:
    if st.button("Стоп"):
        STOP_FILE.write_text("stop", encoding="utf-8")
        st.warning("Остановка запрошена.")

st.subheader("Журнал")
st.code("\n".join(state.get("log") or []) or "пусто")

st.subheader("Настройки")
st.caption("Плечо выключено. Новые лимиты применятся после Стоп и нового Старта.")
risk = config.get("risk") or {}
trading = config.get("trading") or {}
with st.form("limits"):
    a, b, c = st.columns(3)
    max_lots = a.number_input("Макс. лотов на бумагу", min_value=1, max_value=100, value=int(risk.get("max_lots_per_instrument") or 10))
    max_pos = b.number_input("Макс. позиций", min_value=1, max_value=20, value=int(risk.get("max_open_positions") or 5))
    max_loss = c.number_input("Макс. убыток за день, руб", min_value=100.0, value=float(risk.get("max_daily_loss_rub") or 5000))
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

st.subheader("Свечи")
files = list(CANDLES_DIR.glob("*.parquet")) if CANDLES_DIR.exists() else []
if files:
    names = sorted(f.stem.replace("_1min", "") for f in files)
    selected = st.selectbox("Инструмент", names)
    frame = pd.read_parquet(CANDLES_DIR / f"{selected}_1min.parquet")
    st.caption(f"Свечей: {len(frame)}. График последних 300 минут.")
    if "close" in frame.columns:
        chart = frame.tail(300)
        st.line_chart(chart.set_index("time")["close"] if "time" in chart.columns else chart["close"])
else:
    st.info("Истории свечей ещё нет.")
