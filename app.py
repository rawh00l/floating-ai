"""Minimalist Always-on-Top Floating Gemini AI Assistant for Windows."""

from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from config import load_config, save_config
from gemini_client import GeminiError, build_user_parts, list_compatible_models
from screen_capture import (
    capture_region_png,
    capture_region_signature,
    capture_screen_png,
    get_monitor_rect,
    get_virtual_screen_rect,
    signatures_differ,
)
from updater import UpdateError, check_for_update, download_and_install_update
from version import APP_VERSION
from workers import AnswerJob, AnswerWorker, OCRJob, OCRWorker
from win32_helper import (
    GlobalHotkeyListener,
    TrayIcon,
    acquire_single_instance,
    configure_tool_window,
    focus_window,
    force_topmost,
    get_root_hwnd,
    is_windows_autostart_enabled,
    set_windows_autostart,
)

# Color palette (clean dark glass-inspired minimal theme)
BG_MAIN = "#12141a"
BG_BAR = "#181b23"
BG_INPUT = "#1c202a"
BG_BTN = "#252a37"
BG_BTN_HOVER = "#313849"
ACCENT = "#6366f1"
ACCENT_HOVER = "#7578ff"
TEXT_PRIMARY = "#eef1f7"
TEXT_MUTED = "#8b93a7"
TEXT_USER = "#93c5fd"
TEXT_MODEL = "#6ee7b7"
TEXT_ERROR = "#fca5a5"
BORDER_COLOR = "#2a3040"


def _enable_dpi_awareness() -> None:
    """Ensure crisp text rendering on Windows high-DPI displays."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_autostart_command() -> str:
    """Return the command string for Windows Run registry startup."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pythonw if pythonw.exists() else sys.executable)
    return f'"{exe}" "{Path(__file__).resolve()}" --tray'


