#!/usr/bin/env python3
"""Sample audit of church points against sources outside this repository. Reads data, changes nothing.

For each city: draw a fixed random sample (seed below, so anyone gets the same churches), then compare every
sampled point with
  - London:   the official postcode centre (api.postcodes.io, ONS/OS data) and its borough;
              churches OpenStreetMap maps within 150 m.
  - Mumbai:   churches OpenStreetMap maps within 150 m (1 km for points the data itself calls approximate);
              the ward OpenStreetMap gives for the point.
  - Shenzhen: the district OpenStreetMap gives for the point; churches OpenStreetMap maps within 600 m.
London points whose address is withheld (often a private home) are never sampled or looked up.

Run from the repository root:  python3 tools/audit_sample.py [london mumbai shenzhen] --out DIR
Needs network access to api.postcodes.io, nominatim.openstreetmap.org and overpass.private.coffee or overpass-api.de.
A point placed from OpenStreetMap agrees with OpenStreetMap by construction: read those rows as a consistency check only.
"""
import csv, json, math, pathlib, random, re, sys, time, unicodedata, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED, N = 20261226, 30
UA = {'User-Agent': 'church-map-audit/1.0', 'Accept': 'application/json'}


def dist(a, b, c, d):
    p = math.pi / 180
    x = (d - b) * p * math.cos((a + c) * p / 2)
    return 6371000 * math.hypot(x, (c - a) * p)


def get(url, data=None, tries=4):
    for i in range(tries):
        try:
            h = dict(UA)
            if data is not None and not isinstance(data, bytes):
                data = json.dumps(data).encode(); h['Content-Type'] = 'application/json'
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=120) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            err = e; time.sleep(5 * (i + 1))
    raise err


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    s = re.sub(r"\b(st|saint|saints|the|of|and|church|parish|chapel|cathedral|rc|roman|catholic|c of e|cofe|our|lady)\b", ' ', s.replace('.', ' ').replace("'", ''))
    return set(re.findall(r'[a-z0-9]{3,}', s))


