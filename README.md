# Job Bot 🤖

An automated job-hunting assistant that reads your resume, finds matching **internships and entry-level / fresher jobs**, scores them against your skills, and applies to the best matches for you — within daily limits you control.

Built in Python with Playwright for browser automation and optional Claude (Anthropic API) support for smarter screening answers and tailored cover letters.

---

## ✨ Features

- **Resume parsing** – reads PDF or DOCX resumes and detects your skills automatically.
- **Multi-source search**
  | Source | How | Auto-apply |
  |---|---|---|
  | Greenhouse, Lever, Ashby company boards | Official public job feeds | ✅ Fills the company's application form |
  | Remotive, Arbeitnow | Public remote-job feeds | ✅ When the link leads to a Greenhouse/Lever/Ashby form; otherwise listed in the report |
  | LinkedIn | Your logged-in browser (Easy Apply only) | ✅ |
  | Naukri | Your logged-in browser | ✅ (skips "Apply on company site") |
  | Internshala | Your logged-in browser | ✅ |
- **Smart filtering** – drops senior roles, jobs needing more experience than you set, and locations you didn't choose (including "US only" remote jobs).
- **Match scoring (0–100)** – skill overlap + TF-IDF text similarity, optionally refined by Claude.
- **Honest form filling** – answers questions only from your profile and `custom_answers`. If a *required* question can't be answered truthfully, the job is skipped and marked `manual` — it never makes up answers.
- **Tracking & reports** – SQLite history, an HTML report and a CSV export; already-handled jobs are skipped on later runs.
- **Safety limits** – per-site daily caps, dry-run mode, and LinkedIn auto-stop on security checks. Captchas are never bypassed.

## 🧠 How it works

```
resume.pdf ──► skill extraction ──► search all sources ──► filter ──► score
                                                                      │
             report.html / applications.csv ◄── track in SQLite ◄── apply (top matches, within limits)
```

## 🚀 Getting started

### Requirements
- Python 3.10+
- Chromium (installed via Playwright)

### Setup

```bash
git clone https://github.com/tonmoyShivam/job-bot.git
cd job-bot

pip install -r requirements.txt
python -m playwright install chromium

cp config.example.yaml config.yaml      # Windows: copy config.example.yaml config.yaml
```

Open `config.yaml`, fill in your profile (name, email, phone, links, preferences), put your resume in the folder and set `resume_path`.

```bash
python main.py check    # verify the bot reads your resume and skills correctly
python main.py login    # sign in to LinkedIn / Naukri / Internshala once in the browser that opens
```

### Optional: AI mode
Set an Anthropic API key for better screening-question answers, tailored cover letters and smarter matching:

```bash
export ANTHROPIC_API_KEY=sk-ant-...           # PowerShell: $env:ANTHROPIC_API_KEY="sk-ant-..."
```

## 🛠 Usage

```bash
python main.py search                        # find + score only, applies to nothing (start here)
python main.py run --dry-run --max 3         # fill 3 real forms but don't submit
python main.py run                           # find, score and apply
python main.py run --only linkedin internshala
python main.py report                        # writes data/report.html and data/applications.csv
```

**Windows one-click:** double-click `run_bot.bat`. It finds Python, installs dependencies, and runs the bot on the career-board sources, logging to `run_log.txt`.

### The report
`data/report.html` lists every job the bot handled:
- **applied** – submitted
- **manual** – a good match the bot couldn't finish (captcha, external site, or an unanswerable question). Apply to these yourself — they're often your best leads.
- **failed** – technical error; retried next run

### Run daily
- **Windows:** Task Scheduler → Daily → Program `python`, Arguments `main.py run`, Start in the project folder (or point it at `run_bot.bat`).
- **macOS / Linux:** `0 10 * * * cd /path/to/job-bot && python3 main.py run >> data/log.txt 2>&1`

## ⚙️ Tuning

- **Too few applications?** Lower `min_score` (e.g. 45), add `keywords`, or add companies under `companies:` (slugs from `boards.greenhouse.io/<slug>`, `jobs.lever.co/<slug>`, `jobs.ashbyhq.com/<slug>`).
- **Many "can't answer" skips?** Add those questions to `custom_answers`, or enable AI mode.
- **Wrong kinds of jobs?** Use `title_must_contain_any`, extend `title_exclude`, or raise `min_score`.

## 📁 Project structure

```
main.py                 command-line entry point
config.example.yaml     template config (copy to config.yaml)
run_bot.bat             Windows one-click runner
requirements.txt
jobbot/
├── resume.py           resume reading + skill detection
├── matcher.py          filters + scoring
├── formfill.py         answers application forms
├── llm.py              optional Claude helpers
├── browser.py          Playwright browser with persistent profile
├── runner.py           search → score → apply pipeline
├── db.py, models.py    SQLite tracking
├── report.py           HTML / CSV reports
└── sites/              one module per job source (ats, feeds, linkedin, naukri, internshala)
data/                   created at runtime: jobs.db, report.html, applications.csv, browser_profile
```

## ⚠️ Disclaimer

- **LinkedIn, Naukri and Internshala don't allow automation.** Using the bot on them may get your account warned or restricted. Keep `per_site_limit` low and `headless: false`. Use at your own risk.
- **Sites change their layouts.** If a source stops working, update the CSS selectors at the top of `jobbot/sites/<site>.py`.
- **It applies as you.** Review the report regularly and keep your config accurate.
- **Never commit** `config.yaml`, your resume, or `data/` (it contains your logged-in browser sessions). They're already in `.gitignore`.

## 👤 Author

**Tonmoy Shivam** — SRM Institute of Science and Technology
GitHub: [@tonmoyShivam](https://github.com/tonmoyShivam)
