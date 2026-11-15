"""Generic application-form filler used by every site.

For each field it finds the question text, then answers it from (in order):
  1. your custom_answers in config.yaml
  2. built-in rules mapped to your profile
  3. Claude (if ANTHROPIC_API_KEY is set)
Required questions it can't answer honestly are reported back so the job can be skipped.
"""
import difflib
import re
import time
from datetime import date
from pathlib import Path

from . import llm

INFO_JS = r"""
(el) => {
  const txt = n => (n && (n.innerText || n.textContent) || '').replace(/\s+/g, ' ').trim();
  const r = el.getBoundingClientRect();
  const st = getComputedStyle(el);
  const visible = (r.width > 0 || r.height > 0) && st.visibility !== 'hidden' && st.display !== 'none';
  let own = el.getAttribute('aria-label') || '';
  const lb = el.getAttribute('aria-labelledby');
  if (!own && lb) own = lb.split(/\s+/).map(id => txt(document.getElementById(id))).join(' ');
  if (!own && el.id) { try { own = txt(document.querySelector('label[for="' + CSS.escape(el.id) + '"]')); } catch (e) {} }
  if (!own) own = txt(el.closest('label'));
  let q = '';
  let p = el.parentElement;
  for (let i = 0; i < 7 && p && !q; i++, p = p.parentElement) {
    const lg = p.querySelector(':scope > legend, :scope > fieldset > legend');
    if (lg) { q = txt(lg); break; }
    for (const c of p.children) {
      if (c.contains(el)) break;               // only look at things BEFORE the field
      if (c.querySelector && c.querySelector('input,select,textarea')) continue;
      const t = txt(c);
      if (t && t.length < 400) q = t;          // keep the closest preceding text
    }
  }
  const type = (el.getAttribute('type') || '').toLowerCase();
  const choice = type === 'radio' || type === 'checkbox';
  let label = choice ? (q || own) : (own || q || el.getAttribute('placeholder') || el.name || '');
  const options = el.tagName === 'SELECT' ? Array.from(el.options).map(o => o.text.trim()) : [];
  const required = el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test(label) || /\*\s*$/.test(own);
  return {
    tag: el.tagName.toLowerCase(), type, name: el.name || '', id: el.id || '',
    role: el.getAttribute('role') || '', label: label.slice(0, 400), optionLabel: own.slice(0, 200),
    visible, disabled: !!el.disabled, readonly: !!el.readOnly,
    value: el.isContentEditable ? txt(el) : (el.value || ''), checked: !!el.checked,
    selectedIndex: el.tagName === 'SELECT' ? el.selectedIndex : -1,
    options, required, editable: !!el.isContentEditable,
    accept: el.getAttribute('accept') || ''
  };
}
"""

SKIP_TYPES = {"hidden", "submit", "button", "image", "reset", "search"}
DECLINE_RX = re.compile(r"decline|prefer not|don.?t wish|not to (say|disclose|answer)|rather not", re.I)
CONSENT_RX = re.compile(r"\b(i )?(agree|consent|acknowledge|accept|certify|confirm|understand|authori[sz]e)\b|privacy|terms|gdpr|data processing", re.I)
NEGATIVE_CHECKBOX_RX = re.compile(r"follow .* (company|page)|newsletter|marketing|job alerts?|subscribe|talent community", re.I)


def _p(profile, key, default=""):
    v = profile.get(key)
    return str(v) if v not in (None, "") else default


