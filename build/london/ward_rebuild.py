#!/usr/bin/env python3
"""Rebuild London's ward figures from the current church list (28 Dec 2026).

The original December 2026 scripts were not kept, so the method was rebuilt and checked against the
stored figures. What comes back exactly: ward residents and non-Christian share (684 of 684 wards), the
percentile rule, the index, the 25 robust wards, "needed by 2041". What comes back closely: people per
nearby church (median difference 2.9%, rank correlation 0.99; the original small-area centre points are
not recorded) and residents more than 1 km from a worship place (correlation 0.99).

So that a ward does not move only because the rebuilt model differs a little from the lost one, each
modelled figure is the STORED figure times (or plus) the model's change between two church lists:
  before  the places the stored figures were built on (before the December postcode moves)
  now     london/data/churches.json (points moved, duplicates merged)
Everything built on those figures is then worked out again.

Inputs here: lsoa_2021.csv (ONS Census 2021 TS030, ONS LSOA 2021 points, ONS LSOA to 2024 ward lookup;
Open Government Licence v3.0), lsoa_grid.npz (LSOA of each 100 m cell), before_2026_12_28.json.gz.
Writes: wards.json, ward_languages.json, the LD3 and LD4 blocks in london/index.html, UR7 in london/ur7.js
and london/data/review/london_ward_changes_2026_12_28.csv.
Needs numpy and scipy. Usage: python3 build/london/ward_rebuild.py [--check]
"""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import rankdata, spearmanr

HERE = Path(__file__).resolve().parent
LON = HERE.parents[1] / "london"
KX, KY = np.cos(np.radians(51.5)) * 111320, 111200
BW = 500  # Gaussian decay in metres, cut at 1 km: the best fit to the stored figures
SEED = 20261228

B = json.loads(gzip.open(HERE / "before_2026_12_28.json.gz").read())
W0 = B["wards"]
nW = len(W0)
wi = {w["c"]: i for i, w in enumerate(W0)}
col = lambda k: np.array([w[k] if w[k] is not None else np.nan for w in W0], float)
LS = list(csv.DictReader(open(HERE / "lsoa_2021.csv")))
lat, lon = (np.array([float(r[k]) for r in LS]) for k in ("lat", "lon"))
pop, non, oth = (np.array([int(r[k]) for r in LS]) for k in ("residents", "no_religion", "other_religion"))
lwi = np.array([wi[r["ward24"]] for r in LS])
agg = lambda v: np.bincount(lwi, v, nW)
wpop = agg(pop)
counted0 = defaultdict(lambda: True, {n: c for n, _, c in B["records"]})  # a church added since then counts
size = lambda s: 1.0 if not s else min(4.0, max(0.25, (s / 60000) ** 0.5))


def access(P, wt):
    d = np.hypot((lon[:, None] - P[None, :, 1]) * KX, (lat[:, None] - P[None, :, 0]) * KY)
    near = d <= 1000
    f = np.where(near, np.exp(-0.5 * (d / BW) ** 2), 0)
    out = {"reach": agg(near.sum(1) * pop) / wpop}
    for k, q in (("b", non + oth), ("n", non), ("o", oth)):
        den = (f * q[:, None]).sum(0)
        r = np.where(den > 0, 1 / np.where(den > 0, den, 1), 0)
        out[k] = agg((f * r).sum(1) * pop) / wpop
        out[k + "s"] = agg((f * r * wt).sum(1) * pop) / wpop
    return out


CELL = np.load(HERE / "lsoa_grid.npz")["cell"].astype(int)
G = B["ld3"]["gap"]
cla = G["lat0"] - (np.arange(CELL.shape[0]) + .5) * G["dlat"]
clo = G["lon0"] + (np.arange(CELL.shape[1]) + .5) * G["dlon"]
per = np.bincount(CELL[CELL >= 0], minlength=len(LS))
DEN = np.where(CELL >= 0, (pop / np.maximum(per, 1))[CELL], 0)


def far(P):
    Y, X = np.meshgrid(cla, clo, indexing="ij")
    d, _ = cKDTree(np.c_[P[:, 1] * KX, P[:, 0] * KY]).query(np.c_[X.ravel() * KX, Y.ravel() * KY])
    return (d.reshape(X.shape) > 1000) & (CELL >= 0)


