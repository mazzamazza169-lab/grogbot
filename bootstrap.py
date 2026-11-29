"""Подготовка бота. Запуск: python bootstrap.py"""

import json
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))


def check_python():
    if sys.version_info < (3, 10):
        print("[ERROR] Нужен Python 3.10 или новее")
        sys.exit(1)
    print(f"[OK] Python {sys.version_info.major}.{sys.version_info.minor}")


def install_requirements():
    print("[*] Проверяю и устанавливаю зависимости...")
    py = sys.executable
    common = [py, "-m", "pip", "install", "--timeout", "120"]
    others = BASE_DIR / "requirements-base.txt"
    if others.exists():
        subprocess.check_call(common + ["-r", str(others)])

    sdk = common + [
        "t-tech-investments",
        "--index-url", "https://opensource.tbank.ru/api/v4/projects/238/packages/pypi/simple",
        "--trusted-host", "opensource.tbank.ru",
    ]
    try:
        subprocess.check_call(sdk)
    except subprocess.CalledProcessError:
        print("[!] SDK Т-Банка не переустановился. Если он уже стоит, продолжаю.")
    print("[OK] Зависимости проверены")


def main():
    print("=" * 60)
    print("  MOEX Auto Bot — подготовка")
    print("=" * 60)
    check_python()

    try:
        from core.updater import check_once
        check_once()
    except Exception as exc:
        print(f"[updater] пропуск: {exc}")

    install_requirements()

    from config.settings import CONFIG_FILE, BotConfig, TradingSettings
    from core.broker.client import BrokerClient
    from core.broker.token_manager import detect_token_type, get_or_ask_token
    from core.data.candles import download_all
    from core.instruments.selector import select_liquid_shares

    token = get_or_ask_token()
    if not token:
        print("[ERROR] Токен не получен. Выход.")
        sys.exit(1)

    is_sandbox, msg = detect_token_type(token)
    print(f"[OK] Тип токена: {'ПЕСОЧНИЦА' if is_sandbox else 'БОЕВОЙ'} — {msg}")
    if not is_sandbox:
        print("\n!!! ВНИМАНИЕ: боевой токен. Сначала лучше песочница. !!!\n")

    with BrokerClient(token, is_sandbox=is_sandbox) as broker:
        accounts = broker.get_accounts()
        if not accounts:
            print("[ERROR] Счета не найдены")
            sys.exit(1)
        print("\nСчета:")
        for acc in accounts:
            print(f"  - {acc.id} | {acc.name} | {acc.type}")
        account_id = accounts[0].id
        print(f"\n[OK] Рабочий счёт: {account_id}")

        settings = TradingSettings()
        instruments = select_liquid_shares(broker, settings, max_count=settings.max_instruments)
        answer = input("\nСкачать минутные свечи за 365 дней? (y/n): ").strip().lower()
        if answer in ("y", "yes", "д", "да"):
            download_all(broker, instruments, days=365)
        else:
            print("[!] Загрузку данных пропускаю.")

        config = BotConfig(is_sandbox=is_sandbox, account_id=account_id, trading=settings)
        save_data = config.model_dump()
        save_data.pop("token", None)
        CONFIG_FILE.write_text(json.dumps(save_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[OK] Конфигурация сохранена: {CONFIG_FILE}")

    print("\nДальше веб-панель:  python -m streamlit run web/app.py")
    print("Следить за релизами: python -m core.updater --watch")


if __name__ == "__main__":
    main()
