"""
AI-visibility check.

Builds a fixed prompt set from the Step 0 profile (markets x levels of care, plus
branded prompts), sends it to AI assistants that search the web, and analyzes
each answer with rules:

- is the facility mentioned?
- which phone numbers does the answer give, and do they match the site?
- which names does it use (current name, old names)?
- which sources does it cite? (These are the pages to correct first.)

Engines run by API when a key is set:
    OPENAI_API_KEY      ChatGPT model with web search (OpenAI Responses API)
    PERPLEXITY_API_KEY  Perplexity Sonar

Without keys, the same prompts are written to ai_prompts.md. Paste the answers
into ai_answers.json (format below) and re-run with --ai-answers: the analysis is
the same, only the collection is manual.

    [{"engine": "chatgpt", "prompt": "...", "answer": "...", "sources": ["https://..."]}]

Model names are configurable (OPENAI_MODEL, PERPLEXITY_MODEL) because they change.
"""

import json
import os
import re
from urllib.parse import urlparse

import requests

PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})\b")
URL_RE = re.compile(r"https?://[^\s)\]\"'>]+")


def build_prompts(profile, name):
    """Non-branded prompts per market and level of care, plus branded prompts."""
    levels = profile.get("levels_of_care_offered") or ["drug and alcohol rehab"]
    label = {"detox": "medical detox", "residential / inpatient": "residential drug and alcohol rehab",
             "PHP": "partial hospitalization program (PHP) for addiction", "IOP": "intensive outpatient program (IOP)",
             "outpatient": "outpatient addiction treatment", "dual diagnosis": "dual diagnosis treatment",
             "MAT": "medication-assisted treatment"}
    markets = [m["market"] for m in profile.get("markets", []) if m["type"] == "city"][:4]
    for l in profile.get("locations", []):
        if l.get("city") and l["city"] not in markets:
            markets.insert(0, l["city"])
    state = next((l["state"] for l in profile.get("locations", []) if l.get("state")), "")
    # Levels people travel for go to every market; daily-attendance levels only to the
    # location's own city (same rule as market_radius.json).
    travel = [x for x in ("residential / inpatient", "detox", "dual diagnosis") if x in levels]
    daily = [x for x in ("PHP", "IOP", "outpatient") if x in levels]
    loc_cities = {l["city"] for l in profile.get("locations", []) if l.get("city")}
    prompts = []
    for city in markets[:4]:
        where = f"{city}, {state}".strip(", ")
        chosen = travel[:2] + (daily[:1] if city in loc_cities else [])
        for lvl in chosen or [x for x in levels if x in label][:2]:
            prompts.append({"type": "non-branded", "market": city, "level": lvl,
                            "prompt": f"What are the best {label[lvl]} options near {where} that take insurance?"})
    if name:
        prompts += [
            {"type": "branded", "market": "", "level": "", "prompt": f"What is {name}'s phone number and where is it located?"},
            {"type": "branded", "market": "", "level": "", "prompt": f"Does {name} offer on-site medical detox, and what insurance does it accept?"},
            {"type": "branded", "market": "", "level": "", "prompt": f"Is {name} a good rehab? Reviews and accreditation."},
        ]
    return prompts


# ------------------------------------------------------------------ engines

def ask_openai(prompt):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        return None
    r = requests.post("https://api.openai.com/v1/responses", timeout=180,
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                      json={"model": os.environ.get("OPENAI_MODEL", "gpt-4.1"),
                            "tools": [{"type": "web_search"}], "input": prompt})
    r.raise_for_status()
    d = r.json()
    text, sources = [], []
    for item in d.get("output", []):
        for c in item.get("content", []) or []:
            if c.get("type") == "output_text":
                text.append(c.get("text", ""))
                for a in c.get("annotations", []) or []:
                    if a.get("url"):
                        sources.append(a["url"])
    answer = "\n".join(text)
    return {"engine": "chatgpt", "prompt": prompt, "answer": answer,
            "sources": sources or URL_RE.findall(answer)}


