#!/usr/bin/env python3
"""Fill blank denominations, service times and languages from what churches say on their own websites (offline).

data/review/london_website_facts.csv holds one line per fact, read by hand on the day shown, with the words on the
page and its address. Rules used when it was written:
  - a denomination is recorded only when the church names it, names the body it belongs to, or publishes a statement
    of faith that settles it (speaking in tongues as the sign of baptism in the Holy Spirit is Pentecostal teaching);
    "Spirit-filled", "Bible-believing" or silence is not enough, and the record stays "not stated";
  - times are for weekly services in person; pages that disagree with themselves or meet only online are left out;
  - Evangelical Alliance members with no other affiliation are "Independent evangelical", as elsewhere on the map.
Only blank fields are filled: python3 scripts/apply_website_facts.py [--check]
"""
import csv
import json
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
BASIS = {"own words": "the church’s own website", "named body": "the church’s own website",
         "statement of faith": "the statement of faith on the church’s website", "name of the church": "the name of the church",
         "language of the service page": "the church’s own website"}


def main():
    path = DATA / "churches.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    by, n = {str(r["n"]): r for r in rows}, {"denomination": 0, "services": 0, "languages": 0}
    for f in csv.DictReader(open(DATA / "review/london_website_facts.csv", encoding="utf-8")):
        r, k = by.get(f["id"]), f["field"]
        if r is None or k == "none" or (r["location_basis"] or "").startswith("Address withheld"):
            continue
        if k == "denomination" and not r.get("denom_group"):
            r["denom_group"], r["dg_basis"] = f["denom_group"], BASIS[f["basis"]]
            r["denomination"] = r.get("denomination") or f["value"]
            if f["page"]:
                r["denom_src"] = f["page"]
        elif k == "services" and not r.get("services"):
            r["services"], r["services_src"] = f["value"], f["page"]
        elif k == "languages" and not r.get("languages"):
            r["languages"] = f["value"].split("; ")
        else:
            continue
        n[k] += 1
    if "--check" in sys.argv:
        sys.exit(f"facts still to apply: {n}" if any(n.values()) else print("website facts are applied"))
    if any(n.values()):
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("filled:", n)


if __name__ == "__main__":
    main()
