"""Fair test 3: does practice (steady learner) make the map better on links it was never given?
Hide 7,000 random links (new seed): 5,000 PRACTICE + 2,000 fresh EXAM links, all removed from the map.
Clues for candidate X (source A): chains A->M->X (log count), chains weighted 1/log(2+links of M), X links back to A,
siblings (M links to both A and X, log count), popularity of X (log in-links).
Practice: try every weighting on a fixed grid (216 settings) on the 5,000 practice links; keep the one with best practice Hits@10.
Exam: on the 2,000 exam links, compare FIXED (test 1's exact chain rule) vs PRACTISED (the kept weighting).
Verdict (fixed before running): PASS if PRACTISED Hits@10 > FIXED Hits@10 on the exam and the paired sign test p < 0.01."""
import sqlite3, random, math, json, sys, time, hashlib, itertools
import numpy as np
DB, OUT = sys.argv[1], sys.argv[2]
SEED, NP_, NT, K, PACE = 20261216, 5000, 2000, 10, 0.01
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
rng = random.Random(SEED)
hidden = rng.sample(edges, NP_ + NT)
practice, exam = hidden[:NP_], hidden[NP_:]
hs = set(hidden)
out, inn, indeg = {}, {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, []).append(d); inn.setdefault(d, []).append(s); indeg[d] = indeg.get(d, 0) + 1
key = {x: hashlib.sha256(f"{SEED}:{x}".encode()).digest() for x in names}
order = sorted(names, key=lambda x: (-indeg.get(x, 0), key[x]))
pos = {x: i for i, x in enumerate(order)}
print(f"map: {len(names):,} articles, {len(edges):,} links; hidden {NP_:,} practice + {NT:,} exam links (seed {SEED})", flush=True)

def pop_rank(B, removed):
    return pos[B] - sum(1 for x in removed if pos[x] < pos[B]) + 1

def fixed_rank(A, B):  # test 1's rule, unchanged
    outA = set(out.get(A, ())); sc = {}
    for M in outA:
        for X in out.get(M, ()):
            if X != A and X not in outA: sc[X] = sc.get(X, 0) + 1
    sB = sc.get(B, 0)
    if sB: return 1 + sum(1 for X, s in sc.items() if (s, -pos[X]) > (sB, -pos[B]))
    return len(sc) + pop_rank(B, {A} | outA | set(sc))

def clues(A):
    outA = set(out.get(A, ())); f = {}
    for M in outA:
        w = 1 / math.log(2 + len(out.get(M, ())))
        for X in out.get(M, ()):
            if X != A and X not in outA: v = f.setdefault(X, [0, 0.0, 0, 0]); v[0] += 1; v[1] += w
    for X in inn.get(A, ()):
        if X != A and X not in outA: f.setdefault(X, [0, 0.0, 0, 0])[2] = 1
    for M in inn.get(A, ()):
        for X in out.get(M, ()):
            if X != A and X not in outA: f.setdefault(X, [0, 0.0, 0, 0])[3] += 1
    Xs = list(f)
    V = np.array([[math.log1p(f[X][0]), f[X][1], f[X][2], math.log1p(f[X][3]), math.log1p(indeg.get(X, 0))] for X in Xs]).reshape(-1, 5)
    P = np.array([pos[X] for X in Xs], dtype=np.int64)
    return outA, Xs, V, P

def ranks(A, B, W):  # rank of B under every weighting column of W
    outA, Xs, V, P = clues(A)
    if B not in f_index(Xs): return np.full(W.shape[1], len(Xs) + pop_rank(B, {A} | outA | set(Xs)))
    b = Xs.index(B); S = V @ W; sB = S[b]
    return 1 + (S > sB).sum(0) + ((S == sB) & (P[:, None] < P[b])).sum(0)
f_index = set

