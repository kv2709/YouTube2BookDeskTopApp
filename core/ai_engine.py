"""
ИИ-обработка текста через OpenAI-совместимые API.
Этот модуль — ядро для будущей миграции в Flask.
"""
import time
import httpx
from openai import OpenAI

from .providers import (
    PROVIDERS, CUSTOM_PROVIDER_KEY,
    get_base_url, get_models_for_provider, get_provider_info
)
from .prompts import PROMPTS, MODE_NAMES, MODE_ORDER
from .text_utils import split_text_for_ai, sanitize_filename
from .exporters import save_fb2, save_pdf


def chat_completion(
        client: OpenAI,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
) -> str:
    """Один запрос к LLM. Возвращает текст ответа."""
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=temperature,
    )
    return resp.choices[0].message.content.strip()


def process_text_with_ai(
        *,
        provider_key: str,
        api_key: str,
        model: str,
        selected_modes: list[str],
        text: str,
        title: str,
        lang: str,
        output_format: str = "fb2",
        save_dir: str = ".",
        custom_provider: dict | None = None,
        proxy_url: str | None = None,
        on_log: callable = None,
        on_progress: callable = None,
) -> dict:
    """
    Главная функция ИИ-обработки.
    Возвращает dict с результатами: {success, files, total_done, n_modes}.
    Идеально ложится на Flask-эндпоинт.
    """
    source_lang = "русском" if lang == "ru" else "английском"
    n_modes = len(selected_modes)

    # Определяем base_url и список моделей-кандидатов
    if provider_key == CUSTOM_PROVIDER_KEY:
        base_url = get_base_url(provider_key, custom_provider)
        if not base_url:
            raise ValueError("Не указан Base URL для своего провайдера.")
        candidates = [model] + [
            m for m in get_models_for_provider(provider_key, custom_provider)
            if m and m != model
        ]
    else:
        base_url = get_base_url(provider_key)
        candidates = [model] + [m for m in PROVIDERS[provider_key]["models"] if m != model]

    # Создаём OpenAI-клиент с прокси (если указан)
    http_client = None
    if proxy_url and proxy_url.strip():
        http_client = httpx.Client(proxy=proxy_url.strip(), timeout=120.0)
        client = OpenAI(api_key=api_key, base_url=base_url, http_client=http_client)
    else:
        client = OpenAI(api_key=api_key, base_url=base_url)

    safe_title = sanitize_filename(title)
    saved_files = []

    total_done = 0
    for mode_idx, mode in enumerate(selected_modes):
        mode_num = mode_idx + 1
        system_prompt = PROMPTS[mode]
        user_prompt = (
            f"Исходный язык текста: {source_lang}.\n"
            f"Язык ответа: русский.\n"
            f"Текст для обработки:\n{text}"
        )

        if on_log:
            on_log("")
            on_log("=" * 50)
            on_log(f"📋 Режим {mode_num}/{n_modes}: {MODE_NAMES[mode]}")
            on_log("=" * 50)

        base_progress = int(100 * mode_idx / n_modes)
        end_progress = int(100 * (mode_idx + 1) / n_modes)

        def set_mode_progress(pct, msg, _bp=base_progress, _ep=end_progress,
                              _mn=mode_num, _nm=n_modes):
            overall = _bp + int((_ep - _bp) * pct / 100)
            if on_progress:
                on_progress(overall, f"[{_mn}/{_nm}] {msg}")

        set_mode_progress(5, "Подготовка...")

        result_text = None
        last_err = None

        for m in candidates:
            try:
                set_mode_progress(10, f"Запрос к {m}...")
                if on_log:
                    on_log(f"⏳ Модель: {m}")

                if len(text) > 80000:
                    if on_log:
                        on_log(f"⚠️ Текст длинный ({len(text)} симв.), разбиваю на части...")
                    parts = split_text_for_ai(text, 80000)
                    combined = []
                    for i, part in enumerate(parts):
                        set_mode_progress(10 + int(60 * i / len(parts)),
                                          f"Часть {i+1}/{len(parts)}...")
                        pu = (
                            f"Исходный язык текста: {source_lang}.\n"
                            f"Язык ответа: русский.\n"
                            f"Текст для обработки (часть {i+1} из {len(parts)}):\n{part}"
                        )
                        combined.append(chat_completion(client, m, system_prompt, pu))
                        time.sleep(1)
                    result_text = "\n---\n".join(combined)
                else:
                    result_text = chat_completion(client, m, system_prompt, user_prompt)

                if on_log:
                    on_log(f"✅ Успех с моделью: {m}")
                break
            except Exception as e:
                s = str(e)
                if "402" in s or "Insufficient Balance" in s:
                    raise ValueError(
                        "На балансе аккаунта НЕТ СРЕДСТВ (ошибка 402).\n"
                        "DeepSeek API платный (предоплата). Варианты:\n"
                        "1) Переключите провайдера на OpenRouter (бесплатно, карта не нужна)\n"
                        "2) Пополните баланс DeepSeek на странице Top up"
                    )
                if "401" in s or "Unauthorized" in s or "invalid_api_key" in s:
                    raise ValueError("Неверный API-ключ. Проверьте ключ и что провайдер выбран верно.")
                last_err = e
                if on_log:
                    on_log(f"⚠️ Модель {m} не сработала ({type(e).__name__}), пробую следующую...")
                time.sleep(1)

        if result_text is None:
            raise ValueError(f"Ни одна модель не ответила. Последняя ошибка: {last_err}")

        result_paragraphs = [p.strip() for p in result_text.split("\n") if p.strip()]
        suffix = f"_{mode_num:02d}"

        if output_format in ('fb2', 'both'):
            fname = f"{safe_title}{suffix}.fb2"
            save_fb2(result_paragraphs, f"{title} [{MODE_NAMES[mode]}]", 'ru', fname, save_dir)
            saved_files.append(fname)
        if output_format in ('pdf', 'both'):
            fname = f"{safe_title}{suffix}.pdf"
            save_pdf(result_paragraphs, f"{title} [{MODE_NAMES[mode]}]", fname, save_dir)
            saved_files.append(fname)

        set_mode_progress(100, f"Готово ({MODE_NAMES[mode]})")
        if on_log:
            on_log(f"✅ Режим {mode_num} завершён. Файл(ы): {safe_title}{suffix}")
        total_done += 1

    # Закрываем http_client если создавали
    if http_client:
        http_client.close()

    return {
        "success": True,
        "total_done": total_done,
        "n_modes": n_modes,
        "files": saved_files,
        "save_dir": save_dir,
    }