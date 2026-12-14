"""Practice, timed, then ask the 10 questions again.
New clue added after seeing the Andy Warhol miss: hub-adjusted chains (a chain into a page that tens of thousands of pages
link to counts less). Because that clue was designed after the miss, the 10 questions are no longer a clean exam,
so a FRESH 1,000-question exam (same format, never seen) is the fair check.
Practice: 5,000 multiple-choice questions (1 real hidden link + 4 popular decoys), separate from the 10 and from the exam.
It tries 540 weightings and keeps the best on practice. All 10 + 5,000 + 1,000 links are hidden from the map.
Verdict (fixed before running): PRACTICE HELPED if new weights beat old weights on the fresh exam with sign test p < 0.01."""
import sqlite3, random, math, json, sys, time, itertools
import numpy as np
DB, SEED = sys.argv[1], 20261218
rng = random.Random(SEED)
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
eset = set(edges); indeg0 = {}
for s, d in edges: indeg0[d] = indeg0.get(d, 0) + 1
ok = lambda x: not names[x].startswith("art_") and not any(c.isdigit() for c in names[x])
pool = [e for e in edges if indeg0.get(e[0], 0) >= 50 and ok(e[0]) and ok(e[1])]
qs = rng.sample(pool, 10)                                   # the same 10 questions, same options (same draws as make_task.py)
dst_pool = [d for _, d in edges if ok(d)]
def options(A, B, r):
    opts = {B}
    while len(opts) < 5:
        X = r.choice(dst_pool)
        if X != A and (A, X) not in eset: opts.add(X)
    opts = sorted(opts, key=lambda x: names[x]); r.shuffle(opts); return opts
ten = [(A, B, options(A, B, rng)) for A, B in qs]
r2 = random.Random(SEED + 1); taken = set(qs)
rest = [e for e in pool if e not in taken]
more = r2.sample(rest, 6000)
practice = [(A, B, options(A, B, r2)) for A, B in more[:5000]]
exam = [(A, B, options(A, B, r2)) for A, B in more[5000:]]
hs = set(qs) | set(more)
out, inn, indeg = {}, {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, set()).add(d); inn.setdefault(d, set()).add(s); indeg[d] = indeg.get(d, 0) + 1
def clues(A, X):
    aw = sum(1 / math.log(2 + len(out.get(M, ()))) for M in out.get(A, ()) if X in out.get(M, ()))
    back = 1.0 if A in out.get(X, ()) else 0.0
    sib = math.log1p(sum(1 for M in inn.get(A, ()) if X in out.get(M, ())))
    pop = math.log1p(indeg.get(X, 0))
    return [aw, back, sib, pop, aw / math.log(2 + indeg.get(X, 0))]
LABELS = ("chains/weighted", "links back", "shared linkers", "popularity", "hub-adjusted chains")
OLD = np.array([3, 3, 1, 0.1, 0])
def feats(qset): return [(np.array([clues(A, X) for X in opts]), opts.index(B)) for A, B, opts in qset]
def picks(F, w): return [int(np.argmax(V @ w)) for V, _ in F]

print("=== PRACTICE: 5,000 questions, 540 weightings ===", flush=True)
t0 = time.perf_counter()
FP = feats(practice)
GRID = [g for g in itertools.product((0, 1, 3), (0, 1, 3), (0, 0.3, 1), (-0.3, -0.1, 0, 0.1, 0.3), (0, 1, 3, 10)) if any(g)]
Wm = np.array(GRID, dtype=float).T
right = np.zeros(len(GRID))
for i, (V, b) in enumerate(FP, 1):
    right += (V @ Wm).argmax(0) == b
    if i % 1000 == 0:
        j = int(right.argmax()); print(f"practised {i:,}/5,000   old weights {100*np.mean([p == b for p, (_, b) in zip(picks(FP[:i], OLD), FP[:i])]):5.1f}%   best so far {100*right[j]/i:5.1f}%", flush=True)
best = np.array(GRID[int(right.argmax())], dtype=float)
secs = time.perf_counter() - t0
print(f"\nPRACTICE TIME: {secs:.1f} s on this laptop's CPU, no GPU")
print("kept weights: " + "  ".join(f"{l} {x:g}" for l, x in zip(LABELS, best)) + f"   (practice {100*right.max()/5000:.1f}% right)\n", flush=True)

print("=== THE 10 QUESTIONS AGAIN ===", flush=True)
F10 = feats(ten); po, pn = picks(F10, OLD), picks(F10, best); L = "abcde"
for i, ((A, B, opts), (V, b)) in enumerate(zip(ten, F10), 1):
    print(f"{i:2d}. {names[A][:28]:<28} key {L[b]}   before {L[po[i-1]]} {'RIGHT' if po[i-1]==b else 'wrong'}   after practice {L[pn[i-1]]} {'RIGHT' if pn[i-1]==b else 'wrong'}  ({names[opts[pn[i-1]]][:30]})", flush=True)
print(f"10 questions: before {sum(p == b for p, (_, b) in zip(po, F10))}/10   after {sum(p == b for p, (_, b) in zip(pn, F10))}/10\n")

FE = feats(exam); eo, en = picks(FE, OLD), picks(FE, best)
ro = [p == b for p, (_, b) in zip(eo, FE)]; rn = [p == b for p, (_, b) in zip(en, FE)]
up = sum(n and not o for o, n in zip(ro, rn)); down = sum(o and not n for o, n in zip(ro, rn)); m = up + down
p = min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, down) + 1)) / 2 ** m) if m else 1.0
v = "PRACTICE HELPED" if sum(rn) > sum(ro) and p < 0.01 else "NOT SHOWN"
print(f"=== FRESH EXAM, 1,000 unseen questions ===\nold weights {sum(ro)}/1000   after practice {sum(rn)}/1000   (fixed {up}, broke {down}, p = {p:.2g})  ->  {v}")
json.dump(dict(practice_seconds=secs, kept=dict(zip(LABELS, best.tolist())), ten_before=po, ten_after=pn,
               exam_old=sum(ro), exam_new=sum(rn), fixed=up, broke=down, p=p, verdict=v), open("practise_again.json", "w"), indent=1)
