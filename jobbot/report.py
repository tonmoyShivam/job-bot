import csv
import html
from datetime import date, timedelta
from pathlib import Path

from .db import DB

COLS = ["updated", "status", "score", "source", "company", "title", "location", "url", "note", "reasons"]
COLORS = {"applied": "#1a7f37", "dry_run": "#0969da", "manual": "#9a6700", "failed": "#cf222e",
          "skipped": "#6e7781", "low_score": "#6e7781", "new": "#0969da"}


def export(cfg, days=7):
    db = DB(cfg["data_dir"])
    since = (date.today() - timedelta(days=days)).isoformat()
    rows = db.rows(since=since)
    out = Path(cfg["data_dir"])
    with open(out / "applications.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(db.rows())

    order = {"applied": 0, "manual": 1, "dry_run": 2, "new": 3, "failed": 4, "low_score": 5, "skipped": 6}
    rows.sort(key=lambda r: (order.get(r["status"], 9), -(r["score"] or 0)))
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    def row(r):
        c = COLORS.get(r["status"], "#333")
        return (f"<tr><td><span class=b style='background:{c}'>{r['status']}</span></td>"
                f"<td>{'' if r['score'] is None else round(r['score'])}</td><td>{html.escape(r['source'] or '')}</td>"
                f"<td><a href='{html.escape(r['url'] or '')}' target=_blank>{html.escape(r['title'] or '')}</a><br>"
                f"<small>{html.escape(r['company'] or '')} · {html.escape(r['location'] or '')}</small></td>"
                f"<td><small>{html.escape(r['note'] or '')}</small></td><td><small>{(r['updated'] or '')[:16]}</small></td></tr>")

    summary = " · ".join(f"<b>{v}</b> {k}" for k, v in sorted(counts.items(), key=lambda x: order.get(x[0], 9)))
    page = f"""<!doctype html><meta charset=utf-8><title>Job Bot report</title>
<style>body{{font:14px system-ui,sans-serif;margin:24px;color:#1f2328}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #d0d7de;padding:8px;text-align:left;vertical-align:top}}a{{color:#0969da}}
.b{{color:#fff;border-radius:10px;padding:2px 8px;font-size:12px}}</style>
<h1>Job Bot: last {days} days</h1><p>{summary}</p>
<p>"manual" = good match the bot couldn't finish (external site, captcha, or a question it couldn't answer). Apply to these yourself.</p>
<table><tr><th>Status</th><th>Score</th><th>Site</th><th>Job</th><th>Note</th><th>When</th></tr>
{''.join(row(r) for r in rows if r['status'] not in ('skipped', 'low_score'))}
</table>"""
    (out / "report.html").write_text(page, encoding="utf-8")
    return out / "report.html", out / "applications.csv", counts
