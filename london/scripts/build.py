#!/usr/bin/env python3
"""Build everything that is derived from the JSON source files in data/.

The JSON and GeoJSON files in data/ are the source of truth. This script writes:

  data/js/*.js                one per source file, which the map page loads
                              as plain <script> tags. churches.js holds only what
                              the map, the list and the filters need
  data/js/church/*.js         the rest of each church card, one file per borough,
                              which the page fetches when a church is opened
  data/churches.csv           one row per church
  data/church_finances.csv    one row per church per financial year
  data/wards.csv              one row per ward (684 wards)
  data/churches_points.geojson  every church as a point, for GIS tools

Run it after editing any JSON file:   python3 scripts/build.py
Check that the committed copies match: python3 scripts/build.py --check
Standard library only; output is deterministic.
"""
import csv
import io
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# source file -> the JavaScript constant name the page expects
SOURCES = {
    "churches.json": "DATA",
    "attendance_reported.json": "AT",
    "donation_history.json": "DH",
    "boroughs.geojson": "GEO",
    "about.json": "META",
    "ward_languages.json": "LGD",
    "wards.json": "WD",
    "ward_boundaries.geojson": "WG",
}


def load(name):
    with open(DATA / name, encoding="utf-8") as f:
        return json.load(f)


# ---- what the map page downloads ----
# The page needs only part of each church record to draw the map, the list and the filters.
# Everything else is card text. It goes into one small file per borough, which the page
# fetches when somebody opens a church there (28 Dec 2026).
CARD_ONLY = [
    "uncertain", "history", "vn", "register_url", "acc_note", "acc_by", "founded_note", "founded_src",
    "spend3_n", "remark", "osm_url", "acny_url", "rank1000", "cio", "company_no",
    "pastor_title", "source_url", "govt_funding", "pastor_email", "email", "phone", "website",
    "inc_charitable", "inc_trading", "inc_investments", "inc_other",
    "exp_charitable", "exp_raising", "exp_grants", "exp_other",
    "funds_unrestricted", "funds_restricted", "investments", "cash", "reserves",
    "subt_note", "subt_src", "deanery", "benefice", "name_zh", "dg_basis", "pb_fy", "point_borough",
]
# a filter asks only whether these are there, so the first download says 1 for yes
FLAGS = ["acc_by", "remark", "pastor_email", "email", "phone", "website"]
# working notes the page never shows; they stay in churches.json and churches.csv
NOT_ON_PAGE = ["uncertain_tags", "worship_postcode", "rank_old", "denom_src", "website_old", "verified_swap", "services_src"]
FH_BANDS = [("Surplus over 10% of income", .10, 9), ("Surplus 2–10%", .02, .10), ("Roughly balanced (within 2%)", -.02, .02),
            ("Deficit 2–10%", -.10, -.02), ("Deficit over 10% of income", -9, -.10)]
SPEND_BANDS = [("£10m and over", 1e7, 1e12), ("£3m–£10m", 3e6, 1e7), ("£1.5m–£3m", 1.5e6, 3e6), ("£1m–£1.5m", 1e6, 1.5e6),
               ("£500k–£1m", 5e5, 1e6), ("£300k–£500k", 3e5, 5e5), ("£200k–£300k", 2e5, 3e5), ("£100k–£200k", 1e5, 2e5),
               ("£50k–£100k", 5e4, 1e5), ("£10k–£50k", 1e4, 5e4), ("Under £10k", 0.5, 1e4)]


