"""Answer the exams on the FULL FluidGraph map, using FluidGraph's own lookups (graph.Graph: callees / callers).
Map: build_full_map.py modules (no 20-link cap, exam links held out) -> `fluidgraph build`.
MAP ALONE: test 6's practised weights (no re-tuning) over 5 clues read from FluidGraph lookups.
HYBRID: one-hop = read A's article, pick the option it links to (several -> map, none -> map).
        two-hop = read A's article, then for each option the 2 bridge pages the map ranks highest (at most 11 reads).
FULL READ (two-hop): read A and every page it links to (exact).
Verdicts (fixed before running):
  ONE-HOP  HYBRID BEATS MAP if hybrid right > map right, sign test p < 0.01.
  TWO-HOP  HYBRID BEATS MAP likewise; FEW LOOKUPS if hybrid >= 95% of full read's right answers with <= 11 reads."""
import sys, os, json, math, re, html, time, zlib
import numpy as np
from fluidgraph import store, graph
ROOT, WIKI, CURVE, EXAMS = sys.argv[1:5]
g = graph.Graph(store.Project(ROOT))
W = np.array(json.load(open(CURVE))["results"][-1]["weights"])
ex = json.load(open(EXAMS))
_out, _inn = {}, {}
KIND = {i: (nm, k) for i, nm, k in g.db.execute("SELECT id, name, kind FROM defs")}
NAMES = {nm for nm, k in KIND.values()}
def node(x):             # FluidGraph's own name lookup; names it has no definition for are skipped first (its NotFound path spends ~270 ms suggesting near names)
    if x not in NAMES: return None
    try: return g.one(x)
    except (graph.NotFound, graph.Ambiguous): return None
def out(x):              # FluidGraph links out of x's definition (same links callees() gives, raw rows)
    if x not in _out:
        n = node(x); ids = set(g.starts(n)) if n else set()
        _out[x] = {KIND[d][0] for s, d, how, line, lvl in g.outof(ids) if d in KIND and d not in ids and KIND[d][1] == "func"} if n else set()
    return _out[x]
def inn(x):              # FluidGraph links into x (same links callers() gives, raw rows)
    if x not in _inn:
        n = node(x); ids = set(g.starts(n)) if n else set()
        _inn[x] = {KIND[s][0] for s, d, how, line, lvl in g.into(ids) if s in KIND and s not in ids and KIND[s][1] == "func"} if n else set()
    return _inn[x]
def clues(A, X):
    aw = sum(1 / math.log(2 + len(out(M))) for M in out(A) if X in out(M))
    back = 1.0 if A in out(X) else 0.0
    ia, ix = inn(A), inn(X)
    sib = math.log1p(len(ia & ix))
    d = len(ix)
    return [aw, back, sib, math.log1p(d), aw / math.log(2 + d)]
def ms(A, X): return float(np.dot(W, clues(A, X)))
def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip()); s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit(): s = "art_" + s
    return s[:60]
print("indexing the text for lookups ...", flush=True)
raw = open(WIKI, "rb").read(); index = {}
for m in re.finditer(rb"<title>(.*?)</title>.*?<text[^>]*>(.*?)</text>", raw, re.S):
    title = html.unescape(m.group(1).decode("utf-8", "ignore")).strip()
    if ":" in title or m.group(2).lstrip()[:9].lower() == b"#redirect": continue
    fn = slug(title)
    if fn not in index: index[fn] = (m.start(2), m.end(2))
BS, zsz, tl = 65536, {}, {}
def read(fn):            # one lookup: the blocks holding fn's article; returns its links and compressed bytes read
    if fn not in index: return set(), 0
    a, b = index[fn]; kb = 0
    for i in range(a // BS, (b - 1) // BS + 1):
        if i not in zsz: zsz[i] = len(zlib.compress(raw[i * BS:(i + 1) * BS], 9))
        kb += zsz[i]
    if fn not in tl:
        body = raw[a:b].decode("utf-8", "ignore")
        tl[fn] = {slug(t) for t in re.findall(r"\[\[(.*?)(?:\|.*?)?\]\]", body) if ":" not in t}
    return tl[fn], kb
def sign(a, b):
    up = sum(x and not y for x, y in zip(a, b)); dn = sum(y and not x for x, y in zip(a, b)); m = up + dn
    return up, dn, (min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0)
res = {}
print("\n=== ONE-HOP: 2,000 questions ===", flush=True)
R1 = []; t0 = time.perf_counter()
for i, q in enumerate(ex["one_hop"], 1):
    A, B, o = q["A"], q["B"], q["options"]; b = o.index(B)
    sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc))
    L, kb = read(A); hit = [j for j, X in enumerate(o) if X in L]
    hp = hit[0] if len(hit) == 1 else (max(hit, key=lambda j: sc[j]) if hit else mp)
    R1.append(dict(A=A, B=B, map=mp == b, hybrid=hp == b, kb=kb / 1e3))
    m1 = sum(r["map"] for r in R1); h1 = sum(r["hybrid"] for r in R1)
    print(f"[1-hop {i:4d}] {A[:28]:>28} -> {o[hp][:28]:<28} {'RIGHT' if hp == b else 'wrong'}  map {'RIGHT' if mp == b else 'wrong'} | map {100*m1/i:5.1f}%  hybrid {100*h1/i:5.1f}%", flush=True)