def neighbours():
    feats = json.loads((LON / "data/ward_boundaries.geojson").read_text(encoding="utf-8"))["features"]
    vert, cen = {}, np.zeros((nW, 2))
    for f in feats:
        i, g = wi[f["properties"]["ward24_code"]], f["geometry"]
        for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            for ring in poly:
                for x, y in ring:
                    vert.setdefault((round(x, 5), round(y, 5)), set()).add(i)
    for k in (0, 1):
        cen[:, k] = agg((lat, lon)[k] * pop) / wpop
    A = [set() for _ in range(nW)]
    for s in vert.values():
        for i in s:
            A[i] |= s - {i}
    xy = np.c_[cen[:, 1] * KX, cen[:, 0] * KY]
    t = cKDTree(xy)
    knn = [set(q[1:]) for q in t.query(xy, 7)[1]]
    band = [set(q) - {i} or knn[i] for i, q in enumerate(t.query_ball_point(xy, 2500))]
    return [[sorted(s) for s in N] for N in (A, knn, band)]


def moran(v, N, perms):
    z = (v - v.mean()) / v.std()
    rng = np.random.default_rng(SEED)
    lag = np.array([z[s].mean() if s else 0 for s in N])
    p = np.ones(nW)
    for i, s in enumerate(N):
        if s:
            o = np.delete(z, i)
            sim = o[rng.integers(0, nW - 1, (perms, len(s)))].mean(1)
            c = (sim >= lag[i]).sum()
            p[i] = (min(c, perms - c) + 1) / (perms + 1)
    lab = np.array([("H" if a > 0 else "L") + ("H" if b > 0 else "L") for a, b in zip(z, lag)])
    return p, lab


def simple(v, N):
    p, lab = moran(v, N[0], 999)
    return np.where(p < .05, lab, "ns")


def strict(v, N):
    votes = []
    for n in N:
        p, lab = moran(v, n, 9999)
        o = np.argsort(p)
        ok = p[o] <= .05 * np.arange(1, nW + 1) / nW
        cut = p[o][ok].max() if ok.any() else -1
        votes.append(np.where(p <= cut, lab, "ns"))
    out = np.full(nW, "ns", dtype="<U2")
    for i in range(nW):
        k, c = Counter(v[i] for v in votes).most_common(1)[0]
        if c >= 2:
            out[i] = k
    return out


# 9 figures are kept before ranking, so wards that tie also tie on processors that round the last digit another way
nine = lambda v: np.array([float(f"{x:.9g}") for x in np.ravel(v)]).reshape(np.shape(v))
pr = lambda v: rankdata(nine(v)) / nW * 100
rank = lambda v: rankdata(-nine(v), "min")


def ranges(P):
    w = np.random.default_rng(SEED).dirichlet([4] * 4, 1000)
    R = np.array([rankdata(-nine(P @ x)) for x in w])
    return np.percentile(R, 5, 0), np.percentile(R, 95, 0)


