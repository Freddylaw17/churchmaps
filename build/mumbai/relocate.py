#!/usr/bin/env python3
"""Move Mumbai parishes that were placed only at a locality or postcode centre (27 Dec 2026).

A sample audit (26 Dec 2026) found 39 of 126 points approximate and two pairs of parishes
drawn on one spot. Each of the 39 was looked up on OpenStreetMap from its published address;
the evidence and the decision for every one is in build/mumbai/relocation_2026_12_27.csv:

  moved_to_building  a church of that name is mapped in the locality the address names.
                     The point is now the building (placed "building").
  moved_near         the parish school at the same address, or the middle of the short street
                     the address names. Still approximate (placed "near"), usually within a
                     few hundred metres.
  left_doubtful      a candidate exists but the link is weak. Not moved.
  duplicate_left     the church found is already on the map as another row. Not moved: the
                     two rows need merging, which changes the totals.
  left               nothing better found, or only a rough landmark. Not moved.

Each moved church gets its electoral and administrative ward again from the new point.
NOT recomputed: the ward figures (churches per ward, people beyond a walk, the Gap Index).
They were worked out with the old points, and the original working files are gone.

Changes mumbai/index.html, mumbai/data/mumbai_churches.csv and .geojson. Idempotent.
Run tools/place_fix.py afterwards.   Usage: python3 build/mumbai/relocate.py [--check]
"""
import csv, io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGE = os.path.join(ROOT, 'mumbai', 'index.html')
CSV = os.path.join(ROOT, 'mumbai', 'data', 'mumbai_churches.csv')
GEO = os.path.join(ROOT, 'mumbai', 'data', 'mumbai_churches.geojson')
NEAR = ("approximately, at its parish school or the middle of the short street in its published address, "
        "found on OpenStreetMap. It may be a few hundred metres out.")
CSV_PLACED = {'building': 'church building (OpenStreetMap)', 'near': 'parish school or street of its address (approximate)'}


def inside(lo, la, ring):
    r = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i], ring[i - 1]
        if (y1 > la) != (y2 > la) and lo < (x2 - x1) * (la - y1) / (y2 - y1) + x1:
            r = not r
    return r


def which(lo, la, feats):
    for f in feats:
        polys = f['geometry']['coordinates'] if f['geometry']['type'] == 'MultiPolygon' else [f['geometry']['coordinates']]
        if any(inside(lo, la, g[0]) and not any(inside(lo, la, h) for h in g[1:]) for g in polys):
            return f['properties']
    return None


moves = {r['id']: r for r in csv.DictReader(open(os.path.join(ROOT, 'build', 'mumbai', 'relocation_2026_12_27.csv'), encoding='utf-8'))
         if r['decision'].startswith('moved')}
page = open(PAGE, encoding='utf-8').read()
D = json.loads(re.search(r"const D=(\{.*?\});\s*\n", page, re.S).group(1))
new, wards = page, {}
for cid, m in moves.items():
    i = new.index('{"id":"%s",' % cid); j = new.index('}', i) + 1
    c = json.loads(new[i:j])
    la, lo = round(float(m['new_lat']), 6), round(float(m['new_lon']), 6)
    w, b = which(lo, la, D['nta']['features']), which(lo, la, D['boro'])
    if not w or not b:
        sys.exit('%s: new point is outside every ward' % cid)
    kind = 'building' if m['decision'] == 'moved_to_building' else 'near'
    c.update(la=la, lo=lo, p=kind, nt=w['n'], b=b['n'], ev='osm' if kind == 'building' else c.get('ev', ''))
    if kind == 'building':
        c['sub'] = ''
    wards[cid] = (c['b'], c['nt'], kind, la, lo)
    new = new[:i] + json.dumps(c, ensure_ascii=False, separators=(',', ':')) + new[j:]
if ",near:'" not in new:
    new = new.replace(",none:'not placed on the map.'};", ",near:'%s',none:'not placed on the map.'};" % NEAR, 1)

rows = list(csv.DictReader(open(CSV, encoding='utf-8', newline='')))
for r in rows:
    if r['id'] in wards:
        b, nt, kind, la, lo = wards[r['id']]
        r.update(administrative_ward=b, electoral_ward=nt, placed=CSV_PLACED[kind], latitude=str(la), longitude=str(lo))
buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\r\n'); w.writeheader(); w.writerows(rows)
geo = json.load(open(GEO, encoding='utf-8'))
for f in geo['features']:
    p = f['properties']
    if p['id'] in wards:
        b, nt, kind, la, lo = wards[p['id']]
        p.update(administrative_ward=b, electoral_ward=nt, placed=CSV_PLACED[kind]); f['geometry']['coordinates'] = [lo, la]
out = {PAGE: new, CSV: buf.getvalue(), GEO: json.dumps(geo, ensure_ascii=False)}
stale = [os.path.relpath(p, ROOT) for p, t in out.items() if open(p, encoding='utf-8', newline='').read() != t]
if '--check' in sys.argv:
    sys.exit('relocate: out of date: ' + ', '.join(stale) if stale else 0)
for p, t in out.items():
    open(p, 'w', encoding='utf-8', newline='').write(t)
print('relocate: %d parishes moved; %d file(s) written' % (len(moves), len(stale)))
