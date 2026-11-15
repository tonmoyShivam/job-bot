import html as _html
import re
import time

import requests
from bs4 import BeautifulSoup

from ..browser import has_captcha, click_first
from ..formfill import FormFiller
from ..models import NeedsManual, SkipJob

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def get_json(url, **kw):
    r = requests.get(url, headers=UA, timeout=25, **kw)
    r.raise_for_status()
    return r.json()


def html_to_text(s):
    if not s:
        return ""
    s = _html.unescape(s)  # Greenhouse double-escapes its HTML
    return re.sub(r"\n{3,}", "\n\n", BeautifulSoup(s, "html.parser").get_text("\n")).strip()


def ats_apply(cfg, browser, job, resume_text, url, form_selectors, submit_selectors, success_rx):
    """Shared flow for single-page application forms (Greenhouse, Lever, Ashby)."""
    page = browser.page
    page.goto(url, wait_until="domcontentloaded")
    time.sleep(2.5)
    if has_captcha(page):
        raise NeedsManual("captcha on form")

    form = None
    for sel in form_selectors:
        form = page.query_selector(sel)
        if form:
            break
    if not form:
        # Ashby/others sometimes need an "Apply" tab click first
        click_first(page, ["a:has-text('Apply')", "button:has-text('Apply for this job')", "button:has-text('Apply')"])
        time.sleep(2)
        for sel in form_selectors:
            form = page.query_selector(sel)
            if form:
                break
    if not form:
        raise NeedsManual("application form not found (page layout may have changed)")

    filler = FormFiller(cfg, resume_text, job).fill(form)
    if filler.unknown and cfg["apply"]["skip_on_unknown_required"]:
        raise NeedsManual("can't answer: " + " | ".join(filler.unknown[:4]))

    if cfg["apply"]["mode"] == "dry_run":
        return f"dry run: filled {filler.filled} fields"

    if not click_first(page, submit_selectors, timeout=8000):
        raise NeedsManual("submit button not found")
    for _ in range(15):
        time.sleep(1)
        try:
            body = page.inner_text("body", timeout=3000)
        except Exception:
            body = ""
        if re.search(success_rx, body, re.I):
            return f"submitted ({filler.filled} fields)"
        if has_captcha(page):
            raise NeedsManual("captcha after submit")
    # validation errors still on the page?
    errs = page.query_selector_all("[class*='error' i]:visible, [aria-invalid='true']")
    if errs:
        raise NeedsManual(f"form showed {len(errs)} validation error(s) after submit")
    return "submitted (no confirmation text seen; check your email)"
