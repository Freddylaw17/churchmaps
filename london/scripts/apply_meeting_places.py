#!/usr/bin/env python3
"""Put churches at the meeting place their own website gives, and correct website links (offline).

data/review/london_meeting_places.csv: one line per church, read by hand on the day shown, with the page and its words.
An earlier step (scripts/apply_postcodes.py) had moved most of these points from the meeting place to the charity's
registered postcode, which is often an office or a home. The record then takes its address, postcode, borough, ward
and point from the meeting place; the point is the centre of the postcode (data/sources/postcodes_io.json).
Where the website could not be read, `source` names the public directory that lists the building instead.
data/review/london_address_hidden.csv: churches whose address nothing confirms as a meeting place. The address and
phone are removed and the point goes to the centre of the ward, as for addresses the register withholds.
data/review/london_website_links.csv: links that changed address, or that no longer lead to the church (new = blank).
Safe to run again: python3 scripts/apply_meeting_places.py [--check]
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate import edge_m, locate, polygons  # noqa: E402

DATA = ROOT / "data"
CONTACT = re.compile(r"\s*Map point is the charity's contact address on the register[^.]*\.")

HIDDEN = "Address withheld: it may be a private home or office. Shown at the centre of its ward."
HIDDEN_NOTE = ("No public source confirms the registered address as a meeting place, so it is not shown; "
               "the map point is the centre of its ward, not the place of worship.")


def rows(name):
    return list(csv.DictReader(open(DATA / "review" / name, encoding="utf-8")))


def ward_of(p, wards, polys):
    """The ward whose shape on this map holds the point; at a boundary or in a gap, the nearest in the borough."""
    return locate(p["lon"], p["lat"], polys) or min(
        (c for c in polys if c in wards and wards[c]["b"] == p["borough"]), key=lambda c: edge_m(p["lon"], p["lat"], polys[c]))


def main():
    path = DATA / "churches.json"
    churches = json.loads(path.read_text(encoding="utf-8"))
    by = {d["n"]: d for d in churches}
    pcs = json.loads((DATA / "sources/postcodes_io.json").read_text(encoding="utf-8"))["results"]
    wards = {w["c"]: w for w in json.loads((DATA / "wards.json").read_text(encoding="utf-8"))}
    polys = {f["properties"]["ward24_code"]: polygons(f["geometry"])
             for f in json.loads((DATA / "ward_boundaries.geojson").read_text(encoding="utf-8"))["features"]}
    centre = {d["wc"]: (d["lat"], d["lon"]) for d in churches if d["location_basis"] == HIDDEN}
    changed = {"places": 0, "hidden": 0, "links": 0}
    for f in rows("london_meeting_places.csv"):
        d, p = by[f["id"]], pcs[f["postcode"]]
        if (d["location_basis"] or "").startswith("Address withheld"):
            sys.exit(f"{f['id']}: address is withheld, never placed from here")
        wc = ward_of(p, wards, polys)
        new = {"address": f["address"], "postcode": f["postcode"], "lat": round(p["lat"], 6), "lon": round(p["lon"], 6),
               "borough": p["borough"], "wc": wc, "wn": wards[wc]["n"], "location_precision": "postcode",
               "location_basis": f"Meeting place given on the {f['source']} (read {f['read_on']}); "
                                 f"point at the centre of postcode {f['postcode']}",
               "ps": "Worship place (church website)" if f["source"] == "church website" else "Worship place (from source)",
               "pc": 1}
        if d.get("worship_postcode"):
            new["worship_postcode"] = f["postcode"]
        if d.get("services"):
            new["services"] = d["services"].replace(f" (at {f['postcode']})", "")
        note = CONTACT.sub("", d.get("uncertain") or "").strip() or None
        if note != d.get("uncertain"):
            new["uncertain"] = note
        if any(d.get(k) != v for k, v in new.items()):
            d.update(new)
            if d.get("uncertain_tags"):
                d["uncertain_tags"] = [t for t in d["uncertain_tags"] if t != "location"]
            changed["places"] += 1
    for f in rows("london_address_hidden.csv"):
        d = by[f["id"]]
        if d["location_basis"] == HIDDEN:
            continue
        d["postcode"] = d["postcode"].split()[0]
        d["lat"], d["lon"] = centre[d["wc"]]
        for k in ("address", "phone", "worship_postcode"):
            d.pop(k, None)
        d.update(location_basis=HIDDEN, location_precision="ward_centroid", ps="Not confirmed", pc=0)
        d["uncertain"] = " ".join(filter(None, [d.get("uncertain"), HIDDEN_NOTE]))
        d["uncertain_tags"] = ["location"] + [t for t in d.get("uncertain_tags") or [] if t != "location"]
        changed["hidden"] += 1
    for f in rows("london_website_links.csv"):
        d = by[f["id"]]
        if (d.get("website") or "") != f["new"]:
            d["website_old"], d["website"] = f["old"], f["new"] or None
            changed["links"] += 1
    if "--check" in sys.argv:
        sys.exit(f"still to apply: {changed}" if any(changed.values()) else print("meeting places and links are applied"))
    if any(changed.values()):
        path.write_text(json.dumps(churches, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("changed:", changed)


if __name__ == "__main__":
    main()
