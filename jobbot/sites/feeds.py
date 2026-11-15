"""Public job feeds (no login). Their 'apply' links go to the employer's site,
so these jobs are auto-applied only when the link is a Greenhouse/Lever/Ashby form;
otherwise they land in the report as 'manual' with a link."""
from ..models import Job
from .common import get_json, html_to_text


def remotive_search(cfg):
    jobs, seen = [], set()
    for kw in cfg["search"]["keywords"]:
        try:
            data = get_json("https://remotive.com/api/remote-jobs", params={"search": kw, "limit": 50})
        except Exception as e:
            print(f"  remotive '{kw}': {e}")
            continue
        for j in data.get("jobs", []):
            if j["id"] in seen:
                continue
            seen.add(j["id"])
            jobs.append(Job(
                source="remotive", ext_id=str(j["id"]), title=j.get("title", ""),
                company=j.get("company_name", ""),
                location=j.get("candidate_required_location") or "Remote", url=j.get("url", ""),
                description=html_to_text(j.get("description", "")), remote=True,
                job_type=(j.get("job_type") or "").lower()))
    return jobs


def arbeitnow_search(cfg):
    jobs = []
    kws = [k.lower() for k in cfg["search"]["keywords"]]
    words = {w for k in kws for w in k.split() if len(w) > 3 and w not in ("intern", "internship")}
    for page in (1, 2, 3):
        try:
            data = get_json("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
        except Exception as e:
            print(f"  arbeitnow: {e}")
            break
        for j in data.get("data", []):
            t = j.get("title", "").lower()
            if not any(w in t for w in words):
                continue
            jobs.append(Job(
                source="arbeitnow", ext_id=j["slug"], title=j.get("title", ""), company=j.get("company_name", ""),
                location=j.get("location", ""), url=j.get("url", ""),
                description=html_to_text(j.get("description", "")), remote=bool(j.get("remote")),
                job_type=" ".join(j.get("job_types") or []).lower()))
    return jobs
