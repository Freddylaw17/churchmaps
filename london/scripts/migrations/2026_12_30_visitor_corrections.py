#!/usr/bin/env python3
"""30 Dec 2026: the first corrections sent through the site's "Suggest a correction" form.

Both were checked on the church's own website on 30 December 2026 before being used:
  OSMw562225198  now called Hope Church West End (Hope Community Church and Mosaic Multicultural
                 Church merged in September 2025)
  WEB001         The Boathouse Church, Putney, which was missing. Its accounts are part of The
                 Co-Mission Churches Trust (1139922), already on the map as a national body.
Who sent a correction is never stored here. New records found only on a church's own website have
src "web" and an id starting WEB.

Idempotent: python3 scripts/migrations/2026_12_30_visitor_corrections.py [--check]
"""
import json
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "data/churches.json"
HOPE = {
    "name": "Hope Church West End",
    "remark": "Formed in September 2025, when Hope Community Church and Mosaic Multicultural Church merged.",
    "address": "34 Neal Street, London",
    "services": "Sunday 10:30am",
    "services_src": "Church website",
}
HOPE_NOTE = "Name, address, service time and the 2025 merger confirmed on the church's own website (https://hopechurchwestend.co.uk) on 30 Dec 2026, after a visitor's correction."
BOATHOUSE = {
    "rank": None,
    "n": "WEB001",
    "name": "The Boathouse Church, Putney",
    "scope": "No accounts of its own",
    "remark": "Meets in the school hall. One of the Co-Mission network of churches.",
    "denom_group": "Independent evangelical",
    "denomination": "Co-Mission (independent evangelical church-planting network)",
    "borough": "Wandsworth",
    "postcode": "SW15 1LY",
    "lat": 51.46916,
    "lon": -0.22854,
    "location_basis": "Meeting place given on the church website (read 2026-12-30); point at the school (OpenStreetMap)",
    "address": "Oasis Academy Putney, 184 Lower Richmond Road, London",
    "website": "https://www.theboathousechurch.co.uk/",
    "services": "Sunday 10:30am",
    "services_src": "Church website",
    "spend": None,
    "src": "web",
    "source_url": "https://www.theboathousechurch.co.uk/Groups/368837/Our_Location.aspx",
    "vs": "Partly verified",
    "vn": ["Added after a visitor reported it missing. Meeting place, service time and network confirmed on the church's own website on 30 Dec 2026."],
    "acc_by": {
        "n": "1139922",
        "name": "Co-Mission Churches",
        "why": "The church's website says it operates through The Co-Mission Churches Trust, which files one set of accounts for its churches.",
        "in_index": True,
        "url": "https://register-of-charities.charitycommission.gov.uk/en/charity-search/-/charity-details/1139922",
    },
    "ps": "Worship place (church website)",
    "pc": 1,
    "wc": "E05014022",
    "wn": "Thamesfield",
    "lg": [],
    "location_precision": "address",
}


def main():
    rows = json.loads(PATH.read_text(encoding="utf-8"))
    by = {r["n"]: r for r in rows}
    done = by["OSMw562225198"]["name"] == HOPE["name"] and "WEB001" in by
    if "--check" in sys.argv:
        if not done:
            sys.exit("visitor corrections of 30 Dec 2026 are not in churches.json")
        print("visitor corrections in place")
        return
    if done:
        print("nothing to do")
        return
    hope = by["OSMw562225198"]
    hope.update(HOPE)
    hope["vn"] = [v for v in hope["vn"] if "The name differs" not in v] + [HOPE_NOTE]
    if "WEB001" not in by:
        rows.append(BOATHOUSE)
    PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("2 corrections applied;", len(rows), "records")


if __name__ == "__main__":
    main()
