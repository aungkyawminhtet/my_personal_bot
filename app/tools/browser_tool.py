"""Playwright browser controller for Google Classroom, Gmail, and general web automation."""

from __future__ import annotations

import time
import urllib.parse
from typing import Any, Optional
from playwright.async_api import async_playwright, BrowserContext, Page, Playwright

from app.config import BROWSER_PROFILE_DIR, SCREENSHOTS_DIR, load_settings


class BrowserController:
    """Manages a persistent Chrome profile for Classroom, Gmail, and browser control."""

    def __init__(self) -> None:
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._current_headless: Optional[bool] = None

    async def _ensure_page(self, force_visible: bool = False) -> Page:
        desired_headless = False if force_visible else bool(load_settings().get("browser_headless", False))

        # If we need a visible window for login but current browser is headless, restart visibly
        if self._context is not None and force_visible and self._current_headless:
            await self.close()

        if self._context is None:
            self._playwright = await async_playwright().start()
            launch_kwargs = {
                "user_data_dir": str(BROWSER_PROFILE_DIR),
                "headless": desired_headless,
                "viewport": {"width": 1280, "height": 820},
                "args": ["--disable-blink-features=AutomationControlled"],
            }
            try:
                self._context = await self._playwright.chromium.launch_persistent_context(
                    channel="chrome",
                    **launch_kwargs,
                )
            except Exception:
                self._context = await self._playwright.chromium.launch_persistent_context(
                    **launch_kwargs,
                )
            self._current_headless = desired_headless
            self._page = (
                self._context.pages[0]
                if self._context.pages
                else await self._context.new_page()
            )
        elif self._page is None or self._page.is_closed():
            self._page = await self._context.new_page()
        return self._page

    async def open_for_login(self, url: str = "https://classroom.google.com") -> dict[str, Any]:
        """Open a visible Chrome window so the user can sign into Google once."""
        page = await self._ensure_page(force_visible=True)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        return {
            "status": "opened_for_login",
            "url": page.url,
            "message": (
                "Opened your dedicated Chrome window. Sign into your Google account there — "
                "your login will stay saved in browser_profile/ for Classroom & Gmail automation."
            ),
        }

    async def check_classroom_assignments(self) -> dict[str, Any]:
        """Open Google Classroom's To-do (Not Turned In) page and extract visible assignments."""
        page = await self._ensure_page()
        await page.goto(
            "https://classroom.google.com/a/not-turned-in/all",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        await page.wait_for_timeout(3000)

        if "accounts.google.com" in page.url:
            return {
                "login_required": True,
                "error": (
                    "You are not signed into Google in the bot's Chrome profile yet. "
                    "Send /login in Telegram (or click 'Open Chrome to Sign In' in the Control Panel) "
                    "to sign into your Google account once."
                ),
            }

        data = await page.evaluate(
            """() => {
                const bodyText = (document.body ? document.body.innerText : '').trim();
                const links = Array.from(document.querySelectorAll('a[href*="/c/"]'))
                    .map(a => ({
                        text: (a.innerText || '').replace(/\\s+/g, ' ').trim(),
                        href: a.href
                    }))
                    .filter(item => item.text.length > 0)
                    .slice(0, 40);
                return {
                    url: window.location.href,
                    title: document.title,
                    page_text: bodyText.slice(0, 5000),
                    assignment_links: links
                };
            }"""
        )
        return data

    async def check_gmail_inbox(self, query: str = "") -> dict[str, Any]:
        """Open Gmail in the logged-in Chrome profile and extract recent email subjects & senders."""
        page = await self._ensure_page()
        if query.strip():
            encoded = urllib.parse.quote(query.strip())
            target_url = f"https://mail.google.com/mail/u/0/#search/{encoded}"
        else:
            target_url = "https://mail.google.com/mail/u/0/#inbox"

        await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(3500)

        if "accounts.google.com" in page.url:
            return {
                "login_required": True,
                "error": (
                    "You are not signed into Gmail in the bot's Chrome profile yet. "
                    "Send /login in Telegram to sign into your Google account once."
                ),
            }

        data = await page.evaluate(
            """() => {
                const rows = Array.from(document.querySelectorAll('tr.zA')).slice(0, 15);
                const emails = rows.map(row => {
                    const senderEl = row.querySelector('.yW span[email], .yW span, .zF, .yP');
                    const subjectEl = row.querySelector('.bog, .bqe');
                    const snippetEl = row.querySelector('.y2');
                    const timeEl = row.querySelector('.xW span');
                    const isUnread = row.classList.contains('zE');
                    return {
                        unread: isUnread,
                        sender: senderEl ? (senderEl.getAttribute('name') || senderEl.innerText || '').trim() : '',
                        subject: subjectEl ? subjectEl.innerText.trim() : '(No Subject)',
                        snippet: snippetEl ? snippetEl.innerText.replace(/^\\s*-\\s*/, '').trim() : '',
                        time: timeEl ? (timeEl.getAttribute('title') || timeEl.innerText || '').trim() : ''
                    };
                });
                const fallbackText = emails.length === 0 && document.body
                    ? document.body.innerText.slice(0, 3000)
                    : '';
                return {
                    url: window.location.href,
                    title: document.title,
                    count: emails.length,
                    emails,
                    fallback_text: fallbackText
                };
            }"""
        )
        return data

    async def open_url(self, url: str) -> dict[str, Any]:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        page = await self._ensure_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(800)
        return await self.get_page_info()

    async def get_page_info(self) -> dict[str, Any]:
        page = await self._ensure_page()
        title = await page.title()
        url = page.url
        text = await page.evaluate(
            """() => {
                const body = document.body ? document.body.innerText : '';
                return body.replace(/\\s+/g, ' ').trim().slice(0, 3500);
            }"""
        )
        elements = await page.evaluate(
            """() => {
                const nodes = Array.from(document.querySelectorAll('a, button, input, textarea, select, [role="button"]'));
                return nodes
                    .filter(el => {
                        const rect = el.getBoundingClientRect();
                        return rect.width > 0 && rect.height > 0;
                    })
                    .slice(0, 40)
                    .map(el => ({
                        tag: el.tagName.toLowerCase(),
                        text: (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().slice(0, 80),
                        type: el.getAttribute('type') || '',
                        name: el.getAttribute('name') || '',
                        id: el.id || '',
                    }));
            }"""
        )
        return {
            "url": url,
            "title": title,
            "text_preview": text,
            "interactive_elements": elements,
        }

    async def click(self, target: str) -> dict[str, Any]:
        page = await self._ensure_page()
        try:
            locator = page.get_by_text(target, exact=False).first
            if await locator.count() > 0:
                await locator.click(timeout=8000)
            else:
                await page.locator(target).first.click(timeout=8000)
        except Exception:
            await page.locator(target).first.click(timeout=8000)
        await page.wait_for_timeout(800)
        return {
            "clicked": target,
            "url": page.url,
            "title": await page.title(),
        }

    async def type_text(self, target: str, text: str, press_enter: bool = False) -> dict[str, Any]:
        page = await self._ensure_page()
        locator = None
        for candidate in (
            page.get_by_placeholder(target, exact=False).first,
            page.get_by_label(target, exact=False).first,
            page.locator(target).first,
        ):
            try:
                if await candidate.count() > 0:
                    locator = candidate
                    break
            except Exception:
                continue

        if locator is None:
            return {"error": f"Could not find input matching '{target}'."}

        await locator.click(timeout=8000)
        await locator.fill(text, timeout=8000)
        if press_enter:
            await locator.press("Enter")
            await page.wait_for_timeout(1000)
        return {
            "typed_into": target,
            "pressed_enter": press_enter,
            "url": page.url,
            "title": await page.title(),
        }

    async def scroll(self, direction: str = "down", amount: int = 600) -> dict[str, Any]:
        page = await self._ensure_page()
        delta = abs(int(amount)) * (-1 if direction.lower() == "up" else 1)
        await page.mouse.wheel(0, delta)
        await page.wait_for_timeout(400)
        return {"scrolled": direction, "amount": abs(int(amount)), "url": page.url}

    async def screenshot(self) -> dict[str, Any]:
        page = await self._ensure_page()
        filename = f"shot_{int(time.time() * 1000)}.png"
        filepath = SCREENSHOTS_DIR / filename
        await page.screenshot(path=str(filepath), full_page=False)
        return {
            "screenshot_path": str(filepath),
            "screenshot_url": f"/screenshots/{filename}",
            "url": page.url,
            "title": await page.title(),
        }

    async def close(self) -> dict[str, Any]:
        if self._context is not None:
            await self._context.close()
            self._context = None
            self._page = None
            self._current_headless = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None
        return {"status": "closed"}


browser_controller = BrowserController()
