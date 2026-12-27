#!/usr/bin/env python3
"""One-off data fix, 27 December 2026. Kept so the change can be audited and re-run.

826 churches are drawn at the contact address on the charity register, and the map
said of all of them that this "may not be where it meets". A sample audit (26 Dec 2026)
found 9 such records in 30. Each was then checked against OpenStreetMap places of
worship (extract of 27 Dec 2026) and against the wording of its own address; the
result for every record is in data/review/london_contact_address_check.csv:

  meets_here               a place of worship of the same name is mapped within 75 m of
                           the point (or up to 300 m: the point is a postcode centre), or
                           the address itself names the church's own building.
                           location_basis now says so, and the note that the point may be
                           an office or a home is removed from `uncertain`.
  registered_address_only  a care-of address, PO box, office floor, company-services
                           address or national office. location_basis now says it is a
                           postal or office address, not a meeting place.
  not_confirmed            nothing found either way. Unchanged.

No map point is moved, so wards and ward figures are unchanged. Hand checks of random
draws: 0 wrong in 25 meets_here; the name matching was tightened three times before that.
The list of company-services addresses is from general knowledge, not a fetched source.

Idempotent. Usage: python3 scripts/migrations/2026_12_27_contact_address_check.py [--check]
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "data" / "churches.json"
OLD = "Charity register contact address"
HERE = "Church building at its charity register address ({how}, 27 Dec 2026)"
ONLY = "Charity register contact address: a postal or office address, not a meeting place ({how})"
NOTE = ("Map point is the charity's contact address on the register, which may be an "
        "office or a trustee's home rather than the place of worship.")

rows = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/review/london_contact_address_check.csv", encoding="utf-8"))}
data = json.loads(P.read_text(encoding="utf-8"))
n = {"meets_here": 0, "registered_address_only": 0}
for r in data:
    c = rows.get(str(r["n"]))
    if not c or c["result"] not in n or r.get("location_basis") != OLD:
        continue
    if c["result"] == "meets_here":
        how = "OpenStreetMap place of worship of the same name" if c["osm_id"] else "the address names the church's own building"
        r["location_basis"] = HERE.format(how=how)
        if r.get("uncertain") and NOTE in r["uncertain"]:
            r["uncertain"] = " ".join(r["uncertain"].replace(NOTE, "").split())
    else:
        r["location_basis"] = ONLY.format(how=c["evidence"])
    n[c["result"]] += 1
if "--check" in sys.argv:
    sys.exit("not applied yet: %s" % n if sum(n.values()) else 0)
if sum(n.values()):
    P.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("contact address check applied:", n)
