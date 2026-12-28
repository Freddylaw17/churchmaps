#!/usr/bin/env python3
"""One-off data fix, 28 December 2026. Kept so the change can be audited and re-run.

After the two passes of 27 December, 262 churches were still drawn at an unconfirmed charity
register contact address. The 201 that list a website had it read on 28 December 2026 (up to six
pages each, robots.txt respected) and every result was judged by hand. The verdict and the page
that supports it are in data/review/london_contact_address_website_check.csv:

  website_confirms         the site gives this address for its services, for visitors, or as its
                           church building. location_basis says so; the caution note is removed.
  website_meets_elsewhere  the site gives another place for its services. The point is NOT moved;
                           location_basis and `uncertain` say so and name the place.
  website_not_clear        the address is absent, or only given as a contact, office or
                           registered address, or the site contradicts itself. Unchanged.
  website_not_read         the site did not answer or had almost no text. Unchanged.
  no_website               Unchanged.

An address in a page footer or under "office" does not count as confirmation. No map point is
moved, so wards and ward figures are unchanged.

Idempotent. Usage: python3 scripts/migrations/2026_12_28_website_check.py [--check]
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "data" / "churches.json"
OLD = "Charity register contact address"
HERE = "Worship address (church website gives the same address as the register, 28 Dec 2026)"
ELSE = "Charity register contact address: not where it meets (church website, 28 Dec 2026)"
NOTE = ("Map point is the charity's contact address on the register, which may be an "
        "office or a trustee's home rather than the place of worship.")
# Rotherhithe: an earlier note said the site gives no address; its contact page now does.
FIX = {"237780": [("gives no address or pastor", "gives no pastor"), ("; actual worship venue unverified", ""),
                  ("exact venue not published; ", "")]}
rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/review/london_contact_address_website_check.csv", encoding="utf-8"))}
data = json.loads(P.read_text(encoding="utf-8")); n = {"website_confirms": 0, "website_meets_elsewhere": 0}
for r in data:
    c = rows.get(str(r["n"]))
    if not c or c["class"] not in n or r.get("location_basis") != OLD:
        continue
    rest = " ".join((r.get("uncertain") or "").replace(NOTE, "").split())
    if c["class"] == "website_confirms":
        r["location_basis"] = HERE
        if r.get("uncertain"):
            r["uncertain"] = rest
    else:
        r["location_basis"] = ELSE
        r["uncertain"] = (rest + f" Its website says it meets at {c['venue_on_website']} (read 28 December 2026). "
                          "The map point is still its charity register contact address.").strip()
        for old, new in FIX.get(str(r["n"]), []):
            for k in ("uncertain", "address"):
                r[k] = r[k].replace(old, new)
    n[c["class"]] += 1
if "--check" in sys.argv:
    sys.exit("not applied yet: %s" % n if sum(n.values()) else 0)
if sum(n.values()):
    P.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("website check applied:", n)
