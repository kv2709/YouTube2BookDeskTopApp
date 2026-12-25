"""
Экспорт в FB2 и PDF.
"""
import xml.sax.saxutils as saxutils
from datetime import datetime

try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF_AVAILABLE = False


def save_fb2(
    paragraphs: list[str],
    title: str,
    lang: str,
    filename: str,
    save_dir: str = ".",
    on_log: callable = None,
) -> str:
    """Сохраняет текст в FB2. Возвращает полный путь к файлу."""
    import os
    filepath = os.path.join(save_dir, filename)
    esc = saxutils.escape

    sections = []
    for i in range(0, len(paragraphs), 15):
        sections.append(paragraphs[i:i + 15])

    fb2_parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" '
        'xmlns:l="http://www.w3.org/1999/xlink">',
        '<description>',
        '  <title-info>',
        '    <genre>nonfiction</genre>',
        f'    <book-title>{esc(title)}</book-title>',
        f'    <lang>{lang}</lang>',
        f'    <date value="{datetime.now().strftime("%Y-%m-%d")}">'
        f'{datetime.now().strftime("%d.%m.%Y")}</date>',
        '  </title-info>',
        '  <document-info>',
        '    <author><nickname>YouTube Transcript</nickname></author>',
        f'    <date value="{datetime.now().strftime("%Y-%m-%d")}">'
        f'{datetime.now().strftime("%d.%m.%Y")}</date>',
        '    <program-used>YouTube2Book v3.6 — вайб-кодинг Qwen 3.7Plus '
        'по идее и под руководством Юрия Киреева, 2026</program-used>',
        '  </document-info>',
        '</description>',
        '<body>',
        f'<title><p>📖 {esc(title)}</p></title>'
    ]

    for idx, section in enumerate(sections, 1):
        fb2_parts.append('<section>')
        fb2_parts.append(f'  <title><p>Часть {idx}</p></title>')
        for para in section:
            fb2_parts.append(f'  <p>{esc(para)}</p>')
        fb2_parts.append('</section>')

    fb2_parts.extend(['</body>', '</FictionBook>'])

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write('\n'.join(fb2_parts))

    if on_log:
        on_log(f"✅ Сохранено: {filename}")
    return filepath


def save_pdf(
    paragraphs: list[str],
    title: str,
    filename: str,
    save_dir: str = ".",
    on_log: callable = None,
) -> str | None:
    """Сохраняет текст в PDF. Возвращает путь или None, если fpdf2 не установлен."""
    import os
    if not FPDF_AVAILABLE:
        if on_log:
            on_log("⚠️ Библиотека fpdf2 не установлена. PDF пропущен.")
        return None

    filepath = os.path.join(save_dir, filename)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    font_paths = ['C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/times.ttf']
    font_loaded = False
    for fp in font_paths:
        try:
            pdf.add_font('Uni', '', fp)
            pdf.add_font('Uni', 'B', fp)
            font_loaded = True
            break
        except Exception:
            continue

    title_font = 'Uni' if font_loaded else 'Helvetica'
    pdf.set_font(title_font, 'B' if font_loaded else '', 18)
    pdf.multi_cell(0, 10, title, align='C')
    pdf.ln(10)

    pdf.set_font(title_font, '', 12)
    for para in paragraphs:
        pdf.multi_cell(0, 7, para)
        pdf.ln(3)

    pdf.output(filepath)
    if on_log:
        on_log(f"✅ Сохранено: {filename}")
    return filepath