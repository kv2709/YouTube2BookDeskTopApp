YouTube2Book/
├── main.py              # точка входа (GUI)
├── requirements.txt     # зависимости
├── youtube2book_config.json  # конфиг (генерируется автоматически)
│
├── core/                # БИЗНЕС-ЛОГИКА (без зависимостей от GUI!)
│   ├── __init__.py
│   ├── config.py        # загрузка/сохранение конфига
│   ├── providers.py     # PROVIDERS, маппинг ключ↔имя
│   ├── prompts.py       # PROMPTS, MODE_NAMES, MODE_ORDER
│   ├── transcript.py    # получение субтитров + перевод
│   ├── text_utils.py    # build_paragraphs, split_text_for_ai, extract_video_id
│   ├── ai_engine.py     # ai_worker, _chat — вызов OpenAI-совместимых API
│   └── exporters.py     # save_fb2, save_pdf
│
└── gui/                 # TKINTER-ОБЁРТКА
    ├── __init__.py
    └── app.py           # YouTubeConverterApp




Что даёт такая структура для миграции на Flask
Модуль                Как ляжет на Flask
core/transcript.py    Роут /api/transcript — принимает video_id, возвращает JSON с текстом
core/ai_engine.py     Роут /api/process — принимает JSON с текстом и режимами, возвращает результат + файлы
core/exporters.py     Используется внутри ai_engine, файлы можно отдавать через send_file()
core/providers.py     Роут /api/providers — возвращает список провайдеров и моделей
core/config.py        Заменить на сессию Flask (session) или БД (если появится регистрация)
gui/app.py            Удаляется целиком — заменяется HTML-шаблонами + JS-фронтендом
