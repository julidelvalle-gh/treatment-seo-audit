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

HELPLINES = {"8006624357", "8002738255", "8009427711"}  # SAMHSA etc., quoted in content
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
                          "text_numbers": sorted({"".join(m) for m in PHONE_RE.findall(text)} - HELPLINES)}
            except Exception as e:
                out[u] = {"error": str(e)[:160]}
        b.close()
    return out


def finding(pages, rendered):
    """Pages where, after scripts run, a visitor gets more than one number to call.

    A swap from the raw/schema number to a tracking number is how call tracking is
    supposed to work, so it is reported as context, not as a problem. The problem is
    two different tap-to-call numbers on one page, or a visible number that isn't the
    tap-to-call one (not swapped, so not attributed to the page)."""
    raw_by_url = {p["url"]: p for p in pages}
    rows, swaps = [], set()
    for u, r in rendered.items():
        if "error" in r:
            continue
        p = raw_by_url.get(u, {})
        raw = set(p.get("tel_targets", []))
        ren = set(r["tel_rendered"])
        for a in raw:
            for b in ren - raw:
                swaps.add(f"{a} -> {b}")
        hard = set(r["text_numbers"]) - ren
        if len(ren) >= 2 or (ren and hard):
            rows.append({"url": u, "tel_raw": sorted(raw), "tel_rendered": sorted(ren), "visible_not_tap": sorted(hard)})
    if not rows:
        return None
    total = len([u for u in rendered if "error" not in rendered[u]])
    ev = [f'{r["url"]}: tap-to-call numbers after scripts run: {", ".join(r["tel_rendered"])}'
          + (f'; other visible numbers: {", ".join(r["visible_not_tap"])}' if r["visible_not_tap"] else "")
          for r in rows[:8]]
    ev.append(f"Context (expected with call tracking): swaps seen {', '.join(sorted(swaps)) or 'none'}")
    return dict(
        id="phone_paths", title="Visitors get more than one number to call on the same page (rendered check)",
        category="Conversion", impact=5, affected=len(rows), of=total, blocker=False,
        evidence=ev,
        why_it_costs_admissions="Two numbers on one page usually means two tracking setups competing, so calls are credited to the wrong source or not at all, and you can't tell which pages bring admissions.",
        fix="Keep one call-tracking tool; make every phone element swappable by it; keep one main number in schema and directories. Then test on mobile.",
    )
