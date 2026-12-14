"""More truth x more practice: does the map get better with more true relations and more practice? Time and size.
Fixed fresh exam: 2,000 multiple-choice questions (1 real hidden link + 4 popular decoys), never practised, hidden from every map.
TRUTH: the map keeps 25%, 50%, 75% or 100% of its true links (random subsets). SIZE = links x 8 bytes (two 4-byte ids).
PRACTICE: 0 (old weights 3,3,1,0.1,0), 500, 2,000, 10,000 or 30,000 practice questions; best of 540 weightings kept. Timed.
Verdicts (fixed before running), sign tests on the same 2,000 exam questions:
  MORE PRACTICE HELPS if full map with 30,000 practice beats full map with 0 practice, p < 0.01.
  MORE TRUTH HELPS    if full map beats the 25% map (both 30,000 practice), p < 0.01."""
import sqlite3, random, math, json, sys, time, itertools
import numpy as np
DB, SEED = sys.argv[1], 20261219
rng = random.Random(SEED)
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
eset = set(edges); indeg0 = {}
for s, d in edges: indeg0[d] = indeg0.get(d, 0) + 1
ok = lambda x: not names[x].startswith("art_") and not any(c.isdigit() for c in names[x])
pool = [e for e in edges if indeg0.get(e[0], 0) >= 50 and ok(e[0]) and ok(e[1])]
dst_pool = [d for _, d in edges if ok(d)]
def options(A, B):
    opts = {B}
    while len(opts) < 5:
        X = rng.choice(dst_pool)
        if X != A and (A, X) not in eset: opts.add(X)
    opts = sorted(opts, key=lambda x: names[x]); rng.shuffle(opts); return opts
picked = rng.sample(pool, 32000)
exam = [(A, B, options(A, B)) for A, B in picked[:2000]]
practice = [(A, B, options(A, B)) for A, B in picked[2000:]]
hs = set(picked)
keep_edges = [e for e in edges if e not in hs]
order = list(range(len(keep_edges))); rng.shuffle(order)
print(f"map has {len(edges):,} true links; exam 2,000 + practice up to 30,000 hidden from every map; pool {len(pool):,}\n", flush=True)
LABELS = ("chains/weighted", "links back", "shared linkers", "popularity", "hub-adjusted chains")
OLD = np.array([3, 3, 1, 0.1, 0.0])
GRID = [g for g in itertools.product((0, 1, 3), (0, 1, 3), (0, 0.3, 1), (-0.3, -0.1, 0, 0.1, 0.3), (0, 1, 3, 10)) if any(g)]
Wm = np.array(GRID, dtype=float).T
results, exam_right = [], {}
print(f"{'truth':>6} {'links':>10} {'size':>8} | {'practice':>8} {'practice time':>13} | {'exam right':>10} {'answer time':>12}", flush=True)
for frac in (0.25, 0.5, 0.75, 1.0):
    n = int(len(keep_edges) * frac)
    out, inn, indeg = {}, {}, {}
    for k in order[:n]:
        s, d = keep_edges[k]; out.setdefault(s, set()).add(d); inn.setdefault(d, set()).add(s); indeg[d] = indeg.get(d, 0) + 1
    def clues(A, X):
        aw = sum(1 / math.log(2 + len(out.get(M, ()))) for M in out.get(A, ()) if X in out.get(M, ()))
        back = 1.0 if A in out.get(X, ()) else 0.0
        sib = math.log1p(sum(1 for M in inn.get(A, ()) if X in out.get(M, ())))
        return [aw, back, sib, math.log1p(indeg.get(X, 0)), aw / math.log(2 + indeg.get(X, 0))]
    t = time.perf_counter(); FE = [(np.array([clues(A, X) for X in o]), o.index(B)) for A, B, o in exam]; feat_e = time.perf_counter() - t
    t = time.perf_counter(); FP = [(np.array([clues(A, X) for X in o]), o.index(B)) for A, B, o in practice]; feat_p = (time.perf_counter() - t) / len(practice)
    for npr in (0, 500, 2000, 10000, 30000):
        t = time.perf_counter()
        if npr == 0: w = OLD
        else:
            right = np.zeros(len(GRID))
            for V, b in FP[:npr]: right += (V @ Wm).argmax(0) == b
            w = np.array(GRID[int(right.argmax())], dtype=float)
        ptime = (time.perf_counter() - t) + feat_p * npr
        t = time.perf_counter(); r = [int(np.argmax(V @ w)) == b for V, b in FE]; atime = (time.perf_counter() - t + feat_e) / len(FE)
        exam_right[(frac, npr)] = r
        results.append(dict(truth=frac, links=n, size_mb=n * 8 / 1e6, practice=npr, practice_s=ptime, exam=sum(r), answer_ms=1000 * atime, weights=w.tolist()))
        print(f"{int(frac*100):>5}% {n:>10,} {n*8/1e6:>6.1f}MB | {npr:>8,} {ptime:>11.2f} s | {sum(r):>5}/2000 {1000*atime:>9.3f} ms", flush=True)
    if frac == 1.0:
        L = "abcde"; print("\nsample answers from the full map after 30,000 practice:")
        for (A, B, o), (V, b) in list(zip(exam, FE))[:6]:
            j = int(np.argmax(V @ w)); print(f"  {names[A][:30]:<30} -> picked {names[o[j]][:34]:<34} {'RIGHT' if j == b else 'wrong (real: ' + names[B][:30] + ')'}")
def sign(a, b):
    up = sum(x and not y for x, y in zip(a, b)); dn = sum(y and not x for x, y in zip(a, b)); m = up + dn
    return up, dn, (min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0)
u1, d1, p1 = sign(exam_right[(1.0, 30000)], exam_right[(1.0, 0)])
u2, d2, p2 = sign(exam_right[(1.0, 30000)], exam_right[(0.25, 30000)])
v1 = "MORE PRACTICE HELPS" if sum(exam_right[(1.0, 30000)]) > sum(exam_right[(1.0, 0)]) and p1 < 0.01 else "PRACTICE: NOT SHOWN"
v2 = "MORE TRUTH HELPS" if sum(exam_right[(1.0, 30000)]) > sum(exam_right[(0.25, 30000)]) and p2 < 0.01 else "TRUTH: NOT SHOWN"
print(f"\n{v1}: full map 30,000 practice vs 0 practice  (+{u1} / -{d1}, p = {p1:.2g})")
print(f"{v2}: full map vs 25% map, both 30,000 practice  (+{u2} / -{d2}, p = {p2:.2g})")
json.dump(dict(results=results, practice_verdict=v1, truth_verdict=v2, p_practice=p1, p_truth=p2), open("curve.json", "w"), indent=1)
