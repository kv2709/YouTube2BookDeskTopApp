"""
Получение транскрипта с YouTube и перевод.

Важно: библиотека translators при импорте делает сетевой запрос на
geolocation.onetrust.com для определения региона. Если этот хост недоступен
(таймаут WinError 10060), импорт падает и блокирует запуск всего GUI.
Поэтому:
  1. Регион фиксируется через env var translators_default_region ДО импорта.
  2. Сам импорт translators — ленивый, внутри функции перевода, чтобы
     приложение стартовало даже без доступа к onetrust.
"""
import os
import time

# Фиксируем регион до любого импорта translators — иначе библиотека лезет в сеть
# за гео-локацией и падает по таймауту. "EN" = европейский бэкенд, "CN" = китайский.
os.environ.setdefault("translators_default_region", "EN")

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError:
    YouTubeTranscriptApi = None

# Ленивый импорт translators: None = ещё не пробовали, False = недоступен,
# иначе — сам модуль.
_ts = None
_ts_checked = False


def _get_translators():
    """Возвращает модуль translators или None, если он недоступен.
    Импорт выполняется один раз, при первом обращении (лениво)."""
    global _ts, _ts_checked
    if _ts_checked:
        return _ts
    _ts_checked = True
    try:
        import translators as ts
        _ts = ts
    except Exception:
        _ts = None
    return _ts


# Тип колбэка для прогресса: (value: int, text: str)
ProgressCallback = callable


def get_transcript(
        video_id: str,
        on_log: ProgressCallback = None,
        on_progress: ProgressCallback = None,
) -> tuple[list[dict] | None, str | None, bool | None]:
    """
    Получает транскрипт для видео.
    Возвращает (raw_data, language_code, is_generated) или (None, None, None) при ошибке.
    Прокси берётся из переменных окружения HTTP_PROXY/HTTPS_PROXY (устанавливаются в app.py).
    """
    if YouTubeTranscriptApi is None:
        if on_log:
            on_log("❌ Библиотека youtube-transcript-api не установлена")
        return None, None, None

    try:
        ytt_api = YouTubeTranscriptApi()
        transcript_list = ytt_api.list(video_id)
    except Exception as e:
        if on_log:
            on_log(f"❌ Не удалось подключиться к API YouTube: {e}")
        return None, None, None

    # 1. Русские субтитры
    try:
        chosen = transcript_list.find_transcript(['ru'])
        if on_log:
            on_log(f"✅ Найдены русские субтитры: "
                   f"{'авто' if chosen.is_generated else 'ручные'}")
        return chosen.fetch().to_raw_data(), 'ru', chosen.is_generated
    except Exception:
        if on_log:
            on_log("ℹ️ Русских субтитров нет, ищу другие варианты...")

    # 2. Английские субтитры
    en_transcript = None
    try:
        en_transcript = transcript_list.find_transcript(
            ['en', 'en-US', 'en-GB', 'en-CA', 'en-AU']
        )
        if on_log:
            on_log(f"ℹ️ Найдены английские субтитры ({en_transcript.language}): "
                   f"{'авто' if en_transcript.is_generated else 'ручные'}")
    except Exception:
        for transcript in transcript_list:
            if transcript.language_code.startswith('en'):
                en_transcript = transcript
                if on_log:
                    on_log(f"ℹ️ Найдены английские субтитры ({transcript.language})")
                break

    if en_transcript:
        # 2a. Родной перевод YouTube
        try:
            if on_progress:
                on_progress(20, "Перевожу через YouTube API...")
            if on_log:
                on_log("⏳ Перевожу субтитры на русский через YouTube API...")
            ru_transcript = en_transcript.translate('ru')
            raw_data = ru_transcript.fetch().to_raw_data()
            if on_log:
                on_log("✅ Перевод через YouTube завершён!")
            return raw_data, 'ru', False
        except Exception as e:
            exc_name = type(e).__name__
            if on_log:
                on_log(f"⚠️ Родной перевод YouTube не сработал (ошибка: {exc_name}).")
            if exc_name in ['IpBlocked', 'RequestBlocked', 'TooManyRequests', 'TranslationDisabled']:
                if on_log:
                    on_log("🔄 YouTube заблокировал перевод. Включаю альтернативные сервисы...")
                if _get_translators() is not None:
                    try:
                        en_raw_data = en_transcript.fetch().to_raw_data()
                        return _translate_with_alternatives(
                            en_raw_data, on_log, on_progress
                        )
                    except Exception as alt_e:
                        if on_log:
                            on_log(f"❌ Альтернативные переводчики не справились: {alt_e}")
                else:
                    if on_log:
                        on_log("❌ Модуль 'translators' недоступен (нет сети для инициализации).")
            else:
                if on_log:
                    on_log(f"⚠️ Неожиданная ошибка при переводе: {e}")
    else:
        if on_log:
            on_log("ℹ️ Английских субтитров нет.")

    # 3. fallback: любой доступный язык
    try:
        chosen = next(iter(transcript_list))
        if on_log:
            on_log(f"⚠️ Найдены только субтитры на языке: {chosen.language}")
            on_log("⚠️ Текст будет сохранён в оригинале!")
        return chosen.fetch().to_raw_data(), chosen.language, chosen.is_generated
    except Exception:
        if on_log:
            on_log("❌ Субтитры для этого видео недоступны.")
        return None, None, None


