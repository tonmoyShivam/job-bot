"""Naukri.com. Needs a logged-in browser profile (run `python main.py login`).
Automating Naukri is against its terms of use."""
import re
import time
from urllib.parse import quote_plus

from ..browser import has_captcha, click_first
from ..formfill import FormFiller
from ..models import Job, NeedsManual, SkipJob

CARD_JS = r"""
() => Array.from(document.querySelectorAll('div.srp-jobtuple-wrapper, article.jobTuple, div.cust-job-tuple')).map(c => {
  const t = s => { const e = c.querySelector(s); return e ? e.innerText.replace(/\s+/g,' ').trim() : ''; };
  const a = c.querySelector('a.title');
  return {
    id: c.getAttribute('data-job-id') || (a && (a.href.match(/-(\d{6,})/) || [])[1]),
    title: t('a.title'), url: a ? a.href : '',
    company: t('a.comp-name, .comp-name'), location: t('span.locWdth, .loc-wrap, .location'),
    exp: t('span.expwdth, .exp-wrap, .experience'),
    desc: t('span.job-desc, .job-description') + ' ' + Array.from(c.querySelectorAll('ul.tags-gt li, ul.tags li')).map(l => l.innerText).join(', ')
  };
}).filter(x => x.id && x.title)
"""


def search(cfg, browser):
    page = browser.page
    s = cfg["search"]
    cities = [l for l in s["locations"] if l.lower() not in ("india", "remote")]
    days = min(int(s.get("posted_within_days", 7)), 30)
    jobs, seen = [], set()
    for kw in s["keywords"]:
        slug = re.sub(r"[^a-z0-9]+", "-", kw.lower()).strip("-")
        url = f"https://www.naukri.com/{slug}-jobs?k={quote_plus(kw)}&experience=0&jobAge={days}"
        if cities:
            url += "&l=" + quote_plus(", ".join(cities))
        if s.get("include_remote"):
            url += "&wfhType=2"   # include remote
        page.goto(url, wait_until="domcontentloaded")
        time.sleep(4)
        if has_captcha(page):
            print("  naukri: security check; stopping")
            break
        for c in page.evaluate(CARD_JS)[:30]:
            if c["id"] in seen:
                continue
            seen.add(c["id"])
            jobs.append(Job(source="naukri", ext_id=c["id"], title=c["title"], company=c["company"],
                            location=c["location"], url=c["url"],
                            description=f"Experience: {c['exp']}\n{c['desc']}",
                            remote=bool(re.search(r"remote|work from home", c["location"], re.I))))
        browser.pause(0.5)
    return jobs


def _chatbot(cfg, page, filler):
    """Naukri sometimes asks screening questions in a chat drawer after clicking Apply."""
    for _ in range(12):
        drawer = page.query_selector(".chatbot_DrawerContentWrapper, [class*='chatbot_Drawer']")
        if not drawer or not drawer.is_visible():
            return True
        msgs = drawer.query_selector_all(".botMsg, [class*='botMsg']")
        question = msgs[-1].inner_text().strip() if msgs else ""
        radios = drawer.query_selector_all("input[type=radio]")
        chips = drawer.query_selector_all(".chatbot_Chip, [class*='chip' i]")
        if radios:
            labels = [r.evaluate("e => (e.closest('label') || e.parentElement).innerText.trim()") for r in radios]
            opt = filler.choose(question, labels)
            if opt is None:
                raise NeedsManual(f"naukri question: {question[:80]}")
            radios[labels.index(opt)].evaluate("e => e.click()")
        elif chips:
            labels = [c.inner_text().strip() for c in chips]
            opt = filler.choose(question, labels)
            if opt is None:
                raise NeedsManual(f"naukri question: {question[:80]}")
            chips[labels.index(opt)].click()
        else:
            box = drawer.query_selector("div.textArea[contenteditable], [contenteditable='true'], input[type=text], textarea")
            ans = filler.answer(question)
            if not box or ans is None:
                raise NeedsManual(f"naukri question: {question[:80]}")
            box.click()
            box.type(str(ans), delay=10)
        time.sleep(0.6)
        click_first(drawer, [".sendMsg", "div.send", "button:has-text('Save')", "[class*='send' i]"])
        time.sleep(2)
    raise NeedsManual("naukri questionnaire too long")


def apply(cfg, browser, job, resume_text):
    page = browser.page
    page.goto(job.url, wait_until="domcontentloaded")
    time.sleep(3.5)
    if has_captcha(page):
        raise NeedsManual("captcha")
    body = page.inner_text("body", timeout=8000)
    if page.query_selector("#already-applied") or re.search(r"\bAlready applied\b", body, re.I):
        raise SkipJob("already applied")
    if page.query_selector("#company-site-button") or "Apply on company site" in body:
        raise NeedsManual("applies on company website")
    if cfg["apply"]["mode"] == "dry_run":
        return "dry run: Apply button found"
    if not click_first(page, ["#apply-button", "button:has-text('Apply')"], timeout=6000):
        raise NeedsManual("no Apply button")
    time.sleep(3)
    if "login" in page.url.lower() or page.query_selector("form[name='login-form'], #usernameField"):
        raise NeedsManual("Naukri not logged in (run: python main.py login)")
    _chatbot(cfg, page, FormFiller(cfg, resume_text, job))
    time.sleep(2)
    txt = page.inner_text("body", timeout=5000)
    if re.search(r"successfully applied|applied to|application sent|you have applied", txt, re.I):
        return "submitted"
    return "submitted (no confirmation seen)"
