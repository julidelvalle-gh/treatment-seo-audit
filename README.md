# treatment-seo-audit

A repeatable SEO audit for U.S. addiction and mental health treatment center websites. It finds the problems most likely to cost a facility **calls and admissions**, not just traffic, including whether the facility shows up, with the right name and phone number, in AI answers (ChatGPT, Perplexity).

Built with Claude Code as the AI coding assistant. It comes with a Claude Code skill, so the audit runs as a guided workflow: it profiles the facility first, asks when the site doesn't match what you told it, then audits. Run it on any treatment center site tomorrow by changing the URL.

## Run it

**With Claude Code (recommended):** open the repo and ask, for example, "audit rippleranch.com". The skill in `.claude/skills/treatment-seo-audit/` runs Step 0, asks you to confirm locations and markets, runs the full audit and checks the findings before ranking them.

**From the command line:**

```bash
pip install -r requirements.txt
playwright install chromium          # only for --render

# Step 0 only: who is the facility, where is it, which markets does it target?
python audit.py https://www.example-recovery.com --name "Example Recovery" --city "San Antonio" --profile-only

# Full audit
python audit.py https://www.example-recovery.com --name "Example Recovery" --city "San Antonio" \
  --old-names "Example Recovery at Austin" --psi --render --ai --gbp
```

API keys (all optional; each check falls back to a manual version without its key):

| Variable | Used for |
|---|---|
| `OPENAI_API_KEY`, `PERPLEXITY_API_KEY` | AI-visibility check (assistants with web search) |
| `GOOGLE_PLACES_API_KEY` | Google Business Profile check |
| `PAGESPEED_API_KEY` | PageSpeed Insights without the shared free quota |
| `ANTHROPIC_API_KEY` | Optional owner-facing summary (`--summary`) |

In production, all of these run by API on every client, on a schedule. The manual fallbacks exist so anyone can run the audit with free tools only.

Results go to `output/<domain>/`:

| File | What it is |
|---|---|
| `profile.md` / `profile.json` | Step 0: locations, targeted markets, levels of care, near-duplicate market pages, questions |
| `report.md` | Findings ranked by likely impact on admissions, with evidence and a fix for each |
| `findings.json` | Same findings, machine-readable |
| `pages.csv` | One row per crawled page with the raw signals (to double-check any finding) |
| `ai_prompts.md` | The AI-visibility prompts, generated from Step 0 |
| `ai_visibility.md` / `ai_answers.json` | Each AI answer, analyzed: mentioned or not, phone given, old names, cited sources |
| `gbp_checklist.md` | Manual Google Business Profile checklist (only when there's no API key) |

## How it works

1. **Discover pages.** Plain HTTP requests (Python `requests`, no browser): the sitemap(s) first, internal links if there's no sitemap. Pages that drive admissions (programs, insurance, admissions, contact, locations) go first. A page that returns a 5xx error is retried once before it is reported as broken.
2. **Step 0: profile the facility (rule-based).** Separates **locations** (physical addresses, from schema and page text) from **markets** (cities and states the site targets in titles, H1s and URLs), detects the levels of care offered and which market pages promote which, and flags market pages that are near-copies of each other. If the site doesn't match what you said (a different city, several addresses, cities targeted without a location), it asks before going on.
3. **Market reach by level of care** (`market_radius.json`, editable). People travel for detox and residential care; PHP, IOP and outpatient need a daily commute. These are assumptions with their sources, meant to be replaced with the facility's own aggregated data (GA4 geography of converting visits, call-tracking caller regions, admissions team input). Never patient records.
4. **Check each page (rule-based).** Indexability, click-to-call links and phone numbers, call-tracking tools loaded (CallRail, CallTrackingMetrics, Invoca…), schema phone vs clickable phone, insurance CTA, schema (MedicalBusiness, FAQPage, telephone, address), medical reviewer, accreditation (Joint Commission, CARF, LegitScript) and how many key pages show it, titles, H1s, word count.
5. **Rendered phone check** (`--render`). Opens key pages in a headless browser (Playwright, mobile viewport) and compares the tap-to-call number in the raw HTML with the one visitors get after call-tracking scripts run, plus numbers hard-coded in the text that no script replaces.
6. **AI visibility** (`--ai`). Prompts are built from Step 0 (each market × level of care, plus branded prompts), sent to assistants that search the web, and every answer is analyzed with rules: is the facility mentioned, which phone number and name does it give, which sources does it cite. Without keys, run `ai_prompts.md` by hand and pass the answers with `--ai-answers`; the analysis is the same. Fewer than 6 answers are marked as a small sample and weigh less.
7. **Google Business Profile** (`--gbp`). Compares the public listing's name, address, phone and website with the site.
8. **Speed** (`--psi`). PageSpeed Insights on the homepage and key pages, mobile: lab score and, when Google has enough traffic, real-user data (Chrome UX Report).
9. **Rank.** `score = impact on calls/admissions (1–5) × share of pages affected`. Blockers keep a high score even when they hit one page.

Design principle: **rules decide the ranking; AI only summarizes, and every URL and number it writes is checked against the data.** The AI-visibility check uses AI answers as the thing being measured, never as the judge.

## Limits

- Text matching (insurance, accreditation, medical review, levels of care, city names) can miss unusual wording or catch it out of context. Step 0 is a starting point to confirm, not a verdict.
- AI answers change from one run to the next and by location; a few prompts are a sample, not a measurement. Track them over time.
- The rendered check finds which numbers are shown, not whether they ring or where the calls go. Check that every number still works before calling it "lost calls".
- Without PageSpeed, download times are measured from wherever the audit runs.
- Can't see private data: Search Console, call tracking by landing page, admissions, Google Business Profile insights.
- Public information only. It doesn't submit forms or contact anyone.
