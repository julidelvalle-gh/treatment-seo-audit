---
name: treatment-seo-audit
description: Audit a U.S. addiction or mental health treatment center website and rank its top SEO problems by cost in calls and admissions, including AI-answer visibility. Use when asked to audit a treatment center, rehab or behavioral health site.
---

# Treatment center SEO audit

You run `audit.py` in this repo and turn its output into a ranked, verified list of problems. The script decides what is a problem and how it ranks; you run it, ask the user what only they can answer, verify, and write.

## Business rules (apply them when you interpret results)

- **Location is not market.** A facility has physical locations (addresses). It can also target other cities and states. A single-site facility with Austin and San Antonio pages does not have locations there; those are markets of the one site.
- **People travel for residential care and detox, not for daily programs.** PHP, IOP and outpatient need a commute and convert locally. Reach per level of care is in `market_radius.json`: assumptions, editable with the facility's aggregated data (GA4 geography of converting visits, call-tracking caller regions, admissions team input). Never ask for or use patient records.
- **What matters is admissions.** A phone path that breaks attribution or connects to a dead line outranks a title tag.
- **Evidence vs hypothesis.** State as fact only what the outputs show. Everything else is labeled "hypothesis" or goes under "check first".

## Steps

1. **Collect input.** Ask for the site URL. Ask, but don't require: the facility's current name, the city the user believes it's in, and former names. Missing input is fine; Step 0 fills gaps.
2. **Step 0.** Run `python audit.py <url> --name ... --city ... --old-names ... --profile-only`. Read `output/<domain>/profile.md`.
3. **Ask before auditing.** If profile.md lists questions (several addresses, a city that isn't where the address is, markets without a location), ask the user each one in plain words, for example: "There's one location in Spring Branch, but the site targets Austin, San Antonio and Texas. Should I audit those as markets of that location?" Also ask whether the market-reach assumptions fit this client. Update `market_radius.json` if they correct it.
4. **Full audit.** Run with `--yes --psi --render --ai --gbp` (plus `--cache output/cache` to make re-runs cheap). Use the API keys that are set; for checks without a key, tell the user which manual file was written (`ai_prompts.md`, `gbp_checklist.md`) and offer to analyze answers they paste, with `--ai-answers`.
5. **Verify before you rank.** For each of the top findings, open at least one evidence URL (browser or rendered check) and confirm it. In particular:
   - Raw HTML vs rendered: phone numbers can be swapped by scripts. Trust the rendered check over the raw one.
   - A "broken page" must still fail after a retry.
   - A schema check that passes may only mean the markup exists, not that it's correct (address, phone, type).
   - AI-visibility findings from fewer than 6 answers are a sample. Say how many prompts and which engines; say which engines were not tested.
   - Don't turn "a number isn't tracked on this page" into "calls are lost". That needs the number to be dead or unanswered: put it under "check first".
   Drop or downgrade any finding you can't confirm, and say so.
6. **Write the top 5.** Rank by cost in calls and admissions. At least one must be about AI answers. For each: the problem in one line, the evidence (counts and URLs from the outputs only), why it costs admissions, the fix, and whether it's a **quick fix** or a **project**. Then a short "check first" list (what needs client data or access) and "not tested".
7. **Never invent numbers.** Every number you write must be in the outputs. If you summarize with `--summary`, read the verification flags it prints and remove anything flagged.

## Outputs to read

`profile.md`, `report.md`, `ai_visibility.md`, `findings.json`, `pages.csv` (raw signals per page, to double-check anything).