def build_rules(profile):
    full = f"{_p(profile, 'first_name')} {_p(profile, 'last_name')}".strip()
    site = _p(profile, "portfolio") or _p(profile, "github") or _p(profile, "linkedin")
    student = "Student" if not _p(profile, "current_company") else _p(profile, "current_company")
    # Order matters: more specific patterns first.
    return [
        (r"first\s*name|given name|fname", _p(profile, "first_name")),
        (r"last\s*name|surname|family name|lname", _p(profile, "last_name")),
        (r"middle name", ""),
        (r"preferred (first )?name", _p(profile, "first_name")),
        (r"e-?mail", _p(profile, "email")),
        (r"country code|phone (country|code)", "India (+91)"),
        (r"phone|mobile|contact (no|number)|whatsapp|cell", _p(profile, "phone")),
        (r"linked\s*in", _p(profile, "linkedin")),
        (r"git\s*hub", _p(profile, "github")),
        (r"portfolio|personal (website|site)|website|blog|other (url|link)|^url", site),
        (r"current (company|employer|organi[sz]ation)|most recent (company|employer)", student),
        (r"current (title|role|designation|job title)", "Student"),
        (r"current (ctc|salary|compensation)", _p(profile, "current_ctc", "0")),
        (r"expected (ctc|salary|compensation|stipend)|salary expectation|desired (pay|salary|compensation)|compensation expectation", _p(profile, "expected_ctc")),
        (r"notice period", _p(profile, "notice_period", "Immediately")),
        (r"(when|how soon) can you (start|join)|earliest start|available to start|start date|joining date|available from", "Immediately"),
        (r"relocat", _p(profile, "willing_to_relocate", "Yes")),
        (r"sponsor|visa", _p(profile, "needs_sponsorship", "No")),
        (r"authori[sz]ed to work|legally (eligible|authori[sz]ed|able) to work|right to work|work permit|eligible to work", _p(profile, "authorized_to_work_in_india", "Yes")),
        (r"\b(18|eighteen) years|over the age|at least 18|age of majority", "Yes"),
        (r"(currently )?(enrolled|pursuing|a student)|are you a student", "Yes"),
        (r"previously (worked|been employed|applied)|ever (worked|been employed) (for|at|by)|former employee", "No"),
        (r"(college|university|school|institute|institution)( name)?$|^(college|university|school)|name of (your )?(college|university|institution)", _p(profile, "college")),
        (r"\bdegree\b|qualification|education level|highest education", _p(profile, "degree")),
        (r"major|discipline|field of study|branch|speciali[sz]ation|stream", _p(profile, "major")),
        (r"graduat|passing year|year of (completion|passing)|batch|completion year", _p(profile, "graduation_year")),
        (r"cgpa|\bgpa\b|percentage|grade|marks|score in", _p(profile, "cgpa")),
        (r"years? of (relevant |professional |total |work |industry )?experience|how many years|total experience|experience in years", _p(profile, "years_experience", "0")),
        (r"\bgender\b|\bsex\b", _p(profile, "gender", "Prefer not to say")),
        (r"race|ethnic|veteran|disabilit|hispanic|latino|lgbt|sexual orientation|transgender|pronoun", "Decline to self-identify"),
        (r"how did you (hear|find|learn|come across)|where did you (hear|find)|source of application|referral source", _p(profile, "how_did_you_hear", "Company website")),
        (r"referr(ed|al) by|employee referral|referral (name|code)|who referred", ""),
        (r"\bcity\b|current location|where are you (based|located)|location \(city\)|^location", _p(profile, "city")),
        (r"\bcountry\b", _p(profile, "country", "India")),
        (r"\b(state|province)\b", ""),
        (r"address", f"{_p(profile, 'city')}, {_p(profile, 'country', 'India')}"),
        (r"^(full |your |legal |candidate )?name\b|^name\*?$", full),
    ]


COVER_RX = re.compile(r"cover letter|why (do you|are you|would you|should we)|why .* (join|interested|this role|us)|"
                      r"tell us (about|why)|about yourself|additional information|anything else|message to (the )?(hiring|recruiter)|"
                      r"why .* (hire|fit|suitable)", re.I)


class UnknownRequired(Exception):
    pass


