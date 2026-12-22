"""
Step 0: build a profile of the facility before auditing.

It separates two things that are easy to confuse on treatment center sites:

- LOCATIONS: where the facility physically is (addresses in schema or in the page).
- MARKETS: the cities and states the site targets in titles, H1s and URLs.

A single-site facility that targets other cities is normal for residential care
(people travel for it), but each market page needs its own content, and daily-
attendance programs (outpatient, IOP, PHP) don't travel as far. The profile also
lists the levels of care the site offers, and which market pages promote which.

Everything here is rule-based. The profile ends with "questions": mismatches
between what the user said and what the site shows. The skill asks them before
running the full audit.
"""

import json
import re
from collections import defaultdict
from urllib.parse import urlparse

from bs4 import BeautifulSoup

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
STATE_NAMES = {v.lower(): v for v in US_STATES.values()}

# Words that follow "in"/"near" in titles but are not places.
NOT_PLACES = {"recovery", "treatment", "rehab", "detox", "care", "addiction", "the", "a", "our",
              "your", "mental", "health", "residential", "inpatient", "outpatient", "texas hill",
              "network", "person", "network insurance", "crisis", "recovery center"}

# Levels of care that need daily attendance travel less far than residential.
DAILY_LEVELS = {"PHP", "IOP", "outpatient"}

ADDRESS_RE = re.compile(
    r"\d{2,6}\s+[A-Z0-9][\w .'-]{2,40}?,\s*([A-Z][a-zA-Z .'-]{2,30}),\s*(" +
    "|".join(US_STATES) + r"|" + "|".join(US_STATES.values()) + r")\.?\s+(\d{5})")
NEAR_RE = re.compile(r"\b(?:in|near|serving|around)\s+((?:[A-Z][a-z]+)(?:\s[A-Z][a-z]+){0,2})")


def schema_addresses(html):
    """PostalAddress blocks from JSON-LD."""
    out = []
    soup = BeautifulSoup(html, "html.parser")

    def walk(node):
        if isinstance(node, dict):
            t = node.get("@type")
            if t == "PostalAddress" or (isinstance(t, list) and "PostalAddress" in t):
                out.append({k: node.get(k, "") for k in
                            ("streetAddress", "addressLocality", "addressRegion", "postalCode")})
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(tag.string or tag.get_text() or "{}"))
        except (json.JSONDecodeError, TypeError):
            pass
    return out


def text_addresses(text):
    return [{"city": m.group(1).strip(), "state": m.group(2), "zip": m.group(3)}
            for m in ADDRESS_RE.finditer(text)]


def places_in(s):
    """Cities/states named after 'in', 'near', 'serving' in a title or H1."""
    found = set()
    for m in NEAR_RE.finditer(s or ""):
        cand = m.group(1).strip()
        if cand.lower() in NOT_PLACES or cand.split()[0].lower() in NOT_PLACES:
            continue
        found.add(cand)
    for name in STATE_NAMES.values():
        if re.search(rf"\b{name}\b", s or "", re.I):
            found.add(name)
    return found


def slug_places(url, known):
    """City/state names that appear in the URL slug, matched against names found elsewhere."""
    slug = urlparse(url).path.lower().replace("_", "-")
    hits = set()
    for name in known:
        token = name.lower().replace(" ", "-")
        if re.search(rf"(^|[-/]){re.escape(token)}($|[-/])", slug):
            hits.add(name)
    return hits


def shingles(text, k=5):
    w = re.findall(r"[a-z0-9']+", text.lower())
    return {" ".join(w[i:i + k]) for i in range(max(0, len(w) - k + 1))}


