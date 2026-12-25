"""
Утилиты для работы с текстом: извлечение ID, построение абзацев, разбиение.
"""
import re


def extract_video_id(url: str) -> str | None:
    """Извлекает YouTube video ID из URL."""
    patterns = [
        r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
        r'(?:embed\/)([0-9A-Za-z_-]{11})',
        r'(?:youtu\.be\/)([0-9A-Za-z_-]{11})'
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    if re.match(r'^[0-9A-Za-z_-]{11}$', url.strip()):
        return url.strip()
    return None


def build_paragraphs(transcript: list[dict]) -> list[str]:
    """
    Собирает сырой транскрипт в осмысленные абзацы.
    Возвращает список строк.
    """
    paragraphs = []
    current = []
    current_len = 0
    last_end = 0

    for fragment in transcript:
        text = fragment['text'].strip()
        if not text:
            continue
        start = fragment['start']
        gap = start - last_end if last_end else 0
        new_para = (
            gap > 1.5
            or current_len + len(text) > 280
            or (text and text[0].isupper() and last_end and gap > 0.8)
        )
        if new_para and current:
            paragraphs.append(' '.join(current))
            current = []
            current_len = 0
        current.append(text)
        current_len += len(text) + 1
        last_end = start + fragment.get('duration', 0)

    if current:
        paragraphs.append(' '.join(current))

    cleaned = []
    for p in paragraphs:
        p = re.sub(r'\s+', ' ', p).strip()
        p = re.sub(r'\[.*?\]', '', p)
        p = re.sub(r'\(.*?\)', '', p) if len(p) > 50 else p
        if len(p) > 20:
            cleaned.append(p)
    return cleaned


def split_text_for_ai(text: str, max_chars: int = 80000) -> list[str]:
    """Разбивает длинный текст на части для отправки в ИИ."""
    parts = []
    current = ""
    for para in text.split("\n"):
        if len(current) + len(para) + 2 > max_chars:
            if current:
                parts.append(current.strip())
            current = para
        else:
            current = current + "\n" + para if current else para
    if current:
        parts.append(current.strip())
    return parts


def sanitize_filename(title: str, max_len: int = 100) -> str:
    """Делает из заголовка безопасное имя файла."""
    return re.sub(r'[\\/*?:"<>|]', '', title).strip('. ')[:max_len]