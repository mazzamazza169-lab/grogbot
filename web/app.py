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
from core.updater import check_once, load_config, local_sha, local_version

MSK = ZoneInfo("Europe/Moscow")
PID_FILE = STORAGE_DIR / "trade.pid"

st.set_page_config(page_title="MOEX Auto Bot", layout="wide")
st.title("MOEX Auto Bot")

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
c3.metric("День, руб", state.get("daily_pnl", 0))
c4.metric("Версия", local_version())
st.caption(f"Токен: {'есть' if token else 'нет'}. Сессия: {'открыта' if state.get('session_open') else 'закрыта'}. Релиз: {local_sha() or 'ещё не ставился'}. Репозиторий: {(load_config() or {}).get('repo') or 'не задан'}")

left, right = st.columns(2)
with left:
    if st.button("Старт", disabled=alive):
        if STOP_FILE.exists():
            STOP_FILE.unlink()
        log_path = LOGS_DIR / "trade.log"
        handle = open(log_path, "a", encoding="utf-8")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(
            [sys.executable, str(BASE_DIR / "trade.py")],
            cwd=str(BASE_DIR),
            stdout=handle,
            stderr=handle,
            creationflags=flags,
        )
        PID_FILE.write_text(str(proc.pid), encoding="utf-8")
        st.success("Запустил. Через полминуты обнови страницу.")
with right:
    if st.button("Стоп"):
        STOP_FILE.write_text("stop", encoding="utf-8")
        st.warning("Остановка запрошена.")

st.subheader("Позиции")
positions = state.get("positions") or {}
if positions:
    rows = []
    for ticker, pos in positions.items():
        rows.append({
            "тикер": ticker,
            "лоты": pos.get("lots"),
            "вход": pos.get("entry"),
            "стоп": pos.get("stop"),
            "тейк": pos.get("take"),
            "цена": pos.get("price"),
        })
    st.dataframe(rows, use_container_width=True)
else:
    st.info("Открытых позиций бот сейчас не видит.")

st.subheader("Журнал")
st.code("\n".join(state.get("log") or []) or "пусто")

st.subheader("Настройки")
st.caption("Плечо выключено и из панели не включается. Новые лимиты применятся после остановки и нового старта.")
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
    st.caption(f"Свечей: {len(frame)}")
    if "close" in frame.columns:
        st.line_chart(frame.tail(300).set_index("time")["close"] if "time" in frame.columns else frame.tail(300)["close"])
else:
    st.info("Истории ещё нет. Её качает bootstrap.py, это не мешает торговле по текущим ценам.")

st.divider()
st.caption("Сейчас бот торгует пересечение двух средних в песочнице, по 1 лоту и не больше лимита. Локальный ИИ ещё не подключён. Прогноз на этом шаге — направление средней, не обещание прибыли.")