def _get_resource_path(filename: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / filename


class FloatingGeminiApp:
    """Frameless, always-on-top floating Gemini assistant."""

    def __init__(self, start_hidden: bool = False) -> None:
        _enable_dpi_awareness()
        self.config = load_config()
        self.history: list[dict] = []
        self.last_reply: str = ""
        self.is_streaming: bool = False
        self.visible: bool = not start_hidden
        self.settings_open: bool = not bool(self.config.get("api_key", "").strip())
        self._last_visible_transparency: int = min(90, self.config["transparency"])
        self._ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.selected_region: tuple[int, int, int, int] | None = None
        self.watch_mode: bool = False
        self.shortcut_prompt_open: bool = False
        self._last_watch_sig: bytes | None = None
        self._last_ocr_png_hash: str = ""
        self._last_watch_trigger_ts: float = 0.0
        self._watch_settle_pending: bool = False
        self._region_overlay: tk.Toplevel | None = None

        self.answer_worker = AnswerWorker(
            self._get_api_settings,
            lambda kind, payload: self._ui_queue.put((kind, payload)),
        )
        self.ocr_worker = OCRWorker(
            self._get_api_settings,
            self.answer_worker,
            lambda kind, payload: self._ui_queue.put((kind, payload)),
        )

        self.root = tk.Tk()
        self.root.title("Floating AI")
        ico_path = _get_resource_path("app.ico")
        if ico_path.exists():
            try:
                self.root.iconbitmap(str(ico_path))
            except Exception:
                pass
        self.root.overrideredirect(True)
        self.root.configure(bg=BORDER_COLOR)
        self.root.geometry(self.config.get("geometry", "420x500+80+80"))
        self.root.minsize(300, 170)

        self._drag_offset = (0, 0)
        self._resize_start = (0, 0, 0, 0)

        self._build_ui()
        self._apply_transparency(self.config["transparency"], persist=False)

        self.root.update_idletasks()
        self._hwnd = get_root_hwnd(self.root.winfo_id())
        configure_tool_window(self._hwnd)

        if start_hidden:
            self.root.withdraw()

        # Hotkey + system tray listeners (run on daemon threads, signal via queue)
        self.hotkey_listener = GlobalHotkeyListener(
            self.config.get("hotkey", "Ctrl+Alt+G"),
            lambda: self._ui_queue.put(("toggle_hotkey", None)),
        )
        if not self.hotkey_listener.start() and self.hotkey_listener.error:
            self._append_system_note(self.hotkey_listener.error, is_error=True)

        self.tray = TrayIcon(
            tooltip=f"Floating AI ({self.config.get('hotkey', 'Ctrl+Alt+G')})",
            on_toggle=lambda: self._ui_queue.put(("toggle_tray", None)),
            on_show=lambda: self._ui_queue.put(("show", None)),
            on_reset_opacity=lambda: self._ui_queue.put(("reset_opacity", None)),
            on_quit=lambda: self._ui_queue.put(("quit", None)),
        )
        self.tray.start()

        if not self.config.get("api_key", "").strip():
            self._append_system_note(
                "API key daal kar Save karein. Phir neeche prompt likh kar Enter dabayein."
            )
        else:
            self._append_system_note(
                f"Ready! Shortcut: {self.config.get('hotkey', 'Ctrl+Alt+G')} | Screen button se live text extract karein"
            )

        self.root.after(40, self._process_ui_queue)
        self.root.after(350, self._keep_topmost_loop)
        self.root.after(700, self._watch_loop)
        self.root.after(80, self._focus_input)
        if self.config.get("api_key", "").strip():
            self._refresh_models_async()

    def _build_ui(self) -> None:
        # 1px outer border container
        self.container = tk.Frame(self.root, bg=BG_MAIN)
        self.container.pack(fill="both", expand=True, padx=1, pady=1)

        # --- Top Bar (draggable) ---
        self.topbar = tk.Frame(self.container, bg=BG_BAR, height=36)
        self.topbar.pack(fill="x", side="top")
        self.topbar.pack_propagate(False)

        self.dot_label = tk.Label(
            self.topbar, text="●", fg=ACCENT, bg=BG_BAR, font=("Segoe UI", 10)
        )
        self.dot_label.pack(side="left", padx=(10, 4))

        self.title_label = tk.Label(
            self.topbar,
            text="",
            fg=TEXT_PRIMARY,
            bg=BG_BAR,
            font=("Segoe UI Semibold", 9),
        )
        self.title_label.pack(side="left", fill="x", expand=True)

        # Bind drag on topbar and title labels
        for widget in (self.topbar, self.dot_label, self.title_label):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<ButtonRelease-1>", self._end_drag)

        # Right-side controls: Quit, Hide (single-click), Settings
        self.quit_btn = self._make_bar_button(self.topbar, "×", self.quit_app, width=3)
        self.quit_btn.pack(side="right", padx=(2, 6), pady=5)

        self.hide_btn = self._make_bar_button(
            self.topbar, "Hide", self.hide_window, padx=8
        )
        self.hide_btn.pack(side="right", padx=2, pady=5)

        self.settings_btn = self._make_bar_button(
            self.topbar, "⚙", self._toggle_settings, width=3
        )
        self.settings_btn.pack(side="right", padx=2, pady=5)

        # Transparency slider (0% = solid, 100% = completely transparent)
        self.trans_var = tk.IntVar(value=self.config["transparency"])
        self.trans_value_lbl = tk.Label(
            self.topbar,
            text=f"{self.config['transparency']}%",
            fg=TEXT_MUTED,
            bg=BG_BAR,
            font=("Segoe UI", 8),
            width=4,
            anchor="e",
        )
        self.trans_value_lbl.pack(side="right", padx=(0, 4))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Flat.Horizontal.TScale",
            background=BG_BAR,
            troughcolor=BG_INPUT,
            borderwidth=0,
            sliderthickness=11,
            sliderlength=12,
        )
        self.trans_slider = ttk.Scale(
            self.topbar,
            from_=0,
            to=100,
            orient="horizontal",
            length=78,
            style="Flat.Horizontal.TScale",
            command=self._on_slider_move,
        )
        self.trans_slider.set(self.config["transparency"])
        self.trans_slider.pack(side="right", padx=(4, 2))

        self.trans_icon_lbl = tk.Label(
            self.topbar,
            text="Trans",
            fg=TEXT_MUTED,
            bg=BG_BAR,
            font=("Segoe UI", 8),
        )
        self.trans_icon_lbl.pack(side="right", padx=(4, 0))

        # --- Collapsible Settings Bar ---
        self.settings_frame = tk.Frame(self.container, bg=BG_BAR, pady=8, padx=10)
        self._build_settings_panel()
        if self.settings_open:
            self.settings_frame.pack(fill="x", side="top")

        # --- Shortcut Prompt Banner ("Screen read karna hai?") ---
        self.shortcut_banner = tk.Frame(self.container, bg="#1e2433", padx=10, pady=6)
        tk.Label(
            self.shortcut_banner,
            text="Screen read?",
            fg=TEXT_PRIMARY,
            bg="#1e2433",
            font=("Segoe UI Semibold", 8),
        ).pack(side="left")

        self._make_bar_button(
            self.shortcut_banner,
            "No",
            self._dismiss_shortcut_prompt,
            bg=BG_BTN,
            padx=8,
        ).pack(side="right", padx=(4, 0))
        self._make_bar_button(
            self.shortcut_banner,
            "Full",
            self._shortcut_full_screen,
            bg=BG_BTN,
            padx=8,
        ).pack(side="right", padx=(4, 0))
        area_cta = tk.Button(
            self.shortcut_banner,
            text="Select Area",
            command=self._shortcut_select_area,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            borderwidth=0,
            font=("Segoe UI Semibold", 8),
            padx=8,
            pady=2,
            cursor="hand2",
        )
        area_cta.pack(side="right")

        # --- Bottom Prompt Bar (packed BEFORE chat_wrap so shrinking NEVER hides it) ---
        bottom_bar = tk.Frame(self.container, bg=BG_MAIN)
        bottom_bar.pack(fill="x", side="bottom", padx=(10, 14), pady=(2, 10))

        right_controls = tk.Frame(bottom_bar, bg=BG_MAIN)
        right_controls.pack(side="right", fill="y", padx=(6, 0))

        self.ask_btn = tk.Button(
            right_controls,
            text="Ask",
            command=self._send_prompt,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            borderwidth=0,
            font=("Segoe UI Semibold", 9),
            padx=14,
            cursor="hand2",
        )
        self.ask_btn.pack(fill="both", expand=True)

        input_box_wrap = tk.Frame(bottom_bar, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER_COLOR)
        input_box_wrap.pack(side="left", fill="x", expand=True)

        self.prompt_input = tk.Text(
            input_box_wrap,
            width=1,
            height=2,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            selectbackground=ACCENT,
            relief="flat",
            borderwidth=0,
            wrap="word",
            font=("Segoe UI", 10),
            padx=8,
            pady=6,
        )
        self.prompt_input.pack(fill="both", expand=True)
        self.prompt_input.bind("<Return>", self._on_enter_key)
        self.prompt_input.bind("<KeyPress>", self._on_prompt_keypress)

        # --- Mini Action Strip (Area / Watch / Screen / Copy / Clear) packed bottom BEFORE chat_wrap ---
        action_bar = tk.Frame(self.container, bg=BG_MAIN)
        action_bar.pack(fill="x", side="bottom", padx=10, pady=(2, 2))

        self.status_lbl = tk.Label(
            action_bar,
            text="",
            fg=TEXT_MUTED,
            bg=BG_MAIN,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.status_lbl.pack(side="left", fill="x", expand=True)

        self.clear_btn = self._make_bar_button(
            action_bar, "Clear", self._clear_chat, bg=BG_MAIN, padx=4
        )
        self.clear_btn.pack(side="right")

        self.copy_btn = self._make_bar_button(
            action_bar, "Copy", self._copy_last_reply, bg=BG_MAIN, padx=4
        )
        self.copy_btn.pack(side="right", padx=(2, 0))

        self.read_screen_btn = self._make_bar_button(
            action_bar, "Screen", self._read_screen_now, bg=BG_BTN, padx=5
        )
        self.read_screen_btn.pack(side="right", padx=(2, 0))

        self.watch_btn = tk.Button(
            action_bar,
            text="Watch",
            command=self._toggle_watch_mode,
            bg=BG_MAIN,
            fg=TEXT_MUTED,
            activebackground=BG_BTN_HOVER,
            activeforeground=TEXT_PRIMARY,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 8),
            padx=5,
            cursor="hand2",
        )
        self.watch_btn.pack(side="right", padx=(2, 0))

        self.area_btn = self._make_bar_button(
            action_bar, "Area", self._start_region_selection, bg=BG_MAIN, padx=4
        )
        self.area_btn.pack(side="right", padx=(2, 0))

        # --- Chat Output Area (packed LAST so it shrinks gracefully on small windows) ---
        chat_wrap = tk.Frame(self.container, bg=BG_MAIN)
        chat_wrap.pack(fill="both", expand=True, padx=10, pady=(8, 2))

        self.chat_text = tk.Text(
            chat_wrap,
            width=1,
            height=1,
            bg=BG_MAIN,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            selectbackground=ACCENT,
            relief="flat",
            borderwidth=0,
            wrap="word",
            font=("Segoe UI", 10),
            state="disabled",
            padx=2,
            pady=2,
        )
        self.chat_scroll = tk.Scrollbar(
            chat_wrap,
            command=self.chat_text.yview,
            bg=BG_MAIN,
            troughcolor=BG_MAIN,
            activebackground=BG_BTN_HOVER,
            relief="flat",
            width=8,
        )
        self.chat_text.configure(yscrollcommand=self.chat_scroll.set)
        self.chat_text.pack(side="left", fill="both", expand=True)
        self.chat_scroll.pack(side="right", fill="y")

        self.chat_text.tag_configure("user_lbl", foreground=TEXT_USER, font=("Segoe UI Semibold", 9))
        self.chat_text.tag_configure("model_lbl", foreground=TEXT_MODEL, font=("Segoe UI Semibold", 9))
        self.chat_text.tag_configure("body", foreground=TEXT_PRIMARY, font=("Segoe UI", 10))
        self.chat_text.tag_configure("note", foreground=TEXT_MUTED, font=("Segoe UI", 9))
        self.chat_text.tag_configure("error", foreground=TEXT_ERROR, font=("Segoe UI", 9))

        # Bottom-right resize grip
        self.grip = tk.Label(
            self.container,
            text="◢",
            fg=TEXT_MUTED,
            bg=BG_MAIN,
            font=("Segoe UI", 7),
            cursor="size_nw_se",
        )
        self.grip.place(relx=1.0, rely=1.0, anchor="se")
        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._on_resize)
        self.grip.bind("<ButtonRelease-1>", self._end_resize)

    def _build_settings_panel(self) -> None:
        # Row 1: API Key + Save button (Save packed FIRST so it is ALWAYS visible)
        row1 = tk.Frame(self.settings_frame, bg=BG_BAR)
        row1.pack(fill="x", pady=(0, 6))
        tk.Label(row1, text="API Key", fg=TEXT_MUTED, bg=BG_BAR, font=("Segoe UI", 8), width=7, anchor="w").pack(side="left")

        self.save_settings_btn = tk.Button(
            row1,
            text="Save",
            command=self._save_settings,
            bg=ACCENT,
            fg="#ffffff",
            activebackground=ACCENT_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI Semibold", 8),
            padx=10,
            pady=2,
            cursor="hand2",
        )
        self.save_settings_btn.pack(side="right", padx=(6, 0))

        self.api_key_var = tk.StringVar(value=self.config.get("api_key", ""))
        self.api_key_entry = tk.Entry(
            row1,
            textvariable=self.api_key_var,
            show="•",
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            font=("Segoe UI", 9),
            width=10,
        )
        self.api_key_entry.pack(side="left", fill="x", expand=True, ipady=3, padx=(4, 0))

        # Row 2: Model & Shortcut
        row2 = tk.Frame(self.settings_frame, bg=BG_BAR)
        row2.pack(fill="x")

        tk.Label(row2, text="Model", fg=TEXT_MUTED, bg=BG_BAR, font=("Segoe UI", 8), width=7, anchor="w").pack(side="left")
        self.model_var = tk.StringVar(value=self.config.get("model", "auto") or "auto")
        style = ttk.Style()
        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_BTN,
            foreground=TEXT_PRIMARY,
            arrowcolor=TEXT_PRIMARY,
            borderwidth=0,
        )
        self.model_combo = ttk.Combobox(
            row2,
            textvariable=self.model_var,
            values=["auto"],
            style="Dark.TCombobox",
            font=("Segoe UI", 8),
            width=10,
        )
        self.model_combo.pack(side="left", fill="x", expand=True, ipady=1, padx=(4, 8))

        tk.Label(row2, text="Key", fg=TEXT_MUTED, bg=BG_BAR, font=("Segoe UI", 8)).pack(side="left")
        self.hotkey_var = tk.StringVar(value=self.config.get("hotkey", "Ctrl+Alt+G"))
        tk.Entry(
            row2,
            textvariable=self.hotkey_var,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            font=("Segoe UI", 8),
            width=11,
        ).pack(side="left", ipady=3, padx=(4, 0))

        # Row 3: Start with Windows toggle + App Version / Auto-Update
        row3 = tk.Frame(self.settings_frame, bg=BG_BAR)
        row3.pack(fill="x", pady=(6, 0))
        self.update_btn = self._make_bar_button(
            row3, f"v{APP_VERSION} • Update", self._check_updates_async, bg=BG_BTN, padx=6
        )
        self.update_btn.pack(side="right")

        self.autostart_var = tk.BooleanVar(
            value=self.config.get("autostart", False) or is_windows_autostart_enabled()
        )
        tk.Checkbutton(
            row3,
            text="Start with Windows",
            variable=self.autostart_var,
            bg=BG_BAR,
            fg=TEXT_MUTED,
            selectcolor=BG_INPUT,
            activebackground=BG_BAR,
            activeforeground=TEXT_PRIMARY,
            font=("Segoe UI", 8),
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side="left")

    def _make_bar_button(
        self,
        parent: tk.Widget,
        text: str,
        command,
        bg: str = BG_BTN,
        width: int | None = None,
        padx: int = 4,
    ) -> tk.Button:
        kwargs = {
            "text": text,
            "command": command,
            "bg": bg,
            "fg": TEXT_PRIMARY,
            "activebackground": BG_BTN_HOVER,
            "activeforeground": TEXT_PRIMARY,
            "relief": "flat",
            "borderwidth": 0,
            "font": ("Segoe UI", 8),
            "padx": padx,
            "cursor": "hand2",
        }
        if width is not None:
            kwargs["width"] = width
        btn = tk.Button(parent, **kwargs)
        btn.bind("<Enter>", lambda _e: btn.configure(bg=BG_BTN_HOVER))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg))
        return btn

    # --- Transparency 0% to 100% ---
    def _on_slider_move(self, value: str) -> None:
        pct = max(0, min(100, int(float(value))))
        self._apply_transparency(pct, persist=True)

    def _apply_transparency(self, transparency_pct: int, persist: bool = True) -> None:
        pct = max(0, min(100, int(transparency_pct)))
        alpha = max(0.0, min(1.0, 1.0 - (pct / 100.0)))
        self.root.attributes("-alpha", alpha)
        self.trans_value_lbl.configure(text=f"{pct}%")
        if pct < 95:
            self._last_visible_transparency = pct
        if persist:
            self.config["transparency"] = pct
            save_config(self.config)

    # --- Show / Hide / Topmost ---
    def hide_window(self) -> None:
        """Single-click hide; background hotkey and tray icon stay active."""
        self.visible = False
        self.config["geometry"] = self.root.geometry()
        save_config(self.config)
        self.root.withdraw()

    def show_window(self, ensure_visible_opacity: bool = True) -> None:
        """Show the floating window on top of all apps and focus the prompt box."""
        self.visible = True
        if ensure_visible_opacity and self.config.get("transparency", 0) >= 98:
            restore_pct = self._last_visible_transparency if self._last_visible_transparency < 95 else 10
            self.trans_slider.set(restore_pct)
            self._apply_transparency(restore_pct, persist=True)
        self.root.deiconify()
        self.root.update_idletasks()
        self._hwnd = get_root_hwnd(self.root.winfo_id())
        focus_window(self._hwnd)
        self._focus_input()

    def toggle_window(self) -> None:
        """Toggle visibility; if 100% transparent, restore visibility on hotkey/tray."""
        if self.visible and self.config.get("transparency", 0) >= 98:
            self.show_window(ensure_visible_opacity=True)
        elif self.visible:
            self.hide_window()
        else:
            self.show_window(ensure_visible_opacity=True)

    def _keep_topmost_loop(self) -> None:
        if self.visible:
            force_topmost(self._hwnd)
        self.root.after(350, self._keep_topmost_loop)

    def _focus_input(self) -> None:
        if self.visible:
            self.prompt_input.focus_set()

    # --- Drag & Resize ---
    def _start_drag(self, event: tk.Event) -> None:
        self._drag_offset = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _on_drag(self, event: tk.Event) -> None:
        x = event.x_root - self._drag_offset[0]
        y = event.y_root - self._drag_offset[1]
        self.root.geometry(f"+{x}+{y}")

    def _end_drag(self, _event: tk.Event) -> None:
        self.config["geometry"] = self.root.geometry()
        save_config(self.config)

    def _start_resize(self, event: tk.Event) -> None:
        self._resize_start = (
            event.x_root,
            event.y_root,
            self.root.winfo_width(),
            self.root.winfo_height(),
        )

    def _on_resize(self, event: tk.Event) -> None:
        sx, sy, sw, sh = self._resize_start
        nw = max(300, sw + (event.x_root - sx))
        nh = max(170, sh + (event.y_root - sy))
        self.root.geometry(f"{nw}x{nh}")

    def _end_resize(self, _event: tk.Event) -> None:
        self.config["geometry"] = self.root.geometry()
        save_config(self.config)

    # --- Settings ---
    def _toggle_settings(self) -> None:
        if self.settings_open:
            self.settings_frame.pack_forget()
            self.settings_open = False
        else:
            if self.root.winfo_height() < 260:
                self.root.geometry(f"{self.root.winfo_width()}x280")
            self.settings_frame.pack(fill="x", side="top", after=self.topbar)
            self.settings_open = True
            self._refresh_models_async()

    def _refresh_models_async(self) -> None:
        api_key = self.api_key_var.get().strip() or self.config.get("api_key", "").strip()
        if not api_key:
            return

        def worker() -> None:
            try:
                models = list_compatible_models(api_key)
                self._ui_queue.put(("models_loaded", models))
            except GeminiError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _check_updates_async(self) -> None:
        self.update_btn.configure(state="disabled", text="Checking...")
        self._set_status("Checking GitHub releases...")

        def worker() -> None:
            try:
                has_update, latest, url = check_for_update()
                self._ui_queue.put(("update_checked", (has_update, latest, url)))
            except UpdateError as exc:
                self._ui_queue.put(("update_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _start_update_download(self, latest: str, url: str) -> None:
        self.update_btn.configure(state="disabled", text="Downloading...")
        self._set_status(f"Downloading v{latest}...")

        def worker() -> None:
            try:
                download_and_install_update(
                    url,
                    on_progress=lambda pct: self._ui_queue.put(("worker_status", f"Downloading v{latest}... {pct}%")),
                )
                self._ui_queue.put(("quit", None))
            except UpdateError as exc:
                self._ui_queue.put(("update_error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _save_settings(self) -> None:
        new_key = self.api_key_var.get().strip()
        new_model = self.model_var.get().strip() or "auto"
        new_hotkey = self.hotkey_var.get().strip() or "Ctrl+Alt+G"
        old_hotkey = self.config.get("hotkey", "Ctrl+Alt+G")

        if new_key != self.config.get("api_key", ""):
            self.config["cached_working_model"] = ""
        self.config["api_key"] = new_key
        self.config["model"] = new_model
        want_autostart = bool(self.autostart_var.get())
        self.config["autostart"] = want_autostart
        try:
            set_windows_autostart(want_autostart, _get_autostart_command())
        except OSError:
            pass

        if new_hotkey.lower() != old_hotkey.lower():
            test_listener = GlobalHotkeyListener(
                new_hotkey, lambda: self._ui_queue.put(("toggle_hotkey", None))
            )
            if test_listener.start():
                self.hotkey_listener.stop()
                self.hotkey_listener = test_listener
                self.config["hotkey"] = new_hotkey
                self._set_status(f"Saved! Shortcut: {new_hotkey}")
            else:
                test_listener.stop()
                self._set_status(test_listener.error or "Invalid shortcut", error=True)
                self.hotkey_var.set(old_hotkey)
                save_config(self.config)
                return
        else:
            self._set_status("Settings saved!")

        save_config(self.config)
        if new_key:
            self._refresh_models_async()
        if self.settings_open and new_key:
            self._toggle_settings()
        self._focus_input()

    # --- Chat, Region Selection, Auto-Watch OCR & Streaming ---
    def _show_shortcut_prompt(self) -> None:
        if self.shortcut_prompt_open:
            return
        anchor = self.settings_frame if self.settings_open else self.topbar
        self.shortcut_banner.pack(fill="x", side="top", after=anchor)
        self.shortcut_prompt_open = True

    def _dismiss_shortcut_prompt(self) -> None:
        if self.shortcut_prompt_open:
            self.shortcut_banner.pack_forget()
            self.shortcut_prompt_open = False
        self._focus_input()

    def _shortcut_full_screen(self) -> None:
        self._dismiss_shortcut_prompt()
        self._read_screen_now()

    def _shortcut_select_area(self) -> None:
        self._dismiss_shortcut_prompt()
        self._start_region_selection()

    def _on_prompt_keypress(self, event: tk.Event) -> None:
        if self.shortcut_prompt_open and event.char and event.char.isprintable():
            self.shortcut_banner.pack_forget()
            self.shortcut_prompt_open = False

    def _update_watch_button(self) -> None:
        if self.watch_mode:
            self.watch_btn.configure(bg=ACCENT, fg="#ffffff")
        else:
            self.watch_btn.configure(bg=BG_MAIN, fg=TEXT_MUTED)

    def _get_api_settings(self) -> tuple[str, str, str]:
        return (
            self.config.get("api_key", ""),
            self.config.get("model", "auto") or "auto",
            self.config.get("cached_working_model", ""),
        )

    def _toggle_watch_mode(self) -> None:
        if not self.watch_mode and self.selected_region is None:
            self._start_region_selection()
            return
        self.watch_mode = not self.watch_mode
        self._update_watch_button()
        if self.watch_mode and self.selected_region is not None:
            self._nudge_window_outside_region(self.selected_region)
            rx, ry, rw, rh = self.selected_region
            try:
                self._last_watch_sig = capture_region_signature(rx, ry, rw, rh)
            except Exception:
                self._last_watch_sig = None
            self._set_status(f"Watch ON ({rw}x{rh}) - page change par auto OCR")
        else:
            self.ocr_worker.clear_pending()
            self.answer_worker.clear_pending()
            self._set_status("Watch OFF")

    def _start_region_selection(self) -> None:
        """Open a translucent drag-to-select overlay across the screen."""
        if self._region_overlay is not None:
            return
        self._dismiss_shortcut_prompt()
        was_visible = self.visible
        if was_visible:
            self.root.withdraw()
            self.root.update()
            time.sleep(0.06)

        vx, vy, vw, vh = get_virtual_screen_rect()
        overlay = tk.Toplevel(self.root)
        self._region_overlay = overlay
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        overlay.attributes("-alpha", 0.30)
        overlay.configure(bg="#090b10", cursor="crosshair")
        overlay.geometry(f"{vw}x{vh}+{vx}+{vy}")

        canvas = tk.Canvas(overlay, bg="#090b10", highlightthickness=0, cursor="crosshair")
        canvas.pack(fill="both", expand=True)

        canvas.create_rectangle(
            vw // 2 - 210, 18, vw // 2 + 210, 48, fill="#181b23", outline=ACCENT, width=1
        )
        canvas.create_text(
            vw // 2,
            33,
            text="Screen ka area drag karke select karein  •  Esc to cancel",
            fill=TEXT_PRIMARY,
            font=("Segoe UI Semibold", 10),
        )

        state: dict[str, object] = {"sx": 0, "sy": 0, "rect": None, "lbl": None}

        def cleanup(restore_focus: bool = True) -> None:
            if self._region_overlay is not None:
                try:
                    self._region_overlay.destroy()
                except Exception:
                    pass
                self._region_overlay = None
            if was_visible:
                self.root.deiconify()
                self.root.update_idletasks()
                if restore_focus:
                    focus_window(self._hwnd)
                    self._focus_input()

        def on_press(ev: tk.Event) -> None:
            state["sx"] = ev.x
            state["sy"] = ev.y
            if state["rect"]:
                canvas.delete(state["rect"])
            if state["lbl"]:
                canvas.delete(state["lbl"])
            state["rect"] = canvas.create_rectangle(
                ev.x, ev.y, ev.x, ev.y, outline="#818cf8", width=2, fill="#1e293b"
            )
            state["lbl"] = canvas.create_text(
                ev.x + 8, ev.y - 12, text="", fill="#e0e7ff", font=("Segoe UI Semibold", 9), anchor="w"
            )

        def on_drag(ev: tk.Event) -> None:
            if not state["rect"]:
                return
            sx = int(state["sx"])
            sy = int(state["sy"])
            canvas.coords(state["rect"], sx, sy, ev.x, ev.y)
            w = abs(ev.x - sx)
            h = abs(ev.y - sy)
            canvas.coords(state["lbl"], min(sx, ev.x) + 6, max(12, min(sy, ev.y) - 10))
            canvas.itemconfigure(state["lbl"], text=f"{w} × {h}")

        def on_release(ev: tk.Event) -> None:
            sx = int(state["sx"])
            sy = int(state["sy"])
            x1 = vx + min(sx, ev.x)
            y1 = vy + min(sy, ev.y)
            w = abs(ev.x - sx)
            h = abs(ev.y - sy)
            cleanup(restore_focus=True)
            if w >= 20 and h >= 20:
                self.selected_region = (x1, y1, w, h)
                self._last_ocr_png_hash = ""
                self.ocr_worker.reset_dedup()
                self.watch_mode = True
                self._update_watch_button()
                self._nudge_window_outside_region(self.selected_region)
                self._read_selected_region(auto_triggered=False)
            else:
                self._set_status("Area bahut chhota tha — cancel kiya gaya.")

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<ButtonRelease-1>", on_release)
        overlay.bind("<Escape>", lambda _e: cleanup(restore_focus=True))
        overlay.focus_force()

    def _nudge_window_outside_region(self, region: tuple[int, int, int, int]) -> None:
        """If the floating window overlaps the watched area, move it neatly beside it."""
        if not self.visible or not self._window_overlaps_region(region):
            return
        mx, my, mw, mh = get_monitor_rect(self._hwnd)
        ww = self.root.winfo_width()
        wh = self.root.winfo_height()
        rx, ry, rw, rh = region
        gap = 12

        candidates = [
            (rx + rw + gap, max(my + 20, min(ry, my + mh - wh - 20))),  # right of region
            (rx - ww - gap, max(my + 20, min(ry, my + mh - wh - 20))),  # left of region
            (max(mx + 20, min(rx, mx + mw - ww - 20)), ry + rh + gap),  # below region
            (max(mx + 20, min(rx, mx + mw - ww - 20)), ry - wh - gap),  # above region
        ]
        for cx, cy in candidates:
            if cx >= mx and cy >= my and cx + ww <= mx + mw and cy + wh <= my + mh:
                self.root.geometry(f"+{cx}+{cy}")
                self.root.update_idletasks()
                self.config["geometry"] = self.root.geometry()
                save_config(self.config)
                return

    def _window_overlaps_region(self, region: tuple[int, int, int, int]) -> bool:
        if not self.visible:
            return False
        wx = self.root.winfo_rootx()
        wy = self.root.winfo_rooty()
        ww = self.root.winfo_width()
        wh = self.root.winfo_height()
        rx, ry, rw, rh = region
        return not (wx + ww <= rx or rx + rw <= wx or wy + wh <= ry or ry + rh <= wy)

    def _watch_loop(self) -> None:
        """Monitor selected region for page/content switches and feed OCRWorker."""
        if (
            self.watch_mode
            and self.selected_region is not None
            and not self.ocr_worker.is_busy
            and not self._watch_settle_pending
            and self._region_overlay is None
        ):
            if self._window_overlaps_region(self.selected_region):
                self._set_status("Watch paused: window ko selected area se side rakhein")
            elif time.time() - self._last_watch_trigger_ts >= 1.0:
                rx, ry, rw, rh = self.selected_region
                try:
                    sig = capture_region_signature(rx, ry, rw, rh)
                    if self._last_watch_sig is None:
                        self._last_watch_sig = sig
                    elif signatures_differ(self._last_watch_sig, sig):
                        self._watch_settle_pending = True
                        self._last_watch_sig = sig
                        self.root.after(400, self._confirm_watch_change)
                except Exception:
                    pass
        self.root.after(700, self._watch_loop)

    def _confirm_watch_change(self) -> None:
        self._watch_settle_pending = False
        if (
            not self.watch_mode
            or self.selected_region is None
            or self.ocr_worker.is_busy
            or self._window_overlaps_region(self.selected_region)
        ):
            return
        rx, ry, rw, rh = self.selected_region
        try:
            self._last_watch_sig = capture_region_signature(rx, ry, rw, rh)
        except Exception:
            pass
        self._read_selected_region(auto_triggered=True)

    def _capture_screen_cleanly(self, region: tuple[int, int, int, int] | None = None) -> bytes:
        """Capture either the selected region or full monitor cleanly."""
        if region is not None:
            rx, ry, rw, rh = region
            if self._window_overlaps_region(region):
                was_visible = self.visible
                if was_visible:
                    self.root.withdraw()
                    self.root.update()
                    time.sleep(0.08)
                try:
                    return capture_region_png(rx, ry, rw, rh)
                finally:
                    if was_visible:
                        self.root.deiconify()
                        self.root.update_idletasks()
                        focus_window(self._hwnd)
                        self._focus_input()
            return capture_region_png(rx, ry, rw, rh)

        was_visible = self.visible
        if was_visible:
            self.root.withdraw()
            self.root.update()
            time.sleep(0.08)
        try:
            return capture_screen_png(self._hwnd)
        finally:
            if was_visible:
                self.root.deiconify()
                self.root.update_idletasks()
                focus_window(self._hwnd)
                self._focus_input()

    def _read_selected_region(self, auto_triggered: bool = False) -> None:
        if self.selected_region is None:
            return
        if not auto_triggered and (self.ocr_worker.is_busy or self.answer_worker.is_busy):
            return
        rx, ry, rw, rh = self.selected_region
        try:
            png_bytes = self._capture_screen_cleanly(self.selected_region)
            self._last_watch_sig = capture_region_signature(rx, ry, rw, rh)
        except Exception as exc:
            self._append_system_note(f"Region capture failed: {exc}", is_error=True)
            self._set_status("Region capture failed", error=True)
            return

        png_hash = hashlib.sha256(png_bytes).hexdigest()
        if auto_triggered and png_hash == self._last_ocr_png_hash:
            return
        self._last_ocr_png_hash = png_hash
        self._last_watch_trigger_ts = time.time()

        typed = "" if auto_triggered else self.prompt_input.get("1.0", "end-1c").strip()
        if typed:
            self.prompt_input.delete("1.0", "end")
            self._dispatch_prompt(
                prompt=typed,
                display_prompt=f"[Area {rw}x{rh}] {typed}",
                png_bytes=png_bytes,
                status_text="Reading area...",
            )
            return

        self.ocr_worker.submit(
            OCRJob(
                png_bytes=png_bytes,
                auto_triggered=auto_triggered,
                width=rw,
                height=rh,
            )
        )

    def _read_screen_now(self) -> None:
        if self.is_streaming:
            return
        if self.selected_region is not None:
            self._read_selected_region(auto_triggered=False)
            return
        typed = self.prompt_input.get("1.0", "end-1c").strip()
        if typed:
            self.prompt_input.delete("1.0", "end")
            prompt = typed
            display_prompt = f"[Screen] {typed}"
        else:
            prompt = (
                "Read the attached screenshot carefully and extract all visible text accurately. "
                "Preserve structure, headings, code, and key details cleanly."
            )
            display_prompt = "[Read Screen]"
        self._dispatch_prompt(prompt=prompt, display_prompt=display_prompt, capture_screen=True)

    def _on_enter_key(self, event: tk.Event) -> str | None:
        # Shift+Enter adds a newline; plain Enter sends prompt
        if event.state & 0x0001:
            return None
        self._send_prompt()
        return "break"

    def _send_prompt(self) -> None:
        if self.is_streaming:
            return
        prompt = self.prompt_input.get("1.0", "end-1c").strip()
        if not prompt:
            return
        self.prompt_input.delete("1.0", "end")
        self._dismiss_shortcut_prompt()
        self._dispatch_prompt(prompt=prompt, display_prompt=prompt, capture_screen=False)

    def _dispatch_prompt(
        self,
        prompt: str,
        display_prompt: str,
        capture_screen: bool = False,
        png_bytes: bytes | None = None,
        status_text: str | None = None,
    ) -> None:
        if capture_screen and png_bytes is None:
            self._set_status("Screen read kar raha hai...")
            try:
                png_bytes = self._capture_screen_cleanly(self.selected_region)
            except Exception as exc:
                self._append_system_note(f"Screen capture failed: {exc}", is_error=True)
                self._set_status("Screen capture failed", error=True)
                return

        history_snapshot = list(self.history) + [
            {"role": "user", "parts": build_user_parts(prompt, png_bytes)}
        ]
        self._set_status(status_text or ("Reading screen..." if png_bytes else "Thinking..."))
        self.answer_worker.submit(
            AnswerJob(
                prompt=prompt,
                display_label="You\n",
                display_body=display_prompt,
                png_bytes=png_bytes,
                history=history_snapshot,
                from_ocr=False,
            )
        )

    def _append_text(self, text: str, tag: str) -> None:
        self.chat_text.configure(state="normal")
        self.chat_text.insert("end", text, tag)
        self.chat_text.see("end")
        self.chat_text.configure(state="disabled")

    def _append_system_note(self, text: str, is_error: bool = False) -> None:
        tag = "error" if is_error else "note"
        self._append_text(f"{text}\n\n", tag)

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_lbl.configure(text=text, fg=TEXT_ERROR if error else TEXT_MUTED)

    def _copy_last_reply(self) -> None:
        if not self.last_reply:
            self._set_status("Copy karne ke liye abhi koi answer nahi hai.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self.last_reply)
        self._set_status("Last answer copied!")

    def _clear_chat(self) -> None:
        self.history.clear()
        self.last_reply = ""
        self._last_ocr_png_hash = ""
        self.ocr_worker.reset_dedup()
        self.ocr_worker.clear_pending()
        self.answer_worker.clear_pending()
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        self.chat_text.configure(state="disabled")
        self._set_status("Chat cleared.")

    # --- Event Queue & Lifecycle ---
    def _process_ui_queue(self) -> None:
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "toggle_hotkey":
                    was_hidden = not self.visible
                    self.toggle_window()
                    if was_hidden and self.visible:
                        self._show_shortcut_prompt()
                elif kind == "toggle_tray":
                    self.toggle_window()
                elif kind == "show":
                    self.show_window(ensure_visible_opacity=True)
                elif kind == "reset_opacity":
                    self.trans_slider.set(10)
                    self._apply_transparency(10, persist=True)
                    self.show_window(ensure_visible_opacity=True)
                elif kind == "models_loaded":
                    models = list(payload) if isinstance(payload, list) else []
                    self.model_combo["values"] = ["auto", *models]
                elif kind == "worker_status":
                    self._set_status(str(payload))
                elif kind == "answer_start":
                    label, body, is_ocr = payload
                    self.is_streaming = True
                    self.ask_btn.configure(state="disabled", text="...")
                    self.read_screen_btn.configure(state="disabled")
                    self._append_text(str(label), "user_lbl")
                    self._append_text(f"{body}\n\n", "note" if is_ocr else "body")
                    self._append_text("Answer\n", "model_lbl")
                    self._set_status("Answer worker running...")
                elif kind == "ocr_skipped":
                    used_model = str(payload)
                    watch_tag = " • Watch ON" if self.watch_mode else ""
                    self._finish_worker_turn(f"No text change • {used_model}{watch_tag}")
                elif kind == "chunk":
                    self._append_text(str(payload), "body")
                elif kind == "answer_done":
                    job, full_reply, used_model = payload
                    self.last_reply = str(full_reply)
                    user_text = job.display_body if job.from_ocr else job.prompt
                    self.history.append({"role": "user", "parts": [{"text": str(user_text)}]})
                    self.history.append({"role": "model", "parts": [{"text": self.last_reply}]})
                    if len(self.history) > 8:
                        self.history = self.history[-8:]
                    self._append_text("\n\n", "body")
                    self._persist_working_model(str(used_model))
                    watch_tag = " • Watch ON" if self.watch_mode else ""
                    self._finish_worker_turn(f"Ready • {used_model}{watch_tag}")
                elif kind == "worker_error":
                    self._append_text(f"{payload}\n\n", "error")
                    self._finish_worker_turn("Error", error=True)
                elif kind == "update_checked":
                    has_update, latest, url = payload
                    self.update_btn.configure(state="normal", text=f"v{APP_VERSION} • Update")
                    if has_update and url:
                        if messagebox.askyesno(
                            "Update Available",
                            f"Naya version v{latest} available hai (current: v{APP_VERSION}).\n"
                            "Abhi auto-download aur install karein?",
                            parent=self.root,
                        ):
                            self._start_update_download(str(latest), str(url))
                        else:
                            self._set_status(f"Update v{latest} available")
                    else:
                        self._set_status(f"Up to date (v{APP_VERSION})")
                elif kind == "update_error":
                    self.update_btn.configure(state="normal", text=f"v{APP_VERSION} • Update")
                    self._set_status(str(payload), error=True)
                elif kind == "quit":
                    self.quit_app()
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._process_ui_queue)

    def _finish_worker_turn(self, status_text: str, error: bool = False) -> None:
        self.is_streaming = False
        self._watch_settle_pending = False
        self.ask_btn.configure(state="normal", text="Ask")
        self.read_screen_btn.configure(state="normal")
        self._last_watch_trigger_ts = time.time()
        self._set_status(status_text, error=error)

    def _persist_working_model(self, used_model: str) -> None:
        configured = (self.config.get("model") or "auto").strip()
        changed = False
        if self.config.get("cached_working_model") != used_model:
            self.config["cached_working_model"] = used_model
            changed = True
        if configured.lower() not in ("auto", "latest") and configured != used_model:
            self.config["model"] = "auto"
            self.model_var.set("auto")
            changed = True
        if changed:
            save_config(self.config)

    def quit_app(self) -> None:
        self.config["geometry"] = self.root.geometry()
        save_config(self.config)
        self.ocr_worker.stop()
        self.answer_worker.stop()
        self.hotkey_listener.stop()
        self.tray.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    _mutex = acquire_single_instance()
    if _mutex is None:
        sys.exit(0)
    FloatingGeminiApp(start_hidden="--tray" in sys.argv[1:]).run()