class FormFiller:
    def __init__(self, cfg, resume_text, job):
        self.cfg = cfg
        self.profile = cfg["profile"]
        self.resume_text = resume_text
        self.job = job
        self.rules = [(re.compile(rx, re.I), val) for rx, val in build_rules(self.profile)]
        self.custom = [(re.compile(rx, re.I), str(val)) for rx, val in (cfg.get("custom_answers") or {}).items()]
        self._cover = None
        self.unknown = []
        self.filled = 0
        self.log = []

    # ---------------- answers ----------------
    def cover_letter(self):
        if self._cover is None:
            txt = llm.cover_letter(self.cfg, self.resume_text, self.job, self.profile) if self.cfg["ai"]["enabled"] else None
            if not txt:
                vals = {k: _p(self.profile, k) for k in ("first_name", "last_name", "degree", "major", "college", "graduation_year")}
                try:
                    txt = self.cfg["cover_letter_template"].format(title=self.job.title, company=self.job.company, **vals)
                except (KeyError, IndexError):
                    txt = self.cfg["cover_letter_template"]
            self._cover = txt.strip()
        return self._cover

    def answer(self, question, options=None, multiline=False):
        q = (question or "").strip().rstrip("*").strip()
        if not q:
            return None
        for rx, val in self.custom:
            if rx.search(q):
                return val
        if multiline and COVER_RX.search(q):
            return self.cover_letter()
        for rx, val in self.rules:
            if rx.search(q):
                return val if val != "" else None
        if self.cfg["ai"]["enabled"]:
            return llm.answer_question(self.cfg, q, options, self.resume_text, self.job, self.profile)
        return None

    @staticmethod
    def best_option(answer, options):
        """Pick the option that best matches an answer string."""
        if answer is None:
            return None
        opts = [o for o in options if o and not re.match(r"^\s*(select|choose|--|please select|none selected)", o, re.I)]
        if not opts:
            return None
        a = str(answer).strip().lower()
        if DECLINE_RX.search(a):
            for o in opts:
                if DECLINE_RX.search(o):
                    return o
        for o in opts:
            if o.strip().lower() == a:
                return o
        if a in ("yes", "no"):
            for o in opts:
                if re.match(rf"^\s*{a}\b", o, re.I):
                    return o
        if a.isdigit():  # e.g. years "0" -> "0-1 years" / "Less than 1 year"
            n = int(a)
            for o in opts:
                nums = [int(x) for x in re.findall(r"\d+", o)]
                if nums and (nums[0] == n or (len(nums) > 1 and nums[0] <= n <= nums[1])):
                    return o
            if n == 0:
                for o in opts:
                    if re.search(r"less than|no experience|fresher|none|^0", o, re.I):
                        return o
        for o in opts:
            ol = o.lower()
            if a and (a in ol or ol in a):
                return o
        best = difflib.get_close_matches(a, [o.lower() for o in opts], n=1, cutoff=0.5)
        if best:
            return next(o for o in opts if o.lower() == best[0])
        return None

    def choose(self, question, options):
        ans = self.answer(question, options)
        opt = self.best_option(ans, options)
        if opt is None and self.cfg["ai"]["enabled"] and ans is not None:
            ans2 = llm.answer_question(self.cfg, question, options, self.resume_text, self.job, self.profile)
            opt = self.best_option(ans2, options)
        return opt

    def _miss(self, info):
        if info["required"]:
            self.unknown.append(info["label"][:120] or info["name"])

    # ---------------- filling ----------------
    def fill(self, root):
        """Fill every field inside `root` (a Page or ElementHandle/Locator scope)."""
        handles = root.query_selector_all("input, textarea, select, [contenteditable='true']")
        done_groups = set()
        for h in handles:
            try:
                info = h.evaluate(INFO_JS)
            except Exception:
                continue
            if info["disabled"] or info["readonly"] or info["type"] in SKIP_TYPES:
                continue
            try:
                if info["type"] == "file":
                    self._file(h, info)
                elif not info["visible"] and info["type"] not in ("radio", "checkbox"):
                    continue
                elif info["type"] == "radio":
                    key = info["name"] or info["label"]
                    if key in done_groups:
                        continue
                    done_groups.add(key)
                    self._radio_group(root, h, info)
                elif info["type"] == "checkbox":
                    self._checkbox(h, info)
                elif info["tag"] == "select":
                    self._select(h, info)
                elif info["role"] == "combobox" and info["tag"] == "input":
                    self._combobox(h, info)
                elif info["editable"]:
                    self._contenteditable(h, info)
                else:
                    self._text(h, info)
            except Exception as e:
                self.log.append(f"error on '{info.get('label','')[:60]}': {e}")
                self._miss(info)
        return self

    def _file(self, h, info):
        label = f"{info['label']} {info['name']} {info['id']}".lower()
        resume = self.cfg["resume_path"]
        if "cover" in label:
            if not info["required"]:
                return
            p = Path(self.cfg["data_dir"]) / "cover_letter.txt"
            p.write_text(self.cover_letter(), encoding="utf-8")
            h.set_input_files(str(p))
        else:
            try:
                if h.evaluate("e => e.files && e.files.length > 0"):
                    return
            except Exception:
                pass
            h.set_input_files(resume)
        self.filled += 1

    def _text(self, h, info):
        if info["value"].strip():
            return
        multiline = info["tag"] == "textarea"
        ans = self.answer(info["label"], multiline=multiline)
        if ans is None and multiline and info["required"]:
            ans = self.cover_letter() if COVER_RX.search(info["label"]) else None
        if ans is None:
            return self._miss(info)
        if info["type"] == "number":
            m = re.search(r"\d+(\.\d+)?", str(ans))
            ans = m.group(0) if m else "0"
        if info["type"] == "date":
            ans = date.today().isoformat()
        h.fill(str(ans))
        self.filled += 1

    def _contenteditable(self, h, info):
        if info["value"].strip():
            return
        ans = self.answer(info["label"], multiline=True) or (self.cover_letter() if info["required"] or COVER_RX.search(info["label"]) else None)
        if ans is None:
            return self._miss(info)
        h.click()
        h.type(str(ans), delay=5)
        self.filled += 1

    def _select(self, h, info):
        opts = info["options"]
        if info["selectedIndex"] > 0 or (info["value"] and not re.match(r"^\s*(select|choose)", opts[info["selectedIndex"]] if 0 <= info["selectedIndex"] < len(opts) else "", re.I)):
            return
        opt = self.choose(info["label"], opts)
        if opt is None:
            return self._miss(info)
        h.select_option(label=opt)
        self.filled += 1

    def _combobox(self, h, info):
        if info["value"].strip():
            return
        ans = self.answer(info["label"])
        if ans is None:
            return self._miss(info)
        h.click()
        h.fill(str(ans))
        time.sleep(1.2)  # let the dropdown load suggestions
        h.press("ArrowDown")
        h.press("Enter")
        self.filled += 1

    def _checkbox(self, h, info):
        if info["checked"]:
            return
        text = f"{info['optionLabel']} {info['label']}"
        if NEGATIVE_CHECKBOX_RX.search(info["optionLabel"] or ""):
            return
        if CONSENT_RX.search(text):
            if self.cfg["apply"]["auto_accept_consent"]:
                self._check(h)
            else:
                self._miss(info)
            return
        if info["required"]:
            ans = self.answer(info["label"], [info["optionLabel"]])
            if ans and (ans.lower().startswith("y") or self.best_option(ans, [info["optionLabel"]])):
                self._check(h)
            else:
                self._miss(info)

    def _radio_group(self, root, first, info):
        name = info["name"]
        radios = root.query_selector_all(f"input[type=radio][name=\"{name}\"]") if name else [first]
        infos = [r.evaluate(INFO_JS) for r in radios]
        if any(i["checked"] for i in infos):
            return
        options = [i["optionLabel"] for i in infos]
        opt = self.choose(info["label"], options)
        if opt is None:
            info["required"] = info["required"] or any(i["required"] for i in infos)
            return self._miss(info)
        self._check(radios[options.index(opt)])
        self.filled += 1

    @staticmethod
    def _check(h):
        try:
            h.check(force=True, timeout=3000)
        except Exception:
            h.evaluate("e => { e.click(); }")
