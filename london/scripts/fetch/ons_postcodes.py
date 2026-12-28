#!/usr/bin/env python3
"""Download the centre of every live London postcode from the ONS Postcode Directory.

Source: ONS Open Geography Portal, ONSPD_Online_latest_Postcode_Centroids
(Open Government Licence v3.0; contains Royal Mail data and OS data,
Crown copyright and database right). Region E12000007 (London), not terminated.

Writes one small file per postcode district, data/postcodes/<district>.json:
  {"9DA": [lat, lon], ...}   degrees times 10,000 (about 10 metres)
so the map can find a postcode by loading one file from this site. The visitor's
postcode is never sent to another service. index.json records the source, the
date and the number of postcodes. Needs the internet; standard library only.
"""
import concurrent.futures as cf
import datetime
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "postcodes"
API = ("https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
       "ONSPD_Online_latest_Postcode_Centroids/FeatureServer/0")
WHERE = "RGN26CD='E12000007' AND DOTERM IS NULL"
PCD = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?) (\d[A-Z]{2})$")


def get(path="", **params):
    url = f"{API}{path}?{urllib.parse.urlencode({**params, 'f': 'json'})}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = json.load(r)
            if "error" not in data:
                return data
            problem = data["error"]
        except OSError as e:
            problem = e
    raise SystemExit(f"ONS service failed: {problem}")


def borough(code):
    """All live postcodes of one borough, 2,000 at a time (a London-wide query pages too slowly)."""
    where = f"LAD26CD='{code}' AND DOTERM IS NULL"
    rows = []
    while True:
        got = get("/query", where=where, outFields="PCDS,LAT,LONG", returnGeometry="false",
                  orderByFields="OBJECTID", resultOffset=len(rows), resultRecordCount=2000)["features"]
        rows += [f["attributes"] for f in got]
        if len(got) < 2000:
            return rows


def main():
    total = get("/query", where=WHERE, returnCountOnly="true")["count"]
    with cf.ThreadPoolExecutor(6) as pool:
        rows = [r for part in pool.map(borough, [f"E090000{i:02d}" for i in range(1, 34)]) for r in part]
    districts = {}
    for r in rows:
        m = PCD.match(r["PCDS"])
        lat, lon = float(r["LAT"]), float(r["LONG"])
        if not m or not (51.2 < lat < 51.8 and -0.6 < lon < 0.4):
            raise SystemExit(f"unexpected postcode record: {r}")
        districts.setdefault(m[1], {})[m[2]] = [round(lat * 1e4), round(lon * 1e4)]
    found = sum(map(len, districts.values()))
    if found != total or total < 150_000:
        raise SystemExit(f"expected {total} postcodes, got {found}")
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        if old.stem not in districts and old.stem != "index":
            old.unlink()
    dump = lambda v: json.dumps(v, separators=(",", ":"), sort_keys=True) + "\n"
    for name, codes in districts.items():
        (OUT / f"{name}.json").write_text(dump(codes))
    (OUT / "index.json").write_text(json.dumps({
        "source": "ONS Postcode Directory (Open Government Licence v3.0; contains Royal Mail data, OS data and ONS data, Crown copyright and database right)",
        "retrieved": datetime.date.today().isoformat(), "postcodes": total,
        "districts": sorted(districts)}, indent=1) + "\n")
    print(f"{total:,} live London postcodes in {len(districts)} districts")


if __name__ == "__main__":
    main()
