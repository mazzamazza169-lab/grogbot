"""Глобальные настройки. Жёсткие лимиты риска бот не может отключить."""

from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = BASE_DIR / "storage"
CANDLES_DIR = STORAGE_DIR / "candles"
LOGS_DIR = BASE_DIR / "logs"
ENV_FILE = BASE_DIR / ".env"
CONFIG_FILE = BASE_DIR / "config" / "bot_config.json"
STATE_FILE = STORAGE_DIR / "state.json"
STOP_FILE = STORAGE_DIR / "STOP"

for d in (STORAGE_DIR, CANDLES_DIR, LOGS_DIR):
    d.mkdir(parents=True, exist_ok=True)


class RiskLimits(BaseModel):
    max_lots_per_instrument: int = Field(default=10)
    max_open_positions: int = Field(default=5)
    max_daily_loss_rub: float = Field(default=5000.0)
    max_daily_loss_pct: float = Field(default=3.0)
    max_position_risk_pct: float = Field(default=1.0)
    allow_leverage: bool = Field(default=False)


class TradingSettings(BaseModel):
    default_stop_loss_pct: float = 1.5
    default_take_profit_pct: float = 3.0
    trailing_stop: bool = True
    trailing_stop_activation_pct: float = 1.0
    trailing_stop_distance_pct: float = 0.8
    work_extended_hours: bool = True
    min_volume_rub: float = 50_000_000
    max_instruments: int = 15


class BotConfig(BaseModel):
    risk: RiskLimits = RiskLimits()
    trading: TradingSettings = TradingSettings()
    token: Optional[str] = None
    is_sandbox: Optional[bool] = None
    account_id: Optional[str] = None
    allow_real: bool = False
    app_name: str = "moex_auto_bot"
