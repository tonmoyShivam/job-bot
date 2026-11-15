from . import ats, feeds, linkedin, naukri, internshala

# name -> (search_fn, needs_browser_for_search, apply_fn or None)
SITES = {
    "greenhouse": (ats.greenhouse_search, False, ats.greenhouse_apply),
    "lever": (ats.lever_search, False, ats.lever_apply),
    "ashby": (ats.ashby_search, False, ats.ashby_apply),
    "remotive": (feeds.remotive_search, False, None),
    "arbeitnow": (feeds.arbeitnow_search, False, None),
    "linkedin": (linkedin.search, True, linkedin.apply),
    "naukri": (naukri.search, True, naukri.apply),
    "internshala": (internshala.search, True, internshala.apply),
}

APPLIERS = {k: v[2] for k, v in SITES.items() if v[2]}
