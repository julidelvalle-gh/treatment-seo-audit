#!/usr/bin/env python3
"""
treatment-seo-audit: a small, repeatable SEO audit for behavioral health
treatment center websites.

It crawls a site (sitemap first, then internal links), runs deterministic
checks on each page and on the site as a whole, and ranks the problems by
how much they likely cost the facility in calls and admissions, not just
traffic.

Usage:
    python audit.py https://www.example-recovery.com --name "Example Recovery" --profile-only
    python audit.py https://www.example-recovery.com --name "Example Recovery" --psi --render --ai --gbp

Step 0 (profile_step.py) separates physical locations from targeted markets and
asks before auditing when the site doesn't match the input. Optional checks:
rendered phone numbers (render_check.py), AI visibility (ai_check.py), Google
Business Profile (gbp_check.py), PageSpeed with real-user data. See README.md.
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup

import ai_check
import gbp_check
import render_check
from profile_step import build_profile, profile_markdown

UA = ("Mozilla/5.0 (compatible; treatment-seo-audit/1.0; "
      "+https://github.com/; public SEO review)")
TIMEOUT = 15

AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot",
           "Claude-SearchBot", "PerplexityBot", "Google-Extended", "CCBot"]

# Schema types that tell search engines and AI "this is a medical facility
# at this address with this phone number".
FACILITY_TYPES = {"MedicalBusiness", "MedicalClinic", "MedicalOrganization",
                  "LocalBusiness", "Hospital", "Physician", "HealthAndBeautyBusiness"}

SERVICE_TERMS = {
    "detox": r"\bdetox(ification)?\b",
    "residential / inpatient": r"\b(residential|inpatient)\b",
    "PHP": r"\b(php|partial hospitali[sz]ation)\b",
    "IOP": r"\b(iop|intensive outpatient)\b",
    "outpatient": r"\boutpatient\b",
    "dual diagnosis": r"\bdual[- ]diagnosis|co-occurring\b",
    "MAT": r"\b(mat|medication[- ]assisted)\b",
}
TRUST_TERMS = {
    "Joint Commission": r"joint commission|jcaho",
    "CARF": r"\bcarf\b",
    "LegitScript": r"legitscript",
    "NAATP": r"\bnaatp\b",
    "state license": r"licensed by|state licen[cs]e|license (no\.|number|#)",
}
INSURANCE_TERMS = r"verify (your )?insurance|insurance verification|check (your )?(insurance|coverage)|we accept|in-network|aetna|cigna|blue cross|bcbs|united ?healthcare|humana|tricare"
REVIEW_TERMS = r"medically reviewed|clinically reviewed|reviewed by|medical reviewer"
# National helplines that pages quote (not the facility's numbers).
HELPLINES = {"8006624357", "8002738255", "8009427711"}
PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})\b")


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------

session = requests.Session()
session.headers.update({"User-Agent": UA})
CACHE_DIR = None  # set by --cache


class CachedResponse:
    """Minimal stand-in for requests.Response, rebuilt from the cache."""
    def __init__(self, d):
        self.url = d["final_url"]
        self.status_code = d["status"]
        self.headers = requests.structures.CaseInsensitiveDict(d.get("headers", {}))
        self.text = d.get("text", "")
        self.ok = 200 <= self.status_code < 400


def cache_path(url):
    import hashlib
    return os.path.join(CACHE_DIR, hashlib.sha1(norm(url).encode()).hexdigest() + ".json")


def fetch(url, retry=False):
    """GET a URL. Returns (response or None, seconds, error).

    With --cache, pages are saved after the first fetch and reused on the next
    run, so you can re-run the analysis without hitting the site again.
    """
    if CACHE_DIR and not retry and os.path.exists(cache_path(url)):
        with open(cache_path(url)) as f:
            d = json.load(f)
        return CachedResponse(d), d.get("seconds", 0), None
    t0 = time.time()
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        sec = round(time.time() - t0, 2)
        if CACHE_DIR:
            os.makedirs(CACHE_DIR, exist_ok=True)
            with open(cache_path(url), "w") as f:
                json.dump({"url": url, "final_url": r.url, "status": r.status_code, "seconds": sec,
                           "headers": {k: v for k, v in r.headers.items()
                                       if k.lower() in ("content-type", "x-robots-tag")},
                           "text": r.text}, f)
        return r, sec, None
    except requests.RequestException as e:
        return None, round(time.time() - t0, 2), str(e)


def norm(url):
    url, _ = urldefrag(url)
    return url.rstrip("/") or url


def same_site(url, root_host):
    host = urlparse(url).netloc.lower().removeprefix("www.")
    return host == root_host


def sitemap_urls(base, limit=500):
    """Read sitemap(s) listed in robots.txt or at /sitemap.xml."""
    found, queue, seen = [], [], set()
    r, _, _ = fetch(urljoin(base, "/robots.txt"))
    if r is not None and r.ok:
        queue += re.findall(r"(?im)^\s*sitemap:\s*(\S+)", r.text)
    if not queue:
        queue = [urljoin(base, "/sitemap.xml"), urljoin(base, "/sitemap_index.xml")]
    while queue and len(found) < limit:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        r, _, _ = fetch(sm)
        if r is None or not r.ok:
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
        for loc in locs:
            if loc.endswith(".xml"):
                queue.append(loc)
            else:
                found.append(loc)
    return found, sorted(seen)


def priority(url):
    """Crawl the pages that drive admissions first."""
    u = url.lower()
    score = 0
    for kw, w in [("detox", 5), ("residential", 5), ("inpatient", 5), ("rehab", 4),
                  ("treatment", 4), ("program", 3), ("insurance", 5), ("admission", 5),
                  ("contact", 4), ("location", 4), ("about", 2), ("iop", 4),
                  ("outpatient", 4), ("php", 4), ("mental-health", 4), ("alcohol", 3),
                  ("drug", 3)]:
        if kw in u:
            score += w
    if any(x in u for x in ["/blog/", "/news/", "/tag/", "/author/", "/category/", "/page/"]):
        score -= 3
    return -score, len(u)


# --------------------------------------------------------------------------
# Page analysis
# --------------------------------------------------------------------------

def jsonld_types(soup):
    types, blocks, has_phone, has_address = set(), 0, False, False

    def walk(node):
        nonlocal has_phone, has_address
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, list):
                types.update(map(str, t))
            elif t:
                types.add(str(t))
            if "telephone" in node:
                has_phone = True
            if "address" in node:
                has_address = True
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for tag in soup.find_all("script", type="application/ld+json"):
        blocks += 1
        try:
            walk(json.loads(tag.string or tag.get_text() or "{}"))
        except (json.JSONDecodeError, TypeError):
            types.add("INVALID_JSON")
    return types, blocks, has_phone, has_address


CALL_TRACKERS = {"callrail": "CallRail", "tctm.co": "CallTrackingMetrics", "calltrackingmetrics": "CallTrackingMetrics",
                 "invoca": "Invoca", "ringba": "Ringba", "marchex": "Marchex", "dialogtech": "DialogTech/Invoca",
                 "whatconverts": "WhatConverts"}


def analyze_page(url, r, seconds):
    soup = BeautifulSoup(r.text, "html.parser")
    srcs = " ".join((t.get("src") or "") + " " + (t.string or "")[:2000] for t in soup.find_all("script")).lower()
    # Search the whole raw HTML: lazy-loading plugins often move script URLs out of src.
    raw_low = r.text.lower()
    trackers = sorted({name for key, name in CALL_TRACKERS.items() if key in srcs or key in raw_low})
    schema_tel = sorted({re.sub(r"\D", "", m)[-10:] for m in re.findall(r'"telephone"\s*:\s*"([^"]+)"', r.text)})
    for s in soup(["script", "style", "noscript"]):
        if s.get("type") != "application/ld+json":
            s.extract()
    text = " ".join(soup.get_text(" ").split())
    low = text.lower()

    title = (soup.title.get_text(strip=True) if soup.title else "")
    md = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    meta_desc = md.get("content", "").strip() if md else ""
    robots_meta = soup.find("meta", attrs={"name": re.compile("^robots$", re.I)})
    robots_val = robots_meta.get("content", "").lower() if robots_meta else ""
    xrobots = r.headers.get("X-Robots-Tag", "").lower()
    canon = soup.find("link", rel=lambda v: v and "canonical" in v)
    canonical = urljoin(r.url, canon["href"]) if canon and canon.get("href") else ""

    links = [urljoin(r.url, a["href"]) for a in soup.find_all("a", href=True)]
    tel_links = [l for l in links if l.lower().startswith("tel:")]
    phones_in_text = {"".join(m) for m in PHONE_RE.findall(text)} - HELPLINES
    forms = soup.find_all("form")
    imgs = soup.find_all("img")
    imgs_no_alt = [i for i in imgs if not (i.get("alt") or "").strip()]
    types, ld_blocks, ld_phone, ld_address = jsonld_types(soup)
    viewport = bool(soup.find("meta", attrs={"name": "viewport"}))

    return {
        "url": url,
        "final_url": r.url,
        "status": r.status_code,
        "seconds": seconds,
        "redirected": norm(r.url) != norm(url),
        "title": title,
        "title_len": len(title),
        "meta_desc_len": len(meta_desc),
        "h1_count": len(soup.find_all("h1")),
        "h1": " | ".join(h.get_text(" ", strip=True)[:80] for h in soup.find_all("h1"))[:200],
        "noindex": "noindex" in robots_val or "noindex" in xrobots,
        "canonical": canonical,
        "canonical_other": bool(canonical) and norm(canonical) != norm(r.url),
        "word_count": len(text.split()),
        "tel_links": len(tel_links),
        "phones_in_text": len(phones_in_text),
        "phone_numbers": sorted(phones_in_text)[:5],
        "forms": len(forms),
        "insurance_cta": bool(re.search(INSURANCE_TERMS, low)),
        "schema_types": sorted(types),
        "schema_blocks": ld_blocks,
        "schema_facility": bool(types & FACILITY_TYPES),
        "schema_faq": "FAQPage" in types,
        "schema_phone": ld_phone,
        "schema_tel": schema_tel,
        "tel_targets": sorted({re.sub(r"\D", "", l)[-10:] for l in tel_links}),
        "call_trackers": trackers,
        "schema_address": ld_address,
        # A reviewer counts only when named; "reviewed by the clinical team" is generic.
        "medically_reviewed": bool(re.search(REVIEW_TERMS, low)) and not re.search(
            r"reviewed by (the|our) (clinical |medical )?(team|staff)", low),
        "review_generic": bool(re.search(r"reviewed by (the|our) (clinical |medical )?(team|staff)", low)),
        "trust_signals": [k for k, p in TRUST_TERMS.items() if re.search(p, low)],
        "services": [k for k, p in SERVICE_TERMS.items() if re.search(p, low)],
        "images": len(imgs),
        "images_no_alt": len(imgs_no_alt),
        "viewport": viewport,
        "internal_links": [l for l in links if l.startswith("http")],
        "_html": r.text,
        "_text": text,
    }


# --------------------------------------------------------------------------
# Site-level checks
# --------------------------------------------------------------------------

def robots_ai_rules(base):
    """Which AI crawlers does robots.txt block from the whole site?"""
    r, _, _ = fetch(urljoin(base, "/robots.txt"))
    if r is None or not r.ok:
        return {"robots_found": False, "blocked": [], "raw": ""}
    # Group lines into (user-agents, rules) blocks, as robots.txt defines them.
    blocked = set()
    groups, agents, rules = [], [], []
    for line in r.text.splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        k, _, v = line.partition(":")
        k, v = k.strip().lower(), v.strip()
        if k == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(v)
        elif k in ("disallow", "allow"):
            rules.append((k, v))
    if agents:
        groups.append((agents, rules))
    for agents, rules in groups:
        full_block = any(k == "disallow" and v == "/" for k, v in rules) and not any(
            k == "allow" and v == "/" for k, v in rules)
        if full_block:
            blocked.update(agents)
    ai_blocked = [b for b in AI_BOTS if b.lower() in {a.lower() for a in blocked}]
    all_blocked = "*" in blocked
    return {"robots_found": True, "blocked": ai_blocked, "all_blocked": all_blocked,
            "raw": r.text[:3000]}


def pagespeed(url):
    """PageSpeed Insights, mobile. Lab data (Lighthouse, from Google's servers, so it
    doesn't depend on where the audit runs) plus field data from real Chrome users
    (CrUX), when Google has enough traffic for that page or for the whole site.
    Set PAGESPEED_API_KEY to avoid the shared free quota."""
    api = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
    params = {"url": url, "strategy": "mobile", "category": "performance"}
    if os.environ.get("PAGESPEED_API_KEY"):
        params["key"] = os.environ["PAGESPEED_API_KEY"]
    try:
        r = session.get(api, params=params, timeout=120)
        d = r.json()
        if "error" in d:
            return {"url": url, "error": d["error"].get("message", "")[:200]}
        lh = d["lighthouseResult"]
        audits = lh["audits"]
        out = {
            "url": url,
            "score": round(lh["categories"]["performance"]["score"] * 100),
            "lcp": audits["largest-contentful-paint"]["displayValue"],
            "cls": audits["cumulative-layout-shift"]["displayValue"],
            "tbt": audits["total-blocking-time"]["displayValue"],
        }
        for key, label in (("loadingExperience", "field_page"), ("originLoadingExperience", "field_origin")):
            le = d.get(key) or {}
            m = le.get("metrics") or {}
            if m:
                lcp = m.get("LARGEST_CONTENTFUL_PAINT_MS", {})
                inp = m.get("INTERACTION_TO_NEXT_PAINT", {})
                out[label] = {"overall": le.get("overall_category"),
                              "lcp_p75_s": round(lcp["percentile"] / 1000, 1) if "percentile" in lcp else None,
                              "lcp": lcp.get("category"), "inp": inp.get("category")}
        return out
    except Exception as e:  # free API can rate-limit; never fail the audit
        return {"url": url, "error": str(e)[:200]}


# --------------------------------------------------------------------------
# Findings and ranking
# --------------------------------------------------------------------------

# Impact = how directly the problem costs calls/admissions (1-5).
# Likelihood that the problem is real and material is captured by how many
# key pages it affects. Final score = impact * coverage weight.

def is_key_page(p):
    u = p["url"].lower()
    return any(k in u for k in ["detox", "residential", "inpatient", "rehab", "treatment",
                                "program", "insurance", "admission", "contact", "location",
                                "outpatient", "iop", "php", "mental-health"]) or \
        urlparse(p["url"]).path in ("", "/")


def score_extra(f):
    """Same ranking formula as build_findings, for findings from the extra modules."""
    cov = f["affected"] / f["of"] if f["of"] else 0
    weight = max(0.9, cov) if f.get("blocker") else 0.4 + 0.6 * cov
    f["score"] = round(f["impact"] * weight, 2)
    return f


def build_findings(pages, site, home):
    ok = [p for p in pages if p["status"] == 200]
    key = [p for p in ok if is_key_page(p)] or ok
    F = []

    def add(fid, title, impact, affected, total, evidence, why, fix, category, blocker=False):
        # Blockers (a program page out of Google, AI crawlers shut out) cost
        # admissions even when they hit one page, so coverage barely discounts them.
        coverage = affected / total if total else 0
        weight = max(0.9, coverage) if blocker else 0.4 + 0.6 * coverage
        F.append({
            "id": fid, "title": title, "category": category,
            "impact": impact, "affected": affected, "of": total, "blocker": blocker,
            "score": round(impact * weight, 2),
            "evidence": evidence, "why_it_costs_admissions": why, "fix": fix,
        })

    # 1. Crawl / index blockers on money pages
    blocked = [p for p in key if p["noindex"]]
    if blocked:
        add("noindex_key_pages", "Key treatment/admissions pages are set to noindex", 5,
            len(blocked), len(key), [p["url"] for p in blocked[:8]],
            "Pages that can't be indexed can't rank or be cited, so families searching for that program never find it.",
            "Remove noindex from these templates and request re-indexing in Search Console.",
            "Indexing", blocker=True)
    broken = [p for p in pages if p["status"] >= 400]
    if broken:
        add("broken_pages", "Pages in the sitemap/links return errors", 3, len(broken), len(pages),
            [f'{p["status"]} {p["url"]}' for p in broken[:8]],
            "Dead pages waste crawl budget and send people who click from Google to an error instead of a phone number.",
            "Fix or 301-redirect each URL to the closest live program page; remove dead URLs from the sitemap.",
            "Indexing")
    canon = [p for p in key if p["canonical_other"]]
    if canon:
        add("canonical_mismatch", "Key pages canonicalize to a different URL", 4, len(canon), len(key),
            [f'{p["url"]} -> {p["canonical"]}' for p in canon[:8]],
            "A wrong canonical tells Google to rank another URL instead, which can drop program pages from results.",
            "Make each program page self-canonical unless it is a true duplicate.",
            "Indexing", blocker=True)

    # 2. Phone / conversion path
    no_tel = [p for p in key if p["tel_links"] == 0]
    if no_tel:
        add("no_click_to_call", "No click-to-call link on key pages", 5, len(no_tel), len(key),
            [p["url"] for p in no_tel[:8]],
            "Most admissions in this industry start with a phone call, mostly from mobile. If the number isn't tappable, some callers drop off.",
            "Add a tel: link in the header and a sticky mobile call button on every page; track it as a conversion.",
            "Conversion")
    numbers = Counter(n for p in ok for n in p["phone_numbers"])
    if len(numbers) >= 3:
        add("many_phone_numbers", "Many different phone numbers across the site", 3, len(numbers), len(numbers),
            [f"{n} (on {c} pages)" for n, c in numbers.most_common(8)],
            "Several numbers can be fine with call tracking, but they hurt NAP consistency for local rankings if the main number on the site and on Google Business Profile don't match.",
            "Confirm which numbers are tracking lines; keep one canonical number in schema, footer and GBP.",
            "Conversion")
    trackers = sorted({t for p in ok for t in p.get("call_trackers", [])})
    if len(trackers) >= 2:
        add("two_call_trackers", "Two call-tracking tools running at the same time", 4, len(trackers), len(trackers),
            [f"Scripts found: {', '.join(trackers)}"],
            "Two tools swapping numbers on the same page can show the wrong number or split credit, so you can't tell which pages and channels produce admissions.",
            "Keep one call-tracking tool, remove the other script, and re-test number swapping on mobile.",
            "Conversion", blocker=True)
    mism = [p for p in ok if p.get("schema_tel") and p.get("tel_targets") and not set(p["schema_tel"]) & set(p["tel_targets"])]
    if mism:
        add("schema_tel_mismatch", "Phone in schema differs from the clickable phone number", 3, len(mism), len(ok),
            [f'schema {", ".join(p["schema_tel"])} vs tel: {", ".join(p["tel_targets"])} ({p["url"]})' for p in mism[:5]],
            "Search engines and AI answers read the schema number; callers tap the page number. Mismatches spread inconsistent numbers across Google, directories and AI answers.",
            "Put the main admissions number in schema and in the page HTML; let call tracking swap only for tracked visitors.",
            "AI visibility")
    no_ins = [p for p in key if not p["insurance_cta"]]
    if len(no_ins) > len(key) * 0.5:
        add("no_insurance_cta", "Insurance/verification CTA missing on most key pages", 4, len(no_ins), len(key),
            [p["url"] for p in no_ins[:8]],
            "\"Does my insurance cover this?\" is the main question before calling. Without a clear verify-insurance path, people leave to compare elsewhere.",
            "Add a visible 'Verify your insurance' CTA and list accepted carriers on program pages.",
            "Conversion")

    # 3. AI answers / entity clarity
    if site.get("robots", {}).get("blocked"):
        add("ai_bots_blocked", "robots.txt blocks AI crawlers", 5, len(site["robots"]["blocked"]), len(AI_BOTS),
            site["robots"]["blocked"],
            "If ChatGPT, Claude or Perplexity crawlers are blocked, the facility can't be cited when families ask an AI for treatment options.",
            "Allow at least OAI-SearchBot, ChatGPT-User, PerplexityBot and Claude-SearchBot (search/retrieval bots); decide on training bots separately.",
            "AI visibility", blocker=True)
    if not any(p["schema_facility"] for p in ok):
        add("no_facility_schema", "No MedicalBusiness/LocalBusiness schema anywhere", 4, 1, 1,
            [f'Homepage schema types: {", ".join(home["schema_types"]) or "none"}'] if home else [],
            "Structured data is how Google and AI systems confirm what the facility is, where it is and its phone number. Without it they rely on third-party directories (often lead-gen sites).",
            "Add MedicalBusiness (or MedicalClinic) schema with name, address, telephone, geo, openingHours, sameAs, and medicalSpecialty.",
            "AI visibility")
    elif not any(p["schema_phone"] for p in ok):
        add("schema_no_phone", "Facility schema exists but has no telephone", 3, 1, 1,
            [f'Schema types found: {", ".join(sorted(set(t for p in ok for t in p["schema_types"])))}'],
            "AI answers and the knowledge panel may show a directory's number instead of the facility's.",
            "Add the main admissions number to the schema telephone field.",
            "AI visibility")
    if any(p["schema_facility"] for p in ok):
        prog = [p for p in key if not p["schema_facility"] and urlparse(p["url"]).path not in ("", "/")]
        if len(prog) > len(key) * 0.5:
            add("program_pages_no_medical_schema", "Medical/facility schema only on the homepage", 2, len(prog), len(key),
                [p["url"] for p in prog[:6]],
                "Program pages are the ones that rank for 'detox Texas' or 'PTSD treatment San Antonio'. Without medical schema they read as generic articles to search engines and AI.",
                "Add MedicalBusiness as provider plus MedicalTherapy/MedicalWebPage schema on each program page.",
                "AI visibility")
    no_review = [p for p in key if not p["medically_reviewed"]]
    if len(no_review) > len(key) * 0.7:
        generic = [p for p in no_review if p.get("review_generic")]
        add("no_medical_review", "Clinical pages show no named medical reviewer", 3, len(no_review), len(key),
            ([f'{len(generic)} of these say "reviewed by the clinical team", with no name or credentials'] if generic else [])
            + [p["url"] for p in no_review[:8]],
            "Treatment content is YMYL. Google and AI systems favor pages with visible clinical expertise; families trust them more too.",
            "Add 'Medically reviewed by [name, credentials]' with a bio page, and Person schema.",
            "AI visibility")
    trust = set(t for p in ok for t in p["trust_signals"])
    with_trust = [p for p in key if set(p["trust_signals"]) & {"Joint Commission", "CARF", "LegitScript"}]
    if trust & {"Joint Commission", "CARF", "LegitScript"} and len(with_trust) < len(key) * 0.3:
        add("accreditation_hidden", "Accreditation shown on very few key pages", 3, len(key) - len(with_trust), len(key),
            [f"Shown on: {', '.join(p['url'] for p in with_trust[:4])}"],
            "Families often land directly on a program page from Google or an AI answer. If accreditation isn't visible there, they don't see the main trust signal before deciding to call.",
            "Show accreditation badges (and LegitScript) sitewide, near the phone number.",
            "Trust")
    if not trust & {"Joint Commission", "CARF", "LegitScript"}:
        add("no_accreditation", "No accreditation (Joint Commission / CARF / LegitScript) found", 4, 1, 1,
            [f"Trust signals found: {', '.join(sorted(trust)) or 'none'}"],
            "Accreditation is a top trust factor for families and insurers. LegitScript certification is required to run Google Ads for addiction treatment.",
            "If accredited, show the badges sitewide and in schema (hasCredential/award). If not, that is a business issue to flag.",
            "Trust")
    if not any(p["schema_faq"] for p in ok):
        faq_like = [p["url"] for p in ok if "faq" in p["url"].lower()]
        add("no_faq_answers", "No FAQ / direct-answer content marked up", 2, 1, 1,
            faq_like[:3] or ["No FAQ page or FAQPage schema found"],
            "AI answers pull short, direct answers (cost, insurance, length of stay, what to bring). Without them the site is less likely to be quoted.",
            "Add concise Q&A blocks on program pages (cost, insurance, duration, visiting) and mark them up.",
            "AI visibility")

    # 4. On-page basics on money pages
    bad_titles = [p for p in key if p["title_len"] == 0 or p["title_len"] > 65 or p["title_len"] < 20]
    if bad_titles:
        add("titles", "Missing, too long or too short titles on key pages", 2, len(bad_titles), len(key),
            [f'{p["title_len"]} chars: {p["title"][:70]} ({p["url"]})' for p in bad_titles[:8]],
            "Titles are the ad copy in search results; weak ones lower click-through on high-intent searches.",
            "Write titles as 'Program + City/State | Brand' within ~60 characters.",
            "On-page")
    dup = defaultdict(list)
    for p in ok:
        if p["title"]:
            dup[p["title"].strip().lower()].append(p["url"])
    dups = {t: u for t, u in dup.items() if len(u) > 1}
    if dups:
        n = sum(len(u) for u in dups.values())
        add("dup_titles", "Duplicate titles across pages", 2, n, len(ok),
            [f'"{t[:60]}" on {len(u)} pages' for t, u in list(dups.items())[:6]],
            "Duplicates make Google pick one page and ignore the others, often not the program page you want.",
            "Give every page a unique title tied to its program or location.",
            "On-page")
    h1 = [p for p in key if p["h1_count"] != 1]
    if h1:
        add("h1", "Key pages with no H1 or several H1s", 1, len(h1), len(key),
            [f'{p["h1_count"]} H1: {p["url"]}' for p in h1[:8]],
            "Minor on its own, but it usually signals templates that don't describe the program clearly.",
            "One H1 per page naming the program and location.", "On-page")
    thin = [p for p in key if p["word_count"] < 400]
    if thin:
        add("thin_program_pages", "Thin program/key pages (<400 words)", 3, len(thin), len(key),
            [f'{p["word_count"]} words: {p["url"]}' for p in thin[:8]],
            "Families compare programs carefully. Thin pages rank poorly against directories and don't answer what they need before calling.",
            "Expand each program page: who it's for, what a day looks like, length, levels of care, insurance, staff.",
            "Content")
    services = set(s for p in ok for s in p["services"])
    missing = [s for s in SERVICE_TERMS if s not in services]
    if services and len(missing) >= 3:
        add("service_coverage", "Few levels of care described on the site", 2, len(missing), len(SERVICE_TERMS),
            [f"Mentioned: {', '.join(sorted(services))}", f"Not found: {', '.join(missing)}"],
            "Each level of care is a separate search ('PHP near me', 'medical detox [city]'). Not covering it means not showing up for it (only matters if they offer it).",
            "Confirm which levels they offer and give each one its own page.",
            "Content")

    # 5. Speed
    psi_runs = [x for x in (site.get("psi") or []) if x.get("score") is not None]
    def field_bad(x):
        f = x.get("field_page") or x.get("field_origin") or {}
        return f.get("lcp") == "SLOW" or f.get("overall") == "SLOW"
    slow_psi = [x for x in psi_runs if x["score"] < 50 or field_bad(x)]
    if slow_psi:
        ev = []
        for x in slow_psi[:6]:
            f = x.get("field_page") or x.get("field_origin")
            src = "page" if x.get("field_page") else "whole site"
            field = (f"; real users ({src}): LCP p75 {f['lcp_p75_s']}s, {f['lcp']}" if f else "; no real-user data")
            ev.append(f'{x["url"]}: lab score {x["score"]}/100, LCP {x["lcp"]}{field}')
        add("mobile_speed", "Slow on mobile (PageSpeed, key pages)", 3, len(slow_psi), len(psi_runs), ev,
            "People searching in crisis are on phones; slow pages lose calls before the number even loads.",
            "Compress hero images/video, defer chat widgets and third-party scripts, and keep the phone number in the first view.",
            "Speed")
    slow = [p for p in key if p["seconds"] > 3]
    if slow and not psi_runs:
        add("slow_server", "Slow server responses on key pages (>3s)", 2, len(slow), len(key),
            [f'{p["seconds"]}s {p["url"]}' for p in slow[:8]],
            "Slow first byte delays everything else on mobile.",
            "Check hosting/caching; run PageSpeed Insights to confirm (times measured from where the audit ran).", "Speed")

    return sorted(F, key=lambda f: -f["score"])


# --------------------------------------------------------------------------
# Optional AI summary, with verification
# --------------------------------------------------------------------------

def ai_summary(findings, domain):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None, ["ANTHROPIC_API_KEY not set: skipped AI summary."]
    prompt = (
        "You are reviewing an SEO audit of a U.S. addiction/mental health treatment "
        f"center ({domain}). Using ONLY the findings JSON below, write a 150-word "
        "executive summary for the facility's owner: the 3 problems most likely to cost "
        "calls and admissions, and the first fix for each. Do not invent numbers, URLs "
        "or facts that are not in the JSON.\n\n" + json.dumps(findings, indent=1)[:15000])
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                               "content-type": "application/json"},
                      json={"model": os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5"),
                            "max_tokens": 600,
                            "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    # Verification: every URL and number in the summary must appear in findings
    blob = json.dumps(findings)
    issues = []
    for u in set(re.findall(r"https?://[^\s)\]]+", text)):
        if u.rstrip(".,") not in blob:
            issues.append(f"URL not in findings: {u}")
    for n in set(re.findall(r"\b\d+(?:\.\d+)?%?", text)):
        if n not in blob:
            issues.append(f"Number not in findings: {n}")
    return text, issues


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def write_outputs(outdir, domain, pages, findings, site, summary, summary_issues):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "findings.json"), "w") as f:
        json.dump({"domain": domain, "site": {k: v for k, v in site.items() if k != "robots_raw"},
                   "findings": findings}, f, indent=2)
    cols = ["url", "status", "seconds", "title_len", "meta_desc_len", "h1_count", "noindex",
            "canonical_other", "word_count", "tel_links", "phones_in_text", "forms",
            "insurance_cta", "schema_facility", "schema_faq", "schema_phone",
            "medically_reviewed", "trust_signals", "services", "images_no_alt", "schema_types"]
    with open(os.path.join(outdir, "pages.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for p in pages:
            w.writerow([";".join(p[c]) if isinstance(p.get(c), list) else p.get(c, "") for c in cols])

    L = [f"# SEO audit: {domain}", "",
         f"Pages crawled: {len(pages)} ({sum(1 for p in pages if p['status']==200)} OK). "
         f"Key pages (programs, insurance, admissions, contact, locations, home): "
         f"{sum(1 for p in pages if p['status']==200 and is_key_page(p))}.", "",
         "Ranking = impact on calls/admissions (1-5) x share of key pages affected. "
         "Checks are rule-based on public HTML; verify each finding by hand before acting.", ""]
    if not summary and summary_issues:
        L += ["## AI summary", "", f"_{summary_issues[0]}_", ""]
    if summary:
        L += ["## AI summary (Claude, verified against findings)", "", summary.strip(), ""]
        if summary_issues:
            L += ["**Verification flags (do not trust these parts):**", ""] + [f"- {i}" for i in summary_issues] + [""]
        else:
            L += ["_Verification: every URL and number in the summary was found in the findings._", ""]
    rb = site.get("robots", {})
    L += ["## Site-level signals", "",
          f"- robots.txt found: {rb.get('robots_found')}; AI crawlers fully blocked: {', '.join(rb.get('blocked', [])) or 'none'}",
          f"- Sitemaps read: {len(site.get('sitemaps', []))}; URLs in sitemaps: {site.get('sitemap_count', 0)}",
          f"- llms.txt present: {site.get('llms_txt')}",
          f"- HTTPS redirect from http://: {site.get('https_redirect')}"]
    for x in site.get("psi") or []:
        L.append(f"- PageSpeed (mobile) {x.get('url')}: " + (x.get("error") or
                 f"lab {x['score']}/100, LCP {x['lcp']}; field: {x.get('field_page') or x.get('field_origin') or 'no real-user data'}"))
    for note in site.get("notes", []):
        L.append(f"- {note}")
    L += ["", "## Findings, ranked", ""]
    for i, f in enumerate(findings, 1):
        L += [f"### {i}. {f['title']}  (score {f['score']}, impact {f['impact']}/5, {f['affected']}/{f['of']} affected, {f['category']})",
              "", f"**Why it costs admissions:** {f['why_it_costs_admissions']}", "",
              f"**Fix:** {f['fix']}", "", "**Evidence:**", ""] + [f"- {e}" for e in f["evidence"]] + [""]
    L += ["## Not checked by this script (needs private data)", "",
          "- Search Console coverage, queries and CTR; real rankings",
          "- Calls and admissions by landing page (call tracking, CRM)",
          "- Google Business Profile insights (calls, direction requests): owner access only",
          "- Where patients actually come from (aggregated GA4 geography, caller regions, admissions team)"]
    with open(os.path.join(outdir, "report.md"), "w") as f:
        f.write("\n".join(L))


def ask_user(questions, assume_yes):
    """Step 0 questions. In a terminal, ask; otherwise (or with --yes) note them and go on."""
    if not questions:
        return True
    print("\nStep 0 found things to confirm before the full audit:")
    for q in questions:
        print(f"  - {q}")
    if assume_yes or not sys.stdin.isatty():
        print("  (continuing: --yes was given or there is no terminal; answers are noted in profile.md)")
        return True
    ans = input("Continue auditing with all locations and markets as listed? [Y/n] ").strip().lower()
    return ans in ("", "y", "yes", "s", "si", "sí")


def market_findings(profile, pages_by_url, old_names):
    """Findings that come from Step 0: near-duplicate market pages, old names on the site."""
    F = []
    dups = profile.get("near_duplicate_pages", [])
    if dups:
        F.append(dict(
            id="market_page_duplication", title="City/market pages share most of their text (doorway-page risk)",
            category="Local", impact=3, affected=len({d["a"] for d in dups} | {d["b"] for d in dups}),
            of=sum(m["page_count"] for m in profile["markets"]) or 1, blocker=False,
            evidence=[f'{d["market"]}: {d["a"]} and {d["b"]} share {int(d["shared_5word_phrases"]*100)}% of 5-word phrases'
                      for d in dups[:6]],
            why_it_costs_admissions="Near-copies compete with each other for the same searches and can be treated as doorway pages, so none of them ranks well in the markets the facility wants.",
            fix="One page per market with content unique to it (drive time, how families get there, why travel for this level of care); consolidate the rest with redirects or canonicals.",
        ))
    if old_names:
        hits = [(u, n) for u, p in pages_by_url.items() for n in old_names
                if n and (n.lower() in (p.get("_text") or "").lower() or n.lower() in (p.get("title") or "").lower())]
        if hits:
            F.append(dict(
                id="old_name_on_site", title="An old facility name still appears on the site",
                category="AI visibility", impact=3, affected=len({u for u, _ in hits}), of=len(pages_by_url) or 1,
                blocker=False, evidence=[f'"{n}" on {u}' for u, n in hits[:6]],
                why_it_costs_admissions="Two names for one facility split its identity for search engines and AI answers.",
                fix="Replace the old name in copy and titles; keep it only as alternateName in schema.",
            ))
    no_loc = [m for m in profile.get("markets", []) if m["type"] == "city" and not m["has_physical_location"]
              and m["daily_levels_promoted"]]
    if no_loc:
        F.append(dict(
            id="daily_care_far_markets", title="Daily-attendance programs promoted in cities without a location (check reach)",
            category="Local", impact=2, affected=len(no_loc), of=len([m for m in profile["markets"] if m["type"] == "city"]) or 1,
            blocker=False,
            evidence=[f'{m["market"]}: pages mention {", ".join(m["daily_levels_promoted"])} ({m["page_count"]} pages)' for m in no_loc[:6]],
            why_it_costs_admissions="Assumption (editable in market_radius.json): PHP, IOP and outpatient need a daily commute, so they convert locally. Residential and detox can draw from farther away.",
            fix="Lead market pages for distant cities with the levels of care people travel for; confirm with where admitted patients actually come from (aggregated data).",
        ))
    return F


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--name", default="", help="facility name as the client uses it today")
    ap.add_argument("--city", default="", help="city the user believes the facility is in (checked in Step 0)")
    ap.add_argument("--old-names", default="", help="comma-separated former names to look for")
    ap.add_argument("--radius", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "market_radius.json"),
                    help="editable market-reach assumptions per level of care")
    ap.add_argument("--profile-only", action="store_true", help="run Step 0 only and stop (the skill does this first)")
    ap.add_argument("--yes", action="store_true", help="don't stop for Step 0 questions")
    ap.add_argument("--max-pages", type=int, default=40)
    ap.add_argument("--delay", type=float, default=0.5, help="seconds between requests (be polite)")
    ap.add_argument("--psi", action="store_true", help="PageSpeed Insights (mobile, lab + real-user data) on key pages")
    ap.add_argument("--psi-pages", type=int, default=6)
    ap.add_argument("--render", action="store_true", help="headless-browser check of phone numbers after scripts run")
    ap.add_argument("--render-pages", type=int, default=12)
    ap.add_argument("--ai", action="store_true", help="AI-visibility check by API (OPENAI_API_KEY / PERPLEXITY_API_KEY)")
    ap.add_argument("--ai-answers", help="JSON file of AI answers collected by hand (same analysis)")
    ap.add_argument("--gbp", action="store_true", help="Google Business Profile check (GOOGLE_PLACES_API_KEY)")
    ap.add_argument("--gbp-listing", help="JSON of the public listing copied by hand (same fields as the Places API)")
    ap.add_argument("--summary", action="store_true", help="AI summary via Claude API (verified)")
    ap.add_argument("--out", default="output")
    ap.add_argument("--cache", help="folder to save fetched pages and reuse them on re-runs")
    a = ap.parse_args()
    global CACHE_DIR
    CACHE_DIR = a.cache
    old_names = [x.strip() for x in a.old_names.split(",") if x.strip()]

    start = a.url if a.url.startswith("http") else "https://" + a.url
    root_host = urlparse(start).netloc.lower().removeprefix("www.")
    domain = root_host
    outdir = os.path.join(a.out, domain)
    os.makedirs(outdir, exist_ok=True)
    print(f"Auditing {start}")

    home_r, sec, err = fetch(start)
    if home_r is None:
        sys.exit(f"Could not reach {start}: {err}")
    base = home_r.url

    site = {"notes": []}
    sm_urls, sms = sitemap_urls(base)
    site["sitemaps"], site["sitemap_count"] = sms, len(sm_urls)
    site["robots"] = robots_ai_rules(base)
    lr, _, _ = fetch(urljoin(base, "/llms.txt"))
    site["llms_txt"] = bool(lr is not None and lr.ok and "html" not in lr.headers.get("content-type", ""))
    hr, _, _ = fetch("http://" + urlparse(base).netloc)
    site["https_redirect"] = (hr.url.startswith("https://") if hr is not None else "not checked (request failed)")
    print(f"  sitemap URLs: {len(sm_urls)}; AI bots blocked: {site['robots'].get('blocked')}")

    queue = [base] + sorted({norm(u) for u in sm_urls if same_site(u, root_host)}, key=priority)
    seen, pages = set(), []
    while queue and len(pages) < a.max_pages:
        u = norm(queue.pop(0))
        if u in seen or not same_site(u, root_host):
            continue
        if re.search(r"\.(pdf|jpe?g|png|gif|webp|svg|zip|mp4)$", u, re.I):
            continue
        seen.add(u)
        r, sec, err = fetch(u)
        time.sleep(a.delay)
        if r is None:
            pages.append({"url": u, "status": 0, "error": err, "seconds": sec})
            continue
        if "html" not in r.headers.get("content-type", ""):
            continue
        if r.status_code >= 500:  # transient server errors: retry once before reporting
            time.sleep(2)
            r2, sec2, _ = fetch(u, retry=True)
            if r2 is not None and r2.status_code == 200:
                site["notes"].append(f"{u} returned {r.status_code} once and loaded on retry")
                r, sec = r2, sec2
        if r.status_code != 200:
            pages.append({"url": u, "status": r.status_code, "seconds": sec})
            continue
        p = analyze_page(u, r, sec)
        pages.append(p)
        if len(sm_urls) < 5:  # no useful sitemap: follow internal links
            for l in sorted({norm(x) for x in p["internal_links"] if same_site(x, root_host)}, key=priority):
                if l not in seen:
                    queue.append(l)
        print(f"  [{len(pages):>3}] {r.status_code} {u}")

    full = [p for p in pages if p.get("status") == 200]
    for p in pages:  # fill defaults so every row has every key
        for k, v in {"title": "", "title_len": 0, "noindex": False, "canonical_other": False,
                     "word_count": 0, "tel_links": 0, "phone_numbers": [], "schema_types": [],
                     "trust_signals": [], "services": [], "internal_links": [], "h1": ""}.items():
            p.setdefault(k, v)
    home = full[0] if full else None

    # ---- Step 0: who is this facility, where is it, which markets does it target?
    with open(a.radius) as f:
        radius_cfg = json.load(f)
    raw = [{"url": p["url"], "html": p.get("_html", ""), "text": p.get("_text", ""), "title": p["title"],
            "h1": p["h1"], "services": p["services"]} for p in full]
    profile = build_profile(raw, {"name": a.name, "city": a.city, "old_names": old_names}, radius_cfg)
    with open(os.path.join(outdir, "profile.json"), "w") as f:
        json.dump(profile, f, indent=2)
    with open(os.path.join(outdir, "profile.md"), "w") as f:
        f.write(profile_markdown(profile))
    print(f"  Step 0: {len(profile['locations'])} location(s), {len(profile['markets'])} market(s) targeted. "
          f"See {outdir}/profile.md")
    if a.profile_only:
        for q in profile["questions"]:
            print(f"  ? {q}")
        return
    if not ask_user(profile["questions"], a.yes):
        sys.exit("Stopped after Step 0. Adjust --city / --name / market_radius.json and re-run.")

    key_pages = [p for p in full if is_key_page(p)]

    if a.psi:
        targets = [base] + [p["url"] for p in sorted(key_pages, key=lambda p: priority(p["url"]))
                            if norm(p["url"]) != norm(base)][: a.psi_pages - 1]
        print(f"  PageSpeed Insights (mobile) on {len(targets)} pages...")
        site["psi"] = [pagespeed(u) for u in targets]

    extra = market_findings(profile, {p["url"]: p for p in full}, old_names)

    # site-wide phone inventory, used by the rendered, AI and GBP checks
    site_numbers = {"schema": sorted({t for p in full for t in p.get("schema_tel", [])}),
                    "tel_raw": sorted({t for p in full for t in p.get("tel_targets", [])}),
                    "text": sorted({t for p in full for t in p.get("phone_numbers", [])})}

    if a.render:
        if render_check.available():
            urls = [p["url"] for p in sorted(key_pages, key=lambda p: priority(p["url"]))][: a.render_pages]
            print(f"  rendering {len(urls)} pages in a headless browser...")
            rendered = render_check.render_pages(urls)
            site["rendered"] = rendered
            site_numbers["tel_rendered"] = sorted({t for r in rendered.values() for t in r.get("tel_rendered", [])})
            f = render_check.finding(full, rendered)
            if f:
                extra.append(f)
        else:
            site["notes"].append("Rendered check skipped: install playwright (pip install playwright && playwright install chromium)")

    name = a.name or (home["title"].split("|")[-1].split(" - ")[-1].strip() if home else domain)
    prompts = ai_check.build_prompts(profile, name)
    with open(os.path.join(outdir, "ai_prompts.md"), "w") as f:
        f.write(ai_check.prompts_markdown(prompts, domain))
    answers, ai_errors = [], []
    if a.ai:
        if ai_check.engines_available():
            print(f"  AI-visibility check: {len(prompts)} prompts x {', '.join(ai_check.engines_available())}...")
            answers, ai_errors = ai_check.collect(prompts)
        else:
            site["notes"].append("AI check: no OPENAI_API_KEY / PERPLEXITY_API_KEY; prompts written to ai_prompts.md for manual runs")
    if a.ai_answers:
        with open(a.ai_answers) as f:
            answers += json.load(f)
    if answers:
        rows, summ = ai_check.analyze(answers, name, old_names, domain, site_numbers)
        with open(os.path.join(outdir, "ai_answers.json"), "w") as f:
            json.dump({"answers": answers, "analysis": rows, "summary": summ, "errors": ai_errors}, f, indent=2)
        with open(os.path.join(outdir, "ai_visibility.md"), "w") as f:
            f.write(ai_check.results_markdown(rows, summ))
        extra += ai_check.findings_from(rows, summ, domain)
    site["notes"] += ai_errors[:5]

    if a.gbp:
        city = next((l["city"] for l in profile["locations"] if l.get("city")), a.city)
        try:
            places = gbp_check.lookup(f"{name} {city}".strip())
        except Exception as e:
            places = None
            site["notes"].append(f"GBP lookup failed: {str(e)[:120]}")
        if places is None and a.gbp_listing:
            with open(a.gbp_listing) as f:
                places = [json.load(f)]
        if places is None:
            with open(os.path.join(outdir, "gbp_checklist.md"), "w") as f:
                f.write(gbp_check.CHECKLIST)
            site["notes"].append("GBP: no GOOGLE_PLACES_API_KEY; manual checklist written to gbp_checklist.md")
        elif not places:
            site["notes"].append(f"GBP: no listing found for '{name} {city}'")
        else:
            issues = gbp_check.compare(places[0], name, domain, site_numbers, profile["locations"])
            site["gbp"] = {"listing": places[0], "issues": issues}
            f = gbp_check.finding(places[0], issues)
            if f:
                extra.append(f)

    findings = build_findings(full + [p for p in pages if p["status"] != 200], site, home)
    findings = sorted(findings + [score_extra(f) for f in extra], key=lambda f: -f["score"])
    summary, issues = (None, [])
    if a.summary:
        try:
            summary, issues = ai_summary(findings, domain)
        except Exception as e:
            issues = [f"AI summary failed: {e}"]
    for p in pages:
        for k in ("internal_links", "_html", "_text"):
            p.pop(k, None)
    write_outputs(outdir, domain, pages, findings, site, summary, issues)
    print(f"\nDone. {len(findings)} findings. Open {outdir}/report.md")
    for i, f in enumerate(findings[:5], 1):
        print(f"  {i}. [{f['score']}] {f['title']}")


if __name__ == "__main__":
    main()
