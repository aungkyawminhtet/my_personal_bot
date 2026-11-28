"""Configuration, persistent paths, and runtime settings for the Personal Automation Bot."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
_raw_uid = os.getenv("TELEGRAM_ALLOWED_USER_ID", "").strip()
TELEGRAM_ALLOWED_USER_ID = int(_raw_uid) if _raw_uid.isdigit() else None

SMTP_EMAIL = os.getenv("SMTP_EMAIL", "").strip()
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "").strip()
REMINDER_TO_EMAIL = os.getenv("REMINDER_TO_EMAIL", "").strip() or SMTP_EMAIL

CONTROL_PANEL_ENABLED = os.getenv("CONTROL_PANEL_ENABLED", "true").lower() in ("1", "true", "yes")
HOST = os.getenv("HOST", "127.0.0.1").strip()
PORT = int(os.getenv("PORT", "8000"))

BROWSER_HEADLESS = os.getenv("BROWSER_HEADLESS", "false").lower() in ("1", "true", "yes")

# Local persistent directories
BROWSER_PROFILE_DIR = BASE_DIR / "browser_profile"
DATA_DIR = BASE_DIR / "data"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
HISTORY_FILE = DATA_DIR / "chat_history.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
REMINDERS_FILE = DATA_DIR / "reminders.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS: dict[str, Any] = {
    "daily_briefing_enabled": True,
    "daily_briefing_time": "08:00",
    "email_reminders_enabled": True,
    "browser_headless": BROWSER_HEADLESS,
    "last_briefing_date": "",
}


def load_settings() -> dict[str, Any]:
    """Load persisted bot settings, filling in defaults for any missing keys."""
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                settings.update(saved)
        except Exception:
            pass
    return settings


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    """Update and persist bot settings."""
    settings = load_settings()
    settings.update(updates)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    return settings
