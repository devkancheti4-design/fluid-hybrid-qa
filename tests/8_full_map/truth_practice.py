"""Practice on the truth, then the same 1,000 two-hop exam (path first).
PRACTICE: 2,000 separate two-hop questions (A -> M -> B, A's text has no direct link to B), graded by the FULL TEXT.
  During practice the two practice links of each question are treated as forgotten (removed from what the map returns).
  When the map finds a path, nothing to learn. When it says 'don't know', it reads A (truth) and learns which of A's
  links to open: 6 clues per link (chains, links back, shared linkers, hub-adjusted chains, bridge popularity,
  FORGOTTEN = the link is in A's text but not in memory). 1,620 weightings; keep the one whose top 2 links most often
  really lead to the answer.
EXAM: same as path_answer.py, but on 'don't know' the bridges are ranked with the practised weights. At most 11 reads.
CAVEAT (stated before running): in this exam only the exam links were held out of the map, so 'forgotten' points at the
  answer path more sharply than ordinary forgetting would (diluted only by links FluidGraph itself did not resolve).
Verdicts (fixed before running):
  PRACTICE HELPED if practised hybrid right > path-first hybrid right (830, path_answer.json), paired sign test p < 0.01.
  FEW LOOKUPS if practised hybrid >= 95% of the full read's 999 with <= 11 reads per question."""
import sys, itertools, random
src = open("full_answer.py").read().split("res = {}")[0]
exec(src)
prev = json.load(open("path_answer.json"))["rows"]
ok = lambda x: not x.startswith("art_") and not any(c.isdigit() for c in x)
def text(x): return read(x)[0]
rng = random.Random(20261223)
examA = {q["A"] for q in ex["two_hop"]} | {q["A"] for q in ex["one_hop"]}
cand = sorted(n for n in index if n in NAMES and ok(n) and n not in examA)
prac, forget = [], set()
while len(prac) < 2000:
    A = rng.choice(cand)
    if len(inn(A)) < 50: continue
    TA = text(A); Ms = sorted(m for m in TA if m in NAMES and m != A and m in index)
    if not Ms: continue
    M = rng.choice(Ms); Bs = sorted(b for b in text(M) if b in NAMES and ok(b) and b != A and b not in TA)
    if not Bs: continue
    B = rng.choice(Bs); prac.append((A, M, B)); forget |= {(A, M), (M, B)}
def out_f(x): return {y for y in out(x) if (x, y) not in forget}
def inn_f(x): return {y for y in inn(x) if (y, x) not in forget}
def bclues(A, Mb, X, of, inf, memA):
    aw = sum(1 / math.log(2 + len(of(m))) for m in of(Mb) if X in of(m))
    back = 1.0 if Mb in of(X) else 0.0
    sib = math.log1p(len(inf(Mb) & inf(X))); d = len(inf(X))
    return [aw, back, sib, aw / math.log(2 + d), math.log1p(len(inf(Mb))), 0.0 if Mb in memA else 1.0]
BL = ("chains", "links back", "shared linkers", "hub-adjusted chains", "bridge popularity", "forgotten")
GRID = [gg for gg in itertools.product((0, 1, 3), (0, 1, 3), (0, 0.3, 1), (0, 1, 3, 10), (0, 0.3, 1), (0, 1, 3, 10, 30)) if any(gg)]
G = np.array(GRID, dtype=float).T
print(f"=== PRACTICE on the truth: {len(prac):,} questions, {len(GRID)} weightings ===", flush=True)
t0 = time.perf_counter(); good = np.zeros(len(GRID)); cases = known = 0
for i, (A, M, B) in enumerate(prac, 1):
    oa = out_f(A)
    if any(B in out_f(m) for m in oa): known += 1
    else:
        bridges = sorted(b for b in text(A) if b != A and b in NAMES)
        if bridges:
            F = np.array([bclues(A, Mb, B, out_f, inn_f, oa) for Mb in bridges])
            truth = np.array([B in text(Mb) for Mb in bridges]); k = min(2, len(bridges))
            top = np.argpartition(-(F @ G), k - 1, axis=0)[:k]; good += truth[top].any(axis=0); cases += 1
    if i % 250 == 0 and cases:
        j = int(good.argmax()); print(f"practised {i:5,}/2,000   path already known {known}   learning cases {cases}   best finds the path {100*good[j]/cases:5.1f}%  = " + "  ".join(f"{l} {x:g}" for l, x in zip(BL, GRID[j])), flush=True)
