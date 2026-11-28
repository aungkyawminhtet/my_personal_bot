"""Background reminder & daily briefing scheduler."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime
from typing import Any, Awaitable, Callable, Optional

from app.config import REMINDERS_FILE, load_settings, save_settings
from app.tools.email_sender import is_smtp_configured, send_reminder_email


def _load_reminders() -> list[dict[str, Any]]:
    if REMINDERS_FILE.exists():
        try:
            data = json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            return []
    return []


def _save_reminders(reminders: list[dict[str, Any]]) -> None:
    REMINDERS_FILE.write_text(
        json.dumps(reminders, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def add_reminder(
    title: str,
    remind_at: str,
    details: str = "",
    send_email: bool = True,
) -> dict[str, Any]:
    """Schedule a one-time reminder. remind_at must be 'YYYY-MM-DD HH:MM' in local time."""
    try:
        dt = datetime.strptime(remind_at.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return {
            "error": "Invalid datetime format. Use 'YYYY-MM-DD HH:MM' (24-hour local time), e.g. '2026-11-28 17:00'."
        }

    reminder = {
        "id": uuid.uuid4().hex[:8],
        "title": title.strip(),
        "details": details.strip(),
        "remind_at": dt.strftime("%Y-%m-%d %H:%M"),
        "send_email": bool(send_email),
        "sent": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    reminders = _load_reminders()
    reminders.append(reminder)
    _save_reminders(reminders)
    return {"status": "scheduled", "reminder": reminder}


def list_reminders(include_sent: bool = False) -> dict[str, Any]:
    """Return scheduled reminders."""
    reminders = _load_reminders()
    if not include_sent:
        reminders = [r for r in reminders if not r.get("sent")]
    reminders.sort(key=lambda r: r.get("remind_at", ""))
    return {"count": len(reminders), "reminders": reminders}


def delete_reminder(reminder_id: str) -> dict[str, Any]:
    """Delete a reminder by ID."""
    reminders = _load_reminders()
    kept = [r for r in reminders if r.get("id") != reminder_id]
    if len(kept) == len(reminders):
        return {"error": f"Reminder '{reminder_id}' not found."}
    _save_reminders(kept)
    return {"status": "deleted", "id": reminder_id}


class BackgroundScheduler:
    """Runs in the background to trigger due reminders and daily briefings."""

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._notify_callback: Optional[Callable[[str], Awaitable[None]]] = None
        self._briefing_callback: Optional[Callable[[], Awaitable[None]]] = None

    def start(
        self,
        notify_callback: Callable[[str], Awaitable[None]],
        briefing_callback: Callable[[], Awaitable[None]],
    ) -> None:
        self._notify_callback = notify_callback
        self._briefing_callback = briefing_callback
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while True:
            try:
                await self._check_due_reminders()
                await self._check_daily_briefing()
            except Exception as exc:
                print(f"[Scheduler] Error: {exc}")
            await asyncio.sleep(30)

    async def _check_due_reminders(self) -> None:
        now = datetime.now()
        reminders = _load_reminders()
        changed = False
        settings = load_settings()

        for r in reminders:
            if r.get("sent"):
                continue
            try:
                due = datetime.strptime(r["remind_at"], "%Y-%m-%d %H:%M")
            except Exception:
                continue

            if now >= due:
                r["sent"] = True
                changed = True
                title = r.get("title", "Reminder")
                details = r.get("details", "")
                text = f"⏰ Reminder: {title}"
                if details:
                    text += f"\n\n{details}"

                if self._notify_callback:
                    try:
                        await self._notify_callback(text)
                    except Exception as exc:
                        print(f"[Scheduler] Telegram notify failed: {exc}")

                if (
                    r.get("send_email", True)
                    and settings.get("email_reminders_enabled", True)
                    and is_smtp_configured()
                ):
                    await asyncio.to_thread(
                        send_reminder_email,
                        f"Reminder: {title}",
                        details or f"Scheduled reminder for {r['remind_at']}: {title}",
                    )

        if changed:
            _save_reminders(reminders)

    async def _check_daily_briefing(self) -> None:
        settings = load_settings()
        if not settings.get("daily_briefing_enabled", True):
            return

        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        if settings.get("last_briefing_date") == today:
            return

        target_hm = settings.get("daily_briefing_time", "08:00")
        if now.strftime("%H:%M") >= target_hm:
            save_settings({"last_briefing_date": today})
            if self._briefing_callback:
                try:
                    await self._briefing_callback()
                except Exception as exc:
                    print(f"[Scheduler] Daily briefing failed: {exc}")


scheduler = BackgroundScheduler()
