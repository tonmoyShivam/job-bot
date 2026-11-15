"""Company career boards with public JSON feeds: Greenhouse, Lever, Ashby."""
from ..models import Job
from .common import get_json, html_to_text, ats_apply

REMOTE_WORDS = ("remote", "anywhere", "work from home")


# ---------------- Greenhouse ----------------
def greenhouse_search(cfg):
    jobs = []
    for slug in cfg["companies"].get("greenhouse") or []:
        try:
            data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"})
        except Exception as e:
            print(f"  greenhouse/{slug}: {e}")
            continue
        for j in data.get("jobs", []):
            loc = (j.get("location") or {}).get("name", "")
            jobs.append(Job(
                source="greenhouse", ext_id=f"{slug}/{j['id']}", title=j.get("title", ""),
                company=(j.get("company_name") or slug).title() if j.get("company_name") else slug.title(),
                location=loc, url=f"https://job-boards.greenhouse.io/{slug}/jobs/{j['id']}",
                description=html_to_text(j.get("content", "")),
                remote=any(w in loc.lower() for w in REMOTE_WORDS),
                extra={"absolute_url": j.get("absolute_url")}))
    return jobs


def greenhouse_apply(cfg, browser, job, resume_text):
    return ats_apply(
        cfg, browser, job, resume_text, job.url,
        form_selectors=["form#application-form", "form#application_form", "form[action*='applications']", "#application form", "form"],
        submit_selectors=["button:has-text('Submit application')", "button:has-text('Submit Application')", "#submit_app", "button[type=submit]"],
        success_rx=r"thank you for applying|application (has been )?(submitted|received)|thanks for applying")


# ---------------- Lever ----------------
def lever_search(cfg):
    jobs = []
    for slug in cfg["companies"].get("lever") or []:
        try:
            data = get_json(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
        except Exception as e:
            print(f"  lever/{slug}: {e}")
            continue
        for j in data:
            cat = j.get("categories") or {}
            loc = cat.get("location") or ", ".join(cat.get("allLocations") or [])
            desc = (j.get("descriptionPlain") or "") + "\n" + "\n".join(
                f"{l.get('text','')}\n{html_to_text(l.get('content',''))}" for l in j.get("lists") or [])
            jobs.append(Job(
                source="lever", ext_id=f"{slug}/{j['id']}", title=j.get("text", ""), company=slug.title(),
                location=loc, url=j.get("applyUrl") or f"https://jobs.lever.co/{slug}/{j['id']}/apply",
                description=desc, remote=(j.get("workplaceType") == "remote") or "remote" in loc.lower(),
                job_type=(cat.get("commitment") or "").lower()))
    return jobs


def lever_apply(cfg, browser, job, resume_text):
    return ats_apply(
        cfg, browser, job, resume_text, job.url,
        form_selectors=["form#application-form", "form[action*='apply']", "form"],
        submit_selectors=["#btn-submit", "button:has-text('Submit application')", "button[type=submit]"],
        success_rx=r"application (has been )?(submitted|received)|thank(s| you) for applying")


# ---------------- Ashby ----------------
def ashby_search(cfg):
    jobs = []
    for slug in cfg["companies"].get("ashby") or []:
        try:
            data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
        except Exception as e:
            print(f"  ashby/{slug}: {e}")
            continue
        for j in data.get("jobs", []):
            if j.get("isListed") is False:
                continue
            loc = j.get("location") or ""
            jobs.append(Job(
                source="ashby", ext_id=f"{slug}/{j['id']}", title=j.get("title", ""), company=slug.title(),
                location=loc, url=(j.get("jobUrl") or f"https://jobs.ashbyhq.com/{slug}/{j['id']}").rstrip("/") + "/application",
                description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
                remote=bool(j.get("isRemote")) or "remote" in loc.lower(),
                job_type=(j.get("employmentType") or "").lower()))
    return jobs


def ashby_apply(cfg, browser, job, resume_text):
    return ats_apply(
        cfg, browser, job, resume_text, job.url,
        form_selectors=["form[class*='application' i]", "div[class*='application-form' i]", "form"],
        submit_selectors=["button:has-text('Submit Application')", "button:has-text('Submit application')", "button[type=submit]"],
        success_rx=r"thank(s| you) for applying|application (was |has been )?(submitted|received)|successfully submitted")


def detect_ats(url):
    """Map an external apply URL to an ATS applier, if we support it."""
    u = (url or "").lower()
    if "greenhouse.io" in u or "gh_jid=" in u:
        return "greenhouse"
    if "jobs.lever.co" in u:
        return "lever"
    if "ashbyhq.com" in u:
        return "ashby"
    return None
