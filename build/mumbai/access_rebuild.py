#!/usr/bin/env python3
"""Mumbai walking access rebuilt with the map's original method, from inputs anyone can fetch again.

build/mumbai/pop_access.py read working files that were not kept. This script rebuilds the same
measure (two-step floating catchment, 800 / 1,200 / 1,600 m on the walking network) from:

  walking network, building floor area   an OpenStreetMap extract that contains Greater Mumbai
                                         (used: download.openstreetmap.fr, asia/india/maharashtra.osm.pbf,
                                         sequence 7432459, 27 Dec 2026, md5 f87e07cd004fb29daf3abc3cb71235ac)
  slum clusters                          datameet/Municipal_Spatial_Data, Mumbai/slumClusters.geojson
  wards and their 2011 residents         the map page itself (D.nta, m.pop)
  churches                               the map page (D.cong) now, and at an earlier git version (--ref)

Residents are placed as in the original: a 0.0015-degree grid inside each ward, weighted by mapped
residential floor area plus slum-cluster land, the slum weight set so that 41.8% of residents fall in
slum clusters (Census 2011). Each run uses the same network and residents, so the difference between
the two church lists is the effect of the changed listings alone.

  python3 build/mumbai/access_rebuild.py PBF SLUMS --ref GITREF --out access.json [--draws N --sens FILE]

access.json has the layout tools/rebuild/apply.py reads (1,200 m), plus "_limits" with the city-wide
figures and the Gap Index sensitivity rows for 800 and 1,600 m. --draws moves every approximate
church (placement 'area' within 800 m, 'near' within 200 m) at random N times and writes, per ward,
how often it stays in the stable top fifth.
"""
import argparse, collections, json, math, os, pickle, subprocess, sys, time
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import shape, Point, box
from shapely.ops import unary_union
from shapely.prepared import prep

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'rebuild'))
import gap as G
BW, BS, BE, BN = 72.76, 18.87, 73.02, 19.31
WALK_BAD = {'motorway', 'motorway_link', 'trunk_link', 'construction', 'proposed', 'raceway', 'bus_guideway', 'corridor',
            'platform', 'elevator', 'busway', 'abandoned', 'disused', 'razed'}
NORES = {'industrial', 'warehouse', 'commercial', 'office', 'retail', 'church', 'temple', 'mosque', 'school', 'hospital',
         'train_station', 'roof', 'garage', 'shed', 'construction', 'government', 'university', 'college'}
S = 0.0015; SC = np.array([110950., 105200.]); CAP = 300.0; LIMS = (800, 1200, 1600)


def extract(pbf, cache):
    if os.path.exists(cache): return pickle.load(open(cache, 'rb'))
    import osmium
    inb = lambda la, lo: BS <= la <= BN and BW <= lo <= BE
    nodes = {}; edges = []; grid = collections.defaultdict(float)
    def area(cs):
        a = 0
        for k in range(len(cs) - 1):
            (y1, x1), (y2, x2) = cs[k], cs[k + 1]; a += x1 * y2 - x2 * y1
        return abs(a) / 2 * 110950 * 105200
    class H(osmium.SimpleHandler):
        def way(s, w):
            if not len(w.tags): return
            t = {x.k: x.v for x in w.tags}
            try: cs = [(nd.lat, nd.lon) for nd in w.nodes]
            except Exception: return
            if not cs or not (inb(*cs[0]) or inb(*cs[-1])): return
            hw = t.get('highway')
            if hw and hw not in WALK_BAD and t.get('foot') != 'no' and t.get('access') not in ('private', 'no') and t.get('area') != 'yes':
                ids = [nd.ref for nd in w.nodes]
                for k in range(len(ids) - 1):
                    (la1, lo1), (la2, lo2) = cs[k], cs[k + 1]; nodes[ids[k]] = (la1, lo1); nodes[ids[k + 1]] = (la2, lo2)
                    edges.append((ids[k], ids[k + 1], math.hypot((la1 - la2) * 110950, (lo1 - lo2) * 105200)))
            b = t.get('building')
            if b and w.is_closed() and b not in NORES:
                la = sum(c[0] for c in cs) / len(cs); lo = sum(c[1] for c in cs) / len(cs)
                if inb(la, lo):
                    try: lv = max(1, min(60, float(t.get('building:levels', ''))))
                    except ValueError: lv = 1
                    grid[(int(la / S), int(lo / S))] += area(cs) * lv
    H().apply_file(pbf, locations=True, idx='flex_mem')
    out = (nodes, edges, dict(grid)); pickle.dump(out, open(cache, 'wb')); return out


