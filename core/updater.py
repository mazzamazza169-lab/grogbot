"""
Проверка релизов в GitHub и установка поверх текущей папки.
Не трогает .env, свечи и логи.
"""

import io
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
UPDATE_FILE = ROOT / "update.json"
VERSION_FILE = ROOT / "version.txt"
SHA_FILE = ROOT / ".installed_sha"
KEEP_NAMES = {".env", ".env.bak", ".installed_sha"}
KEEP_DIRS = {"storage", "logs"}


def load_config() -> dict:
    if not UPDATE_FILE.exists():
        return {}
    return json.loads(UPDATE_FILE.read_text(encoding="utf-8"))


def local_version() -> str:
    if VERSION_FILE.exists():
        return VERSION_FILE.read_text(encoding="utf-8").strip()
    return "0"


def local_sha() -> str:
    if SHA_FILE.exists():
        return SHA_FILE.read_text(encoding="utf-8").strip()
    return ""


def github_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": "grogbot-updater", "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def latest_release(repo: str) -> dict | None:
    try:
        data = github_json(f"https://api.github.com/repos/{repo}/releases/latest")
        if isinstance(data, dict) and data.get("tag_name") and data.get("zipball_url"):
            return {"id": data["tag_name"], "zip_url": data["zipball_url"]}
    except Exception:
        pass
    try:
        commit = github_json(f"https://api.github.com/repos/{repo}/commits/main")
        sha = commit["sha"]
        return {"id": sha, "zip_url": f"https://codeload.github.com/{repo}/zip/refs/heads/main"}
    except Exception as exc:
        print(f"[updater] обновление не прочитано: {exc}")
        return None


def download(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": "grogbot-updater"})
    with urlopen(req, timeout=120) as resp:
        return resp.read()


def apply_zip(blob: bytes, tag: str) -> None:
    tmp = ROOT / "_update_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        zf.extractall(tmp)
    children = [p for p in tmp.iterdir() if p.is_dir()]
    src = children[0] if len(children) == 1 else tmp
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if not rel.parts:
            continue
        if rel.parts[0] in KEEP_DIRS or rel.name in KEEP_NAMES:
            continue
        dest = ROOT / rel
        if path.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
    shutil.rmtree(tmp, ignore_errors=True)
    SHA_FILE.write_text(tag, encoding="utf-8")
    print(f"[updater] установлен релиз {tag}")


def check_once(force: bool = False) -> bool:
    cfg = load_config()
    repo = (cfg.get("repo") or "").strip()
    if not repo or repo.startswith("OWNER/"):
        print("[updater] в update.json не указан repo.")
        return False
    release = latest_release(repo)
    if not release:
        print("[updater] обновлений пока нет")
        return False
    tag = release["id"]
    if not force and tag == local_sha():
        print(f"[updater] уже стоит {tag[:7]}")
        return False
    zip_url = release.get("zip_url")
    if not zip_url:
        return False
    print(f"[updater] качаю {tag} ...")
    apply_zip(download(zip_url), tag)
    return True


def watch() -> None:
    cfg = load_config()
    minutes = int(cfg.get("check_every_minutes") or 15)
    while True:
        try:
            check_once()
        except Exception as exc:
            print(f"[updater] ошибка: {exc}")
        time.sleep(max(1, minutes) * 60)


if __name__ == "__main__":
    if "--watch" in sys.argv:
        watch()
    else:
        check_once(force="--force" in sys.argv)
