#!/usr/bin/env python3
"""Merge two parishes that were on the map twice (27 Dec 2026, agreed with Freddy).

The Archdiocese directory row was placed at a postcode centre and the same church was also
listed from OpenStreetMap at its building:
  p-olic-borivli     = w231592042  Our Lady of the Immaculate Conception, Mt Poinsur
  p-stanthony-malad  = w698820953  St Anthony, Malwani
The directory row is kept (name, address, Mass languages) and takes the building's point and
wards; the OpenStreetMap-only row is removed. 126 churches become 124 (86 parishes, 38 others).
Ward figures are not recomputed (see relocate.py).

Changes mumbai/index.html, mumbai/data/mumbai_churches.csv and .geojson. Idempotent.
"""
import csv, io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGE, CSV, GEO = (os.path.join(ROOT, 'mumbai', p) for p in ('index.html', 'data/mumbai_churches.csv', 'data/mumbai_churches.geojson'))
PAIRS = {'p-olic-borivli': 'w231592042', 'p-stanthony-malad': 'w698820953'}
BUILDING = 'church building (OpenStreetMap)'

page = open(PAGE, encoding='utf-8').read()
def obj(cid):
    i = page.find('{"id":"%s",' % cid)
    return (i, page.index('}', i) + 1) if i >= 0 else None
for keep, drop in PAIRS.items():
    d = obj(drop)
    if not d:
        continue
    w = json.loads(page[d[0]:d[1]])
    end = d[1] + (1 if page[d[1]] == ',' else 0)
    start = d[0] - (1 if page[d[1]] != ',' and page[d[0] - 1] == ',' else 0)
    page = page[:start] + page[end:]
    k = obj(keep); c = json.loads(page[k[0]:k[1]])
    c.update(la=w['la'], lo=w['lo'], p='building', ev='osm', sub='', nt=w['nt'], b=w['b'])
    page = page[:k[0]] + json.dumps(c, ensure_ascii=False, separators=(',', ':')) + page[k[1]:]

rows = list(csv.DictReader(open(CSV, encoding='utf-8', newline='')))
by = {r['id']: r for r in rows}
for keep, drop in PAIRS.items():
    if drop in by:
        w = by[drop]
        by[keep].update(administrative_ward=w['administrative_ward'], electoral_ward=w['electoral_ward'], placed=BUILDING, latitude=w['latitude'], longitude=w['longitude'])
rows = [r for r in rows if r['id'] not in PAIRS.values()]
buf = io.StringIO(); wr = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator='\r\n'); wr.writeheader(); wr.writerows(rows)
geo = json.load(open(GEO, encoding='utf-8')); gb = {f['properties']['id']: f for f in geo['features']}
for keep, drop in PAIRS.items():
    if drop in gb:
        w = gb[drop]
        gb[keep]['properties'].update(administrative_ward=w['properties']['administrative_ward'], electoral_ward=w['properties']['electoral_ward'], placed=BUILDING)
        gb[keep]['geometry'] = w['geometry']
geo['features'] = [f for f in geo['features'] if f['properties']['id'] not in PAIRS.values()]
out = {PAGE: page, CSV: buf.getvalue(), GEO: json.dumps(geo, ensure_ascii=False)}
stale = [os.path.relpath(p, ROOT) for p, t in out.items() if open(p, encoding='utf-8', newline='').read() != t]
if '--check' in sys.argv:
    sys.exit('merge_duplicates: out of date: ' + ', '.join(stale) if stale else 0)
for p, t in out.items():
    open(p, 'w', encoding='utf-8', newline='').write(t)
print('merge_duplicates: %d churches now; %d file(s) written' % (len(rows), len(stale)))