def load_page(ref=None):
    rel = 'mumbai/index.html'; p = os.path.join(ROOT, rel)
    if ref:
        p = os.path.join(os.path.dirname(ARGS.out), 'ref_page.html')
        open(p, 'wb').write(subprocess.run(['git', '-C', ROOT, 'show', f'{ref}:{rel}'], capture_output=True, check=True).stdout)
    return G.load(p)


def residents(D, grid, slums):
    slum = unary_union([shape(f['geometry']).buffer(0) for f in json.load(open(slums))['features']]); ps = prep(slum)
    CELLS = []
    for f in D['nta']['features']:
        g = shape(f['geometry']).buffer(0); pg = prep(g); pop = f['properties']['m']['pop'][0]; x0, y0, x1, y1 = g.bounds; cells = []
        for i in range(int(y0 / S), int(y1 / S) + 1):
            for j in range(int(x0 / S), int(x1 / S) + 1):
                c = Point((j + .5) * S, (i + .5) * S)
                if not pg.contains(c): continue
                b = box(j * S, i * S, (j + 1) * S, (i + 1) * S)
                cells.append((c.y, c.x, grid.get((i, j), 0), b.intersection(slum).area * 110950 * 105200 if ps.intersects(b) else 0))
        if not cells:
            c = g.representative_point(); cells = [(c.y, c.x, 1, 0)]
        CELLS.append((pop, cells))
    def place(K):
        pts = []; ids = []; sl = []
        for n, (pop, cells) in enumerate(CELLS):
            b = np.array([x[2] for x in cells], float); s_ = np.array([x[3] for x in cells], float) * K; w = b + s_
            if w.sum() <= 0: w = np.ones(len(cells)); s_ = np.zeros(len(cells))
            sl.append(100 * s_.sum() / w.sum())
            for (la, lo, _, __), v in zip(cells, w * pop / w.sum()):
                if v > 0: pts.append((la, lo, v)); ids.append(n)
        return pts, ids, sl, sum(s * p for s, (p, _) in zip(sl, CELLS)) / sum(p for p, _ in CELLS)
    lo_, hi_ = 0.01, 50.
    for _ in range(40):
        K = (lo_ * hi_) ** .5; t = place(K)[3]
        if t < 41.8: lo_ = K
        else: hi_ = K
    pts, ids, sl, t = place(K); print('slum factor', round(K, 3), 'slum share', round(t, 2), flush=True)
    return np.array(pts), np.array(ids), sl


