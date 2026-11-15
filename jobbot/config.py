import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    "resume_path": "resume.pdf",
    "profile": {},
    "custom_answers": {},
    "cover_letter_template": "Dear Hiring Team at {company},\n\nI would love to join as {title}.\n\nRegards,\n{first_name} {last_name}",
    "search": {
        "keywords": ["software engineer"],
        "locations": ["India", "Remote"],
        "include_remote": True,
        "job_types": ["internship", "entry"],
        "max_years_experience": 1,
        "title_must_contain_any": [],
        "title_exclude": ["senior", "lead", "manager", "principal", "staff", "director"],
        "posted_within_days": 7,
    },
    "apply": {
        "mode": "auto",
        "min_score": 55,
        "daily_limit": 40,
        "per_site_limit": {},
        "auto_accept_consent": True,
        "headless": False,
        "delay_seconds": [4, 10],
        "skip_on_unknown_required": True,
    },
    "sources": {},
    "companies": {"greenhouse": [], "lever": [], "ashby": []},
    "ai": {"model": "claude-haiku-5-5", "use_for_scoring": True,
           "use_for_questions": True, "use_for_cover_letter": True},
}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path=None):
    path = Path(path or ROOT / "config.yaml")
    if not path.exists():
        raise SystemExit(f"Config not found: {path}\nCopy config.example.yaml to config.yaml and fill it in.")
    with open(path, encoding="utf-8") as f:
        cfg = _merge(DEFAULTS, yaml.safe_load(f) or {})
    rp = Path(cfg["resume_path"])
    if not rp.is_absolute():
        rp = path.parent / rp
    cfg["resume_path"] = str(rp)
    cfg["ai"]["enabled"] = bool(os.environ.get("ANTHROPIC_API_KEY"))
    cfg["data_dir"] = str(path.parent / "data")
    Path(cfg["data_dir"]).mkdir(exist_ok=True)
    return cfg