def name_match(a, b, raw_a='', raw_b=''):
    if raw_a and raw_b and (raw_a in raw_b or raw_b in raw_a): return True      # Chinese and other non-Latin names
    A, B = norm(a), norm(b)
    return bool(A and B and len(A & B) >= max(1, min(len(A), len(B)) // 2 + min(len(A), len(B)) % 2))


def osm_churches(points, radius):
    """Christian places of worship OpenStreetMap has within `radius` m of any point: one request for the whole sample."""
    els = []
    for k in range(0, len(points), 10):                                 # ten points a request keeps each one light
        arounds = ''.join(f'nwr(around:{radius},{la:.6f},{lo:.6f})["amenity"="place_of_worship"]["religion"="christian"];' for la, lo in points[k:k + 10])
        q = f'[out:json][timeout:90];({arounds});out center tags;'
        r = None
        for i in range(30):                                             # the public servers are often busy: take turns and wait
            try:
                r = get(('https://overpass.private.coffee', 'https://overpass-api.de')[i % 2] + '/api/interpreter',
                        data=('data=' + urllib.parse.quote(q)).encode(), tries=1)
                break
            except Exception as e:
                err = e; time.sleep(25)
        if r is None: raise err
        els += r['elements']
    r = {'elements': list({(e['type'], e['id']): e for e in els}.values())}
    out = []
    for e in r['elements']:
        la, lo = (e['lat'], e['lon']) if 'lat' in e else (e['center']['lat'], e['center']['lon'])
        t = e.get('tags', {})
        out.append({'lat': la, 'lon': lo, 'names': [t[k] for k in t if k == 'name' or k.startswith('name:') or k in ('alt_name', 'official_name', 'old_name')]})
    return out


def nearest(osm, la, lo, radius, name, extra=''):
    near = sorted(((dist(la, lo, o['lat'], o['lon']), o) for o in osm), key=lambda x: x[0])
    near = [(d, o) for d, o in near if d <= radius]
    named = [(d, o) for d, o in near if any(name_match(name, n, extra, n) or name_match(extra, n) for n in o['names'])]
    return {'osm_within': len(near), 'osm_nearest_m': round(near[0][0]) if near else None,
            'osm_same_name_m': round(named[0][0]) if named else None,
            'osm_nearest_name': (near[0][1]['names'] or ['(unnamed)'])[0] if near else None}


def reverse(la, lo):
    time.sleep(1.1)                                                     # the service asks for at most one request a second
    r = get(f'https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=14&accept-language=en&lat={la}&lon={lo}')
    return r.get('address', {})


def sample(rows):
    rows = sorted(rows, key=lambda r: r['id'])
    return random.Random(SEED).sample(rows, min(N, len(rows)))


def london():
    L = json.loads((ROOT / 'london/data/churches.json').read_text(encoding='utf8'))
    pop = [dict(id=str(r['n']) + '|' + r['name'], name=r['name'], lat=r['lat'], lon=r['lon'], postcode=r.get('postcode') or '',
                borough=r.get('borough') or '', basis=r.get('location_basis') or '', denom=r.get('denom_group') or '')
           for r in L if r.get('lat') and not (r.get('location_basis') or '').startswith('Address withheld')]
    S = sample(pop)
    pc = get('https://api.postcodes.io/postcodes', data={'postcodes': [s['postcode'] for s in S]})['result']
    pc = {(x['query'] or '').replace(' ', '').upper(): x['result'] for x in pc}
    osm = osm_churches([(s['lat'], s['lon']) for s in S], 150)
    for s in S:
        p = pc.get(s['postcode'].replace(' ', '').upper())
        s['postcode_found'] = bool(p)
        s['postcode_m'] = round(dist(s['lat'], s['lon'], p['latitude'], p['longitude'])) if p and p.get('latitude') else None
        s['official_borough'] = (p or {}).get('admin_district')
        s['borough_ok'] = None if not p else (p['admin_district'] or '').lower().replace('city of westminster', 'westminster') == s['borough'].lower()
        s.update(nearest(osm, s['lat'], s['lon'], 150, s['name']))
    return {'population': len(pop), 'excluded_withheld': len(L) - len(pop), 'total': len(L), 'sample': S}


def mumbai():
    R = list(csv.DictReader((ROOT / 'mumbai/data/mumbai_churches.csv').open(encoding='utf8')))
    pop = [dict(id=r['id'], name=r['name'], lat=float(r['latitude']), lon=float(r['longitude']), source=r['source'], placed=r['placed'],
                ward=r['administrative_ward'], address=r['address']) for r in R]
    S = sample(pop)
    osm = osm_churches([(s['lat'], s['lon']) for s in S], 1000)
    for s in S:
        approx = 'approximate' in s['placed']
        s['approximate'] = approx
        s.update(nearest(osm, s['lat'], s['lon'], 1000 if approx else 150, s['name']))
        a = reverse(s['lat'], s['lon'])
        s['osm_place'] = ', '.join(x for x in (a.get('suburb') or a.get('neighbourhood'), a.get('city_district'), a.get('city') or a.get('county')) if x)
    dup = sum(1 for i, a in enumerate(pop) for b in pop[i + 1:] if dist(a['lat'], a['lon'], b['lat'], b['lon']) < 30)
    return {'population': len(pop), 'total': len(pop), 'pairs_within_30m_whole_list': dup, 'sample': S}


def shenzhen():
    C = json.loads((ROOT / 'shenzhen/data.json').read_text(encoding='utf8'))['churches']
    pop = [dict(id=c['n'], name=c.get('e') or '', name_zh=c['n'], lat=c['lat'], lon=c['lng'], district=c['d'], cat=c['cat'],
                conf=c.get('conf') or '', addr=c.get('addr') or '') for c in C]
    S = sample(pop)
    osm = osm_churches([(s['lat'], s['lon']) for s in S], 600)
    for s in S:
        s.update(nearest(osm, s['lat'], s['lon'], 600, s['name'], s['name_zh'].replace('基督教', '').replace('天主教', '')))
        time.sleep(1.1)
        a = get(f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=12&accept-language=zh&lat={s['lat']}&lon={s['lon']}").get('address', {})
        s['osm_district'] = a.get('city_district') or a.get('district') or a.get('county') or a.get('city') or ''
        s['district_ok'] = s['district'] in json.dumps(a, ensure_ascii=False)
    return {'population': len(pop), 'total': len(pop), 'sample': S}


if __name__ == '__main__':
    out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else pathlib.Path('.')
    args = [a for a in sys.argv[1:] if not a.startswith('--') and pathlib.Path(a) != out]
    for city in args or ['london', 'mumbai', 'shenzhen']:
        res = {'city': city, 'seed': SEED, 'drawn': time.strftime('%Y-%m-%d'), **globals()[city]()}
        (out / f'audit_{city}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf8')
        print(city, 'population', res['population'], 'sample', len(res['sample']))
