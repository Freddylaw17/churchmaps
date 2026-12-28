#!/usr/bin/env python3
"""28 Dec 2026: merge London records that list the same church twice.

data/review/london_duplicate_check.csv holds every pair of records (addresses not withheld) within
250 m of each other that share a website or most of their name, each judged by hand. Only pairs
whose verdict starts with "merge" are merged here. The record with more filled fields stays; it
takes what it lacks (website, phone, service times, languages, founding year, links) from the other,
keeps the other's id in `merged_ids` (old links still open the right card), and takes the other's
map point when that point is a mapped building and its own is not. Accounts are never added up.
Spending ranks are then numbered again without gaps.

Records whose address is withheld were not searched. Idempotent: python3 scripts/migrations/2026_12_28b_merge_duplicates.py [--check]
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
FILL = ["website", "phone", "email", "services", "services_src", "languages", "osm_url", "acny_url", "source_url",
        "heritage", "subt", "name_zh", "worship_postcode", "sites"]
TOGETHER = [("founded", "founded_note", "founded_src"), ("denom_group", "denomination"), ("address", "postcode")]
POINT = ["lat", "lon", "location_basis", "location_precision", "wc", "wn", "borough"]
SRC = {"cc": "Charity register", "osm": "OpenStreetMap", "acny": "A Church Near You",
       "rc": "Diocesan directory", "cn": "UK Chinese church directory"}
# the fuller record is a trust named after the church: the card shows the church's own name
NAME = {"297739": "Chelsea Old Church"}
FLAG_NOTE = re.compile(r"\s*The map point lies in [^;]+; the point \(and its ward\) may be wrong\.")
empty = lambda v: v in (None, "", [], {})


def main():
    check = "--check" in sys.argv
    path = DATA / "churches.json"
    text = path.read_text(encoding="utf-8")
    rows = json.loads(text)
    by = {str(r["n"]): r for r in rows}
    pairs = [(r["id_a"], r["id_b"]) for r in csv.DictReader(open(DATA / "review/london_duplicate_check.csv", encoding="utf-8"))
             if r["verdict"].startswith("merge")]
    group = {}
    for a, b in pairs:
        g = group.get(a, {a}) | group.get(b, {b})
        for i in g:
            group[i] = g
    groups = sorted({tuple(sorted(g)) for g in group.values()})
    side = {f: json.loads((DATA / f).read_text(encoding="utf-8")) for f in ("attendance_reported.json", "donation_history.json")}
    gone, log = set(), []
    for g in groups:
        here = [by[i] for i in g if i in by]
        if len(here) < 2:
            continue
        here.sort(key=lambda r: (-sum(not empty(v) for v in r.values()), -(r.get("spend3") or 0), str(r["n"])))
        keep, rest = here[0], here[1:]
        note = []
        for o in rest:
            assert not (o["location_basis"] or "").startswith("Address withheld")
            for f in FILL:
                if empty(keep.get(f)) and not empty(o.get(f)):
                    keep[f] = o[f]
            for t in TOGETHER:
                if empty(keep.get(t[0])) and not empty(o.get(t[0])):
                    for f in t:
                        if f in o:
                            keep[f] = o[f]
            if keep.get("location_precision") != "building" and o.get("location_precision") == "building":
                for f in POINT:
                    keep[f] = o[f]
                keep["ps"], keep["pc"] = o["ps"], o["pc"]
                if keep.pop("point_check", None):  # its address lay in another borough: use the building's
                    keep.pop("point_borough", None)
                    keep["address"], keep["postcode"] = o.get("address"), o.get("postcode")
                    keep["uncertain"] = FLAG_NOTE.sub("", keep.get("uncertain") or "").strip() or None
            keep["lg"] = sorted(set(keep.get("lg") or []) | set(o.get("lg") or []))
            also = keep.get("also") or []
            if o["src"] != keep["src"] and SRC[o["src"]] not in also:
                also = also + [SRC[o["src"]]]
            if also:
                keep["also"] = also
            for d in side.values():
                if str(o["n"]) in d:
                    v = d.pop(str(o["n"]))
                    d.setdefault(str(keep["n"]), v)
            what = f"charity no. {o['n']}" if o["src"] == "cc" else SRC[o["src"]]
            note.append(f"“{o['name']}” ({what})")
            gone.add(str(o["n"]))
            log.append((str(keep["n"]), keep["name"], str(o["n"]), o["name"]))
        keep["name"] = NAME.get(str(keep["n"]), keep["name"])
        keep["merged_ids"] = (keep.get("merged_ids") or []) + [str(o["n"]) for o in rest]
        keep["vn"] = (keep.get("vn") or []) + ["Also listed as " + " and ".join(note) + "; merged into this record on 28 Dec 2026"]
    if check:
        if gone:
            sys.exit(f"{len(gone)} duplicate records still to merge")
        print("merge up to date:", sum(len(r.get("merged_ids") or []) for r in rows), "records merged")
        return
    if not gone:
        print("nothing to merge")
        return
    rows = [r for r in rows if str(r["n"]) not in gone]
    ranked = sorted((r for r in rows if isinstance(r.get("rank"), int)), key=lambda r: r["rank"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    top = [r for r in ranked if isinstance(r.get("rank1000"), int)] + [r for r in ranked if not isinstance(r.get("rank1000"), int)]
    for i, r in enumerate(top, 1):
        if i <= 1000:
            r["rank1000"] = i
        else:
            r.pop("rank1000", None)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for f, d in side.items():
        end = "\n" if (DATA / f).read_text(encoding="utf-8").endswith("\n") else ""
        (DATA / f).write_text(json.dumps(d, ensure_ascii=False, indent=1) + end, encoding="utf-8")
    with open(DATA / "review/london_merged_records.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["kept_id", "kept_name", "merged_id", "merged_name"])
        w.writerows(log)
    print(len(gone), "records merged;", len(rows), "left")


if __name__ == "__main__":
    main()