def _translate_with_alternatives(
        raw_transcript: list[dict],
        on_log: ProgressCallback = None,
        on_progress: ProgressCallback = None,
) -> tuple[list[dict], str, bool]:
    """Перевод через Yandex/Bing/Baidu при блокировке YouTube."""
    ts = _get_translators()
    if ts is None:
        # translators недоступен — возвращаем оригинал
        if on_log:
            on_log("❌ Модуль 'translators' недоступен. Будет сохранён оригинальный текст.")
        return raw_transcript, 'en', False

    if on_log:
        on_log("⏳ Подготовка текста к переводу...")
    if on_progress:
        on_progress(25, "Подготовка текста...")

    full_text = " ".join(
        [frag['text'].strip() for frag in raw_transcript if frag['text'].strip()]
    )
    chunk_size = 1000
    chunks = []
    for i in range(0, len(full_text), chunk_size):
        chunk = full_text[i:i + chunk_size]
        if i + chunk_size < len(full_text):
            last_space = chunk.rfind(' ')
            if last_space > chunk_size - 100:
                chunk = chunk[:last_space]
        chunks.append(chunk)

    engines = ['yandex', 'bing', 'baidu']
    success_engine = None
    translated_chunks = []

    for engine_idx, engine in enumerate(engines):
        if on_log:
            on_log(f"🔄 Пробую движок: {engine.upper()}...")
        if on_progress:
            on_progress(30 + engine_idx * 10, f"Пробую {engine.upper()}...")

        translated_chunks = []
        success_count = 0

        for i, chunk in enumerate(chunks):
            progress = 30 + engine_idx * 10 + int((i / len(chunks)) * 10)
            if on_progress:
                on_progress(progress, f"Переводим часть {i+1}/{len(chunks)} ({engine.upper()})...")
            time.sleep(2)
            try:
                translated = ts.translate_text(
                    chunk, translator=engine, from_language='en', to_language='ru'
                )
                translated_chunks.append(translated)
                success_count += 1
            except Exception as e:
                if on_log:
                    on_log(f"⚠️ Ошибка при переводе части {i+1} ({engine}): {type(e).__name__}")
                translated_chunks.append(chunk)

        if success_count > len(chunks) * 0.5:
            success_engine = engine
            if on_log:
                on_log(f"✅ Движок {engine.upper()} успешно справился! "
                       f"({success_count}/{len(chunks)} частей)")
            break
        else:
            if on_log:
                on_log(f"⚠️ Движок {engine.upper()} не справился, пробую следующий...")

    if not success_engine:
        if on_log:
            on_log("❌ Ни один движок не справился. Будет сохранён оригинальный текст.")
        return raw_transcript, 'en', False

    translated_text = " ".join(translated_chunks)
    result = []
    safe_text = translated_text.replace('. ', '.|').replace('? ', '?|').replace('! ', '!|')
    sentences = safe_text.split('|')
    start_time = 0.0
    for sent in sentences:
        sent = sent.strip()
        if sent:
            result.append({'text': sent, 'start': start_time, 'duration': 5.0})
            start_time += 5.0

    if on_progress:
        on_progress(60, f"✅ Перевод завершён ({success_engine.upper()})")
    if on_log:
        on_log(f"✅ Перевод завершён с помощью {success_engine.upper()}!")

    return result, 'ru', False