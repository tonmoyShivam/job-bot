"""LinkedIn Easy Apply. Uses your own logged-in browser profile (run `python main.py login`).
Automating LinkedIn is against its User Agreement; keep daily limits low."""
import re
import time
from urllib.parse import quote_plus

from ..browser import has_captcha, click_first
from ..formfill import FormFiller
from ..models import Job, NeedsManual, SkipJob

CARD_JS = r"""
() => Array.from(document.querySelectorAll('li[data-occludable-job-id], div[data-job-id]')).map(c => {
  const t = s => { const e = c.querySelector(s); return e ? e.innerText.replace(/\s+/g,' ').trim() : ''; };
  return {
    id: c.getAttribute('data-occludable-job-id') || c.getAttribute('data-job-id'),
    title: t('a.job-card-list__title--link strong, a.job-card-list__title, a.job-card-container__link, .job-card-list__title'),
    company: t('.artdeco-entity-lockup__subtitle, .job-card-container__primary-description, .job-card-container__company-name'),
    location: t('.artdeco-entity-lockup__caption, .job-card-container__metadata-item, .job-card-container__metadata-wrapper'),
    applied: /\bApplied\b/.test(c.innerText)
  };
}).filter(x => x.id && x.title)
"""


def logged_in(page):
    u = page.url
    return not any(s in u for s in ("/login", "authwall", "/checkpoint", "/signup", "uas/login"))


def search(cfg, browser):
    page = browser.page
    s = cfg["search"]
    exp = []
    if "internship" in s["job_types"]:
        exp.append("1")
    if "entry" in s["job_types"]:
        exp.append("2")
    secs = int(s.get("posted_within_days", 7)) * 86400
    places = [("India", "")]
    if s.get("include_remote"):
        places.append(("Worldwide", "&f_WT=2"))
    jobs, seen = [], set()
    for kw in s["keywords"]:
        for loc, extra in places:
            url = (f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(kw)}&location={quote_plus(loc)}"
                   f"&f_AL=true&f_E={'%2C'.join(exp)}&f_TPR=r{secs}&sortBy=DD{extra}")
            page.goto(url, wait_until="domcontentloaded")
            time.sleep(4)
            if not logged_in(page):
                print("  linkedin: not logged in. Run: python main.py login")
                return jobs
            if has_captcha(page):
                print("  linkedin: security check shown; stopping LinkedIn for today")
                return jobs
            # scroll the results list so lazy cards render
            for _ in range(6):
                page.evaluate("""() => { const l = document.querySelector('.jobs-search-results-list, .scaffold-layout__list > div, .scaffold-layout__list');
                                         if (l) l.scrollBy(0, 1200); else window.scrollBy(0, 1200); }""")
                time.sleep(0.8)
            cards = page.evaluate(CARD_JS)
            for c in cards[:25]:
                if c["id"] in seen or c["applied"]:
                    continue
                seen.add(c["id"])
                desc = ""
                try:
                    page.click(f"[data-occludable-job-id='{c['id']}'] a, [data-job-id='{c['id']}'] a", timeout=5000)
                    time.sleep(1.8)
                    desc = page.inner_text("#job-details, .jobs-description__content, .jobs-box__html-content", timeout=6000)
                except Exception:
                    pass
                jobs.append(Job(source="linkedin", ext_id=c["id"], title=c["title"].split("\n")[0],
                                company=c["company"], location=c["location"],
                                url=f"https://www.linkedin.com/jobs/view/{c['id']}/", description=desc,
                                remote="remote" in c["location"].lower()))
            browser.pause(0.5)
    return jobs


def _modal(page):
    return page.query_selector("div.jobs-easy-apply-modal, div[data-test-modal][role='dialog'], div[role='dialog']")


def _discard(page):
    click_first(page, ["button[aria-label='Dismiss']", "button[aria-label*='Dismiss' i]"])
    time.sleep(1)
    click_first(page, ["button[data-control-name='discard_application_confirm_btn']", "button:has-text('Discard')"])


def apply(cfg, browser, job, resume_text):
    page = browser.page
    page.goto(job.url, wait_until="domcontentloaded")
    time.sleep(3)
    if not logged_in(page):
        raise NeedsManual("LinkedIn not logged in")
    if has_captcha(page):
        raise NeedsManual("LinkedIn security check")
    body = page.inner_text("main", timeout=8000) if page.query_selector("main") else ""
    if re.search(r"Applied \d+ (minute|hour|day|week)s? ago|Application submitted", body):
        raise SkipJob("already applied")
    if not click_first(page, ["button.jobs-apply-button:has-text('Easy Apply')", "button[aria-label*='Easy Apply']"], timeout=6000):
        raise NeedsManual("no Easy Apply button (external application)")
    time.sleep(2)

    filler = FormFiller(cfg, resume_text, job)
    last_progress, stuck = None, 0
    for step in range(15):
        modal = _modal(page)
        if not modal:
            raise NeedsManual("Easy Apply dialog didn't open")
        filler.unknown = []
        filler.fill(modal)
        # don't auto-follow the company
        try:
            fc = modal.query_selector("input#follow-company-checkbox")
            if fc and fc.is_checked():
                fc.evaluate("e => e.click()")
        except Exception:
            pass
        if filler.unknown and cfg["apply"]["skip_on_unknown_required"]:
            _discard(page)
            raise NeedsManual("can't answer: " + " | ".join(filler.unknown[:4]))

        submit = modal.query_selector("button[aria-label='Submit application']")
        if submit and submit.is_visible():
            if cfg["apply"]["mode"] == "dry_run":
                _discard(page)
                return f"dry run: reached submit after {step + 1} step(s)"
            submit.click()
            time.sleep(3)
            txt = page.inner_text("body", timeout=5000)
            click_first(page, ["button[aria-label='Dismiss']"])
            if re.search(r"application was sent|application submitted|applied", txt, re.I):
                return f"submitted ({step + 1} steps)"
            return "submitted (no confirmation seen)"

        if not click_first(modal, ["button[aria-label='Review your application']",
                                   "button[aria-label='Continue to next step']",
                                   "button:has-text('Next')", "button:has-text('Review')"]):
            _discard(page)
            raise NeedsManual("couldn't find Next/Review button")
        time.sleep(2)
        modal = _modal(page)
        errs = modal.query_selector_all(".artdeco-inline-feedback--error, [data-test-form-element-error-messages]") if modal else []
        errs = [e for e in errs if e.is_visible() and e.inner_text().strip()]
        progress = None
        try:
            progress = modal.query_selector("progress, [role='progressbar']").get_attribute("value")
        except Exception:
            pass
        if errs:
            stuck += 1
        elif progress == last_progress:
            stuck += 1
        else:
            stuck = 0
        last_progress = progress
        if stuck >= 2:
            msg = errs[0].inner_text().strip()[:100] if errs else "stuck on a step"
            _discard(page)
            raise NeedsManual(f"form error: {msg}")
    _discard(page)
    raise NeedsManual("too many steps")