best = np.array(GRID[int(good.argmax())], dtype=float); psecs = time.perf_counter() - t0
print(f"\nPRACTICE TIME: {psecs:.0f} s   kept: " + "  ".join(f"{l} {x:g}" for l, x in zip(BL, best)) + "\n", flush=True)
def walk(A, X):
    a, x = node(A), node(X)
    if a is None or x is None: return None
    return g._walk(set(g.starts(a)), set(g.starts(x)), "forward", True, 2)
rows = []
print("=== EXAM: the same 1,000 two-hop questions, path first ===", flush=True)
for i, q in enumerate(ex["two_hop"], 1):
    A, B, o = q["A"], q["B"], q["options"]; b = o.index(B)
    reach = [j for j, X in enumerate(o) if walk(A, X)]
    if len(reach) == 1: hp, reads, kb, how = reach[0], 0, 0, "path"
    else:
        sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc))
        LA, kb = read(A); reads = 1; memA = out(A)
        bridges = sorted(x for x in LA if x != A and x in NAMES); toread = []
        for X in o:
            for Mb in sorted(bridges, key=lambda Mb: (-float(np.dot(best, bclues(A, Mb, X, out, inn, memA))), Mb))[:2]:
                if Mb not in toread: toread.append(Mb)
        found = set()
        for Mb in toread:
            L, k = read(Mb); reads += 1; kb += k; found |= {j for j, X in enumerate(o) if X in L}
        found = sorted(found); hp = found[0] if len(found) == 1 else (max(found, key=lambda j: sc[j]) if found else mp)
        how = "lookups"
    rows.append(dict(A=A, B=B, right=hp == b, before=prev[i - 1]["hybrid"], reads=reads, kb=kb / 1e3, how=how))
    hr = sum(r["right"] for r in rows); br = sum(r["before"] for r in rows)
    print(f"[{i:4d}] {A[:24]:>24} -> ? -> {B[:24]:<24} {'RIGHT' if hp == b else 'wrong'} ({how}, {reads} reads) | before practice {100*br/i:5.1f}%  after {100*hr/i:5.1f}%", flush=True)
hr = sum(r["right"] for r in rows); br = sum(r["before"] for r in rows)
up = sum(r["right"] and not r["before"] for r in rows); dn = sum(r["before"] and not r["right"] for r in rows); m = up + dn
p = min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0
avg = lambda k: sum(r[k] for r in rows) / len(rows)
v1 = "PRACTICE HELPED" if hr > br and p < 0.01 else "PRACTICE HELPED: NOT SHOWN"
v2 = "FEW LOOKUPS" if hr >= 0.95 * 999 and max(r["reads"] for r in rows) <= 11 else "FEW LOOKUPS: NOT SHOWN"
print("\n================ RESULT: two-hop after practising on the truth ================")
print(f"before practice (path first): {br}/1000      after practice: {hr}/1000 ({hr/10:.1f}%), {avg('reads'):.1f} reads, {avg('kb'):.0f} KB per question")
print(f"full read: 999/1000 with 56 reads      practice: {psecs:.0f} s on {cases} learning cases")
print(f"{v1} (+{up} / -{dn}, p = {p:.2g})   {v2} (after = {100*hr/999:.1f}% of full read)")
json.dump(dict(practice_s=psecs, cases=cases, known=known, kept=dict(zip(BL, best.tolist())), before=br, after=hr, up=up, down=dn, p=p, v1=v1, v2=v2, rows=rows), open("truth_practice.json", "w"), indent=1)
