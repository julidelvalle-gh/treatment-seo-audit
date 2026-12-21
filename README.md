# treatment-seo-audit

A small, repeatable SEO audit for U.S. addiction and mental health treatment center websites. It finds the problems most likely to cost a facility **calls and admissions**, not just traffic, including how ready the site is to show up in AI answers (ChatGPT, Perplexity, Google AI Overviews).

Built with Claude as the AI coding assistant. Run it on any treatment center site tomorrow by changing the URL.

## Run it

```bash
pip install -r requirements.txt
python audit.py https://www.example-recovery.com --max-pages 40 --psi
```

Results go to `output/<domain>/`:

| File | What it is |
|---|---|
| `report.md` | Findings ranked by likely impact on admissions, with evidence and a fix for each |
| `findings.json` | Same findings, machine-readable |
| `pages.csv` | One row per crawled page with the raw signals (to double-check any finding) |
| `ai_prompts.md` | Prompts to test AI visibility by hand in ChatGPT, Perplexity and Google |

Options:

- `--max-pages N`: pages to crawl (default 40). Program, insurance, admissions, contact and location pages are crawled first.
- `--psi`: adds Google PageSpeed Insights (mobile) for the homepage. Free API; it can rate-limit, and the audit keeps going if it does.
- `--summary`: asks Claude for a short owner-facing summary (needs `ANTHROPIC_API_KEY`). The script then checks every URL and number in the summary against the real findings and flags anything it can't verify.
- `--delay S`: seconds between requests (default 0.5) to stay polite.
- `--cache DIR`: saves every fetched page and reuses it on the next run, so you can re-run the analysis without hitting the site again.

## How it works

1. **Discover pages:** reads the sitemap(s) from `robots.txt`, or follows internal links if there's no sitemap. It prioritizes the pages that drive admissions.
2. **Check each page (rule-based, no AI):** indexability (noindex, canonical), click-to-call `tel:` links and phone numbers, call-tracking tools loaded (CallRail, CallTrackingMetrics, Invoca…), schema phone vs clickable phone, insurance/verification CTA, schema (MedicalBusiness/LocalBusiness, FAQPage, telephone, address), medical reviewer, accreditation (Joint Commission, CARF, LegitScript) and how many key pages show it, facility schema on program pages (not only the homepage), levels of care covered, titles, H1s, word count.
3. **Check the site:** AI crawlers blocked in `robots.txt` (GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, PerplexityBot, Google-Extended…), `llms.txt`, HTTPS redirect and optional mobile speed.
4. **Rank:** `score = impact on calls/admissions (1–5) × share of key pages affected`. Blockers (a program page out of Google, AI crawlers shut out) keep a high score even when they hit one page.

The checks are deterministic on purpose: the AI is optional and only used to summarize, and its output is verified against the data.

## Limits (be careful with these)

- Reads raw HTML only. Content rendered by JavaScript (some chat widgets, phone numbers swapped by call-tracking scripts) can be missed. Example from the first real run: the raw HTML showed one number on every page, while the browser showed three. Check flagged pages in a browser before reporting them.
- One request can fail temporarily (a 502 that loads on retry). Re-check any "broken page" before reporting it.
- Download times are measured from wherever you run it; use PageSpeed Insights or Search Console Core Web Vitals for real user speed.
- Text matching (insurance, accreditation, medical review) can miss unusual wording or catch it out of context.
- Can't see private data: Search Console, call tracking, Google Business Profile, real rankings and real AI citations. Use `ai_prompts.md` for a manual AI check.
- Public information only. It doesn't submit forms or contact anyone.
