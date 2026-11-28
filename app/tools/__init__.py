"""Tool definitions and async dispatcher for the Gemini Interactions API."""

from __future__ import annotations

import asyncio
from typing import Any

from app.tools.browser_tool import browser_controller
from app.tools.email_sender import send_reminder_email

SENSITIVE_ACTION_KEYWORDS = (
    "submit",
    "send",
    "delete",
    "remove",
    "purchase",
    "buy",
    "pay",
    "checkout",
    "confirm order",
    "turn in",
    "post",
)

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "check_classroom_assignments",
        "description": "Open Google Classroom's To-do / Not Turned In page in the logged-in Chrome profile and return all visible assignments, courses, and due dates (no Google Classroom API needed).",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "type": "function",
        "name": "check_gmail_inbox",
        "description": "Open Gmail in the logged-in Chrome profile and list recent/unread emails, senders, subjects, and snippets (no Gmail API needed). Optionally pass a Gmail search query.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional Gmail search query like 'is:unread', 'meeting', or 'from:professor'. Leave empty for main inbox.",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "send_reminder_email",
        "description": "Send an email reminder to the user right now via free Gmail SMTP (for important meetings, events, or deadlines).",
        "parameters": {
            "type": "object",
            "properties": {
                "subject": {
                    "type": "string",
                    "description": "Email subject line.",
                },
                "body": {
                    "type": "string",
                    "description": "Email message body.",
                },
                "to_email": {
                    "type": "string",
                    "description": "Optional recipient email address. Omit to send to the user's default reminder email.",
                },
            },
            "required": ["subject", "body"],
        },
    },
    {
        "type": "function",
        "name": "add_reminder",
        "description": "Schedule a background reminder for a future meeting, assignment, or event. At that time, the bot automatically messages the user on Telegram and optionally emails them.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Short title of the meeting, event, or task.",
                },
                "remind_at": {
                    "type": "string",
                    "description": "Local date and time in exact 24-hour format 'YYYY-MM-DD HH:MM'.",
                },
                "details": {
                    "type": "string",
                    "description": "Optional extra notes or link.",
                },
                "send_email": {
                    "type": "boolean",
                    "description": "Whether to also send an email reminder (default true).",
                },
            },
            "required": ["title", "remind_at"],
        },
    },
    {
        "type": "function",
        "name": "list_reminders",
        "description": "List all upcoming scheduled reminders.",
        "parameters": {
            "type": "object",
            "properties": {
                "include_sent": {
                    "type": "boolean",
                    "description": "Include already-sent reminders (default false).",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "delete_reminder",
        "description": "Delete a scheduled reminder by its ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "reminder_id": {
                    "type": "string",
                    "description": "The reminder ID from list_reminders.",
                },
            },
            "required": ["reminder_id"],
        },
    },
    {
        "type": "function",
        "name": "browser_open_for_login",
        "description": "Open a visible Chrome window so the user can manually log into Google (for Classroom & Gmail) or another site once.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to open (default 'https://classroom.google.com').",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "browser_open",
        "description": "Open a URL in the dedicated Chrome browser and return the page title, visible text, and clickable elements.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Webpage URL to open.",
                },
            },
            "required": ["url"],
        },
    },
    {
        "type": "function",
        "name": "browser_get_page_info",
        "description": "Read the current webpage URL, title, visible text, and interactive elements.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "type": "function",
        "name": "browser_click",
        "description": "Click a button, link, or element on the current webpage by visible text or CSS selector.",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "Visible text of the button/link or a CSS selector.",
                },
            },
            "required": ["target"],
        },
    },
    {
        "type": "function",
        "name": "browser_type",
        "description": "Type text into an input field on the current webpage, optionally pressing Enter.",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "Placeholder text, label, or CSS selector of the input box.",
                },
                "text": {
                    "type": "string",
                    "description": "Text to type.",
                },
                "press_enter": {
                    "type": "boolean",
                    "description": "Press Enter after typing (default false).",
                },
            },
            "required": ["target", "text"],
        },
    },
    {
        "type": "function",
        "name": "browser_scroll",
        "description": "Scroll the current webpage up or down.",
        "parameters": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["down", "up"],
                    "description": "Scroll direction.",
                },
                "amount": {
                    "type": "integer",
                    "description": "Pixels to scroll (default 600).",
                },
            },
        },
    },
    {
        "type": "function",
        "name": "browser_screenshot",
        "description": "Take a screenshot of the current browser tab to send to the user in Telegram.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "type": "function",
        "name": "browser_close",
        "description": "Close the dedicated Chrome browser window.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
]


def requires_confirmation(tool_name: str, arguments: dict[str, Any]) -> bool:
    """Return True if a browser click looks sensitive and needs user approval."""
    if tool_name == "browser_click":
        target = str(arguments.get("target", "")).lower()
        return any(word in target for word in SENSITIVE_ACTION_KEYWORDS)
    return False


async def execute_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Execute a registered tool asynchronously."""
    args = arguments or {}
    try:
        if tool_name == "check_classroom_assignments":
            return await browser_controller.check_classroom_assignments()
        if tool_name == "check_gmail_inbox":
            return await browser_controller.check_gmail_inbox(**args)
        if tool_name == "send_reminder_email":
            return await asyncio.to_thread(send_reminder_email, **args)
        if tool_name == "add_reminder":
            from app.scheduler import add_reminder
            return add_reminder(**args)
        if tool_name == "list_reminders":
            from app.scheduler import list_reminders
            return list_reminders(**args)
        if tool_name == "delete_reminder":
            from app.scheduler import delete_reminder
            return delete_reminder(**args)
        if tool_name == "browser_open_for_login":
            return await browser_controller.open_for_login(**args)
        if tool_name == "browser_open":
            return await browser_controller.open_url(**args)
        if tool_name == "browser_get_page_info":
            return await browser_controller.get_page_info()
        if tool_name == "browser_click":
            return await browser_controller.click(**args)
        if tool_name == "browser_type":
            return await browser_controller.type_text(**args)
        if tool_name == "browser_scroll":
            return await browser_controller.scroll(**args)
        if tool_name == "browser_screenshot":
            return await browser_controller.screenshot()
        if tool_name == "browser_close":
            return await browser_controller.close()
        return {"error": f"Unknown tool: {tool_name}"}
    except Exception as exc:
        return {"error": f"Tool '{tool_name}' failed: {exc}"}