def main():
    D = json.loads((LON / "data/churches.json").read_text(encoding="utf-8"))
    places = [r for r in D if r["pc"]]
    P0 = np.array([[p[1], p[2]] for p in B["places"] if p[4]])
    P1 = np.array([[r["lat"], r["lon"]] for r in places if counted0[str(r["n"])]])
    m0 = access(P0, np.array([size(p[5]) for p in B["places"] if p[4]]))
    m1 = access(P1, np.array([size(r.get("spend3")) for r in places if counted0[str(r["n"])]]))
    W = [dict(w) for w in W0]
    # church counts: stored count, less records that left the ward, plus records that came in
    for k, before, now in (
            ("chc", Counter(p[3] for p in B["places"] if p[4]), Counter(r["wc"] for r in places if counted0[str(r["n"])])),
            ("ch", Counter(c for _, c, ok in B["records"] if ok), Counter(r["wc"] for r in D if counted0[str(r["n"])]))):
        for w in W:
            w[k] = float(max(0, w[k] + now[w["c"]] - before[w["c"]]))
    chc = np.array([w["chc"] for w in W])
    nonchr = agg(non + oth)
    model = {}
    for f, k in (("wg", "b"), ("wgn", "n"), ("wgo", "o")):
        ratio = np.where((m0[k] > 0) & (m1[k] > 0), m0[k] / np.where(m1[k] > 0, m1[k], 1), 1)
        model[k] = col(f) * ratio
    reach = np.maximum(0, col("reach") + m1["reach"] - m0["reach"])
    P = {"P1": col("P1"), "P2": col("P2"), "P4": col("P4"), "P1n": col("P1n"), "P1o": col("P1o"),
         "P3b": pr(model["b"]), "P3n": pr(model["n"]), "P3o": pr(model["o"])}
    for k in "bno":  # size-weighted versions: stored percentile plus the model's change
        P[f"P3{k}s"] = np.clip(col(f"P3{k}s") + pr(-m1[k + "s"]) - pr(-m0[k + "s"]), 0, 100)
    base = {"b": pr(col("nonchr")), "n": pr(col("none")), "o": pr(col("oth"))}
    imd, gr = pr(col("imd")), pr(col("gr"))
    M = np.c_[base["b"], imd, P["P3b"], gr]
    M0 = np.c_[base["b"], imd, pr(col("wg")), gr]
    idx, idx0 = M.mean(1), M0.mean(1)
    rk = rank(idx)
    FIX = [[.25] * 4] + [[.4 if i == j else .2 for j in range(4)] for i in range(4)]
    robf = lambda M: np.all([rank(M @ np.array(f)) <= 50 for f in FIX], 0)
    N = neighbours()
    s0, s1 = simple(idx0, N), simple(idx, N)
    t0, t1 = strict(idx0, N), strict(idx, N)
    for i, w in enumerate(W):
        if chc[i] != W0[i]["chc"]:  # stored per-church figure kept to the digit where the count is unchanged
            w["npc"] = round(float(nonchr[i] / max(1, chc[i])), 1)
        w["wg"], w["wgn"], w["wgo"] = (float(round(model[k][i])) for k in "bno")
        w["reach"] = round(float(reach[i]), 1)
        for k in ("P3b", "P3n", "P3o", "P3bs", "P3ns", "P3os"):
            w[k] = round(float(P[k][i]), 1)
        w["P3"] = w["P3b"]
        w["idx"], w["rk"] = round(float(idx[i]), 1), int(rk[i])
        if s0[i] != s1[i]:
            w["lisa"] = str(s1[i])
    for w, r in zip(W, robf(M)):
        w["rob"] = bool(r)
    for k in "bno":
        for s in ("", "s"):
            lo, hi = ranges(np.c_[base[k], imd, P[f"P3{k}{s}"], gr])
            for w, a, b in zip(W, lo, hi):
                w[f"lo_{k}{s}"], w[f"hi_{k}{s}"] = int(round(a)), int(round(b))
    # one confirmed church per R residents: the London average every scenario is measured against
    R = round(float(wpop.sum()) / chc.sum())
    L4 = {c: list(v) for c, v in B["ld4"]["ward"].items()}
    U = {c: list(v) for c, v in B["ur7"]["w"].items()}
    short = lambda X, n: int(max(0, np.ceil(X / R) - n))
    for i, w in enumerate(W):
        a, u, n = L4[w["c"]], U[w["c"]], int(w["chc"])
        dn = n - a[5]
        a[5], a[6], a[7] = n, short(a[2], n), round(max(0, a[2] - a[0]) / R, 1)
        u[0], u[1], u[4] = short(a[0], n), a[6], short(a[0] + u[12], n)
        u[5] = max(0, u[5] - dn) if u[5] > 0 else 0  # expected churches held; only the count inside the ward changes
        u[2], u[3] = min(u[1], u[4], u[5]), short(a[4], n)
        if t0[i] != t1[i]:
            u[6] = str(t1[i])
        u[7] = u[7] if u[6] == "HH" else 0
        u[8], u[9] = min(u[8], w["rk"]), max(u[9], w["rk"])
    T = lambda j: sum(u[j] for u in U.values())
    um = dict(B["ur7"]["m"], R=R, gap21_total=T(0), need_total=T(1), lo_total=T(2), hi_total=T(3),
              lisa_counts={k: sum(u[6] == k for u in U.values()) for k in ("ns", "HH", "LL", "HL", "LH")}, hh_small=T(7))
    # 100 m cells more than 1 km from any worship place
    f0 = far(np.array([[p[1], p[2]] for p in B["places"]]))
    f1 = far(np.array([[r["lat"], r["lon"]] for r in places]))
    grid = np.zeros(CELL.shape, bool)
    for a, b, c in G["runs"]:
        grid[a, b:c + 1] = True
    grid = (grid & ~(f0 & ~f1)) | (f1 & ~f0 & (DEN >= G["th"] / 100))
    runs = []
    for y in np.where(grid.any(1))[0]:
        x = np.where(grid[y])[0]
        for s in np.split(x, np.where(np.diff(x) > 1)[0] + 1):
            runs.append([int(y), int(s[0]), int(s[-1])])
    res = G["res"] + float(DEN[f1].sum() - DEN[f0].sum())
    gap = dict(G, runs=runs, res=int(round(res / 500) * 500), pct=round(100 * res / float(wpop.sum()), 1))
    inl = CELL >= 0
    share = lambda f: np.bincount(lwi[CELL[inl]], np.where(f, DEN, 0)[inl], nW) / wpop * 100
    dg = share(f1) - share(f0)
    wgap = {c: round(min(100, max(0, v + float(dg[wi[c]]))), 1) + 0.0 for c, v in B["ld3"]["wgap"].items()}
    # Opportunity Areas: worship places inside each boundary
    page = (LON / "index.html").read_text(encoding="utf-8")
    ur = (LON / "ur7.js").read_text(encoding="utf-8")

    def block(text, name):
        i = text.index("{", text.index(name))
        o, e = json.JSONDecoder().raw_decode(text[i:])
        return o, i, i + e

    def inside(g, pt):
        hit = False
        for poly in g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]:
            for ring in poly:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                    if (y1 > pt[0]) != (y2 > pt[0]) and pt[1] < (x2 - x1) * (pt[0] - y1) / (y2 - y1) + x1:
                        hit = not hit
        return hit

    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    o4, i, j = block(page, "window.LD4={")
    oa_err = 0
    for o, c in zip(o4["oa"], B["ld4"]["oa"]):
        if c is not None:
            b0, b1 = (sum(inside(o["g"], p) for p in Q) for Q in (P0, P1))
            oa_err += b0 != c
            o["chc"] = max(0, c + b1 - b0)
    o4["ward"], o4["R"] = L4, R
    page = page[:i] + dump(o4) + page[j:]
    o3, i, j = block(page, "window.LD3={")
    o3["gap"], o3["wgap"] = gap, wgap
    page = page[:i] + dump(o3) + page[j:]
    ou, i, j = block(ur, "window.UR7=")
    ou["w"], ou["m"] = U, um
    ur = ur[:i] + dump(ou) + ur[j:]
    # languages: churches tagged with each language, by borough
    lang0 = {(b, l): c for b, l, c in B["lang"]}
    lang1 = Counter((r["borough"], l) for r in D for l in r.get("lg") or [])
    lt = (LON / "data/ward_languages.json").read_text(encoding="utf-8")
    L = json.loads(lt)
    L["rows"] = [r[:4] + [max(0, r[4] + lang1[(r[0], r[1])] - lang0.get((r[0], r[1]), 0))] + r[5:] for r in B["lang_rows"]]
    langs = json.dumps(L, ensure_ascii=False, indent=1) + "\n" if lt.startswith("{\n") else dump(L) + ("\n" if lt.endswith("\n") else "")
    log = ["ward,name,borough,churches_before,churches_now,per_nearby_church_before,per_nearby_church_now,index_before,index_now,rank_before,rank_now"]
    for a, b in zip(W0, W):
        log.append(",".join(f'"{x}"' if "," in str(x) else str(x) for x in (a["c"], a["n"], a["b"], int(a["chc"]), int(b["chc"]), int(a["wg"]), int(b["wg"]), a["idx"], b["idx"], a["rk"], b["rk"])))
    out = {LON / "data/wards.json": dump(W) + "\n", LON / "index.html": page, LON / "ur7.js": ur,
           LON / "data/ward_languages.json": langs, LON / "data/review/london_ward_changes_2026_12_28.csv": "\n".join(log) + "\n"}
    bad = [p.name for p, t in out.items() if not p.exists() or p.read_text(encoding="utf-8") != t]
    if "--check" in sys.argv:
        if bad:
            sys.exit("ward figures are out of date: " + ", ".join(bad))
        print("ward figures up to date")
        return
    for p, t in out.items():
        p.write_text(t, encoding="utf-8")
    dr = np.abs(rk - col("rk"))
    v0 = 1 / np.where(m0["b"] > 0, m0["b"], np.nan)
    print(f"model against stored: per nearby church median diff {np.nanmedian(abs(v0 / col('wg') - 1)):.3f}, rank corr {spearmanr(v0, col('wg'), nan_policy='omit')[0]:.3f};"
          f" index {np.abs(idx0 - col('idx')).max():.2f}; robust {(robf(M0) != col('rob').astype(bool)).sum()} differ; strict clusters {Counter(t0)} agree {np.mean([a == b[6] for a, b in zip(t0, B['ur7']['w'].values())]):.3f}; opportunity areas {oa_err} differ")
    print("confirmed", int(chc.sum()), "counted", int(sum(w["ch"] for w in W)), "R", R, "wards without", int((chc == 0).sum()), "scenario", um)
    print("gap", gap["res"], gap["pct"], "runs", len(runs), "robust", sum(w["rob"] for w in W), "lisa", Counter(w["lisa"] for w in W), "median range", np.median([w["hi_b"] - w["lo_b"] for w in W]))
    print("rank change median", np.median(dr), "90%", np.percentile(dr, 90), "max", dr.max(), "corr", round(spearmanr(rk, col("rk"))[0], 4), "top 50 kept", int(((rk <= 50) & (col("rk") <= 50)).sum()))
    print("top 10", [w["n"] for w in sorted(W, key=lambda w: w["rk"])[:10]])
    print("robust out/in", [a["n"] for a, b in zip(W0, W) if a["rob"] and not b["rob"]], [a["n"] for a, b in zip(W0, W) if b["rob"] and not a["rob"]])


if __name__ == "__main__":
    main()
