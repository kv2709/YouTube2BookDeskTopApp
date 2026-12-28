"""
Главное GUI-приложение. Тонкая обёртка над core-модулями.
"""
import os
import re
import sys
import json
import time
import threading
import queue
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

from core.config import load_config, save_config, get_save_dir, apply_proxy, get_proxies
from core.providers import (
    PROVIDERS, CUSTOM_PROVIDER_KEY, DEFAULT_CUSTOM_HINT,
    provider_key_to_name, provider_name_to_key,
    get_provider_info, get_models_for_provider, get_base_url
)
from core.prompts import MODE_NAMES, MODE_ORDER
from core.text_utils import extract_video_id, build_paragraphs, sanitize_filename
from core.transcript import get_transcript
from core.ai_engine import process_text_with_ai
from core.exporters import save_fb2, save_pdf, FPDF_AVAILABLE


class YouTubeConverterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube → FB2/PDF v3.7  |  © 2026 Юрий Киреев & Qwen 3.7Plus")

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(620, screen_w - 60)
        win_h = min(900, screen_h - 100)
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.resizable(False, False)

        self.log_queue = queue.Queue()
        self.progress_queue = queue.Queue()
        self.last_transcript_text = ""
        self.last_title = ""
        self.last_lang = "ru"
        self.conversion_done = False

        self.config = load_config()
        self.setup_ui()
        self.root.after(100, self.check_queues)

    # ============================================================
    # Сборка интерфейса
    # ============================================================
    def setup_ui(self):
        self.main_frame = ttk.Frame(self.root, padding="10")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Верхняя панель ---
        top_frame = ttk.Frame(self.main_frame)
        top_frame.pack(fill=tk.X, pady=(0, 5))

        ttk.Label(top_frame, text="Ссылка на YouTube видео:",
                  font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky=tk.W, pady=(0, 2))
        self.url_var = tk.StringVar()
        ttk.Entry(top_frame, textvariable=self.url_var, width=65,
                  font=("Segoe UI", 9)).grid(row=1, column=0, sticky=tk.EW, pady=(0, 5))

        ttk.Label(top_frame, text="Название книги (необязательно):",
                  font=("Segoe UI", 9, "bold")).grid(row=2, column=0, sticky=tk.W, pady=(0, 2))
        self.title_var = tk.StringVar()
        ttk.Entry(top_frame, textvariable=self.title_var, width=65,
                  font=("Segoe UI", 9)).grid(row=3, column=0, sticky=tk.EW, pady=(0, 5))

        ttk.Label(top_frame, text="Формат вывода:",
                  font=("Segoe UI", 9, "bold")).grid(row=4, column=0, sticky=tk.W, pady=(0, 2))

            # === row 5: радиокнопки формата + "О программе" в одной строке ===
        format_frame = ttk.Frame(top_frame)
        format_frame.grid(row=5, column=0, sticky=tk.W, pady=(0, 5))
        self.format_var = tk.StringVar(value="fb2")
        ttk.Radiobutton(format_frame, text="Только FB2", variable=self.format_var,
                        value="fb2").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Radiobutton(format_frame, text="Только PDF", variable=self.format_var,
                        value="pdf").pack(side=tk.LEFT, padx=(0, 8))
        ttk.Radiobutton(format_frame, text="FB2 и PDF", variable=self.format_var,
                        value="both").pack(side=tk.LEFT)
        ttk.Button(format_frame, text="ℹ️ О программе",
                   command=self.show_about, width=21).pack(side=tk.LEFT, padx=(205, 0))

        # === row 6: подпись прокси ===
        ttk.Label(top_frame, text="Прокси (опционально):",
                  font=("Segoe UI", 9, "bold")).grid(row=6, column=0, sticky=tk.W, pady=(0, 2))

        # === row 7: укороченное поле прокси + кнопка "Проверить" вплотную ===
        proxy_line_frame = ttk.Frame(top_frame)
        proxy_line_frame.grid(row=7, column=0, sticky=tk.W, pady=(0, 2))
        self.proxy_var = tk.StringVar(value=self.config.get("proxy", ""))
        self.proxy_entry = ttk.Entry(proxy_line_frame, textvariable=self.proxy_var,
                                     width=80, font=("Segoe UI", 9))
        self.proxy_entry.pack(side=tk.LEFT)
        ttk.Button(proxy_line_frame, text="🔌 Проверить",
                   command=self.test_proxy, width=16).pack(side=tk.LEFT, padx=(10, 0))

        ttk.Label(top_frame, text="(http://127.0.0.1:порт или socks5://127.0.0.1:порт)",
                  foreground="#888", font=("Segoe UI", 7)).grid(row=8, column=0, sticky=tk.W, pady=(0, 2))

        self.ai_enabled_var = tk.BooleanVar(value=False)
        self.ai_checkbox = ttk.Checkbutton(
            top_frame,
            text="✨ Включить обработку текста с помощью ИИ (появится новая вкладка)",
            variable=self.ai_enabled_var,
            command=self.on_ai_checkbox_changed
        )
        self.ai_checkbox.grid(row=9, column=0, sticky=tk.W, pady=(3, 0))

        top_frame.columnconfigure(0, weight=1)

        # --- Вкладки ---
        self.notebook = ttk.Notebook(self.main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.tab_convert = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_convert, text="📥 Конвертация")
        self.setup_convert_tab()

        self.tab_ai = ttk.Frame(self.notebook)
        self.setup_ai_tab()
    def setup_convert_tab(self):
        frame = ttk.Frame(self.tab_convert, padding="8")
        frame.pack(fill=tk.BOTH, expand=True)

        self.start_btn = ttk.Button(frame, text="🚀 Начать конвертацию",
                                    command=self.start_conversion)
        self.start_btn.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(frame, text="Прогресс:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=(0, 2))
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(0, 2))
        self.progress_label = ttk.Label(frame, text="Готов к работе", font=("Segoe UI", 8))
        self.progress_label.pack(anchor=tk.W, pady=(0, 5))

        ttk.Label(frame, text="Журнал операций:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=(0, 2))
        log_frame = ttk.Frame(frame)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = tk.Text(log_frame, height=10, font=("Consolas", 8),
                                state=tk.DISABLED, bg="#f4f4f4")
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=scrollbar.set)

    def setup_ai_tab(self):
        frame = ttk.Frame(self.tab_ai, padding="8")
        frame.pack(fill=tk.BOTH, expand=True)

        settings_frame = ttk.LabelFrame(frame, text="Настройки ИИ-провайдера", padding="8")
        settings_frame.pack(fill=tk.X, pady=(0, 8))

        # row 0: Провайдер
        ttk.Label(settings_frame, text="Провайдер:", font=("Segoe UI", 9)).grid(
            row=0, column=0, sticky=tk.W, pady=2)
        saved_key = self.config.get("provider", "openrouter")
        display_names = [PROVIDERS[k]["name"] for k in PROVIDERS.keys()]
        self.provider_var = tk.StringVar(value=provider_key_to_name(saved_key))
        self.provider_combo = ttk.Combobox(
            settings_frame, textvariable=self.provider_var,
            values=display_names, state="readonly", width=55, font=("Segoe UI", 9)
        )
        self.provider_combo.grid(row=0, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)
        self.provider_combo.bind("<<ComboboxSelected>>", self.on_provider_changed)

        # row 1: Отображаемое имя
        ttk.Label(settings_frame, text="Отображ. имя:", font=("Segoe UI", 9)).grid(
            row=1, column=0, sticky=tk.W, pady=2)
        self.custom_name_var = tk.StringVar()
        self.custom_name_entry = ttk.Entry(settings_frame, textvariable=self.custom_name_var,
                                           width=55, font=("Segoe UI", 9))
        self.custom_name_entry.grid(row=1, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)

        # row 2: Base URL
        ttk.Label(settings_frame, text="Base URL:", font=("Segoe UI", 9, "bold")).grid(
            row=2, column=0, sticky=tk.W, pady=2)
        self.custom_base_url_var = tk.StringVar()
        self.custom_base_url_entry = ttk.Entry(settings_frame, textvariable=self.custom_base_url_var,
                                               width=55, font=("Segoe UI", 9))
        self.custom_base_url_entry.grid(row=2, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)

        # row 3: Модель
        ttk.Label(settings_frame, text="Модель:", font=("Segoe UI", 9)).grid(
            row=3, column=0, sticky=tk.W, pady=2)
        saved_provider_key = provider_name_to_key(self.provider_var.get())
        initial_model = self.config.get("model", "")
        if not initial_model:
            models0 = get_models_for_provider(saved_provider_key, self.config.get("custom_provider"))
            initial_model = models0[0] if models0 else ""
        self.model_var = tk.StringVar(value=initial_model)
        self.model_combo = ttk.Combobox(
            settings_frame, textvariable=self.model_var,
            values=get_models_for_provider(saved_provider_key, self.config.get("custom_provider")),
            width=55, font=("Segoe UI", 9)
        )
        self.model_combo.grid(row=3, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)

        # row 4: Модели (список) + подсказка в одном фрейме
        ttk.Label(settings_frame, text="Модели:", font=("Segoe UI", 9)).grid(
            row=4, column=0, sticky=tk.W, pady=2)
        self.custom_models_var = tk.StringVar()
        models_line_frame = ttk.Frame(settings_frame)
        models_line_frame.grid(row=4, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)
        self.custom_models_entry = ttk.Entry(models_line_frame, textvariable=self.custom_models_var,
                                             width=55, font=("Segoe UI", 9))
        self.custom_models_entry.pack(side=tk.LEFT)
        ttk.Label(models_line_frame, text="(через запятую)", foreground="#888",
                  font=("Segoe UI", 7)).pack(side=tk.LEFT, padx=(6, 0))
        # row 5: API-ключ
        ttk.Label(settings_frame, text="API-ключ:", font=("Segoe UI", 9)).grid(
            row=5, column=0, sticky=tk.W, pady=2)
        self.api_key_var = tk.StringVar(value=self.config.get("api_key", ""))
        self.api_key_entry = ttk.Entry(settings_frame, textvariable=self.api_key_var,
                                       width=40, show="•", font=("Segoe UI", 9))
        self.api_key_entry.grid(row=5, column=1, sticky=tk.W, padx=5, pady=2)
        self.show_key_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(settings_frame, text="Показать", variable=self.show_key_var,
                        command=self.toggle_key_visibility).grid(row=5, column=2, padx=3)
        ttk.Button(settings_frame, text="💾 Сохранить конфиг", command=self.save_api_key,
                   width=22).grid(row=5, column=3, padx=3)

        # row 6: URL ключа
        ttk.Label(settings_frame, text="URL ключа:", font=("Segoe UI", 9)).grid(
            row=6, column=0, sticky=tk.W, pady=2)
        self.custom_get_key_url_var = tk.StringVar()
        self.custom_get_key_url_entry = ttk.Entry(settings_frame, textvariable=self.custom_get_key_url_var,
                                                  width=55, font=("Segoe UI", 9))
        self.custom_get_key_url_entry.grid(row=6, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)

        # row 7: Подсказка (только для чтения)
        ttk.Label(settings_frame, text="Подсказка:", font=("Segoe UI", 9)).grid(
            row=7, column=0, sticky=tk.NW, pady=2)
        self.custom_hint_text = tk.Text(settings_frame, width=55, height=2,
                                        font=("Segoe UI", 8), wrap=tk.WORD,
                                        state=tk.DISABLED, bg="#f9f9f9")
        self.custom_hint_text.grid(row=7, column=1, columnspan=4, sticky=tk.W, padx=5, pady=2)

        # row 8: Ссылка
        self.get_key_link = ttk.Label(settings_frame, text="🔑 Открыть страницу получения ключа ↗",
                                      foreground="blue", cursor="hand2", font=("Segoe UI", 8))
        self.get_key_link.grid(row=8, column=0, columnspan=4, sticky=tk.W, pady=(4, 0))
        self.get_key_link.bind("<Button-1>", self.open_get_key_url)

        self._refresh_provider_fields()

        # Режимы
        mode_frame = ttk.LabelFrame(frame, text="Режимы обработки (можно выбрать несколько)", padding="8")
        mode_frame.pack(fill=tk.X, pady=(0, 8))
        self.mode_vars = {}
        saved_modes = self.config.get("modes", {})
        positions = {
            "structured": (0, 0), "summary": (0, 1),
            "insights": (1, 0),   "questions": (1, 1),
        }
        for mode_key, (row, col) in positions.items():
            var = tk.BooleanVar(value=saved_modes.get(mode_key, False))
            self.mode_vars[mode_key] = var
            ttk.Checkbutton(mode_frame, text=MODE_NAMES[mode_key],
                            variable=var).grid(row=row, column=col, sticky=tk.W, padx=8, pady=2)

        self.ai_btn = ttk.Button(frame, text="✨ Обработать текст с помощью ИИ",
                                 command=self.start_ai_processing)
        self.ai_btn.pack(fill=tk.X, pady=(0, 8))
        self.ai_btn.config(state=tk.DISABLED)

        self.ai_progress_var = tk.DoubleVar()
        self.ai_progress_bar = ttk.Progressbar(frame, variable=self.ai_progress_var, maximum=100)
        self.ai_progress_bar.pack(fill=tk.X, pady=(0, 2))
        self.ai_progress_label = ttk.Label(frame, text="Ожидание конвертации видео...",
                                           font=("Segoe UI", 8))
        self.ai_progress_label.pack(anchor=tk.W, pady=(0, 5))

        ttk.Label(frame, text="Журнал обработки ИИ:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=(0, 2))
        ai_log_frame = ttk.Frame(frame)
        ai_log_frame.pack(fill=tk.BOTH, expand=True)
        self.ai_log_text = tk.Text(ai_log_frame, height=12, font=("Consolas", 8),
                                   state=tk.DISABLED, bg="#f4f4f4")
        self.ai_log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ai_scrollbar = ttk.Scrollbar(ai_log_frame, orient=tk.VERTICAL, command=self.ai_log_text.yview)
        ai_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.ai_log_text.config(yscrollcommand=ai_scrollbar.set)

    # ============================================================
    # UI-обработчики
    # ============================================================
    def on_ai_checkbox_changed(self):
        if self.ai_enabled_var.get():
            try:
                self.notebook.tabs().index(self.tab_ai)
            except ValueError:
                self.notebook.add(self.tab_ai, text="✨ Обработка текста ИИ")
            self.notebook.select(self.tab_ai)
            self.update_ai_button_state()
        else:
            try:
                self.notebook.tabs().index(self.tab_ai)
                self.notebook.forget(self.tab_ai)
            except ValueError:
                pass
            self.notebook.select(self.tab_convert)

    def _is_custom_provider_selected(self):
        return provider_name_to_key(self.provider_var.get()) == CUSTOM_PROVIDER_KEY

    def _refresh_provider_fields(self):
        is_custom = self._is_custom_provider_selected()
        provider_key = provider_name_to_key(self.provider_var.get())

        if is_custom:
            cp = self.config.get("custom_provider", {})
            self.custom_name_var.set(cp.get("name", ""))
            self.custom_base_url_var.set(cp.get("base_url", ""))
            self.custom_models_var.set(", ".join(cp.get("models", [])))
            self.custom_get_key_url_var.set(cp.get("get_key_url", ""))
            hint_text = cp.get("hint", "") or DEFAULT_CUSTOM_HINT
            state = tk.NORMAL
        else:
            p = PROVIDERS.get(provider_key, {})
            self.custom_name_var.set(p.get("name", ""))
            self.custom_base_url_var.set(p.get("base_url", ""))
            self.custom_models_var.set(", ".join(p.get("models", [])))
            self.custom_get_key_url_var.set(p.get("get_key_url", ""))
            hint_text = p.get("hint", "")
            state = tk.DISABLED

        self.custom_hint_text.config(state=tk.NORMAL)
        self.custom_hint_text.delete("1.0", tk.END)
        self.custom_hint_text.insert("1.0", hint_text)
        self.custom_hint_text.config(state=tk.DISABLED)

        for widget in (self.custom_name_entry, self.custom_base_url_entry,
                       self.custom_models_entry, self.custom_get_key_url_entry):
            widget.config(state=state)

        if is_custom:
            self.model_combo.config(state=tk.NORMAL)
        else:
            self.model_combo.config(state="readonly")

    def on_provider_changed(self, event=None):
        provider_key = provider_name_to_key(self.provider_var.get())
        models = get_models_for_provider(provider_key, self.config.get("custom_provider"))
        self.model_combo.config(values=models)
        if models:
            self.model_var.set(models[0])
        else:
            self.model_var.set("")
        self._refresh_provider_fields()

    def toggle_key_visibility(self):
        self.api_key_entry.config(show="" if self.show_key_var.get() else "•")

    def save_api_key(self):
        provider_key = provider_name_to_key(self.provider_var.get())

        if provider_key == CUSTOM_PROVIDER_KEY:
            models_raw = self.custom_models_var.get().strip()
            models_list = [m.strip() for m in models_raw.split(",") if m.strip()]
            self.config["custom_provider"] = {
                "name": self.custom_name_var.get().strip(),
                "base_url": self.custom_base_url_var.get().strip(),
                "models": models_list,
                "get_key_url": self.custom_get_key_url_var.get().strip(),
                "hint": self.config.get("custom_provider", {}).get("hint", DEFAULT_CUSTOM_HINT)
            }
            if not self.config["custom_provider"]["base_url"]:
                messagebox.showwarning("Ошибка", "Укажите Base URL для своего провайдера!")
                return

        self.config["provider"] = provider_key
        self.config["api_key"] = self.api_key_var.get().strip()
        self.config["model"] = self.model_var.get().strip()
        self.config["proxy"] = self.proxy_var.get().strip()
        self.config["modes"] = {k: v.get() for k, v in self.mode_vars.items()}
        save_config(self.config)
        messagebox.showinfo("Сохранено", "Настройки ИИ сохранены в youtube2book_config.json")

    def open_get_key_url(self, event=None):
        if self._is_custom_provider_selected():
            url = self.custom_get_key_url_var.get().strip()
        else:
            provider_key = provider_name_to_key(self.provider_var.get())
            url = PROVIDERS.get(provider_key, {}).get("get_key_url", "")
        if url and url.startswith("http"):
            webbrowser.open(url)
        else:
            messagebox.showinfo("Инфо", "URL для получения ключа не указан.")

    def test_proxy(self):
        """Проверяет прокси, показывая внешний IP."""
        proxy_url = self.proxy_var.get().strip()
        if not proxy_url:
            messagebox.showinfo("Инфо", "Прокси не указан. Запросы идут напрямую.")
            return

        try:
            import requests
            proxies = get_proxies(proxy_url)
            res = requests.get("https://api.ipify.org?format=json",
                               proxies=proxies, timeout=10)
            ip = res.json().get("ip", "неизвестно")
            messagebox.showinfo("Прокси работает",
                                f"Внешний IP через прокси:\n{ip}\n\n"
                                f"Прокси: {proxy_url}")
        except Exception as e:
            messagebox.showerror("Ошибка прокси",
                                 f"Не удалось подключиться через прокси:\n{e}\n\n"
                                 f"Проверьте адрес и формат (http:// или socks5://)")

    def update_ai_button_state(self):
        if self.ai_enabled_var.get() and self.conversion_done and self.last_transcript_text:
            self.ai_btn.config(state=tk.NORMAL)
            self.ai_progress_label.config(text="✅ Готово к обработке. Выберите режимы и нажмите кнопку.")
        else:
            self.ai_btn.config(state=tk.DISABLED)
            if not self.conversion_done:
                self.ai_progress_label.config(text="⏳ Сначала выполните конвертацию видео на вкладке 'Конвертация'")

    # ============================================================
    # Логирование
    # ============================================================
    def log(self, message):
        self.log_queue.put(message)

    def ai_log(self, message):
        self.log_queue.put(("AI_LOG", message))

    def update_progress(self, value, text):
        self.progress_queue.put(("MAIN", value, text))

    def update_ai_progress(self, value, text):
        self.progress_queue.put(("AI", value, text))

    def check_queues(self):
        try:
            while True:
                item = self.log_queue.get_nowait()
                if isinstance(item, tuple) and item[0] == "AI_LOG":
                    self.ai_log_text.config(state=tk.NORMAL)
                    self.ai_log_text.insert(tk.END, item[1] + "\n")
                    self.ai_log_text.see(tk.END)
                    self.ai_log_text.config(state=tk.DISABLED)
                else:
                    self.log_text.config(state=tk.NORMAL)
                    self.log_text.insert(tk.END, item + "\n")
                    self.log_text.see(tk.END)
                    self.log_text.config(state=tk.DISABLED)
        except queue.Empty:
            pass

        try:
            while True:
                kind, value, text = self.progress_queue.get_nowait()
                if kind == "MAIN":
                    self.progress_var.set(value)
                    self.progress_label.config(text=text)
                elif kind == "AI":
                    self.ai_progress_var.set(value)
                    self.ai_progress_label.config(text=text)
        except queue.Empty:
            pass

        self.root.after(100, self.check_queues)

    # ============================================================
    # Конвертация
    # ============================================================
    def start_conversion(self):
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("Ошибка", "Пожалуйста, введите ссылку на видео!")
            return
        video_id = extract_video_id(url)
        if not video_id:
            messagebox.showerror("Ошибка", "Не удалось распознать ID видео в ссылке.")
            return
        title = self.title_var.get().strip() or f"YouTube_Video_{video_id}"

        self.start_btn.config(state=tk.DISABLED, text="⏳ Обработка...")
        self.progress_var.set(0)
        self.update_progress(0, "Начинаю конвертацию...")
        self.conversion_done = False
        self.update_ai_button_state()
        self.log("--- Начало конвертации ---")
        self.log(f"ID видео: {video_id}")

        thread = threading.Thread(target=self.worker, args=(video_id, title), daemon=True)
        thread.start()

    def worker(self, video_id, title):
        try:
            # Применяем прокси перед сетевыми вызовами
            apply_proxy(self.config.get("proxy", ""))

            self.update_progress(5, "Получаю список субтитров...")
            self.log("⏳ Получаю список доступных субтитров...")

            transcript, lang, is_generated = get_transcript(
                video_id,
                on_log=self.log,
                on_progress=self.update_progress,
            )
            if not transcript:
                self.finish_conversion(False)
                return

            self.update_progress(60, "Обрабатываю текст...")
            self.log("⏳ Обрабатываю текст...")
            paragraphs = build_paragraphs(transcript)
            if not paragraphs:
                self.log("❌ Не удалось собрать осмысленный текст.")
                self.finish_conversion(False)
                return

            self.log(f"✅ Текст обработан: {len(paragraphs)} абзацев. Язык: {lang}")
            self.last_transcript_text = "\n".join(paragraphs)
            self.last_title = title
            self.last_lang = lang

            fmt = self.format_var.get()
            safe_title = sanitize_filename(title)
            save_dir = get_save_dir()

            self.update_progress(75, "Сохраняю файлы...")
            if fmt in ('fb2', 'both'):
                save_fb2(paragraphs, title, lang, f"{safe_title}.fb2", save_dir, on_log=self.log)
            if fmt in ('pdf', 'both'):
                save_pdf(paragraphs, title, f"{safe_title}.pdf", save_dir, on_log=self.log)

            self.update_progress(100, "✅ Готово!")
            self.log("🎉 Конвертация успешно завершена!")
            self.log(f"📁 Ваши файлы ждут вас здесь: {save_dir}")
            messagebox.showinfo("Успех",
                                f"Конвертация завершена!\nФайлы сохранены в папке с программой:\n{save_dir}")
            self.conversion_done = True
            self.update_ai_button_state()
        except Exception as e:
            self.log(f"❌ Критическая ошибка: {str(e)}")
            messagebox.showerror("Ошибка", f"Произошла ошибка:\n{str(e)}")
        finally:
            self.finish_conversion(True)

    def finish_conversion(self, success):
        self.start_btn.config(state=tk.NORMAL, text="🚀 Начать конвертацию")
        if not success:
            self.update_progress(0, "❌ Ошибка")

    # ============================================================
    # Обработка ИИ
    # ============================================================
    def start_ai_processing(self):
        api_key = self.api_key_var.get().strip()
        if not api_key:
            messagebox.showwarning("Ошибка", "Пожалуйста, введите API-ключ!")
            return
        if not self.last_transcript_text:
            messagebox.showwarning("Ошибка", "Нет текста для обработки. Сначала выполните конвертацию.")
            return

        selected_modes = [m for m in MODE_ORDER if self.mode_vars[m].get()]
        if not selected_modes:
            messagebox.showwarning("Ошибка", "Выберите хотя бы один режим обработки!")
            return

        provider_key = provider_name_to_key(self.provider_var.get())
        models = get_models_for_provider(provider_key, self.config.get("custom_provider"))
        model = self.model_var.get().strip() or (models[0] if models else "")

        if provider_key == CUSTOM_PROVIDER_KEY:
            base_url = get_base_url(provider_key, self.config.get("custom_provider"))
            if not base_url:
                messagebox.showwarning("Ошибка",
                                       "Не указан Base URL для своего провайдера.\n"
                                       "Заполните поле 'Base URL' и нажмите 'Сохранить конфиг'.")
                return

        self.config["provider"] = provider_key
        self.config["api_key"] = api_key
        self.config["model"] = model
        self.config["proxy"] = self.proxy_var.get().strip()
        self.config["modes"] = {k: v.get() for k, v in self.mode_vars.items()}
        save_config(self.config)

        self.ai_btn.config(state=tk.DISABLED, text="⏳ Обработка...")
        self.update_ai_progress(0, "Подготовка запроса к ИИ...")
        self.ai_log("--- Начало обработки ИИ ---")

        provider_name = get_provider_info(
            provider_key, self.config.get("custom_provider")
        )["name"]
        self.ai_log(f"Провайдер: {provider_name}")
        self.ai_log(f"Модель: {model}")
        self.ai_log(f"Выбрано режимов: {len(selected_modes)}")
        for idx, m in enumerate(selected_modes, 1):
            self.ai_log(f"  {idx}. {MODE_NAMES[m]} → файл _{idx:02d}")

        thread = threading.Thread(
            target=self.ai_worker,
            args=(provider_key, api_key, model, selected_modes,
                  self.last_transcript_text, self.last_title, self.last_lang),
            daemon=True
        )
        thread.start()

    def ai_worker(self, provider_key, api_key, model, selected_modes, text, title, lang):
        try:
            # Применяем прокси перед сетевыми вызовами
            apply_proxy(self.config.get("proxy", ""))

            result = process_text_with_ai(
                provider_key=provider_key,
                api_key=api_key,
                model=model,
                selected_modes=selected_modes,
                text=text,
                title=title,
                lang=lang,
                output_format=self.format_var.get(),
                save_dir=get_save_dir(),
                custom_provider=self.config.get("custom_provider"),
                proxy_url=self.config.get("proxy", ""),
                on_log=self.ai_log,
                on_progress=self.update_ai_progress,
            )
            self.update_ai_progress(100, "✅ Все режимы завершены!")
            self.ai_log("")
            self.ai_log(f"🎉 Обработка ИИ завершена! Обработано режимов: "
                        f"{result['total_done']}/{result['n_modes']}")
            self.ai_log(f"📁 Файлы сохранены здесь: {result['save_dir']}")
            messagebox.showinfo("Успех",
                                f"Обработка ИИ завершена!\n"
                                f"Обработано режимов: {result['total_done']}\n"
                                f"Файлы сохранены в папке:\n{result['save_dir']}")
        except Exception as e:
            error_msg = str(e)
            self.ai_log("")
            self.ai_log(f"❌ Ошибка: {error_msg}")
            if "429" in error_msg or "rate" in error_msg.lower():
                self.ai_log("💡 Превышен лимит запросов (у бесплатных моделей ~50/день). "
                            "Подождите и попробуйте позже.")
            messagebox.showerror("Ошибка ИИ", f"Не удалось обработать текст:\n{error_msg}")
        finally:
            self.ai_btn.config(state=tk.NORMAL, text="✨ Обработать текст с помощью ИИ")

    # ============================================================
    # О программе
    # ============================================================
    def show_about(self):
        about_text = (
            "YouTube → FB2/PDF Конвертер v3.7\n"
            "Транскрибация YouTube-видео в FB2/PDF\n"
            "с переводом и ИИ-обработкой текста.\n"
            "Поддержка прокси для обхода блокировок.\n"
            "─────────────────────────────\n"
            "© 2026 Юрий Киреев\n"
            "Вайб-кодинг Qwen 3.7Plus\n"
            "по идее и под руководством\n"
            "Юрия Киреева, 2026\n"
            "─────────────────────────────\n"
            "Использует:\n"
            "• youtube-transcript-api\n"
            "• OpenAI SDK (OpenRouter / Gemini / DeepSeek / Свой)\n"
            "• translators (Yandex / Bing / Baidu)\n"
            "• fpdf2"
        )
        messagebox.showinfo("О программе", about_text)