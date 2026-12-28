#!/usr/bin/env python3
"""Carry the 27 Dec 2026 church moves and merges into Mumbai's ward figures.

  python3 build/mumbai/recompute_apply.py [--check]

Reads build/mumbai/recompute_2026_12_27.json, the output of access_rebuild.py: walking access rebuilt
twice on one network and one set of residents, with the church list as it is now and as it was when
the page's figures were made (git 389a75c1). Then:

  1. tools/rebuild/apply.py moves each ward's residents per church and share beyond a 15-minute walk
     by the rebuilt difference, and recomputes the Gap Index, ranks, rank ranges and stable marks.
     A ward no changed church can reach keeps its published access figures exactly. A ward that had
     no church in reach before, and has one now, takes the rebuilt residents per church as it is.
  2. churches per 10,000 residents is counted again from the church points.
  3. the city-wide shares at 10 and 20 minutes and the sensitivity table move by the rebuilt difference.
  4. mumbai/data/mumbai_wards.csv is written again from the page.

Runs once: it stops if the page no longer holds the figures the differences were measured against.
--check passes when the page already holds the result.
"""
import collections, csv, json, os, re, subprocess, sys
from shapely.geometry import shape, Point
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'rebuild'))
import gap as G
PAGE = os.path.join(ROOT, 'mumbai', 'index.html'); REC = os.path.join(ROOT, 'build', 'mumbai', 'recompute_2026_12_27.json')
WARDS = os.path.join(ROOT, 'mumbai', 'data', 'mumbai_wards.csv')
R = json.load(open(REC)); BEFORE = R['_published_before']['acc1200']; AFTER = BEFORE + R['_all']['beyond'] - R['_all']['beyond_ref']


def counts(D):
    polys = [shape(f['geometry']).buffer(0) for f in D['nta']['features']]; c = collections.Counter()
    for ch in D['cong']:
        p = Point(ch['lo'], ch['la']); hit = [i for i, g in enumerate(polys) if g.contains(p)]
        i = hit[0] if hit else min(range(len(polys)), key=lambda i: polys[i].distance(p)); c[i] += 1
    return c


def wards_csv(D):
    K = ['pop', 'dens', 'slum', 'slumland', 'sc', 'st', 'ch', 'ppc', 'beyond', 'gap']
    with open(WARDS, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(HEAD)
        for ft in D['nta']['features']:
            p = ft['properties']; m = p['m']; gr = p.get('gr')
            w.writerow([p['id'], p['n'], p['b'], p['r'], p['km2']] + [(m[k][0] if m[k][0] is not None else '') for k in K]
                       + ([gr[0], gr[1], gr[2]] + gr[3] if gr else [''] * 5) + ['yes' if p.get('cc') == 'l' else ''])


HEAD = next(csv.reader(open(WARDS)))
D = G.load(PAGE); now = D['acc']['1200']['beyond']
if abs(now - AFTER) < 1e-6:
    print('recompute_apply: page already holds the recomputed figures'); sys.exit(0)
if '--check' in sys.argv: sys.exit('recompute_apply: page does not hold the recomputed figures')
if abs(now - BEFORE) > 1e-6: sys.exit('recompute_apply: page figures are not the ones the differences were measured against; nothing done')
import apply as A
upd = A.new_values(D, R); gained = 0
for k, f in zip(G.keys(D), D['nta']['features']):
    # A ward with no church in reach before has no published figure to scale: take the rebuilt one.
    if (f['properties']['m'].get('ppc') or [None])[0] is None and R[k].get('ppc'):
        upd.setdefault(k, {})['ppc'] = R[k]['ppc']; gained += 1
A.R_ALL['now'] = dict(beyond=R['_all']['beyond'], res=R['_all']['res']); A.R_ALL['ref'] = dict(beyond=R['_all']['beyond_ref'], res=R['_all']['res_ref'])
gp = A.regap(D, upd); t, edited = A.edit(PAGE, D, upd, gp); open(PAGE, 'w', encoding='utf8').write(t)
chk = G.load(PAGE); bad = [k for k, f in zip(G.keys(chk), chk['nta']['features']) if k in gp and f['properties'].get('gr') != gp[k]['gr']]
if bad: sys.exit('recompute_apply: check after edit failed for %s; restore the page with git' % bad[:3])
print('recompute_apply:', edited, 'wards edited;', gained, 'wards gained a church within reach')
t = open(PAGE, encoding='utf8').read(); D = G.load(PAGE); c = counts(D); start = t.index('const D='); pos = t.find('"features":[', start); n = 0
for i, f in enumerate(D['nta']['features']):
    a = t.find('{"type":"Feature"', pos); pos = a + 1; b = t.find('{"type":"Feature"', a + 1) if i + 1 < len(D['nta']['features']) else t.find('"boro"', a)
    v = round(1e4 * c.get(i, 0) / f['properties']['m']['pop'][0], 2); s = t[a:b]
    s2 = re.sub(r'"ch":\[-?[0-9.]+', '"ch":[' + json.dumps(v), s, count=1)
    if s2 != s: t = t[:a] + s2 + t[b:]; n += 1
i = t.find('"acc":{', start)
for lim in ('800', '1600'):
    j = t.find('"%s":{' % lim, i); e = t.find('}', j); seg = t[j:e]; L = R['_limits'][lim]
    for k in ('beyond', 'res'):
        m = re.search('"' + k + r'":(-?[0-9.]+)', seg); seg = seg[:m.start(1)] + repr(float(m.group(1)) + L['now'][k] - L['ref'][k]) + seg[m.end(1):]
    t = t[:j] + seg + t[e:]
i = t.find('"gap":{"n":', start); e = t.find('"top5"', i); seg = t[i:e]
for label, (sp1, k1) in R['_sens']['now'].items():
    sp0, k0 = R['_sens']['ref'][label]; m = re.search(re.escape(json.dumps(label)) + r':\[([0-9.]+),([0-9]+)\]', seg)
    seg = seg[:m.start(1)] + json.dumps(round(float(m.group(1)) + sp1 - sp0, 3)) + ',' + str(int(m.group(2)) + k1 - k0) + seg[m.end(2):]
t = t[:i] + seg + t[e:]
open(PAGE, 'w', encoding='utf8').write(t); D = G.load(PAGE); wards_csv(D)
print('recompute_apply: churches per 10,000 changed in', n, 'wards; city-wide share beyond a 15-minute walk', round(BEFORE, 2), '->', round(D['acc']['1200']['beyond'], 2))
