"""Fair test: does practice make the map better at working out links it was never given?
Hide 7,000 random links (fixed seed, new seed): 5,000 PRACTICE links + 2,000 fresh EXAM links. Remove all 7,000 from the map.
Practice: the map plays the 5,000 practice links (3 rounds). Each miss teaches it which chains matter (averaged perceptron).
  Its five clues for a candidate X (source A): chains A->M->X (count), same chains weighted by 1/log(2+links of M),
  X links back to A, siblings (M links to both A and X), popularity of X. Starting weights = the old fixed chain rule.
Exam: on the 2,000 exam links it never practised on, compare FIXED (test 1's exact chain rule) vs PRACTISED.
Verdict (fixed before running): PASS if PRACTISED Hits@10 > FIXED Hits@10 on the exam and the paired sign test p < 0.01."""
import sqlite3, random, math, json, sys, time, hashlib
DB, OUT = sys.argv[1], sys.argv[2]
SEED, NP, NT, ROUNDS, K, PACE = 20261215, 5000, 2000, 3, 10, 0.01
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
rng = random.Random(SEED)
hidden = rng.sample(edges, NP + NT)
practice, exam = hidden[:NP], hidden[NP:]
hs = set(hidden)
out, inn, indeg = {}, {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, []).append(d); inn.setdefault(d, []).append(s); indeg[d] = indeg.get(d, 0) + 1
key = {x: hashlib.sha256(f"{SEED}:{x}".encode()).digest() for x in names}
order = sorted(names, key=lambda x: (-indeg.get(x, 0), key[x]))
pos = {x: i for i, x in enumerate(order)}
NN = len(names)
print(f"map: {NN:,} articles, {len(edges):,} links; hidden {NP:,} practice + {NT:,} exam links (seed {SEED})", flush=True)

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
    def g(X):
        v = f.get(X)
        if v is None: v = f[X] = [0, 0.0, 0, 0]
        return v
    for M in outA:
        w = 1 / math.log(2 + len(out.get(M, ())))
        for X in out.get(M, ()):
            if X != A and X not in outA: v = g(X); v[0] += 1; v[1] += w
    for X in inn.get(A, ()):
        if X != A and X not in outA: g(X)[2] = 1
    for M in inn.get(A, ()):
        for X in out.get(M, ()):
            if X != A and X not in outA: g(X)[3] += 1
    return outA, f

def vec(raw, X):
    c = raw or [0, 0.0, 0, 0]
    return (math.log1p(c[0]), c[1], c[2], math.log1p(c[3]), math.log1p(indeg.get(X, 0)))

def score(w, v): return sum(a * b for a, b in zip(w, v))

def learned_rank(w, A, B, ctx=None):
    outA, f = ctx or clues(A)
    vs = {X: score(w, vec(r, X)) for X, r in f.items()}
    if B in vs:
        sB = vs[B]; return 1 + sum(1 for X, s in vs.items() if (s, -pos[X]) > (sB, -pos[B])), vs, f
    return len(vs) + pop_rank(B, {A} | outA | set(vs)), vs, f

LABELS = ("chains", "chains/weighted", "links back", "siblings", "popularity")
w = [1.0, 0.0, 0.0, 0.0, 1e-6]          # start = the fixed chain rule
wsum, steps = [0.0] * 5, 0
print("starting weights = fixed rule:", dict(zip(LABELS, w)), "\n\n=== PRACTICE (answers shown only for practice links) ===", flush=True)
prng = random.Random(SEED + 1)
for rnd in range(1, ROUNDS + 1):
    games = practice[:]; prng.shuffle(games); hit = 0
    for i, (A, B) in enumerate(games, 1):
        ctx = clues(A)
        r, vs, f = learned_rank(w, A, B, ctx)
        hit += r <= K
        wrong = max((X for X in vs if X != B), key=lambda X: (vs[X], -pos[X]), default=None)
        vB = vec(f.get(B), B)
        if wrong is not None and score(w, vB) <= vs[wrong]:
            vW = vec(f[wrong], wrong); w = [a + b - c for a, b, c in zip(w, vB, vW)]
        wsum = [a + b for a, b in zip(wsum, w)]; steps += 1
        if i % 250 == 0:
            print(f"round {rnd}  game {i:5,}/{NP:,}  practice Hits@10 so far this round {100*hit/i:5.1f}%   weights "
                  + "  ".join(f"{l} {x:+.2f}" for l, x in zip(LABELS, w)), flush=True)
            time.sleep(PACE * 20)
wavg = [a / steps for a in wsum]
print("\nlearned weights (averaged):", "  ".join(f"{l} {x:+.3f}" for l, x in zip(LABELS, wavg)), flush=True)

print("\n=== EXAM: 2,000 fresh hidden links, never practised ===", flush=True)
rows = []
for i, (A, B) in enumerate(exam, 1):
    fr = fixed_rank(A, B); lr, _, _ = learned_rank(wavg, A, B)
    rows.append(dict(A=names[A], B=names[B], fixed_rank=fr, practised_rank=lr))
    fh = sum(r["fixed_rank"] <= K for r in rows); lh = sum(r["practised_rank"] <= K for r in rows)
    tag = "BETTER" if lr < fr else ("worse " if lr > fr else "same  ")
    print(f"[{i:4d}] {tag} fixed {fr:>7,} -> practised {lr:>7,}  {names[A][:34]:<34} -> {names[B][:34]:<34} | fixed {100*fh/i:5.1f}%  practised {100*lh/i:5.1f}%", flush=True)
    time.sleep(PACE)

def hits(k, f): return sum(r[f] <= k for r in rows) / NT
def mrr(f): return sum(1 / r[f] for r in rows) / NT
lo = sum(r["practised_rank"] <= K < r["fixed_rank"] for r in rows); fo = sum(r["fixed_rank"] <= K < r["practised_rank"] for r in rows)
n = lo + fo
p = min(1.0, 2 * sum(math.comb(n, j) for j in range(0, min(lo, fo) + 1)) / 2 ** n) if n else 1.0
res = dict(articles=NN, links=len(edges), practice=NP, exam=NT, rounds=ROUNDS, seed=SEED, weights=dict(zip(LABELS, wavg)),
           fixed=dict(hits10=hits(K, "fixed_rank"), hits1=hits(1, "fixed_rank"), mrr=mrr("fixed_rank")),
           practised=dict(hits10=hits(K, "practised_rank"), hits1=hits(1, "practised_rank"), mrr=mrr("practised_rank")),
           practised_only=lo, fixed_only=fo, sign_p=p,
           verdict="PASS" if hits(K, "practised_rank") > hits(K, "fixed_rank") and p < 0.01 else "FAIL")
json.dump(dict(result=res, rows=rows), open(OUT, "w"), indent=1)
print("\n================ RESULT (exam, 2,000 fresh links) ================")
for m in ("fixed", "practised"):
    r = res[m]; print(f"{m:<10} Hits@10 {100*r['hits10']:5.1f}%   Hits@1 {100*r['hits1']:5.1f}%   MRR {r['mrr']:.3f}")
print(f"practised found, fixed missed: {lo}   fixed found, practised missed: {fo}   sign test p = {p:.2g}")
print(f"VERDICT: {res['verdict']}  (practice {'made it better' if res['verdict']=='PASS' else 'did not make it measurably better'} on links it never saw)")
