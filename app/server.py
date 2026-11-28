"""Optional lightweight Bot Control & Settings Panel (runs alongside the Telegram bot)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    TELEGRAM_ALLOWED_USER_ID,
    load_settings,
    save_settings,
)
from app.scheduler import add_reminder, delete_reminder, list_reminders
from app.telegram_bot import telegram_service
from app.tools.browser_tool import browser_controller
from app.tools.email_sender import is_smtp_configured

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Personal Bot Control Panel")


class SettingsUpdate(BaseModel):
    daily_briefing_enabled: Optional[bool] = None
    daily_briefing_time: Optional[str] = None
    email_reminders_enabled: Optional[bool] = None
    browser_headless: Optional[bool] = None


class SendTelegramRequest(BaseModel):
    message: str


class NewReminderRequest(BaseModel):
    title: str
    remind_at: str
    details: str = ""
    send_email: bool = True


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "control.html")


@app.get("/api/status")
async def status() -> dict:
    return {
        "gemini_configured": bool(GEMINI_API_KEY and GEMINI_API_KEY != "your_gemini_api_key_here"),
        "model": GEMINI_MODEL,
        "telegram_configured": telegram_service.is_configured(),
        "telegram_user_id": TELEGRAM_ALLOWED_USER_ID,
        "smtp_configured": is_smtp_configured(),
        "settings": load_settings(),
    }


@app.post("/api/settings")
async def update_settings(req: SettingsUpdate) -> dict:
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    return {"settings": save_settings(updates)}


@app.post("/api/send")
async def send_telegram(req: SendTelegramRequest) -> dict:
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    ok = await telegram_service.send_to_owner(text)
    if not ok:
        raise HTTPException(
            status_code=400,
            detail="Telegram bot is not connected or TELEGRAM_ALLOWED_USER_ID is not set in .env.",
        )
    return {"status": "sent"}


@app.get("/api/reminders")
async def get_reminders() -> dict:
    return list_reminders(include_sent=False)


@app.post("/api/reminders")
async def create_reminder(req: NewReminderRequest) -> dict:
    res = add_reminder(req.title, req.remind_at, req.details, req.send_email)
    if "error" in res:
        raise HTTPException(status_code=400, detail=res["error"])
    return res


@app.delete("/api/reminders/{reminder_id}")
async def remove_reminder(reminder_id: str) -> dict:
    res = delete_reminder(reminder_id)
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.post("/api/browser/login")
async def browser_login() -> dict:
    return await browser_controller.open_for_login()