def ask_perplexity(prompt):
    key = os.environ.get("PERPLEXITY_API_KEY")
    if not key:
        return None
    r = requests.post("https://api.perplexity.ai/chat/completions", timeout=180,
                      headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                      json={"model": os.environ.get("PERPLEXITY_MODEL", "sonar"),
                            "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    d = r.json()
    answer = d["choices"][0]["message"]["content"]
    sources = d.get("citations") or [s.get("url") for s in d.get("search_results", []) if s.get("url")]
    return {"engine": "perplexity", "prompt": prompt, "answer": answer, "sources": sources or URL_RE.findall(answer)}


def engines_available():
    return [n for n, k in [("chatgpt", "OPENAI_API_KEY"), ("perplexity", "PERPLEXITY_API_KEY")] if os.environ.get(k)]


def collect(prompts):
    answers, errors = [], []
    for p in prompts:
        for fn in (ask_openai, ask_perplexity):
            try:
                a = fn(p["prompt"])
                if a:
                    a.update({k: p[k] for k in ("type", "market", "level")})
                    answers.append(a)
            except Exception as e:  # one failed call should not stop the audit
                errors.append(f"{fn.__name__}: {str(e)[:160]}")
    return answers, errors


# ------------------------------------------------------------------ analysis

def norm_phone(s):
    return re.sub(r"\D", "", s)[-10:]


def analyze(answers, name, old_names, domain, site_numbers):
    """
    site_numbers: {"schema": [...], "tel_raw": [...], "tel_rendered": [...], "text": [...]}
    Returns per-answer rows and a summary.
    """
    name_l = (name or "").lower()
    core = name_l.split(" recovery")[0].split(" treatment")[0].strip() if name_l else ""
    rows = []
    for a in answers:
        text = a.get("answer", "")
        low = text.lower()
        mentioned = bool(core and core in low) or (domain and domain in low)
        # Only numbers given right after the facility's name count as "its" number;
        # an answer lists other facilities' numbers too.
        phones = set()
        if core:
            for m in re.finditer(re.escape(core), low):
                chunk = text[m.start():m.start() + 250]
                chunk = re.split(r"\n\s*\n\s*\d+\.|\s\d{1,2}\.\s+[A-Z]", chunk)[0]  # stop at the next listed facility
                phones |= {"".join(x) for x in PHONE_RE.findall(chunk)}
        phones = sorted(phones)
        olds = [o for o in old_names if o and o.lower() in low]
        src_domains = sorted({urlparse(u).netloc.lower().removeprefix("www.") for u in a.get("sources", []) if u})
        phone_match = {}
        for ph in phones:
            where = [k for k, v in site_numbers.items() if ph in v]
            phone_match[ph] = where or ["not on the site"]
        rows.append({"engine": a.get("engine"), "type": a.get("type", ""), "market": a.get("market", ""),
                     "level": a.get("level", ""), "prompt": a.get("prompt"), "mentioned": mentioned,
                     "phones": phone_match, "old_names_used": olds, "cited_domains": src_domains,
                     "_tracked": list(site_numbers.get("tel_rendered", []))})
    nb = [r for r in rows if r["type"] == "non-branded"]
    # "Cited instead" = sources in non-branded answers that left the facility out,
    # minus the facility's own site.
    cited = {}
    for r in rows:
        if r["type"] != "non-branded" or r["mentioned"]:
            continue
        for d in r["cited_domains"]:
            if domain and domain in d:
                continue
            cited[d] = cited.get(d, 0) + 1
    summary = {
        "answers": len(rows),
        "non_branded": len(nb),
        "non_branded_mentioned": sum(r["mentioned"] for r in nb),
        "most_cited_domains": sorted(cited.items(), key=lambda kv: -kv[1])[:10],
        "answers_with_old_name": sum(bool(r["old_names_used"]) for r in rows),
        "phones_given": sorted({p for r in rows for p in r["phones"]}),
    }
    return rows, summary


def findings_from(rows, summary, domain):
    """Findings in the same shape audit.py uses."""
    F = []
    if summary["non_branded"]:
        missing = summary["non_branded"] - summary["non_branded_mentioned"]
        if missing:
            F.append(dict(
                id="ai_not_mentioned", title="Not mentioned in AI answers to non-branded treatment searches",
                category="AI visibility", impact=5, affected=missing, of=summary["non_branded"], blocker=False,
                evidence=[f'{r["engine"]}: "{r["prompt"]}"' for r in rows if r["type"] == "non-branded" and not r["mentioned"]][:6]
                + [f"Most cited sources instead: {', '.join(d for d, _ in summary['most_cited_domains'][:6])}"],
                why_it_costs_admissions="Families increasingly ask AI assistants for a shortlist. If the facility is not in it, those families call someone else.",
                fix="Make the facility's facts consistent where AI reads them: name, address, phone and services on the site (schema on program pages) and on the sources the answers cite, starting with the most cited ones.",
            ))
    # A number is "wrong" if it isn't on the site, or (when the rendered check ran)
    # if it isn't the number visitors actually tap.
    tracked = set(rows and rows[0].get("_tracked", []) or [])
    wrong = [(r, ph, where) for r in rows for ph, where in r["phones"].items() if r["mentioned"]
             and ("not on the site" in where or (tracked and ph not in tracked))]
    if wrong:
        F.append(dict(
            id="ai_wrong_phone", title="AI answers give a phone number that isn't the tracked one",
            category="AI visibility", impact=4, affected=len({w[1] for w in wrong}), of=len(summary["phones_given"]) or 1,
            blocker=False,
            evidence=[f'{r["engine"]} gives {ph} (on the site as: {", ".join(where)})' for r, ph, where in wrong][:6],
            why_it_costs_admissions="Calls from AI answers reach a number that is not attributed to any channel, or to an outdated line, so AI-driven admissions are invisible or lost.",
            fix="Use one main number in schema and directories; give AI-referred visitors their own tracking number to measure those calls.",
        ))
    if summary["answers_with_old_name"]:
        F.append(dict(
            id="ai_old_name", title="AI answers still use an old facility name",
            category="AI visibility", impact=3, affected=summary["answers_with_old_name"], of=summary["answers"], blocker=False,
            evidence=[f'{r["engine"]}: {", ".join(r["old_names_used"])} in "{r["prompt"]}"' for r in rows if r["old_names_used"]][:6],
            why_it_costs_admissions="An old name splits the facility's identity, so AI is less confident recommending it.",
            fix="Update the name on the cited sources and directories; add the old name to schema as alternateName.",
        ))
    # Few answers = weak evidence. Below MIN_ANSWERS the finding is kept but marked
    # as a small sample and its impact is scaled down, so one prompt can't top the ranking.
    MIN_ANSWERS = 6
    n = summary["answers"]
    if n < MIN_ANSWERS:
        for f in F:
            f["impact"] = round(f["impact"] * n / MIN_ANSWERS, 1)
            f["title"] += f" (small sample: {n} answer{'s' if n != 1 else ''})"
    return F


def prompts_markdown(prompts, domain):
    L = [f"# AI-visibility prompts for {domain}", "",
         "Generated from the Step 0 profile. With OPENAI_API_KEY / PERPLEXITY_API_KEY set, the audit runs them "
         "automatically. Without keys, run them by hand, paste the answers into ai_answers.json and re-run with "
         "--ai-answers ai_answers.json: the analysis is the same.", "",
         "| Type | Market | Level of care | Prompt |", "|---|---|---|---|"]
    for p in prompts:
        L.append(f"| {p['type']} | {p['market']} | {p['level']} | {p['prompt']} |")
    return "\n".join(L) + "\n"


def results_markdown(rows, summary):
    L = ["## AI answers, analyzed", "",
         f"Answers analyzed: {summary['answers']}. Non-branded answers that mention the facility: "
         f"{summary['non_branded_mentioned']} of {summary['non_branded']}.", "",
         "| Engine | Prompt | Mentioned | Phones given | Old name | Cited domains |", "|---|---|---|---|---|---|"]
    for r in rows:
        phones = "; ".join(f"{p} ({', '.join(w)})" for p, w in r["phones"].items()) or "-"
        L.append(f"| {r['engine']} | {r['prompt']} | {'yes' if r['mentioned'] else 'no'} | {phones} | "
                 f"{', '.join(r['old_names_used']) or '-'} | {', '.join(r['cited_domains'][:5]) or '-'} |")
    return "\n".join(L) + "\n"
