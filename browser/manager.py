"""Browser Manager - manages Playwright browser lifecycle with persistent context."""

import os
from playwright.sync_api import sync_playwright, BrowserContext, Page, Playwright


class BrowserManager:
    """Manages a visible Chromium browser with persistent session storage."""

    def __init__(self, user_data_dir="./browser_data"):
        self.user_data_dir = os.path.abspath(user_data_dir)
        self._playwright = None
        self._context = None
        self._page = None

    def start(self):
        """Launch visible Chromium with persistent context (cookies/sessions preserved)."""
        os.makedirs(self.user_data_dir, exist_ok=True)

        self._playwright = sync_playwright().start()
        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            headless=False,
            viewport={"width": 1280, "height": 900},
            locale="ru-RU",
            args=["--disable-blink-features=AutomationControlled"],
        )

        # Use existing page or create new one
        if self._context.pages:
            self._page = self._context.pages[0]
        else:
            self._page = self._context.new_page()

        return self._page

    @property
    def page(self):
        """Get the current active page."""
        if self._page is None or self._page.is_closed():
            if self._context and self._context.pages:
                self._page = self._context.pages[-1]
            else:
                raise RuntimeError("No active page. Call start() first.")
        return self._page

    def stop(self):
        """Gracefully close the browser."""
        try:
            if self._context:
                self._context.close()
        except Exception:
            pass
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
        self._context = None
        self._playwright = None
        self._page = None