u, d, p = sign([r["hybrid"] for r in R1], [r["map"] for r in R1])
res["one"] = dict(map=sum(r["map"] for r in R1), hybrid=sum(r["hybrid"] for r in R1), up=u, down=d, p=p, kb=sum(r["kb"] for r in R1) / len(R1),
                  verdict="HYBRID BEATS MAP" if sum(r["hybrid"] for r in R1) > sum(r["map"] for r in R1) and p < 0.01 else "NOT SHOWN", secs=time.perf_counter() - t0)
print("\n=== TWO-HOP: 1,000 questions ===", flush=True)
R2 = []; t0 = time.perf_counter()
for i, q in enumerate(ex["two_hop"], 1):
    A, M, B, o = q["A"], q["M"], q["B"], q["options"]; b = o.index(B)
    sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc))
    LA, kb = read(A); reads = 1
    bridges = [x for x in LA if x != A and node(x) is not None]
    toread = []
    for X in o:
        for Mb in sorted(bridges, key=lambda Mb: (-ms(Mb, X), Mb))[:2]:
            if Mb not in toread: toread.append(Mb)
    found = set()
    for Mb in toread:
        L, k = read(Mb); reads += 1; kb += k; found |= {j for j, X in enumerate(o) if X in L}
    found = sorted(found); hp = found[0] if len(found) == 1 else (max(found, key=lambda j: sc[j]) if found else mp)
    allf = set(); fkb = read(A)[1]
    for Mb in bridges:
        L, k = read(Mb); fkb += k; allf |= {j for j, X in enumerate(o) if X in L}
    allf = sorted(allf); fp = allf[0] if len(allf) == 1 else (max(allf, key=lambda j: sc[j]) if allf else mp)
    R2.append(dict(A=A, via=M, B=B, map=mp == b, hybrid=hp == b, full=fp == b, reads=reads, kb=kb / 1e3, full_reads=1 + len(bridges), full_kb=fkb / 1e3))
    c = lambda k: sum(r[k] for r in R2)
    print(f"[2-hop {i:4d}] {A[:22]:>22} -> {M[:20]:<20} -> {B[:20]:<20} hybrid {'RIGHT' if hp == b else 'wrong'} ({reads:2d} reads) | map {100*c('map')/i:5.1f}%  hybrid {100*c('hybrid')/i:5.1f}%  full {100*c('full')/i:5.1f}%", flush=True)
c = lambda k: sum(r[k] for r in R2); avg = lambda k: c(k) / len(R2)
u, d, p = sign([r["hybrid"] for r in R2], [r["map"] for r in R2])
res["two"] = dict(map=c("map"), hybrid=c("hybrid"), full=c("full"), up=u, down=d, p=p, reads=avg("reads"), kb=avg("kb"), full_reads=avg("full_reads"), full_kb=avg("full_kb"),
                  verdict="HYBRID BEATS MAP" if c("hybrid") > c("map") and p < 0.01 else "NOT SHOWN",
                  few="FEW LOOKUPS" if c("hybrid") >= 0.95 * c("full") and max(r["reads"] for r in R2) <= 11 else "FEW LOOKUPS: NOT SHOWN", secs=time.perf_counter() - t0)
o1, o2 = res["one"], res["two"]
print("\n================ RESULT: full FluidGraph map ================")
print(f"ONE-HOP (2,000, chance 20%): map alone {o1['map']/20:.1f}%   hybrid {o1['hybrid']/20:.1f}% ({o1['kb']:.0f} KB read)   {o1['verdict']} (+{o1['up']}/-{o1['down']}, p = {o1['p']:.2g})")
print(f"TWO-HOP (1,000, chance 20%): map alone {o2['map']/10:.1f}%   hybrid {o2['hybrid']/10:.1f}% ({o2['reads']:.1f} reads, {o2['kb']:.0f} KB)   full read {o2['full']/10:.1f}% ({o2['full_reads']:.0f} reads, {o2['full_kb']:.0f} KB)")
print(f"TWO-HOP verdicts: {o2['verdict']} (+{o2['up']}/-{o2['down']}, p = {o2['p']:.2g});  {o2['few']} (hybrid {100*o2['hybrid']/max(o2['full'],1):.1f}% of full read)")
json.dump(dict(result=res, one=R1, two=R2), open("full_answer.json", "w"), indent=1)
