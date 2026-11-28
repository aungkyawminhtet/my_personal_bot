"""Gemini 4 Hydrogen personal automation agent with browser, reminder, and email tools."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from google import genai

from app.config import GEMINI_API_KEY, GEMINI_MODEL, HISTORY_FILE
from app.tools import TOOL_DEFINITIONS, execute_tool, requires_confirmation


def _build_system_instruction() -> str:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M (%A)")
    return f"""You are the user's Personal Automation Bot running in the background on their Mac and controlled via Telegram.
Current local date and time: {now_str}.

You can perform real actions with your tools (with ZERO Google Cloud APIs):
1. Google Classroom (`check_classroom_assignments`) — opens Classroom in the user's logged-in Chrome profile and reads assignments & due dates.
2. Gmail (`check_gmail_inbox`) — opens Gmail in the logged-in Chrome profile to check unread/recent emails or search for meetings/events.
3. Email Reminders (`send_reminder_email`) — sends an email reminder via free Gmail SMTP for important meetings or deadlines.
4. Background Reminders (`add_reminder`, `list_reminders`, `delete_reminder`) — schedules reminders that automatically alert the user on Telegram AND by email at the exact time.
5. Full Browser Control (`browser_open`, `browser_get_page_info`, `browser_click`, `browser_type`, `browser_scroll`, `browser_screenshot`, `browser_open_for_login`, `browser_close`) — automates tasks in Chrome and takes screenshots to send in Telegram.

