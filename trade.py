"""Запуск торговли в песочнице: python trade.py

Остановить: создать пустой файл D:\\grogbot\\storage\\STOP
"""

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import CONFIG_FILE, BotConfig
from core.broker.client import BrokerClient
from core.broker.token_manager import load_token
from core.executor.engine import run


def main() -> None:
    token = load_token()
    if not token:
        print("Нет токена. Сначала python bootstrap.py")
        sys.exit(1)
    if not CONFIG_FILE.exists():
        print("Нет config/bot_config.json. Сначала python bootstrap.py")
        sys.exit(1)
    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    config = BotConfig.model_validate(raw)
    if not config.is_sandbox and not config.allow_real:
        print("Боевой счёт выключен. Торговля только в песочнице.")
        sys.exit(1)
    try:
        from core.updater import check_once
        if check_once():
            print("Файлы обновлены с GitHub. Запусти python trade.py ещё раз.")
            sys.exit(0)
    except Exception as exc:
        print(f"Обновление пропущено: {exc}")
    print("Торговля в песочнице." if config.is_sandbox else "ВНИМАНИЕ: боевой счёт.")
    print("Стоп: файл storage\\STOP")
    with BrokerClient(token, is_sandbox=bool(config.is_sandbox)) as broker:
        run(broker, config)


if __name__ == "__main__":
    main()
