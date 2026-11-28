"""Background Telegram bot interface for the Personal Automation Bot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.agent import agent
from app.config import (
    GEMINI_MODEL,
    TELEGRAM_ALLOWED_USER_ID,
    TELEGRAM_BOT_TOKEN,
    load_settings,
)
from app.scheduler import list_reminders
from app.tools.browser_tool import browser_controller
from app.tools.email_sender import is_smtp_configured


class TelegramBotService:
    """Manages the Telegram bot lifecycle and owner-only access control."""

    def __init__(self) -> None:
        self.app: Optional[Application] = None
        self.last_chat_id: Optional[int] = TELEGRAM_ALLOWED_USER_ID

    def is_configured(self) -> bool:
        return bool(
            TELEGRAM_BOT_TOKEN
            and TELEGRAM_BOT_TOKEN != "your_telegram_bot_token_here"
        )

    def _is_authorized(self, user_id: int) -> bool:
        if TELEGRAM_ALLOWED_USER_ID is None:
            return False
        return user_id == TELEGRAM_ALLOWED_USER_ID

    async def _guard(self, update: Update) -> bool:
        user = update.effective_user
        chat = update.effective_chat
        if not user or not chat:
            return False
        if TELEGRAM_ALLOWED_USER_ID is None:
            await chat.send_message(
                f"👋 Your Telegram User ID is: `{user.id}`\n\n"
                f"Add this line to your `.env` file and restart the bot so only YOU can control it:\n"
                f"`TELEGRAM_ALLOWED_USER_ID={user.id}`",
                parse_mode="Markdown",
            )
            return False
        if not self._is_authorized(user.id):
            await chat.send_message("⛔ Unauthorized. This is a private personal bot.")
            return False
        self.last_chat_id = chat.id
        return True

    async def _send_agent_result(self, chat_id: int, result: dict) -> None:
        if not self.app:
            return
        reply = result.get("reply", "(No response)")
        pending = result.get("pending_confirmation")
        reply_markup = None
        if pending:
            reply_markup = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("✅ Approve", callback_data="confirm:yes"),
                        InlineKeyboardButton("❌ Cancel", callback_data="confirm:no"),
                    ]
                ]
            )

        # Telegram messages have a 4096-character limit
        chunks = [reply[i : i + 3900] for i in range(0, len(reply), 3900)] or ["(No response)"]
        for idx, chunk in enumerate(chunks):
            markup = reply_markup if idx == len(chunks) - 1 else None
            await self.app.bot.send_message(chat_id=chat_id, text=chunk, reply_markup=markup)

        for shot_path in result.get("screenshot_paths", []):
            p = Path(shot_path)
            if p.exists():
                with p.open("rb") as f:
                    await self.app.bot.send_photo(chat_id=chat_id, photo=f)

    async def send_to_owner(self, text: str) -> bool:
        """Send a proactive message (reminder, briefing, or Control Panel message) to the owner."""
        target_chat = self.last_chat_id or TELEGRAM_ALLOWED_USER_ID
        if not self.app or not target_chat:
            return False
        chunks = [text[i : i + 3900] for i in range(0, len(text), 3900)]
        for chunk in chunks:
            await self.app.bot.send_message(chat_id=target_chat, text=chunk)
        return True

    async def run_daily_briefing(self) -> None:
        """Triggered automatically by the background scheduler each morning."""
        result = await agent.chat(
            "Run my daily briefing: check my Google Classroom assignments, check unread Gmail emails "
            "for important meetings or events, and list today's reminders. Summarize clearly."
        )
        await self.send_to_owner(f"☀️ Daily Briefing\n\n{result.get('reply', '')}")

    # --- Telegram command handlers ---

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        await update.effective_chat.send_message(
            "🤖 Personal Automation Bot is online!\n\n"
            "Just message me naturally, e.g.:\n"
            "• \"Today do I have any assignments?\"\n"
            "• \"Check my unread emails for meetings\"\n"
            "• \"Remind me about team call at 2026-11-28 17:00\"\n"
            "• \"Open youtube.com and search lo-fi music\"\n\n"
            "Commands:\n"
            "/assignments — Check Google Classroom\n"
            "/emails — Check Gmail inbox\n"
            "/reminders — View scheduled reminders\n"
            "/login — Open Chrome on your Mac to sign into Google once\n"
            "/screenshot — Send current browser screenshot\n"
            "/status — Show bot status & settings\n"
            "/reset — Start a fresh conversation"
        )

    async def _cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        s = load_settings()
        rems = list_reminders()
        await update.effective_chat.send_message(
            f"📊 Bot Status\n"
            f"• Model: {GEMINI_MODEL}\n"
            f"• Email reminders (SMTP): {'Ready' if is_smtp_configured() else 'Not configured'}\n"
            f"• Daily briefing: {'ON at ' + s['daily_briefing_time'] if s['daily_briefing_enabled'] else 'OFF'}\n"
            f"• Browser headless: {'ON' if s['browser_headless'] else 'OFF'}\n"
            f"• Upcoming reminders: {rems['count']}"
        )

    async def _cmd_login(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        res = await browser_controller.open_for_login()
        await update.effective_chat.send_message(f"🌐 {res['message']}")

    async def _cmd_assignments(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        await update.effective_chat.send_action(ChatAction.TYPING)
        res = await agent.chat("Check my Google Classroom assignments and tell me what is due or missing.")
        await self._send_agent_result(update.effective_chat.id, res)

    async def _cmd_emails(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        await update.effective_chat.send_action(ChatAction.TYPING)
        res = await agent.chat("Check my Gmail inbox for unread or important emails and summarize them.")
        await self._send_agent_result(update.effective_chat.id, res)

    async def _cmd_reminders(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        data = list_reminders()
        if data["count"] == 0:
            await update.effective_chat.send_message("⏰ No upcoming reminders scheduled.")
            return
        lines = ["⏰ Upcoming Reminders:"]
        for r in data["reminders"]:
            mail_tag = "📧" if r.get("send_email") else "💬"
            lines.append(f"• [{r['id']}] {r['remind_at']} {mail_tag} — {r['title']}")
        await update.effective_chat.send_message("\n".join(lines))

    async def _cmd_screenshot(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        res = await browser_controller.screenshot()
        p = Path(res["screenshot_path"])
        if p.exists():
            with p.open("rb") as f:
                await update.effective_chat.send_photo(photo=f, caption=res.get("url", ""))

    async def _cmd_reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        agent.reset()
        await update.effective_chat.send_message("🧹 Conversation cleared.")

    async def _on_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._guard(update):
            return
        text = (update.message.text or "").strip()
        if not text:
            return
        await update.effective_chat.send_action(ChatAction.TYPING)
        try:
            res = await agent.chat(text)
            await self._send_agent_result(update.effective_chat.id, res)
        except Exception as exc:
            await update.effective_chat.send_message(f"❌ Error: {exc}")

    async def _on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query:
            return
        await query.answer()
        if not await self._guard(update):
            return
        approved = query.data == "confirm:yes"
        await query.edit_message_text(
            f"{query.message.text}\n\n{'✅ Approved' if approved else '❌ Cancelled'}"
        )
        res = await agent.resolve_confirmation(approved)
        await self._send_agent_result(update.effective_chat.id, res)

    async def start(self) -> bool:
        if not self.is_configured():
            print(
                "[Telegram] TELEGRAM_BOT_TOKEN not set in .env — Telegram bot is paused. "
                "Add your token from @BotFather and restart."
            )
            return False

        self.app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
        self.app.add_handler(CommandHandler(["start", "help"], self._cmd_start))
        self.app.add_handler(CommandHandler("status", self._cmd_status))
        self.app.add_handler(CommandHandler("login", self._cmd_login))
        self.app.add_handler(CommandHandler("assignments", self._cmd_assignments))
        self.app.add_handler(CommandHandler("emails", self._cmd_emails))
        self.app.add_handler(CommandHandler("reminders", self._cmd_reminders))
        self.app.add_handler(CommandHandler("screenshot", self._cmd_screenshot))
        self.app.add_handler(CommandHandler("reset", self._cmd_reset))
        self.app.add_handler(CallbackQueryHandler(self._on_callback, pattern=r"^confirm:(yes|no)$"))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._on_message))

        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling(drop_pending_updates=True)
        print("[Telegram] Bot started and listening in the background.")
        return True

    async def stop(self) -> None:
        if self.app is not None:
            await self.app.updater.stop()
            await self.app.stop()
            await self.app.shutdown()
            self.app = None


telegram_service = TelegramBotService()
