import random
import time
from pathlib import Path

CAPTCHA_SELECTORS = [
    "iframe[src*='recaptcha']", "iframe[src*='hcaptcha']", "iframe[src*='turnstile']",
    "iframe[title*='challenge' i]", "#captcha", ".g-recaptcha", ".h-captcha", "[data-sitekey]",
]


class Browser:
    """One persistent Chromium profile, so logins (LinkedIn, Naukri, Internshala)
    survive between runs. You log in once with `python main.py login`."""

    def __init__(self, cfg, headless=None):
        from playwright.sync_api import sync_playwright
        self.cfg = cfg
        self._pw = sync_playwright().start()
        profile = Path(cfg["data_dir"]) / "browser_profile"
        self.ctx = self._pw.chromium.launch_persistent_context(
            user_data_dir=str(profile),
            headless=cfg["apply"]["headless"] if headless is None else headless,
            viewport={"width": 1366, "height": 900},
            args=["--disable-blink-features=AutomationControlled"],
        )
        self.ctx.set_default_timeout(15000)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def new_page(self):
        return self.ctx.new_page()

    def pause(self, scale=1.0):
        lo, hi = self.cfg["apply"]["delay_seconds"]
        time.sleep(random.uniform(lo, hi) * scale)

    def close(self):
        try:
            self.ctx.close()
        finally:
            self._pw.stop()


def has_captcha(page):
    for sel in CAPTCHA_SELECTORS:
        try:
            el = page.query_selector(sel)
            if el and el.is_visible():
                return True
        except Exception:
            pass
    try:
        body = page.inner_text("body", timeout=3000).lower()[:5000]
        return any(s in body for s in ("verify you are human", "i'm not a robot", "security check", "unusual activity"))
    except Exception:
        return False


def click_first(page_or_el, selectors, timeout=4000):
    """Click the first visible element among selectors. Returns True if clicked."""
    for sel in selectors:
        try:
            if hasattr(page_or_el, "locator"):          # Page / Locator
                loc = page_or_el.locator(sel)
                for i in range(min(loc.count(), 5)):
                    if loc.nth(i).is_visible():
                        loc.nth(i).click(timeout=timeout)
                        return True
            else:                                        # ElementHandle
                for el in page_or_el.query_selector_all(sel):
                    if el.is_visible():
                        el.click(timeout=timeout)
                        return True
        except Exception:
            continue
    return False
