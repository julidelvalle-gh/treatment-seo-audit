# SEO audit: rippleranch.com

Pages crawled: 39 (38 OK). Key pages (programs, insurance, admissions, contact, locations, home): 35.

Ranking = impact on calls/admissions (1-5) x share of key pages affected. Checks are rule-based on public HTML; verify each finding by hand before acting.

## Site-level signals

- robots.txt found: True; AI crawlers fully blocked: none
- Sitemaps read: 5; URLs in sitemaps: 425
- llms.txt present: False
- HTTPS redirect from http://: not checked (browser fetch)

## Findings, ranked

### 1. Two call-tracking tools running at the same time  (score 4.0, impact 4/5, 2/2 affected, Conversion)

**Why it costs admissions:** Two tools swapping numbers on the same page can show the wrong number or split credit, so you can't tell which pages and channels produce admissions.

**Fix:** Keep one call-tracking tool, remove the other script, and re-test number swapping on mobile.

**Evidence:**

- Scripts found: CallRail, CallTrackingMetrics

### 2. Many different phone numbers across the site  (score 3.0, impact 3/5, 3/3 affected, Conversion)

**Why it costs admissions:** Several numbers can be fine with call tracking, but they hurt NAP consistency for local rankings if the main number on the site and on Google Business Profile don't match.

**Fix:** Confirm which numbers are tracking lines; keep one canonical number in schema, footer and GBP.

**Evidence:**

- 8304944717 (on 38 pages)
- 8303023591 (on 4 pages)
- 2106630149 (on 1 pages)

### 3. Accreditation shown on very few key pages  (score 2.9, impact 3/5, 33/35 affected, Trust)

**Why it costs admissions:** Families often land directly on a program page from Google or an AI answer. If accreditation isn't visible there, they don't see the main trust signal before deciding to call.

**Fix:** Show accreditation badges (and LegitScript) sitewide, near the phone number.

**Evidence:**

- Shown on: https://rippleranch.com, https://rippleranch.com/drug-rehab-texas

### 4. Clinical pages show no medical reviewer or author  (score 2.79, impact 3/5, 31/35 affected, AI visibility)

**Why it costs admissions:** Treatment content is YMYL. Google and AI systems favor pages with visible clinical expertise; families trust them more too.

**Fix:** Add 'Medically reviewed by [name, credentials]' with a bio page, and Person schema.

**Evidence:**

- https://rippleranch.com
- https://rippleranch.com/inpatient-drug-rehab-texas
- https://rippleranch.com/drug-and-alcohol-detox
- https://rippleranch.com/residential-treatment
- https://rippleranch.com/lp/texas-detox-treatment
- https://rippleranch.com/mental-health-treatment-san-antonio
- https://rippleranch.com/drug-rehab-texas
- https://rippleranch.com/drug-rehab-austin

### 5. Medical/facility schema only on the homepage  (score 1.97, impact 2/5, 34/35 affected, AI visibility)

**Why it costs admissions:** Program pages are the ones that rank for 'detox Texas' or 'PTSD treatment San Antonio'. Without medical schema they read as generic articles to search engines and AI.

**Fix:** Add MedicalBusiness as provider plus MedicalTherapy/MedicalWebPage schema on each program page.

**Evidence:**

- https://rippleranch.com/inpatient-drug-rehab-texas
- https://rippleranch.com/drug-and-alcohol-detox
- https://rippleranch.com/residential-treatment
- https://rippleranch.com/inpatient-rehab-austin
- https://rippleranch.com/lp/texas-detox-treatment
- https://rippleranch.com/mental-health-treatment-center

### 6. Slow server responses on key pages (>3s)  (score 1.97, impact 2/5, 34/35 affected, Speed)

**Why it costs admissions:** Slow first byte delays everything else on mobile.

**Fix:** Check hosting/caching; run PageSpeed Insights to confirm.

**Evidence:**

- 4.711s https://rippleranch.com/inpatient-drug-rehab-texas
- 9.985s https://rippleranch.com/drug-and-alcohol-detox
- 7.314s https://rippleranch.com/residential-treatment
- 8.452s https://rippleranch.com/inpatient-rehab-austin
- 3.799s https://rippleranch.com/lp/texas-detox-treatment
- 6.267s https://rippleranch.com/mental-health-treatment-center
- 8.654s https://rippleranch.com/mental-health-treatment-san-antonio
- 12.3s https://rippleranch.com/drug-rehab-texas

### 7. Pages in the sitemap/links return errors  (score 1.25, impact 3/5, 1/39 affected, Indexing)

**Why it costs admissions:** Dead pages waste crawl budget and send people who click from Google to an error instead of a phone number.

**Fix:** Fix or 301-redirect each URL to the closest live program page; remove dead URLs from the sitemap.

**Evidence:**

- 502 https://rippleranch.com/alcohol-rehab-san-antonio

### 8. Missing, too long or too short titles on key pages  (score 0.9, impact 2/5, 3/35 affected, On-page)

**Why it costs admissions:** Titles are the ad copy in search results; weak ones lower click-through on high-intent searches.

**Fix:** Write titles as 'Program + City/State | Brand' within ~60 characters.

**Evidence:**

- 72 chars: Insurance Verification for Texas Recovery | Ripple Ranch Recovery Cent (https://rippleranch.com/verify-insurance)
- 79 chars: Contact Our Texas Recovery Center – Get Help Now | Ripple Ranch Recove (https://rippleranch.com/contact-us)
- 84 chars: Xanax Addiction Treatment in Texas – Fast, Safe Detox | Ripple Ranch R (https://rippleranch.com/xanax-addiction-treatment)

## Not checked by this script (needs manual review or private data)

- Google Business Profile: categories, reviews, NAP match with the site
- Real rankings and AI citations (use ai_prompts.md)
- Search Console coverage, queries and CTR; call tracking by landing page
- JavaScript-rendered content (the crawler reads raw HTML only)