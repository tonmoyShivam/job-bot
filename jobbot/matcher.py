import re

from . import llm
from .resume import extract_skills

INTERN_RX = re.compile(r"\bintern(ship)?s?\b|\btrainee\b|\bapprentice", re.I)
ENTRY_RX = re.compile(r"\b(entry[- ]level|fresher|new grad|graduate|junior|jr\.?|associate|campus|early[- ]career|0[-–]1 years?|0[-–]2 years?)\b", re.I)
YEARS_RX = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:[-–to]+\s*\d{1,2}\s*)?(?:years?|yrs?)(?:\s+of)?\s+(?:\w+\s+){0,3}experience", re.I)
REMOTE_RX = re.compile(r"\bremote\b|work from home|\bwfh\b|anywhere", re.I)


def _min_years_required(text):
    """Smallest 'N years experience' figure in the post (ignores 'up to N years')."""
    vals = []
    for m in YEARS_RX.finditer(text[:8000]):
        before = text[max(0, m.start() - 12):m.start()].lower()
        if "up to" in before or "upto" in before:
            continue
        vals.append(int(m.group(1)))
    return min(vals) if vals else None


def hard_filter(cfg, job):
    """Return a reason string if the job should be skipped outright, else None."""
    s = cfg["search"]
    title = " " + job.title.lower() + " "
    for bad in s["title_exclude"]:
        if bad.lower() in title:
            return f"title contains '{bad.strip()}'"
    must = [w.lower() for w in s.get("title_must_contain_any") or []]
    if must and not any(w in title for w in must):
        return "title doesn't match title_must_contain_any"

    text = f"{job.title}\n{job.description}"
    is_intern = bool(INTERN_RX.search(job.title)) or job.job_type == "internship"
    yrs = _min_years_required(text)
    if not is_intern and yrs is not None and yrs > s["max_years_experience"]:
        return f"needs {yrs}+ years experience"

    types = s.get("job_types") or []
    if types and job.source not in ("internshala",):
        ok = ("internship" in types and is_intern) or \
             ("entry" in types and (not is_intern) and (ENTRY_RX.search(job.title) or ENTRY_RX.search(text[:3000]) or (yrs is not None and yrs <= s["max_years_experience"])))
        if not ok:
            return "not an internship / entry-level role"

    loc = (job.location or "").lower()
    allowed = [l.lower() for l in s["locations"]]
    if loc and any(a in loc for a in allowed if a != "remote"):
        return None
    # Boards often flag city jobs as "remote"; only trust remote when the location
    # text itself says remote and names no place, or names India / worldwide.
    remote = bool(REMOTE_RX.search(loc)) or (job.remote and not loc)
    if remote:
        rest = re.sub(r"remote|work from home|wfh|anywhere|[-,/()|;:.\s]+", " ", loc).strip()
        if rest and not re.search(r"india|asia|apac|worldwide|global|international", rest):
            return f"remote but restricted to {job.location}"
    if remote and s.get("include_remote"):
        # remote jobs restricted to e.g. "US only" are useless from India
        if re.search(r"\b(us|usa|united states|uk|europe|eu|canada|americas?)\s*(only|based|residents?)", (loc + " " + job.description[:1500]).lower()) \
                and "india" not in loc and "anywhere" not in loc and "worldwide" not in loc:
            return f"remote but restricted ({job.location})"
        return None
    if not loc or any(a in loc for a in allowed if a != "remote"):
        return None
    return f"location '{job.location}' not in your list"


def keyword_score(resume_skills, resume_text, job):
    job_skills = extract_skills(job.title + " " + job.description)
    if not job_skills:
        overlap = 0.5  # nothing to compare; neutral
        matched = set()
    else:
        matched = job_skills & resume_skills
        overlap = len(matched) / len(job_skills)
    # text similarity (TF-IDF cosine)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        v = TfidfVectorizer(stop_words="english", max_features=5000)
        m = v.fit_transform([resume_text, job.title + " " + job.description])
        cos = float(cosine_similarity(m[0], m[1])[0][0])
    except Exception:
        cos = 0.0
    title_hit = any(s in job.title.lower() for s in resume_skills)
    score = 60 * overlap + 100 * min(cos, 0.4) + (10 if title_hit else 0)
    score = max(0.0, min(100.0, score))
    missing = sorted(job_skills - resume_skills)[:6]
    reason = f"matched {sorted(matched)[:8]}" + (f"; missing {missing}" if missing else "")
    return round(score, 1), reason


def score(cfg, resume_text, resume_skills, job):
    k_score, k_reason = keyword_score(resume_skills, resume_text, job)
    if cfg["ai"]["enabled"]:
        r = llm.score_fit(cfg, resume_text, job)
        if r:
            ai_score, ai_reason = r
            return round(0.7 * ai_score + 0.3 * k_score, 1), f"AI: {ai_reason} | {k_reason}"
    return k_score, k_reason