def similarity(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def build_profile(pages_raw, user_input, radius_cfg):
    """
    pages_raw: list of dicts {url, html, text, title, h1, services}
    user_input: {"name", "city", "state", "old_names"} as given by the user (any may be empty)
    radius_cfg: dict from market_radius.json
    """
    locations, seen = [], set()
    for p in pages_raw:
        for a in schema_addresses(p["html"]):
            key = (a["streetAddress"].lower(), a["postalCode"])
            if a["streetAddress"] and key not in seen:
                seen.add(key)
                locations.append({"source": "schema", "url": p["url"],
                                  "address": a["streetAddress"], "city": a["addressLocality"],
                                  "state": a["addressRegion"], "zip": a["postalCode"]})
        for a in text_addresses(p["text"]):
            key = ("text", a["city"].lower(), a["zip"])
            if key not in seen and not any(l["zip"] == a["zip"] for l in locations):
                seen.add(key)
                locations.append({"source": "page text", "url": p["url"], "address": "",
                                  "city": a["city"], "state": a["state"], "zip": a["zip"]})

    loc_cities = {l["city"].lower() for l in locations if l["city"]}

    # Markets: places named after "in"/"near" in titles/H1s. Regex candidates are
    # noisy ("in Safe Hands", "Austin Locals Can"), so: trim a candidate to a shorter
    # candidate it starts with, and keep a city only if 2+ pages name it (states
    # always count). Then add pages whose URL slug names a kept market.
    raw_places = defaultdict(set)
    for p in pages_raw:
        for place in places_in(p["title"]) | places_in(p["h1"]):
            raw_places[place].add(p["url"])
    def trim(c):
        words = c.split()
        for n in range(1, len(words)):
            if " ".join(words[:n]) in raw_places:
                return " ".join(words[:n])
        return c
    title_places = defaultdict(set)
    for c, urls in raw_places.items():
        title_places[trim(c)] |= urls
    known = {c for c, urls in title_places.items() if len(urls) >= 2 or c in STATE_NAMES.values()}
    market_pages = defaultdict(list)
    for p in pages_raw:
        named = {trim(c) for c in places_in(p["title"]) | places_in(p["h1"])} & known
        for place in named | slug_places(p["url"], known):
            market_pages[place].append(p)

    markets = []
    for place, plist in sorted(market_pages.items(), key=lambda kv: -len(kv[1])):
        is_state = place in STATE_NAMES.values()
        if is_state:
            ab = [k for k, v in US_STATES.items() if v == place]
            has_location = any(l["state"] in (place, *ab) for l in locations)
        else:
            has_location = place.lower() in loc_cities
        levels = sorted({s for p in plist for s in p["services"]})
        markets.append({
            "market": place,
            "type": "state" if is_state else "city",
            "has_physical_location": has_location,
            "pages": [p["url"] for p in plist][:15],
            "page_count": len(plist),
            "levels_of_care_on_these_pages": levels,
            "daily_levels_promoted": sorted(set(levels) & DAILY_LEVELS),
        })

    # Near-duplicate pages within each city market (doorway-page risk).
    dupes = []
    sh = {p["url"]: shingles(p["text"]) for p in pages_raw}
    for m in markets:
        urls = [u for u in m["pages"] if u in sh]
        for i in range(len(urls)):
            for j in range(i + 1, len(urls)):
                s = similarity(sh[urls[i]], sh[urls[j]])
                if s >= 0.35:
                    dupes.append({"market": m["market"], "a": urls[i], "b": urls[j],
                                  "shared_5word_phrases": round(s, 2)})
    # Pages that target different markets but share most of their text.
    city_pages = [(m["market"], u) for m in markets if m["type"] == "city" for u in m["pages"] if u in sh]
    for i in range(len(city_pages)):
        for j in range(i + 1, len(city_pages)):
            (ma, ua), (mb, ub) = city_pages[i], city_pages[j]
            if ma != mb and ua != ub:
                s = similarity(sh[ua], sh[ub])
                if s >= 0.35:
                    dupes.append({"market": f"{ma} vs {mb}", "a": ua, "b": ub,
                                  "shared_5word_phrases": round(s, 2)})

    levels_offered = sorted({s for p in pages_raw for s in p["services"]})

    # Questions for the user: mismatches between what they said and what the site shows.
    questions = []
    uc = (user_input.get("city") or "").strip()
    if len(locations) > 1:
        questions.append(f"I found {len(locations)} physical addresses. Audit all locations, or only one?")
    if uc and uc.lower() not in loc_cities and locations:
        questions.append(
            f"You said {uc}, but the address I found is in {', '.join(sorted({l['city'] for l in locations}))}. "
            f"Should I treat {uc} as a target market of that location?")
    far = [m["market"] for m in markets if m["type"] == "city" and not m["has_physical_location"]
           and (not uc or m["market"].lower() != uc.lower())]
    if far:
        questions.append(
            "The site targets cities without a physical location: " + ", ".join(far) +
            ". Audit them as markets of the facility (recommended for residential care), or leave them out?")
    if not locations:
        questions.append("I found no address in schema or page text. What is the facility's address?")

    return {
        "user_input": user_input,
        "locations": locations,
        "markets": markets,
        "levels_of_care_offered": levels_offered,
        "market_radius_assumptions": radius_cfg,
        "near_duplicate_pages": sorted(dupes, key=lambda d: -d["shared_5word_phrases"])[:20],
        "questions": questions,
    }


def profile_markdown(profile):
    L = ["# Step 0: facility profile", "",
         "Check this before the full audit. Locations come from addresses; markets come from the cities and "
         "states the site targets in titles, H1s and URLs.", "", "## Locations (physical addresses)", ""]
    if profile["locations"]:
        for l in profile["locations"]:
            L.append(f"- {l['address']} {l['city']}, {l['state']} {l['zip']} (from {l['source']}, {l['url']})")
    else:
        L.append("- None found")
    L += ["", "## Markets the site targets", "", "| Market | Type | Physical location there | Pages | Levels of care on those pages |",
          "|---|---|---|---|---|"]
    for m in profile["markets"]:
        L.append(f"| {m['market']} | {m['type']} | {'yes' if m['has_physical_location'] else 'no'} | "
                 f"{m['page_count']} | {', '.join(m['levels_of_care_on_these_pages']) or '-'} |")
    L += ["", f"Levels of care offered on the site: {', '.join(profile['levels_of_care_offered']) or 'none detected'}", "",
          "## Market reach by level of care (editable assumptions)", ""]
    for lvl, cfg in profile["market_radius_assumptions"].get("levels", {}).items():
        L.append(f"- **{lvl}**: {cfg['reach']}. {cfg['basis']}")
    if profile["near_duplicate_pages"]:
        L += ["", "## Pages that share most of their text (doorway-page risk, verify by hand)", ""]
        for d in profile["near_duplicate_pages"]:
            L.append(f"- {d['market']}: {d['a']} and {d['b']} share {int(d['shared_5word_phrases']*100)}% of 5-word phrases")
    L += ["", "## Questions before the full audit", ""]
    L += [f"- {q}" for q in profile["questions"]] or ["- None"]
    return "\n".join(L) + "\n"