Guidelines:
- Always call your tools to check real data. Never make up assignments, emails, or schedules.
- Reply in the same language the user uses (English or Burmese/Myanmar).
- When checking today's tasks or doing a daily briefing, check both `check_classroom_assignments` and `check_gmail_inbox(query="is:unread")` plus `list_reminders()`.
- If you discover an important upcoming meeting or deadline in Gmail/Classroom, offer or schedule a reminder (`add_reminder`) and send an email reminder if requested.
- Keep Telegram replies clean, concise, and easy to read on a phone.
"""


@dataclass
class PendingConfirmation:
    interaction_id: str
    function_calls: list[dict[str, Any]]
    completed_results: list[dict[str, Any]] = field(default_factory=list)
    tool_events: list[dict[str, Any]] = field(default_factory=list)
    screenshot_paths: list[str] = field(default_factory=list)
    description: str = ""


class PersonalAgent:
    """Stateful Gemini agent managing conversations, tool execution, and safety confirmations."""

    def __init__(self) -> None:
        self._client: Optional[genai.Client] = None
        self.previous_interaction_id: Optional[str] = None
        self.history: list[dict[str, Any]] = self._load_history()
        self.pending: Optional[PendingConfirmation] = None
        self._lock = asyncio.Lock()

    def _get_client(self) -> genai.Client:
        if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
            raise RuntimeError(
                "GEMINI_API_KEY is not configured. Add your Gemini API key in .env."
            )
        if self._client is None:
            self._client = genai.Client(api_key=GEMINI_API_KEY)
        return self._client

    def _load_history(self) -> list[dict[str, Any]]:
        if HISTORY_FILE.exists():
            try:
                return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            except Exception:
                return []
        return []

    def _save_history(self) -> None:
        HISTORY_FILE.write_text(
            json.dumps(self.history[-100:], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def reset(self) -> None:
        self.previous_interaction_id = None
        self.pending = None
        self.history = []
        self._save_history()

    async def _create_interaction(self, input_payload: Any, prev_id: Optional[str]) -> Any:
        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": GEMINI_MODEL,
            "input": input_payload,
            "tools": TOOL_DEFINITIONS,
            "system_instruction": _build_system_instruction(),
        }
        if prev_id:
            kwargs["previous_interaction_id"] = prev_id
        return await asyncio.to_thread(client.interactions.create, **kwargs)

    async def chat(self, user_message: str) -> dict[str, Any]:
        async with self._lock:
            if self.pending is not None:
                return {
                    "reply": "Please Approve or Cancel the pending browser action first.",
                    "tool_events": [],
                    "screenshot_paths": [],
                    "pending_confirmation": {"description": self.pending.description},
                }

            self.history.append(
                {
                    "role": "user",
                    "text": user_message,
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                }
            )
            self._save_history()

            interaction = await self._create_interaction(user_message, self.previous_interaction_id)
            return await self._process_interaction_loop(
                interaction, tool_events=[], screenshot_paths=[]
            )

    async def resolve_confirmation(self, approved: bool) -> dict[str, Any]:
        async with self._lock:
            if self.pending is None:
                return {
                    "reply": "There is no pending action to confirm.",
                    "tool_events": [],
                    "screenshot_paths": [],
                    "pending_confirmation": None,
                }

            pending = self.pending
            self.pending = None

            results = list(pending.completed_results)
            tool_events = list(pending.tool_events)
            screenshot_paths = list(pending.screenshot_paths)

            for fc in pending.function_calls:
                if approved:
                    result = await execute_tool(fc["name"], fc["arguments"])
                    tool_events.append(
                        {"tool": fc["name"], "args": fc["arguments"], "status": "approved"}
                    )
                    if isinstance(result, dict) and result.get("screenshot_path"):
                        screenshot_paths.append(result["screenshot_path"])
                else:
                    result = {"cancelled_by_user": True, "message": "User declined this action."}
                    tool_events.append(
                        {"tool": fc["name"], "args": fc["arguments"], "status": "cancelled"}
                    )

                results.append(
                    {
                        "type": "function_result",
                        "name": fc["name"],
                        "call_id": fc["id"],
                        "result": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    }
                )

            interaction = await self._create_interaction(results, pending.interaction_id)
            return await self._process_interaction_loop(
                interaction, tool_events=tool_events, screenshot_paths=screenshot_paths
            )

    async def _process_interaction_loop(
        self,
        interaction: Any,
        tool_events: list[dict[str, Any]],
        screenshot_paths: list[str],
    ) -> dict[str, Any]:
        for _ in range(10):
            self.previous_interaction_id = interaction.id
            steps = getattr(interaction, "steps", None) or []
            function_calls = [s for s in steps if getattr(s, "type", None) == "function_call"]

            if not function_calls:
                reply = getattr(interaction, "output_text", None) or "(No response)"
                self.history.append(
                    {
                        "role": "assistant",
                        "text": reply,
                        "tool_events": tool_events,
                        "timestamp": datetime.now().isoformat(timespec="seconds"),
                    }
                )
                self._save_history()
                return {
                    "reply": reply,
                    "tool_events": tool_events,
                    "screenshot_paths": screenshot_paths,
                    "pending_confirmation": None,
                }

            function_results: list[dict[str, Any]] = []
            for idx, fc in enumerate(function_calls):
                fc_name = fc.name
                fc_args = dict(fc.arguments or {})

                if requires_confirmation(fc_name, fc_args):
                    remaining = [
                        {
                            "id": item.id,
                            "name": item.name,
                            "arguments": dict(item.arguments or {}),
                        }
                        for item in function_calls[idx:]
                    ]
                    desc = f"{fc_name}({json.dumps(fc_args, ensure_ascii=False)})"
                    self.pending = PendingConfirmation(
                        interaction_id=interaction.id,
                        function_calls=remaining,
                        completed_results=function_results,
                        tool_events=tool_events,
                        screenshot_paths=screenshot_paths,
                        description=desc,
                    )
                    return {
                        "reply": f"⚠️ Safety confirmation required:\n{desc}",
                        "tool_events": tool_events,
                        "screenshot_paths": screenshot_paths,
                        "pending_confirmation": {"description": desc},
                    }

                result = await execute_tool(fc_name, fc_args)
                tool_events.append({"tool": fc_name, "args": fc_args, "status": "done"})
                if isinstance(result, dict) and result.get("screenshot_path"):
                    screenshot_paths.append(result["screenshot_path"])

                function_results.append(
                    {
                        "type": "function_result",
                        "name": fc_name,
                        "call_id": fc.id,
                        "result": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    }
                )

            interaction = await self._create_interaction(function_results, interaction.id)

        return {
            "reply": "Reached maximum tool steps for this turn. Tell me if you want me to continue.",
            "tool_events": tool_events,
            "screenshot_paths": screenshot_paths,
            "pending_confirmation": None,
        }


agent = PersonalAgent()
