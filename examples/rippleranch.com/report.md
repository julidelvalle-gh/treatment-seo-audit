# SEO audit: rippleranch.com

Pages crawled: 60 (60 OK). Key pages (programs, insurance, admissions, contact, locations, home): 60.

Ranking = impact on calls/admissions (1-5) x share of key pages affected. Checks are rule-based on public HTML; verify each finding by hand before acting.

## Site-level signals

- robots.txt found: True; AI crawlers fully blocked: none
- Sitemaps read: 5; URLs in sitemaps: 425
- llms.txt present: False
- HTTPS redirect from http://: True

## Findings, ranked

### 1. Two call-tracking tools running at the same time  (score 4.0, impact 4/5, 2/2 affected, Conversion)

**Why it costs admissions:** Two tools swapping numbers on the same page can show the wrong number or split credit, so you can't tell which pages and channels produce admissions.

**Fix:** Keep one call-tracking tool, remove the other script, and re-test number swapping on mobile.

**Evidence:**

- Scripts found: CallRail, CallTrackingMetrics

### 2. Not mentioned in AI answers to non-branded treatment searches  (score 4.0, impact 5/5, 4/6 affected, AI visibility)

**Why it costs admissions:** Families increasingly ask AI assistants for a shortlist. If the facility is not in it, those families call someone else.

**Fix:** Make the facility's facts consistent where AI reads them: name, address, phone and services on the site (schema on program pages) and on the sources the answers cite, starting with the most cited ones.

**Evidence:**

- chatgpt (logged out, run from Buenos Aires, Dec 22 2026): "What are the best residential drug and alcohol rehab options near San Antonio, TX that take insurance?"
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026): "What are the best medical detox options near San Antonio, TX that take insurance?"
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026): "What are the best residential drug and alcohol rehab options near Austin, TX that take insurance?"
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026): "What are the best medical detox options near Austin, TX that take insurance?"
- Most cited sources instead: rippleranch.com, alamobh.com, cenikor.org, lifetimerecoverytx.org, newchoicestc.com, sanantoniorecoverycenter.com

### 3. AI answers give a phone number that isn't the tracked one  (score 4.0, impact 4/5, 2/2 affected, AI visibility)

**Why it costs admissions:** Calls from AI answers reach a number that is not attributed to any channel, or to an outdated line, so AI-driven admissions are invisible or lost.

**Fix:** Use one main number in schema and directories; give AI-referred visitors their own tracking number to measure those calls.

**Evidence:**

- chatgpt (logged out, run from Buenos Aires, Dec 22 2026) gives 8303338130 (on the site as: not on the site)
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026) gives 8303338130 (on the site as: not on the site)
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026) gives 8303338130 (on the site as: not on the site)
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026) gives 8304944717 (on the site as: schema, tel_raw, text)
- chatgpt (logged out, run from Buenos Aires, Dec 22 2026) gives 8304944717 (on the site as: schema, tel_raw, text)

### 4. Many different phone numbers across the site  (score 3.0, impact 3/5, 3/3 affected, Conversion)

**Why it costs admissions:** Several numbers can be fine with call tracking, but they hurt NAP consistency for local rankings if the main number on the site and on Google Business Profile don't match.

**Fix:** Confirm which numbers are tracking lines; keep one canonical number in schema, footer and GBP.

**Evidence:**

- 8304944717 (on 60 pages)
- 8303023490 (on 1 pages)
- 8303023591 (on 1 pages)

### 5. Clinical pages show no named medical reviewer  (score 2.91, impact 3/5, 57/60 affected, AI visibility)

**Why it costs admissions:** Treatment content is YMYL. Google and AI systems favor pages with visible clinical expertise; families trust them more too.

**Fix:** Add 'Medically reviewed by [name, credentials]' with a bio page, and Person schema.

**Evidence:**

- 42 of these say "reviewed by the clinical team", with no name or credentials
- https://rippleranch.com
- https://rippleranch.com/residential-treatment-vs-inpatient
- https://rippleranch.com/outpatient-vs-inpatient-rehab
- https://rippleranch.com/mental-health-inpatient-treatment
- https://rippleranch.com/inpatient-drug-rehab-texas
- https://rippleranch.com/inpatient-alcohol-rehab-near-me
- https://rippleranch.com/types-of-residential-treatment-programs
- https://rippleranch.com/inpatient-drug-rehab-texas-hill-country

### 6. Accreditation shown on very few key pages  (score 2.7, impact 3/5, 50/60 affected, Trust)

**Why it costs admissions:** Families often land directly on a program page from Google or an AI answer. If accreditation isn't visible there, they don't see the main trust signal before deciding to call.

**Fix:** Show accreditation badges (and LegitScript) sitewide, near the phone number.

**Evidence:**

- Shown on: https://rippleranch.com, https://rippleranch.com/inpatient-drug-rehab-texas-hill-country, https://rippleranch.com/women-s-inpatient-rehab, https://rippleranch.com/holistic-alcohol-detox

