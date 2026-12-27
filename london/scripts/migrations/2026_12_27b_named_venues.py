#!/usr/bin/env python3
"""One-off data fix, 27 December 2026 (second pass). Kept so the change can be audited and re-run.

After 2026_12_27_contact_address_check.py, 497 churches were still drawn at an unconfirmed charity
register contact address. Without reading any website, each was classified from the wording of its
own address and notes (data/review/london_contact_address_venue_check.csv):

  named_venue          the address names a venue that is not the church itself: a school, hall,
                       community centre or another church's building (232)
  note_confirms_venue  an earlier note on the record says where it meets, and the address agrees (3)
  plain_address, own_name_only, unit, elsewhere_or_several   no evidence (262). Unchanged.

For the 235 venue records location_basis now says so, and the note that the point may be an office
or a trustee's home is removed. This says the address is a public venue the church uses; it is not
proof of where it worships (a few are circuits or team ministries that meet in several churches).
A church's own name at the start of an address is not counted: the register often adds it.
Hand check: 30 of 30 random named_venue rows were venues (2 of 30 wrong before the rule was tightened).
No map point is moved.

Idempotent. Usage: python3 scripts/migrations/2026_12_27b_named_venues.py [--check]
"""
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "data" / "churches.json"
OLD = "Charity register contact address"
NEW = "Venue named in its charity register address (a hall, school or another church's building)"
NOTE = ("Map point is the charity's contact address on the register, which may be an "
        "office or a trustee's home rather than the place of worship.")
ok = {r["id"] for r in csv.DictReader(open(ROOT / "data/review/london_contact_address_venue_check.csv", encoding="utf-8"))
      if r["class"] in ("named_venue", "note_confirms_venue")}
data = json.loads(P.read_text(encoding="utf-8")); n = 0
for r in data:
    if str(r["n"]) in ok and r.get("location_basis") == OLD:
        r["location_basis"] = NEW; n += 1
        if r.get("uncertain") and NOTE in r["uncertain"]:
            r["uncertain"] = " ".join(r["uncertain"].replace(NOTE, "").split())
if "--check" in sys.argv:
    sys.exit("not applied yet: %d" % n if n else 0)
if n:
    P.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print("named venues applied:", n)
