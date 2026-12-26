"""Configuration persistence for the Floating Gemini AI app."""

import json
import os
from pathlib import Path
from typing import Any

APP_DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "FloatingGeminiAI"
CONFIG_PATH = APP_DATA_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "api_key": "",
    "model": "auto",  # Automatically selects the latest compatible Flash model
    "transparency": 10,  # 0 = fully opaque, 100 = completely transparent
    "hotkey": "Ctrl+Alt+G",
    "geometry": "420x500+80+80",
    "autostart": False,
}


def load_config() -> dict[str, Any]:
    """Load configuration from %APPDATA%\\FloatingGeminiAI\\config.json."""
    config = dict(DEFAULT_CONFIG)
    if not CONFIG_PATH.exists():
        return config
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            config.update(raw)
    except (OSError, json.JSONDecodeError):
        pass
    try:
        config["transparency"] = max(0, min(100, int(config.get("transparency", 10))))
    except (TypeError, ValueError):
        config["transparency"] = 10
    config["autostart"] = bool(config.get("autostart", False))
    if not str(config.get("model", "")).strip() or config.get("model") == "gemini-2.5-flash":
        config["model"] = "auto"
    return config


def save_config(config: dict[str, Any]) -> None:
    """Persist configuration to %APPDATA%\\FloatingGeminiAI\\config.json."""
    try:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(config, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
