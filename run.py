"""Run the Personal Automation Bot (Telegram + Background Scheduler + optional Control Panel)."""

from __future__ import annotations

import asyncio
import signal
import uvicorn

from app.config import CONTROL_PANEL_ENABLED, HOST, PORT
from app.scheduler import scheduler
from app.server import app as control_app
from app.telegram_bot import telegram_service
from app.tools.browser_tool import browser_controller


async def main() -> None:
    await telegram_service.start()
    scheduler.start(
        notify_callback=telegram_service.send_to_owner,
        briefing_callback=telegram_service.run_daily_briefing,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    server_task = None
    uv_server = None
    if CONTROL_PANEL_ENABLED:
        config = uvicorn.Config(control_app, host=HOST, port=PORT, log_level="warning")
        uv_server = uvicorn.Server(config)
        server_task = asyncio.create_task(uv_server.serve())
        print(f"[Control Panel] Optional settings UI available at http://{HOST}:{PORT}")

    print("[Bot] Running in the background. Press Ctrl+C to stop.")
    try:
        await stop_event.wait()
    finally:
        print("\n[Bot] Shutting down...")
        await scheduler.stop()
        await telegram_service.stop()
        await browser_controller.close()
        if uv_server is not None:
            uv_server.should_exit = True
        if server_task is not None:
            await server_task


if __name__ == "__main__":
    asyncio.run(main())