### 7. Visitors get more than one number to call on the same page (rendered check)  (score 2.6, impact 5/5, 4/20 affected, Conversion)

**Why it costs admissions:** Two numbers on one page usually means two tracking setups competing, so calls are credited to the wrong source or not at all, and you can't tell which pages bring admissions.

**Fix:** Keep one call-tracking tool; make every phone element swappable by it; keep one main number in schema and directories. Then test on mobile.

**Evidence:**

- https://rippleranch.com/residential-treatment-vs-inpatient: tap-to-call numbers after scripts run: 8302560732, 8303023490
- https://rippleranch.com/types-of-residential-treatment-programs: tap-to-call numbers after scripts run: 8302560732, 8303023490
- https://rippleranch.com/medical-detox-vs-rehab: tap-to-call numbers after scripts run: 8302560732, 8303023490
- https://rippleranch.com/acute-residential-treatment: tap-to-call numbers after scripts run: 8302560732, 8303023490
- Context (expected with call tracking): swaps seen 8303023490 -> 8302560732, 8304944717 -> 8302560732

### 8. Google Business Profile doesn't match the site  (score 2.08, impact 4/5, 1/5 affected, Local)

**Why it costs admissions:** The listing drives local-pack calls and is a source AI answers read. Mismatched name, phone or address splits the facility's identity.

**Fix:** Align the listing's name, phone, address and website with the site; use the main number on the listing and track calls with a UTM on the website link.

**Evidence:**

- Listing phone 8303338130 does not appear anywhere on the site
- Rating 4.5 from 189 reviews

### 9. Daily-attendance programs promoted in cities without a location (check reach)  (score 2.0, impact 2/5, 2/2 affected, Local)

**Why it costs admissions:** Assumption (editable in market_radius.json): PHP, IOP and outpatient need a daily commute, so they convert locally. Residential and detox can draw from farther away.

**Fix:** Lead market pages for distant cities with the levels of care people travel for; confirm with where admitted patients actually come from (aggregated data).

**Evidence:**

- Austin: pages mention IOP, PHP, outpatient (9 pages)
- San Antonio: pages mention IOP, PHP, outpatient (6 pages)

### 10. Medical/facility schema only on the homepage  (score 1.98, impact 2/5, 59/60 affected, AI visibility)

**Why it costs admissions:** Program pages are the ones that rank for 'detox Texas' or 'PTSD treatment San Antonio'. Without medical schema they read as generic articles to search engines and AI.

**Fix:** Add MedicalBusiness as provider plus MedicalTherapy/MedicalWebPage schema on each program page.

**Evidence:**

- https://rippleranch.com/residential-treatment-vs-inpatient
- https://rippleranch.com/outpatient-vs-inpatient-rehab
- https://rippleranch.com/mental-health-inpatient-treatment
- https://rippleranch.com/inpatient-drug-rehab-texas
- https://rippleranch.com/inpatient-alcohol-rehab-near-me
- https://rippleranch.com/types-of-residential-treatment-programs

### 11. Slow server responses on key pages (>3s)  (score 0.92, impact 2/5, 6/60 affected, Speed)

**Why it costs admissions:** Slow first byte delays everything else on mobile.

**Fix:** Check hosting/caching; run PageSpeed Insights to confirm (times measured from where the audit ran).

**Evidence:**

- 3.82s https://rippleranch.com/alcohol-detox-austin-tx
- 3.63s https://rippleranch.com/alcohol-detox-medications
- 3.43s https://rippleranch.com/alcohol-rehab-texas
- 4.97s https://rippleranch.com/benefits-of-drug-rehabilitation
- 3.28s https://rippleranch.com/drug-rehab-centers-in-san-antonio
- 3.22s https://rippleranch.com/addiction-treatment-programs-near-me

### 12. Missing, too long or too short titles on key pages  (score 0.88, impact 2/5, 4/60 affected, On-page)

**Why it costs admissions:** Titles are the ad copy in search results; weak ones lower click-through on high-intent searches.

**Fix:** Write titles as 'Program + City/State | Brand' within ~60 characters.

**Evidence:**

- 75 chars: Residential Treatment Spring Branch TX Guide for Effective Recovery Op (https://rippleranch.com/residential-treatment-spring-branch-tx)
- 66 chars: Intensive Outpatient Program Austin - Ripple Ranch Recovery Center (https://rippleranch.com/intensive-outpatient-program-austin)
- 68 chars: Do I Need Rehab for Alcohol Addiction | Ripple Ranch Recovery Center (https://rippleranch.com/do-i-need-rehab-for-alcohol-addiction)
- 72 chars: Drug Treatment Centers Austin Texas Guide for Effective Recovery Optio (https://rippleranch.com/drug-treatment-centers-austin-texas-2)

## Not checked by this script (needs private data)

- Search Console coverage, queries and CTR; real rankings
- Calls and admissions by landing page (call tracking, CRM)
- Google Business Profile insights (calls, direction requests): owner access only
- Where patients actually come from (aggregated GA4 geography, caller regions, admissions team)