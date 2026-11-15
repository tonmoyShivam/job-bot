from dataclasses import dataclass, field


@dataclass
class Job:
    source: str            # greenhouse, lever, ashby, remotive, arbeitnow, linkedin, naukri, internshala
    ext_id: str
    title: str
    company: str
    location: str = ""
    url: str = ""          # page to read / apply on
    description: str = ""
    remote: bool = False
    job_type: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def id(self):
        return f"{self.source}:{self.ext_id}"

    def short(self):
        return f"{self.title} @ {self.company} [{self.source}]"


class SkipJob(Exception):
    """Raised by an applier when a job can't be applied to automatically."""


class NeedsManual(SkipJob):
    """The job is fine, but a human has to apply (captcha, external site, unknown question)."""