def main():
    t0 = time.time(); D = load_page(); K = G.keys(D); F = D['nta']['features']
    nodes, edges, grid = extract(ARGS.pbf, os.path.join(os.path.dirname(ARGS.out), 'osm_extract.pkl'))
    print('walk nodes', len(nodes), 'edges', len(edges), 'building cells', len(grid), round(time.time() - t0), 's', flush=True)
    P, PS, slum_share = residents(D, grid, ARGS.slums)
    nid = np.fromiter(nodes.keys(), dtype=np.int64); ix = {k: i for i, k in enumerate(nid)}; N = np.array([nodes[k] for k in nid]); n = len(N)
    e0 = np.array([ix[a] for a, _, _ in edges]); e1 = np.array([ix[b] for _, b, _ in edges]); w = np.array([d for _, _, d in edges])
    M = coo_matrix((np.r_[w, w], (np.r_[e0, e1], np.r_[e1, e0])), shape=(n, n)).tocsr(); kt = cKDTree(N * SC)
    pd_, pn = kt.query(P[:, :2] * SC); pdc = np.minimum(pd_, CAP)
    print('resident points', len(P), round(P[:, 2].sum()), 'median snap m', round(float(np.median(pd_)), 1), flush=True)
    order = np.argsort(pn); pn_s = pn[order]; st = np.searchsorted(pn_s, np.arange(n)); en = np.searchsorted(pn_s, np.arange(n), side='right')
    cache = {}
    def reach(src):
        todo = [u for u in np.unique(src) if u not in cache]
        for k in range(0, len(todo), 48):
            ch = todo[k:k + 48]; Dm = dijkstra(M, indices=ch, limit=max(LIMS))
            for r_, u in enumerate(ch):
                row = Dm[r_]; nd = np.where(np.isfinite(row))[0]; nd = nd[en[nd] > st[nd]]
                cache[u] = (np.concatenate([order[st[q]:en[q]] for q in nd]), np.repeat(row[nd], en[nd] - st[nd])) if len(nd) else (np.array([], int), np.array([]))
            del Dm
    def run(C, lim, drop=True):
        """C: array of (lat, lon). Returns per-ward ppc, beyond, and the city-wide pair."""
        cd, cn = kt.query(C * SC); reach(cn)
        Ai = np.zeros(len(P)); nearest = np.full(len(P), np.inf)
        for j in range(len(C)):
            pp, dd = cache[cn[j]]; d = dd + pdc[pp] + min(cd[j], CAP); mk = d <= lim; pp, d = pp[mk], d[mk]
            np.add.at(Ai, pp, 1 / max(P[pp, 2].sum(), 1)); np.minimum.at(nearest, pp, d)
        ppc = []; bey = []
        for i in range(len(F)):
            mk = PS == i; ww = P[mk, 2]; tot = ww.sum(); acc = (Ai[mk] * ww).sum() / tot
            ppc.append(1 / acc if acc > 0 else None); bey.append(100 * ww[nearest[mk] > lim].sum() / tot)
        if drop:
            for u in set(cn.tolist()) - KEEP: cache.pop(u, None)
        return ppc, bey, dict(beyond=100 * P[nearest > lim, 2].sum() / P[:, 2].sum(), res=float(P[nearest > lim, 2].sum()))
    cong = lambda d: np.array([(c['la'], c['lo']) for c in d['cong']])
    now = cong(D); Dref = load_page(ARGS.ref); ref = cong(Dref)
    KEEP = set(kt.query(np.vstack([now, ref]) * SC)[1].tolist())
    print('churches now', len(now), 'ref', len(ref), flush=True)
    res = {lim: {nm: run(C, lim, drop=False) for nm, C in (('now', now), ('ref', ref))} for lim in LIMS}
    print('walk search done', round(time.time() - t0), 's', flush=True)
    # Gap Index from rebuilt figures: residents per church within the walk, and the page's slum share
    ranked = [i for i, f in enumerate(F) if f['properties'].get('gr')]
    slum_pub = [F[i]['properties']['m']['slum'][0] for i in ranked]; slum_land = [F[i]['properties']['m']['slumland'][0] for i in ranked]
    def gapof(ppc, need=slum_pub):
        v = [ppc[i] for i in ranked]; fill = max(x for x in v if x) * 1.5
        C = np.vstack([G.pct([x if x else fill for x in v]), G.pct(need)]).T; return (C,) + G.gap(C)
    top5 = len(ranked) // 5; topk = round(len(ranked) * .15)
    def sens(nm):
        C, g, *_ = gapof(res[1200][nm][0]); out = {}; top = set(np.argsort(-g)[:topk])
        for label, g2 in (('Walk limit 10 minutes (800 m)', gapof(res[800][nm][0])[1]), ('Walk limit 20 minutes (1,600 m)', gapof(res[1600][nm][0])[1]),
                          ('Slum share by land instead of by residents', gapof(res[1200][nm][0], slum_land)[1]),
                          ('Only slum share', C[:, 1]), ('Only residents per church', C[:, 0])):
            out[label] = [round(G.spear(g, g2), 3), len(top & set(np.argsort(-g2)[:topk]))]
        return out
    final = {}
    for i, k in enumerate(K):
        a, b = res[1200]['now'], res[1200]['ref']
        final[k] = dict(ppc=a[0][i], beyond=a[1][i], ppc_ref=b[0][i], beyond_ref=b[1][i])
    a, b = res[1200]['now'][2], res[1200]['ref'][2]
    final['_all'] = dict(beyond=a['beyond'], res=a['res'], beyond_ref=b['beyond'], res_ref=b['res'])
    final['_limits'] = {str(l): dict(now=res[l]['now'][2], ref=res[l]['ref'][2]) for l in LIMS}
    final['_sens'] = dict(now=sens('now'), ref=sens('ref'))
    final['_slum_share_rebuilt'] = {k: round(s, 2) for k, s in zip(K, slum_share)}
    final['_meta'] = dict(city='mumbai', ref=ARGS.ref, pbf=os.path.basename(ARGS.pbf), limit_m=1200, seconds=round(time.time() - t0))
    json.dump(final, open(ARGS.out, 'w')); print('wrote', ARGS.out, {l: (round(res[l]['now'][2]['beyond'], 2), round(res[l]['ref'][2]['beyond'], 2)) for l in LIMS}, flush=True)
    if ARGS.draws:
        apx = [j for j, c in enumerate(D['cong']) if c.get('p') in ('area', 'near')]; rad = [800 if D['cong'][j]['p'] == 'area' else 200 for j in apx]
        rng = np.random.default_rng(20261227); base = gapof(res[1200]['now'][0]); base_cc = base[4] <= top5; base_rank = base[2]
        stay = np.zeros(len(ranked)); ranks = []; citybey = []
        for d in range(ARGS.draws):
            C = now.copy()
            for j, r in zip(apx, rad):
                rr = r * math.sqrt(rng.random()); th = rng.random() * 2 * math.pi
                C[j, 0] += rr * math.sin(th) / SC[0]; C[j, 1] += rr * math.cos(th) / SC[1]
            ppc, bey, al = run(C, 1200); g = gapof(ppc); stay += (g[4] <= top5); ranks.append(g[2]); citybey.append(al['beyond'])
            if d % 10 == 9: print('draw', d + 1, round(time.time() - t0), 's', flush=True)
        ranks = np.array(ranks); rows = []
        for q, i in enumerate(ranked):
            p = F[i]['properties']
            rows.append(dict(ward=p['n'], rank=int(base_rank[q]), stable=bool(base_cc[q]), stable_share=round(float(stay[q] / ARGS.draws), 2),
                             rank_p5=int(np.percentile(ranks[:, q], 5)), rank_p95=int(np.percentile(ranks[:, q], 95))))
        json.dump(dict(draws=ARGS.draws, moved=len(apx), city_beyond_p5=float(np.percentile(citybey, 5)), city_beyond_p95=float(np.percentile(citybey, 95)),
                       city_beyond=res[1200]['now'][2]['beyond'], wards=rows), open(ARGS.sens, 'w'))
        print('wrote', ARGS.sens, flush=True)


if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('pbf'); a.add_argument('slums'); a.add_argument('--ref', required=True); a.add_argument('--out', required=True)
    a.add_argument('--draws', type=int, default=0); a.add_argument('--sens'); ARGS = a.parse_args(); main()
