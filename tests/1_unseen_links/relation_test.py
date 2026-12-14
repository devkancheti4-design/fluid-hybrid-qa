"""Fair test: can the enwik9 map work out a relation it was never given?
Hide 2,000 links picked at random (fixed seed). Remove them from the map. For each hidden link A -> B,
the map ranks every article as the missing target of A using only the links that remain.
  MAP: count chains A -> M -> X (if A links M and M links X, guess A links X); ties broken by popularity.
  POPULARITY: rank X by how many articles link to it, ignoring A entirely (the no-reasoning guesser).
  RANDOM: Hits@10 = 10 / number of articles.
Score: Hits@10 (true B in the top 10 of ~150,000), Hits@1, MRR. Graded only against the real hidden links.
Verdict (fixed before running): PASS if MAP Hits@10 > POPULARITY Hits@10 and the paired sign test p < 0.01."""
import sqlite3, random, math, json, sys, time, hashlib
DB, OUT = sys.argv[1], sys.argv[2]
SEED, N, K, PACE = 20261214, 2000, 10, 0.02
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
rng = random.Random(SEED)
held = rng.sample(edges, N)
hs = set(held)
out, indeg = {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, []).append(d); indeg[d] = indeg.get(d, 0) + 1
key = {x: hashlib.sha256(f"{SEED}:{x}".encode()).digest() for x in names}
order = sorted(names, key=lambda x: (-indeg.get(x, 0), key[x]))
pos = {x: i for i, x in enumerate(order)}
NN = len(names)
print(f"map: {NN:,} articles, {len(edges):,} links; hidden {N:,} links (seed {SEED}); map keeps {len(edges)-N:,}", flush=True)
print(f"random guessing Hits@{K} = {100*K/NN:.4f}%\n", flush=True)

def pop_rank(B, removed):
    return pos[B] - sum(1 for x in removed if pos[x] < pos[B]) + 1

rows, t0 = [], time.time()
for i, (A, B) in enumerate(held, 1):
    outA = set(out.get(A, ()))
    sc, via = {}, {}
    for M in outA:
        for X in out.get(M, ()):
            if X != A and X not in outA:
                sc[X] = sc.get(X, 0) + 1; via.setdefault(X, M)
    sB = sc.get(B, 0)
    if sB:
        mrank = 1 + sum(1 for X, s in sc.items() if (s, -pos[X]) > (sB, -pos[B]))
    else:
        mrank = 1 + len(sc) + pop_rank(B, {A} | outA | set(sc)) - 1
    prank = pop_rank(B, {A} | outA)
    top = max(sc, key=lambda X: (sc[X], -pos[X])) if sc else order[0]
    rows.append(dict(A=names[A], B=names[B], map_rank=mrank, pop_rank=prank, chains=sB,
                     via=names[via[B]] if sB else None, map_top=names[top]))
    mh = sum(r["map_rank"] <= K for r in rows); ph = sum(r["pop_rank"] <= K for r in rows)
    tag = "MAP FOUND " if mrank <= K else "missed    "
    chain = f"{names[A]} -> {names[via[B]]} -> {names[B]}" if sB else f"{names[A]} -> ? (true: {names[B]})"
    print(f"[{i:4d}] {tag} rank {mrank:>6,}  {chain[:90]:<90}  | map {100*mh/i:5.1f}%  popularity {100*ph/i:4.1f}%", flush=True)
    time.sleep(PACE)

def hits(k, f): return sum(r[f] <= k for r in rows) / N
def mrr(f): return sum(1 / r[f] for r in rows) / N
mo = sum(r["map_rank"] <= K < r["pop_rank"] for r in rows); po = sum(r["pop_rank"] <= K < r["map_rank"] for r in rows)
n = mo + po
p = min(1.0, 2 * sum(math.comb(n, j) for j in range(0, min(mo, po) + 1)) / 2 ** n) if n else 1.0
res = dict(articles=NN, links=len(edges), hidden=N, seed=SEED,
           map=dict(hits10=hits(K, "map_rank"), hits1=hits(1, "map_rank"), mrr=mrr("map_rank")),
           popularity=dict(hits10=hits(K, "pop_rank"), hits1=hits(1, "pop_rank"), mrr=mrr("pop_rank")),
           random_hits10=K / NN, map_only=mo, popularity_only=po, sign_p=p,
           verdict="PASS" if hits(K, "map_rank") > hits(K, "pop_rank") and p < 0.01 else "FAIL")
json.dump(dict(result=res, rows=rows), open(OUT, "w"), indent=1)
print("\n================ RESULT ================")
for m in ("map", "popularity"):
    r = res[m]; print(f"{m:<11} Hits@10 {100*r['hits10']:5.1f}%   Hits@1 {100*r['hits1']:5.1f}%   MRR {r['mrr']:.3f}")
print(f"random      Hits@10 {100*K/NN:.4f}%")
print(f"map found, popularity missed: {mo}   popularity found, map missed: {po}   sign test p = {p:.2g}")
print(f"VERDICT: {res['verdict']}  (the map {'works out' if res['verdict']=='PASS' else 'does not show it works out'} links it was never given)")
