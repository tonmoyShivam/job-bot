"""Optional Claude API helpers. Everything here returns None when AI is off,
so callers fall back to rules."""
import json
import os
import re

_client = None


def _get():
    global _client
    if _client is None and os.environ.get("ANTHROPIC_API_KEY"):
        try:
            import anthropic
            _client = anthropic.Anthropic()
        except Exception as e:  # package missing etc.
            print(f"  [ai] disabled: {e}")
            _client = False
    return _client or None


def _ask(cfg, prompt, max_tokens=400):
    c = _get()
    if not c:
        return None
    try:
        r = c.messages.create(model=cfg["ai"]["model"], max_tokens=max_tokens,
                              messages=[{"role": "user", "content": prompt}])
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
    except Exception as e:
        print(f"  [ai] error: {e}")
        return None


def score_fit(cfg, resume_text, job):
    if not cfg["ai"].get("use_for_scoring"):
        return None
    out = _ask(cfg, f"""Rate how well this candidate fits this job for an internship/entry-level application.
Return ONLY JSON: {{"score": <0-100>, "reason": "<one short sentence>"}}.
Be strict: score below 40 if the job needs years of experience or skills the candidate lacks.

RESUME:
{resume_text[:6000]}

JOB: {job.title} at {job.company} ({job.location})
{job.description[:6000]}""", 150)
    if not out:
        return None
    m = re.search(r"\{.*\}", out, re.S)
    try:
        d = json.loads(m.group(0))
        return float(d["score"]), str(d.get("reason", ""))
    except Exception:
        return None


def answer_question(cfg, question, options, resume_text, job, profile):
    """Answer an application-form question truthfully from the resume/profile.
    Returns a string (or one of `options`), or None if it can't answer honestly."""
    if not cfg["ai"].get("use_for_questions"):
        return None
    opts = f"\nChoose EXACTLY one of these options: {options}" if options else ""
    out = _ask(cfg, f"""You are filling a job application form for the candidate below.
Answer the question truthfully using ONLY facts from the resume and profile. Never invent
experience, employers, numbers or skills. For years of experience with a skill, use 0 unless the
resume shows work experience with it. If the honest answer is unknown, reply exactly: UNKNOWN.
Reply with only the answer text, no explanation. Keep free-text answers under 120 words.{opts}

PROFILE: {json.dumps(profile)}
RESUME:
{resume_text[:5000]}

JOB: {job.title} at {job.company}

QUESTION: {question}""", 300)
    if not out or out.strip().upper().startswith("UNKNOWN"):
        return None
    return out.strip().strip('"')


def cover_letter(cfg, resume_text, job, profile):
    if not cfg["ai"].get("use_for_cover_letter"):
        return None
    return _ask(cfg, f"""Write a short, genuine cover letter (max 180 words) for this application.
Use only facts from the resume; do not invent anything. Plain text, no placeholders, sign with the
candidate's name.

CANDIDATE: {profile.get('first_name')} {profile.get('last_name')}
RESUME:
{resume_text[:5000]}

JOB: {job.title} at {job.company}
{job.description[:3000]}""", 500)