LABELS = ("chains", "chains/weighted", "links back", "siblings", "popularity")
GRID = [g for g in itertools.product((0, 1), (0, 1, 3), (0, 1, 3, 10), (0, 0.3, 1), (0, 0.1, 0.3)) if any(g)]
W = np.array(GRID, dtype=float).T
print(f"\n=== PRACTICE: {len(GRID)} weightings tried on 5,000 practice links ===", flush=True)
hits = np.zeros(len(GRID)); base = GRID.index((1, 0, 0, 0, 0))
for i, (A, B) in enumerate(practice, 1):
    hits += ranks(A, B, W) <= K
    if i % 250 == 0:
        b = int(hits.argmax())
        print(f"practice {i:5,}/{NP_:,}   chain-rule setting {100*hits[base]/i:5.1f}%   best so far {100*hits[b]/i:5.1f}%  = "
              + "  ".join(f"{l} {x:g}" for l, x in zip(LABELS, GRID[b])), flush=True)
        time.sleep(PACE * 20)
best = int(hits.argmax()); wbest = W[:, [best]]
print(f"\nkept weighting: " + "  ".join(f"{l} {x:g}" for l, x in zip(LABELS, GRID[best])) + f"   (practice Hits@10 {100*hits[best]/NP_:.1f}%)", flush=True)

print("\n=== EXAM: 2,000 fresh hidden links, never practised ===", flush=True)
rows = []
for i, (A, B) in enumerate(exam, 1):
    fr = fixed_rank(A, B); lr = int(ranks(A, B, wbest)[0])
    rows.append(dict(A=names[A], B=names[B], fixed_rank=fr, practised_rank=lr))
    fh = sum(r["fixed_rank"] <= K for r in rows); lh = sum(r["practised_rank"] <= K for r in rows)
    tag = "BETTER" if lr < fr else ("worse " if lr > fr else "same  ")
    print(f"[{i:4d}] {tag} fixed {fr:>7,} -> practised {lr:>7,}  {names[A][:34]:<34} -> {names[B][:34]:<34} | fixed {100*fh/i:5.1f}%  practised {100*lh/i:5.1f}%", flush=True)
    time.sleep(PACE)

def h(k, f): return sum(r[f] <= k for r in rows) / NT
def mrr(f): return sum(1 / r[f] for r in rows) / NT
lo = sum(r["practised_rank"] <= K < r["fixed_rank"] for r in rows); fo = sum(r["fixed_rank"] <= K < r["practised_rank"] for r in rows)
n = lo + fo
p = min(1.0, 2 * sum(math.comb(n, j) for j in range(0, min(lo, fo) + 1)) / 2 ** n) if n else 1.0
res = dict(practice=NP_, exam=NT, seed=SEED, grid=len(GRID), kept=dict(zip(LABELS, GRID[best])), practice_hits10=hits[best] / NP_,
           fixed=dict(hits10=h(K, "fixed_rank"), hits1=h(1, "fixed_rank"), mrr=mrr("fixed_rank")),
           practised=dict(hits10=h(K, "practised_rank"), hits1=h(1, "practised_rank"), mrr=mrr("practised_rank")),
           practised_only=lo, fixed_only=fo, sign_p=p,
           verdict="PASS" if h(K, "practised_rank") > h(K, "fixed_rank") and p < 0.01 else "FAIL")
json.dump(dict(result=res, rows=rows), open(OUT, "w"), indent=1)
print("\n================ RESULT (exam, 2,000 fresh links) ================")
for m in ("fixed", "practised"):
    r = res[m]; print(f"{m:<10} Hits@10 {100*r['hits10']:5.1f}%   Hits@1 {100*r['hits1']:5.1f}%   MRR {r['mrr']:.3f}")
print(f"practised found, fixed missed: {lo}   fixed found, practised missed: {fo}   sign test p = {p:.2g}")
print(f"VERDICT: {res['verdict']}  (practice {'made it better' if res['verdict']=='PASS' else 'did not make it measurably better'} on links it never saw)")
