# Personal Automation Bot (Telegram + Browser + Reminders)

A 100% free, background personal automation bot powered by **Gemini (`gemini-4-hydrogen`)** — **no Google Cloud, Gmail API, or Classroom API needed**.

- **Control via Telegram**: Ask naturally (*"Today do I have any assignments?"*, *"Check my unread emails"*, *"Open YouTube and search..."*, *"Remind me about my meeting at 5 PM"*).
- **Google Classroom & Gmail via Browser**: Sign into your dedicated Chrome profile once (`/login`), and the bot checks Classroom & Gmail automatically.
- **Free Email Reminders**: Sends email alerts for important meetings/events via standard Gmail SMTP (free App Password).
- **Background Scheduler**: Runs automatic daily briefings and fires scheduled reminders to Telegram + Email.
- **Optional Control Panel**: Lightweight local settings & message sender at `http://127.0.0.1:8000` (can be disabled with `CONTROL_PANEL_ENABLED=false`).

---

## 1. Install Dependencies

```bash
cd /Users/akmh/Desktop/Workspace/Chatbot
source .venv/bin/activate
pip install --no-cache-dir -r requirements.txt
```

## 2. Create Your Telegram Bot (1 minute)

1. Open Telegram and message **@BotFather**.
2. Send `/newbot`, choose a name & username, and copy the **Bot Token**.
3. Open `.env` and add:
   ```env
   TELEGRAM_BOT_TOKEN=paste_your_token_here
   ```
4. Start the bot (`python3 run.py`) and send `/start` to your new bot on Telegram.
5. The bot will reply with your numeric **Telegram User ID**. Paste it into `.env`:
   ```env
   TELEGRAM_ALLOWED_USER_ID=123456789
   ```
   Restart `python3 run.py` — now only **you** can control your bot.

## 3. Sign Into Google Once (for Classroom & Gmail)

Send `/login` to your Telegram bot (or click **Open Chrome to Sign Into Google Once** in the Control Panel).
Sign into your Google account in the Chrome window that opens — your session stays saved locally in `browser_profile/`.

## 4. Enable Free Email Reminders (Optional)

1. Go to https://myaccount.google.com/apppasswords (requires 2-Step Verification on your Google account).
2. Create an App Password named `Personal Bot` and copy the 16-character password.
3. Add to `.env`:
   ```env
   SMTP_EMAIL=yourname@gmail.com
   SMTP_APP_PASSWORD=xxxx xxxx xxxx xxxx
   ```

## 5. Run in the Background

```bash
source .venv/bin/activate
python3 run.py
```
