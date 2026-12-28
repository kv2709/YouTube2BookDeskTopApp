"""
Загрузка и сохранение конфигурации.
Работает как с файлом (GUI), так и с dict (будущий Flask).
"""
import os
import sys
import json


DEFAULT_CONFIG = {
    "provider": "openrouter",
    "api_key": "",
    "model": "openrouter/free",
    "proxy": "",
    "modes": {
        "structured": True,
        "summary": False,
        "insights": False,
        "questions": False
    },
    "custom_provider": {
        "name": "",
        "base_url": "",
        "models": [],
        "get_key_url": "",
        "hint": ""
    }
}


def get_config_path() -> str:
    """Путь к файлу конфига. Для frozen-приложения — рядом с exe."""
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, "youtube2book_config.json")


def load_config(path: str | None = None) -> dict:
    """Загружает конфиг с гарантией наличия всех полей."""
    config_path = path or get_config_path()
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}

    # Мержим с дефолтом — старые конфиги получают новые поля
    for key, value in DEFAULT_CONFIG.items():
        if key not in cfg:
            cfg[key] = value
        elif isinstance(value, dict):
            for sub_key, sub_value in value.items():
                if sub_key not in cfg[key]:
                    cfg[key][sub_key] = sub_value

    return cfg


def save_config(cfg: dict, path: str | None = None) -> bool:
    """Сохраняет конфиг. Возвращает True при успехе."""
    config_path = path or get_config_path()
    try:
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Не удалось сохранить конфиг: {e}")
        return False


def get_save_dir() -> str:
    """Папка для сохранения результатов (рядом с exe или скриптом)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def apply_proxy(proxy_url: str | None) -> None:
    """
    Устанавливает или снимает переменные окружения HTTP_PROXY/HTTPS_PROXY.
    Это покрывает youtube-transcript-api (httpx), translators (requests), openai (httpx).
    """
    if proxy_url and proxy_url.strip():
        os.environ["HTTP_PROXY"] = proxy_url.strip()
        os.environ["HTTPS_PROXY"] = proxy_url.strip()
        os.environ["ALL_PROXY"] = proxy_url.strip()
    else:
        os.environ.pop("HTTP_PROXY", None)
        os.environ.pop("HTTPS_PROXY", None)
        os.environ.pop("ALL_PROXY", None)


def get_proxies(proxy_url: str | None) -> dict | None:
    """Возвращает dict proxies для requests, или None."""
    if proxy_url and proxy_url.strip():
        return {"http": proxy_url.strip(), "https": proxy_url.strip()}
    return None