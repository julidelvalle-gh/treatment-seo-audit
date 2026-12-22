"""
Rendered phone check (optional, needs Playwright).

The crawler reads raw HTML. Call-tracking scripts swap phone numbers in the
browser, so the raw HTML can show one number while visitors see another. This
step opens key pages in a headless browser and compares:

- tel: links in the raw HTML vs after the page runs its scripts (swapped numbers)
- phone numbers written in the visible text that no script replaced (hard-coded)

Install:  pip install playwright && playwright install chromium
"""

import re

PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})\b")


def available():
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except ImportError:
        return False


def render_pages(urls, wait_ms=4000):
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
                                        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"),
                            viewport={"width": 390, "height": 844})
        page = ctx.new_page()
        for u in urls:
            try:
                page.goto(u, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(wait_ms)
                tels = page.eval_on_selector_all("a[href^='tel:']", "els => els.map(e => e.getAttribute('href'))")
                text = page.inner_text("body")
                out[u] = {"tel_rendered": sorted({re.sub(r"\D", "", t)[-10:] for t in tels}),
                          "text_numbers": sorted({"".join(m) for m in PHONE_RE.findall(text)})}
            except Exception as e:
                out[u] = {"error": str(e)[:160]}
        b.close()
    return out


def finding(pages, rendered):
    """Pages where visitors see more than one phone number after rendering."""
    rows = []
    for p in pages:
        r = rendered.get(p["url"])
        if not r or "error" in r:
            continue
        raw = set(p.get("tel_targets", []))
        ren = set(r["tel_rendered"])
        schema = set(p.get("schema_tel", []))
        txt = set(r["text_numbers"])
        hard = txt - ren  # visible numbers that are not the (swapped) tap-to-call number
        numbers = ren | hard | schema
        if len(numbers) >= 2 and (ren != raw or hard):
            rows.append({"url": p["url"], "tel_raw": sorted(raw), "tel_rendered": sorted(ren),
                         "hard_coded_in_text": sorted(hard), "schema": sorted(schema)})
    if not rows:
        return None
    total = len([u for u in rendered if "error" not in rendered[u]])
    return dict(
        id="phone_paths", title="Visitors see different phone numbers on the same page (rendered check)",
        category="Conversion", impact=5, affected=len(rows), of=total, blocker=True,
        evidence=[f'{r["url"]}: tap-to-call raw {", ".join(r["tel_raw"]) or "-"} -> rendered {", ".join(r["tel_rendered"]) or "-"}; '
                  f'in text {", ".join(r["hard_coded_in_text"]) or "-"}; schema {", ".join(r["schema"]) or "-"}' for r in rows[:8]],
        why_it_costs_admissions="Numbers that the tracking script doesn't replace aren't attributed to the page, so you can't tell which pages bring admissions. If one is an old line, calls may not connect: check whether every number still rings.",
        fix="One call-tracking tool; no phone numbers hard-coded in copy (use the swappable element); one main number in schema.",
    )
