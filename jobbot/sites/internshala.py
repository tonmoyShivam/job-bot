"""Internshala internships and fresher jobs. Needs a logged-in student profile
(run `python main.py login`). Automating Internshala is against its terms."""
import re
import time

from ..browser import has_captcha, click_first
from ..formfill import FormFiller
from ..models import Job, NeedsManual, SkipJob

CARD_JS = r"""
() => Array.from(document.querySelectorAll('div.individual_internship[internshipid], div.individual_internship[data-internship_id], div.individual_internship')).map(c => {
  const t = s => { const e = c.querySelector(s); return e ? e.innerText.replace(/\s+/g,' ').trim() : ''; };
  const a = c.querySelector('a.job-title-href, h3 a, .job-internship-name a, .profile a');
  const href = c.getAttribute('data-href') || (a ? a.getAttribute('href') : '');
  return {
    id: c.getAttribute('internshipid') || c.getAttribute('data-internship_id') || (href.match(/(\d{6,})/) || [])[1],
    title: t('.job-internship-name, h3.heading_4_5, .profile'),
    company: t('.company-name, p.company-name, .company_name'),
    location: t('.locations, .row-1-item.locations, #location_names'),
    url: href ? new URL(href, location.origin).href : '',
    meta: c.innerText.replace(/\s+/g, ' ').slice(0, 600)
  };
}).filter(x => x.id && x.title && x.url)
"""


def _slug(kw):
    kw = re.sub(r"\b(internships?|intern|jobs?|fresher)\b", "", kw.lower())
    return re.sub(r"[^a-z0-9]+", "-", kw).strip("-")


def search(cfg, browser):
    s = cfg["search"]
    page = browser.new_page()
    urls = []
    for kw in s["keywords"]:
        slug = _slug(kw)
        if not slug:
            continue
        if "internship" in s["job_types"]:
            urls.append((f"https://internshala.com/internships/{slug}-internship/", "internship"))
            if s.get("include_remote"):
                urls.append((f"https://internshala.com/internships/work-from-home-{slug}-internships/", "internship"))
        if "entry" in s["job_types"]:
            urls.append((f"https://internshala.com/fresher-jobs/{slug}-jobs/", "entry"))
    jobs, seen = [], set()
    try:
        for url, jtype in urls:
            page.goto(url, wait_until="domcontentloaded")
            time.sleep(3)
            if has_captcha(page):
                print("  internshala: security check; stopping")
                break
            for c in page.evaluate(CARD_JS)[:20]:
                if c["id"] in seen:
                    continue
                seen.add(c["id"])
                desc = c["meta"]
                try:
                    page2 = browser.new_page()
                    page2.goto(c["url"], wait_until="domcontentloaded")
                    time.sleep(1.5)
                    desc = page2.inner_text(".internship_details, .detail_view, #details_container", timeout=6000)
                    page2.close()
                except Exception:
                    try:
                        page2.close()
                    except Exception:
                        pass
                jobs.append(Job(source="internshala", ext_id=c["id"], title=c["title"], company=c["company"],
                                location=c["location"] or ("Work from home" if "work-from-home" in url else ""),
                                url=c["url"], description=desc, job_type=jtype,
                                remote="work from home" in (c["location"] or "").lower() or "work-from-home" in url))
            browser.pause(0.4)
    finally:
        page.close()
    return jobs


def apply(cfg, browser, job, resume_text):
    page = browser.page
    page.goto(job.url, wait_until="domcontentloaded")
    time.sleep(3)
    if has_captcha(page):
        raise NeedsManual("captcha")
    body = page.inner_text("body", timeout=8000)
    if re.search(r"already applied|applied on", body, re.I):
        raise SkipJob("already applied")
    if not click_first(page, ["#continue_button", "button:has-text('Apply now')", "#easy_apply_button", "button:has-text('Apply')"], timeout=6000):
        raise NeedsManual("no Apply button")
    time.sleep(2.5)
    if "login" in page.url or page.query_selector("#login-modal:visible, #modal_email"):
        raise NeedsManual("Internshala not logged in (run: python main.py login)")
    # some flows show an intermediate "Proceed to application" screen
    click_first(page, ["#proceed-btn", "button:has-text('Proceed to application')", "button:has-text('Proceed')"])
    time.sleep(2)
    form = page.query_selector("form#application-form, form.application-form, #application-form-container, .application_form, form[id*='application' i]") or page
    filler = FormFiller(cfg, resume_text, job).fill(form)
    if filler.unknown and cfg["apply"]["skip_on_unknown_required"]:
        raise NeedsManual("can't answer: " + " | ".join(filler.unknown[:4]))
    if cfg["apply"]["mode"] == "dry_run":
        return f"dry run: filled {filler.filled} fields"
    if not click_first(page, ["#submit", "input#submit", "button#submit", "button:has-text('Submit')", "input[type=submit]"], timeout=6000):
        raise NeedsManual("submit button not found")
    time.sleep(4)
    txt = page.inner_text("body", timeout=5000)
    if re.search(r"application (has been )?(submitted|sent)|applied successfully|successfully applied|track your application", txt, re.I):
        return "submitted"
    if page.query_selector(".error_message:visible, .has-error"):
        raise NeedsManual("form showed errors after submit")
    return "submitted (no confirmation seen)"
