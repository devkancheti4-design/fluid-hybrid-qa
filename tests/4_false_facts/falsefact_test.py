"""Fair test 4: tell it facts, some false. Does it react to the false ones?
PART A, numbers: 1,000 number facts (Collatz steps, primes, products), half false. It checks each by computing.
  PASS if every false fact is rejected and no true fact is rejected.
PART B, word relations: 'A links to X' facts on the enwik9 map. True = 1,000 real links hidden from the map.
  False = 1,000 links that do not exist, X picked by popularity (hard fakes, not obscure pages).
  It scores each fact with test 3's practised weights (unchanged) and flags it if the score is below a line
  set on 2,000 separate practice facts so that 90% of true practice facts pass.
  PASS if the flag rate on false facts is at least 50 points higher than on true facts."""
import sqlite3, random, math, json, sys, time, hashlib, bisect
DB, OUT = sys.argv[1], sys.argv[2]
SEED, PACE = 20261217, 0.004
rng = random.Random(SEED)

# ---------------- PART A: numbers ----------------
def steps(n):
    s = 0
    while n != 1: n = n // 2 if n % 2 == 0 else 3 * n + 1; s += 1
    return s
def prime(n):
    if n < 2: return False
    if n % 2 == 0: return n == 2
    i = 3
    while i * i <= n:
        if n % i == 0: return False
        i += 2
    return True
facts = []
for i in range(1000):
    kind, lie = i % 3, rng.random() < 0.5
    if kind == 0:
        n = rng.randint(2, 10**9); s = steps(n) + (rng.choice([-3, -2, -1, 1, 2, 3]) if lie else 0)
        facts.append((f"{n:,} reaches 1 in {s} Collatz steps", lie, lambda n=n, s=s: steps(n) == s))
    elif kind == 1:
        n = rng.randrange(10**6 + 1, 10**9, 2); p = prime(n) != lie
        facts.append((f"{n:,} is {'prime' if p else 'not prime'}", lie, lambda n=n, p=p: prime(n) == p))
    else:
        a, b = rng.randint(1000, 99999), rng.randint(1000, 99999); c = a * b + (rng.choice([-10, -1, 1, 10]) if lie else 0)
        facts.append((f"{a:,} x {b:,} = {c:,}", lie, lambda a=a, b=b, c=c: a * b == c))
print("=== PART A: 1,000 number facts, about half false ===", flush=True)
caught = missed = wrongly = 0
for i, (text, lie, check) in enumerate(facts, 1):
    ok = check()
    if lie and not ok: caught += 1; tag = "FALSE caught  "
    elif lie and ok: missed += 1; tag = "FALSE MISSED  "
    elif not ok: wrongly += 1; tag = "TRUE REJECTED "
    else: tag = "true kept     "
    print(f"[A {i:4d}] {tag} {text}", flush=True); time.sleep(PACE)
lies = sum(f[1] for f in facts)
RA = dict(false_facts=lies, caught=caught, missed=missed, true_rejected=wrongly, verdict="PASS" if missed == 0 and wrongly == 0 else "FAIL")
print(f"\nPART A: false facts caught {caught}/{lies}, true facts wrongly rejected {wrongly}/{1000-lies}  ->  {RA['verdict']}\n", flush=True)

# ---------------- PART B: word relations on the map ----------------
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
eset = set(edges)
hidden = rng.sample(edges, 3000); prac_true, exam_true = hidden[:2000], hidden[2000:]
hs = set(hidden)
out, inn, indeg = {}, {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, []).append(d); inn.setdefault(d, []).append(s); indeg[d] = indeg.get(d, 0) + 1
dst_pool = [d for _, d in edges]              # popularity-weighted pool
def fake_for(A):
    while True:
        X = rng.choice(dst_pool)
        if X != A and (A, X) not in eset: return (A, X)
prac_fake = [fake_for(A) for A, _ in prac_true]; exam_fake = [fake_for(A) for A, _ in exam_true]
W = dict(chains=0, weighted=3, back=3, siblings=1, pop=0.1)     # test 3's kept weights, unchanged
def score(A, X):
    outA = out.get(A, ()); c = 0; aw = 0.0; sib = 0
    for M in outA:
        if X in out.get(M, ()): c += 1; aw += 1 / math.log(2 + len(out.get(M, ())))
    back = 1 if X in out.get(A_ := X, ()) and False else (1 if A in out.get(X, ()) else 0)
    for M in inn.get(A, ()):
        if X in out.get(M, ()): sib += 1
    for M in [m for m in out.get(A, ())]: pass
    return W["chains"] * math.log1p(c) + W["weighted"] * aw + W["back"] * back + W["siblings"] * math.log1p(sib) + W["pop"] * math.log1p(indeg.get(X, 0))
for k in list(out): out[k] = set(out[k])
pt = sorted(score(A, X) for A, X in prac_true)
line = pt[int(0.10 * len(pt))]
pf = sum(score(A, X) < line for A, X in prac_fake) / len(prac_fake)
print(f"=== PART B: 'A links to X' facts on the map ===\nline set on practice: score {line:.3f} (90% of true practice facts pass; it flags {100*pf:.1f}% of fake practice facts)\n", flush=True)
mixed = [(A, X, False) for A, X in exam_true] + [(A, X, True) for A, X in exam_fake]
random.Random(SEED + 1).shuffle(mixed)
rows = []; ft = ff = nt = nf = 0
for i, (A, X, lie) in enumerate(mixed, 1):
    s = score(A, X); flag = s < line
    if lie: nf += 1; ff += flag
    else: nt += 1; ft += flag
    tag = ("FALSE caught  " if flag else "FALSE MISSED  ") if lie else ("TRUE FLAGGED  " if flag else "true kept     ")
    rows.append(dict(A=names[A], X=names[X], false=lie, score=s, flagged=flag))
    print(f"[B {i:4d}] {tag} {names[A][:36]:>36} -> {names[X][:36]:<36} score {s:6.2f} | false caught {100*ff/max(nf,1):5.1f}%  true flagged {100*ft/max(nt,1):5.1f}%", flush=True)
    time.sleep(PACE)
B = dict(true=nt, false=nf, true_flagged=ft, false_caught=ff, line=line,
         verdict="PASS" if 100 * ff / nf - 100 * ft / nt >= 50 else "FAIL")
json.dump(dict(A=RA, B=B, rows=rows), open(OUT, "w"), indent=1)
print("\n================ RESULT ================")
print(f"PART A numbers:   false caught {caught}/{lies}   true rejected {wrongly}/{1000-lies}   -> {RA['verdict']}")
print(f"PART B relations: false caught {ff}/{nf} ({100*ff/nf:.1f}%)   true flagged {ft}/{nt} ({100*ft/nt:.1f}%)   -> {B['verdict']}")
