"""
Провайдеры ИИ и маппинг ключ ↔ отображаемое имя.
"""

PROVIDERS = {
    "openrouter": {
        "name": "OpenRouter — БЕСПЛАТНО (рекомендуется)",
        "base_url": "https://openrouter.ai/api/v1",
        "models": [
            "openrouter/free",
            "nvidia/nemotron-3-ultra:free",
            "google/gemma-4-26b-a4b:free",
            "z-ai/glm-4.5-air:free",
            "deepseek/deepseek-r1:free",
            "qwen/qwen-2.5-72b-instruct:free",
        ],
        "get_key_url": "https://openrouter.ai/keys",
        "hint": "Регистрация по email, КАРТА НЕ НУЖНА. Бесплатные модели: ~50 запросов/день."
    },
    "gemini": {
        "name": "Google Gemini — бесплатный тариф",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "models": ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-2.5-flash"],
        "get_key_url": "https://aistudio.google.com/apikey",
        "hint": "Нужен Google-аккаунт. Бесплатного лимита хватает на 3-5 видео в день."
    },
    "deepseek": {
        "name": "DeepSeek (требует пополнения баланса!)",
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
        "get_key_url": "https://platform.deepseek.com/api_keys",
        "hint": "ВНИМАНИЕ: DeepSeek API платный (предоплата). Ошибка 402 = нет денег на балансе."
    },
    "own_provider": {
        "name": "✏️ Свой провайдер (настраивается ниже)",
        "base_url": "",
        "models": [],
        "get_key_url": "",
        "hint": "Заполните поля выше и нажмите 'Сохранить конфиг'"
    }
}

CUSTOM_PROVIDER_KEY = "own_provider"
DEFAULT_CUSTOM_HINT = "Заполните поля выше и нажмите 'Сохранить конфиг'"


def provider_key_to_name(key: str) -> str:
    """Ключ 'openrouter' → отображаемое имя."""
    if key in PROVIDERS:
        return PROVIDERS[key]["name"]
    return key


def provider_name_to_key(name: str) -> str:
    """Отображаемое имя → ключ 'openrouter'."""
    for k, v in PROVIDERS.items():
        if v["name"] == name:
            return k
    return name


def get_provider_info(provider_key: str, custom_provider: dict | None = None) -> dict:
    """
    Возвращает полную информацию о провайдере.
    Для 'own_provider' берёт данные из custom_provider конфига.
    """
    if provider_key == CUSTOM_PROVIDER_KEY:
        cp = custom_provider or {}
        return {
            "name": cp.get("name", "") or "Свой провайдер",
            "base_url": cp.get("base_url", ""),
            "models": cp.get("models", []),
            "get_key_url": cp.get("get_key_url", ""),
            "hint": cp.get("hint", "") or DEFAULT_CUSTOM_HINT,
        }
    return PROVIDERS.get(provider_key, {})


def get_models_for_provider(provider_key: str, custom_provider: dict | None = None) -> list[str]:
    """Список моделей для провайдера."""
    info = get_provider_info(provider_key, custom_provider)
    return info.get("models", [])


def get_base_url(provider_key: str, custom_provider: dict | None = None) -> str:
    """Base URL для API-запросов."""
    info = get_provider_info(provider_key, custom_provider)
    return info.get("base_url", "")