def dumps(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def pack(rows):
    """Rows as arrays under one list of keys, with repeated text given as a number. LDU() in churches.js undoes it.
    A key a row does not have is left as a gap, so the page sees exactly the same objects as before."""
    keys = columns_of(rows)
    words = []
    for k in keys:
        vals = [r[k] for r in rows if r.get(k) is not None]
        w = list(dict.fromkeys(vals)) if vals and all(isinstance(v, str) for v in vals) else []
        words.append(w if w and len(w) * 2 < len(vals) else None)
    look = [None if w is None else {t: i for i, t in enumerate(w)} for w in words]
    out = []
    for r in rows:
        a = ["" if k not in r else "null" if r[k] is None else str(look[i][r[k]]) if look[i] else dumps(r[k])
             for i, k in enumerate(keys)]
        while a and a[-1] == "":
            a.pop()
        out.append("[" + ",".join(a) + "]")
    return dumps(keys) + "," + dumps([w or 0 for w in words]) + ",[" + ",\n".join(out) + "]"


def accounts(c):
    """The last five years with both figures, as the page's fhCalc() reads them."""
    if c.get("src") != "cc":
        return None
    return [h for h in c.get("history") or [] if h.get("income") is not None and h.get("spend") is not None][-5:] or None


def result_share(c):
    h = accounts(c)
    income = sum(x["income"] for x in h) / len(h) if h else 0
    return (income - sum(x["spend"] for x in h) / len(h)) / income if income > 0 else None


def middle(vals):
    vals = sorted(v for v in vals if v is not None)
    return vals[len(vals) // 2] if vals else None


def peers(churches):
    """Typical result and free reserves for each spending band, shown on the cards for comparison."""
    groups = {}
    for c in churches:
        h, m = accounts(c), result_share(c)
        band = next((b[0] for b in SPEND_BANDS if b[1] <= (c.get("spend") or 0) < b[2]), "£0 or nothing filed yet")
        if h and len(h) >= 3 and m is not None and c["scope"] != "No accounts of its own":
            spend = sum(x["spend"] for x in h) / len(h)
            groups.setdefault(band, []).append((m, c["reserves"] / (spend / 12) if c.get("reserves") is not None and spend > 0 else None))
    return {b: {"n": len(g), "m": middle(m for m, _ in g), "res": middle(r for _, r in g), "rn": sum(r is not None for _, r in g)}
            for b, g in groups.items()}


def first_part(c):
    out = {k: v for k, v in c.items() if k not in CARD_ONLY and k not in NOT_ON_PAGE and v is not None}
    out.update({k: 1 for k in FLAGS if c.get(k)})
    h = c.get("history") or []
    if len(h) >= 2 and (h[0].get("spend") or 0) > 0:
        out["growth"] = (h[-1].get("spend") or 0) / h[0]["spend"] - 1
    if c.get("src") == "cc":
        m = result_share(c)
        out["fhb"] = "Not enough accounts history" if m is None else next((b[0] for b in FH_BANDS if b[1] <= m < b[2]), FH_BANDS[2][0])
    return out


def slug(borough):
    return "-".join("".join(ch if ch.isalnum() else " " for ch in borough.lower()).split())


def church_files(churches):
    parts = {}
    for c in churches:
        parts.setdefault(slug(c["borough"]), []).append({"n": c["n"], **{k: c[k] for k in CARD_ONLY if c.get(k) is not None}})
    out = {f"js/church/{b}.js": "LDD(" + dumps(b) + "," + pack(rows) + ");\n" for b, rows in sorted(parts.items())}
    version = hashlib.sha256("".join(out.values()).encode()).hexdigest()[:10]
    out["js/churches.js"] = (
        "const LDU=(k,w,r)=>r.map(a=>{const o={};for(let i=0;i<a.length;i++)if(i in a)o[k[i]]=w[i]&&a[i]!==null?w[i][a[i]]:a[i];return o});\n"
        f'const DETV="{version}";\nconst FHPEER={dumps(peers(churches))};\nconst DATA=LDU({pack([first_part(c) for c in churches])});\n')
    return out


def cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list) and all(not isinstance(x, (list, dict)) for x in v):
        return "; ".join(str(x) for x in v)
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return v


def to_csv(rows, columns):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([cell(r.get(c)) for c in columns])
    return buf.getvalue()


def columns_of(rows, drop=()):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols and k not in drop:
                cols.append(k)
    return cols


def build():
    out = {}
    for fname, const in SOURCES.items():
        obj = load(fname)
        if const == "DATA":
            out.update(church_files(obj))
            continue
        js = "const " + const + "=" + (f"LDU({pack(obj)})" if const == "WD" else dumps(obj)) + ";\n"
        out["js/" + fname.rsplit(".", 1)[0] + ".js"] = js

    churches = load("churches.json")
    out["churches.csv"] = to_csv(churches, columns_of(churches, drop=("history",)))
    fin = [{"n": c["n"], "name": c["name"], **h} for c in churches for h in c.get("history") or []]
    out["church_finances.csv"] = to_csv(fin, columns_of(fin))

    wards = load("wards.json")
    out["wards.csv"] = to_csv(wards, columns_of(wards))

    feats = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c["lon"], c["lat"]]},
            "properties": {k: v for k, v in c.items() if k not in ("lat", "lon", "history")},
        }
        for c in churches
    ]
    out["churches_points.geojson"] = (
        json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":"))
        + "\n"
    )
    return out


def main():
    check = "--check" in sys.argv
    stale = []
    files = build()
    for name, text in files.items():
        path = DATA / name
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote data/{name}")
    extra = sorted(p.name for p in (DATA / "js/church").glob("*.js") if f"js/church/{p.name}" not in files)
    stale += [f"js/church/{e} (no longer needed)" for e in extra]
    if check:
        if stale:
            print("Out of date (run python3 scripts/build.py): " + ", ".join(stale))
            sys.exit(1)
        print("Derived files are up to date.")


if __name__ == "__main__":
    main()
