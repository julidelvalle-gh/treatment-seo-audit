"""
Google Business Profile check.

With GOOGLE_PLACES_API_KEY set, it looks the facility up with the Places API
(Text Search) and compares the listing's name, address, phone and website with
what the site shows. Without a key, it writes a checklist to fill in by hand from
the public listing on Google Maps.

Only the public listing is visible this way. Calls, direction requests and other
insights need the owner's access.
"""

import os
import re

import requests

FIELDS = ("places.displayName,places.formattedAddress,places.nationalPhoneNumber,places.websiteUri,"
          "places.rating,places.userRatingCount,places.primaryTypeDisplayName,places.businessStatus")


def lookup(query):
    key = os.environ.get("GOOGLE_PLACES_API_KEY")
    if not key:
        return None
    r = requests.post("https://places.googleapis.com/v1/places:searchText", timeout=30,
                      headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS, "Content-Type": "application/json"},
                      json={"textQuery": query})
    r.raise_for_status()
    return r.json().get("places", [])


def compare(listing, name, domain, site_numbers, locations):
    issues = []
    phone = re.sub(r"\D", "", listing.get("nationalPhoneNumber", ""))[-10:]
    if phone:
        where = [k for k, v in site_numbers.items() if phone in v]
        tracked = site_numbers.get("tel_rendered")
        if not where:
            issues.append(f"Listing phone {phone} does not appear anywhere on the site")
        elif tracked and phone not in tracked:
            issues.append(f"Listing phone {phone} is not the number visitors tap on the site "
                          f"(on the site only as: {', '.join(where)})")
    web = (listing.get("websiteUri") or "").lower()
    if domain and domain not in web:
        issues.append(f"Listing website is {web or 'missing'}, not {domain}")
    gname = (listing.get("displayName") or {}).get("text", "")
    if name and name.lower().split(" recovery")[0] not in gname.lower():
        issues.append(f'Listing name "{gname}" differs from "{name}"')
    addr = listing.get("formattedAddress", "")
    if locations and not any(l.get("zip") and l["zip"] in addr for l in locations):
        issues.append(f"Listing address {addr} does not match the site's address")
    if listing.get("businessStatus") and listing["businessStatus"] != "OPERATIONAL":
        issues.append(f"Listing status: {listing['businessStatus']}")
    return issues


def finding(listing, issues):
    if listing is None:
        return None
    if not issues:
        return None
    return dict(
        id="gbp_mismatch", title="Google Business Profile doesn't match the site",
        category="Local", impact=4, affected=len(issues), of=5, blocker=False,
        evidence=issues + [f"Rating {listing.get('rating')} from {listing.get('userRatingCount')} reviews"],
        why_it_costs_admissions="The listing drives local-pack calls and is a source AI answers read. Mismatched name, phone or address splits the facility's identity.",
        fix="Align the listing's name, phone, address and website with the site; use the main number on the listing and track calls with a UTM on the website link.",
    )


CHECKLIST = """## Google Business Profile: manual checklist

Search the facility on Google Maps and fill this in (public view only):

| Check | Listing shows | Site shows | Match? |
|---|---|---|---|
| Name (current, no old names) |  |  |  |
| Address |  |  |  |
| Phone |  |  |  |
| Website link (with UTM?) |  |  |  |
| Primary category |  |  |  |
| Rating and number of reviews |  |  |  |
| Services or levels of care listed |  |  |  |
"""
