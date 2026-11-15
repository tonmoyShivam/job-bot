import traceback

from .browser import Browser
from .db import DB
from .matcher import hard_filter, score
from .models import NeedsManual, SkipJob
from .resume import read_resume, extract_skills
from .sites import SITES, APPLIERS
from .sites.ats import detect_ats


def _site_limit(cfg, site):
    return (cfg["apply"].get("per_site_limit") or {}).get(site, cfg["apply"]["daily_limit"])


def run(cfg, only_sources=None, max_apply=None, search_only=False):
    resume_text = read_resume(cfg["resume_path"])
    skills = extract_skills(resume_text)
    print(f"Resume: {len(resume_text)} chars, {len(skills)} skills found: {', '.join(sorted(skills))}")
    if not skills:
        print("  Warning: no skills detected. Is the resume a scanned image? Use a text-based PDF or DOCX.")
    print(f"AI: {'on (' + cfg['ai']['model'] + ')' if cfg['ai']['enabled'] else 'off (set ANTHROPIC_API_KEY to enable)'}")
    print(f"Mode: {cfg['apply']['mode']}  |  min score {cfg['apply']['min_score']}  |  daily limit {cfg['apply']['daily_limit']}\n")

    db = DB(cfg["data_dir"])
    enabled = [s for s, on in cfg["sources"].items() if on and s in SITES]
    if only_sources:
        enabled = [s for s in enabled if s in only_sources] or [s for s in only_sources if s in SITES]

    browser = None
    stats = {"found": 0, "new": 0, "filtered": 0, "low_score": 0, "applied": 0, "manual": 0, "failed": 0, "dry_run": 0}
    try:
        # ---------- 1. collect ----------
        candidates = []
        for site in enabled:
            search_fn, needs_browser, _ = SITES[site]
            print(f"Searching {site} ...")
            try:
                if needs_browser:
                    browser = browser or Browser(cfg)
                    jobs = search_fn(cfg, browser)
                else:
                    jobs = search_fn(cfg)
            except Exception as e:
                print(f"  {site} search failed: {e}")
                continue
            new = [j for j in jobs if not db.seen(j.id)]
            print(f"  {len(jobs)} found, {len(new)} new")
            stats["found"] += len(jobs)
            stats["new"] += len(new)

            # ---------- 2. filter + score ----------
            for j in new:
                why = hard_filter(cfg, j)
                if why:
                    db.upsert(j, status="skipped", note=why)
                    stats["filtered"] += 1
                    continue
                sc, reasons = score(cfg, resume_text, skills, j)
                if sc < cfg["apply"]["min_score"]:
                    db.upsert(j, sc, reasons, status="low_score")
                    stats["low_score"] += 1
                    continue
                candidates.append((sc, reasons, j))

        candidates.sort(key=lambda x: -x[0])
        print(f"\n{len(candidates)} jobs passed filters and scored >= {cfg['apply']['min_score']}\n")
        if search_only:
            for sc, reasons, j in candidates:
                db.upsert(j, sc, reasons, status="new", note="search-only run")
                print(f"  {sc:5.1f}  {j.short()}\n         {j.url}")
            return stats

        # ---------- 3. apply ----------
        for sc, reasons, j in candidates:
            if max_apply is not None and stats["applied"] + stats["dry_run"] >= max_apply:
                break
            if db.applied_today() >= cfg["apply"]["daily_limit"]:
                print("Daily limit reached.")
                break
            applier_site = j.source if j.source in APPLIERS else detect_ats(j.url)
            if not applier_site:
                db.upsert(j, sc, reasons, status="manual", note="external site - apply via link")
                stats["manual"] += 1
                continue
            if db.applied_today(j.source) >= _site_limit(cfg, j.source):
                db.upsert(j, sc, reasons, status="new", note=f"{j.source} daily limit reached; will retry tomorrow")
                continue

            print(f"[{sc:5.1f}] {j.short()}")
            browser = browser or Browser(cfg)
            try:
                note = APPLIERS[applier_site](cfg, browser, j, resume_text)
                status = "dry_run" if cfg["apply"]["mode"] == "dry_run" else "applied"
                stats[status] += 1
                print(f"        OK: {note}")
                db.upsert(j, sc, reasons, status=status, note=note)
            except NeedsManual as e:
                stats["manual"] += 1
                print(f"        manual: {e}")
                db.upsert(j, sc, reasons, status="manual", note=str(e))
            except SkipJob as e:
                print(f"        skipped: {e}")
                db.upsert(j, sc, reasons, status="skipped", note=str(e))
            except Exception as e:
                stats["failed"] += 1
                print(f"        failed: {e}")
                db.upsert(j, sc, reasons, status="failed", note=f"{type(e).__name__}: {e}"[:300])
                if cfg.get("debug"):
                    traceback.print_exc()
            browser.pause()
    finally:
        if browser:
            browser.close()
    return stats
