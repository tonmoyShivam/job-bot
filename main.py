#!/usr/bin/env python3
"""Job Bot command line.

  python main.py login                 open the browser so you can log in to LinkedIn / Naukri / Internshala once
  python main.py check                 show what the bot reads from your resume
  python main.py search                find + score jobs, apply to nothing
  python main.py run                   find, score and apply (uses apply.mode from config.yaml)
  python main.py run --dry-run         fill forms but never press submit
  python main.py run --only linkedin   just one or more sources
  python main.py report                write data/report.html and data/applications.csv
"""
import argparse
import sys
import webbrowser

from jobbot.config import load_config


def main():
    ap = argparse.ArgumentParser(description="Find jobs that match your resume and apply automatically.")
    ap.add_argument("command", choices=["login", "check", "search", "run", "report"])
    ap.add_argument("--config", default=None, help="path to config.yaml")
    ap.add_argument("--dry-run", action="store_true", help="fill forms but never submit")
    ap.add_argument("--only", nargs="+", help="sources to use, e.g. --only greenhouse lever")
    ap.add_argument("--max", type=int, default=None, help="max applications this run")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()

    cfg = load_config(a.config)
    cfg["debug"] = a.debug
    if a.dry_run:
        cfg["apply"]["mode"] = "dry_run"

    if a.command == "login":
        from jobbot.browser import Browser
        b = Browser(cfg, headless=False)
        sites = ["https://www.linkedin.com/login", "https://www.naukri.com/nlogin/login", "https://internshala.com/login/user"]
        b.page.goto(sites[0])
        for u in sites[1:]:
            b.new_page().goto(u)
        input("\nLog in to each tab in the browser window (type your password there, not here).\n"
              "Press Enter here when you're done... ")
        b.close()
        print("Saved. The bot will reuse these logins.")

    elif a.command == "check":
        from jobbot.resume import read_resume, extract_skills
        text = read_resume(cfg["resume_path"])
        sk = extract_skills(text)
        print(f"Read {len(text)} characters from {cfg['resume_path']}")
        print(f"Skills detected ({len(sk)}): {', '.join(sorted(sk)) or 'NONE - is it a scanned PDF?'}")
        print(f"AI: {'on' if cfg['ai']['enabled'] else 'off'}")
        missing = [k for k in ("first_name", "last_name", "email", "phone") if not cfg["profile"].get(k) or "example" in str(cfg["profile"].get(k)) or "X" in str(cfg["profile"].get(k))]
        if missing:
            print(f"Fill these in config.yaml before running: {', '.join(missing)}")

    elif a.command in ("search", "run"):
        from jobbot.runner import run
        from jobbot.report import export
        stats = run(cfg, only_sources=a.only, max_apply=a.max, search_only=(a.command == "search"))
        print("\nSummary:", ", ".join(f"{k} {v}" for k, v in stats.items()))
        path, _, _ = export(cfg)
        print(f"Report: {path}")

    elif a.command == "report":
        from jobbot.report import export
        path, csv_path, counts = export(cfg)
        print(counts)
        print(f"{path}\n{csv_path}")
        webbrowser.open(path.resolve().as_uri())


if __name__ == "__main__":
    sys.exit(main())
