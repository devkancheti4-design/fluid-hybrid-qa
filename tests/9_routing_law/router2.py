"""ROUTER LAW, round 2: practise the situations the law had no row for, then test again.
The routing law is a PIECE of the system (it gives the sharp intent: which part answers). The system = law + its acts.
QUESTIONS WITHOUT A NEW MAP: a new question's own links are FORGOTTEN (removed from everything the map returns), the same
  way truth_practice.py practised; the text stays the truth. Path = an option reachable in <= 2 forward steps over the
  map's links minus the forgotten ones (checked first to equal FluidGraph's own walk on the 1,000 two-hop exam questions).
  Generated like build_full_map.py: subject with >= 50 known in-links, never a subject used before; one-hop wrong options
  not linked from A's text; two-hop wrong options with no two-step path in the text.
PRACTICE (seed 20261226): two-hop candidates; a candidate is KEPT only if its situation word (round 1's thresholds) has
  no round-1 row; stop when every such word seen has >= 5 questions (design + practice), at 12,000 candidates, or at 30 min.
  Each kept question gets every act measured on the text (same acts and costs as round 1).
LAW: machine-authored by integer program synthesis from round 1's design rows plus the
  practice rows (same label rule: argmax mean(right - 0.01 x reads), tie -> lower act, >= 5 questions).
TESTS
  RE-TEST (round 1's sealed half, SEEN BEFORE: reported, its verdict is weak evidence): ROUTING ERRORS = questions the
    system got wrong while its TRUTH part was right. Round 1: 16.  UNSEEN FIXED if <= 2.
  FRESH (never seen, seed 20261227): 1,000 one-hop + 500 two-hop new questions, natural mix. System vs OUTSIDE methods:
    READ EVERYTHING (act FULL), PLAIN LOOKUPS (act LOOK), PATH-FIRST HYBRID, MAP ALONE. The system BEATS a method if its mean
    (right - 0.01 x reads) is higher AND that method is not more right by a paired sign test on right/wrong (p < 0.05).
    BEATS ALL OUTSIDE if it beats all four. Routing errors on FRESH reported.
    python3 -I router2.py gen  -> practice.json, fresh.json   author -> law2.json   judge -> judge2.json"""
import sys, os, json, math, random, time
HERE = os.path.dirname(os.path.abspath(__file__))
FM = os.path.join(HERE, "..", "8_full_map")
LAMBDA, MIN_EVENTS = 0.01, 5
ACTS = ("SHIP_MAP", "SHIP_PATH", "TRUTH", "LOOK", "FULL")
R1 = json.load(open(os.path.join(HERE, "events.json"))); T = R1["thresholds"]
L1 = json.load(open(os.path.join(HERE, "law.json"))); ROWW = {w for w, _ in L1["rows"]}
def word(e):
    th = T[str(e["hop"])]; conf = sum(e["margin"] >= c for c in th["oct"])
    return (e["hop"] - 1) | (e["path"] << 1) | (conf << 3) | (e["agree"] << 6) | (int(e["deg"] >= th["deg"]) << 7)
def u(o): return o[0] - LAMBDA * o[1]
def signp(up, dn):
    m = up + dn
    return min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0
MODE = sys.argv[1]
if MODE == "gen":
    os.chdir(FM)
    sys.argv = ["full_answer.py", os.path.join(HERE, "..", "..", "enwik9_full_repo"), os.path.join(HERE, "..", "..", "enwik9"),
                os.path.join(HERE, "..", "6_truth_x_practice", "curve.json"), "exams.json"]
    exec(open("full_answer.py").read().split("res = {}")[0])
    out0, inn0 = out, inn; FORGET = set()
    def out(x): return out0(x) if not any(s == x for s, _ in FORGET) else {y for y in out0(x) if (x, y) not in FORGET}
    def inn(x): return inn0(x) if not any(d == x for _, d in FORGET) else {y for y in inn0(x) if (y, x) not in FORGET}
    def reach2(A, X):
        oa = out(A); return X in oa or any(X in out(m) for m in oa)
    def walk(A, X):
        a, x = node(A), node(X)
        if a is None or x is None: return None
        return g._walk(set(g.starts(a)), set(g.starts(x)), "forward", True, 2)
    bad = [i for i, q in enumerate(ex["two_hop"]) if sum(bool(walk(q["A"], X)) for X in q["options"]) != sum(reach2(q["A"], X) for X in q["options"])]
    print(f"path check: my <=2-step reach equals FluidGraph's walk on {1000 - len(bad)}/1000 two-hop exam questions", flush=True)
    if bad: raise SystemExit(f"path check failed on {len(bad)} questions, e.g. {bad[:3]}")
    kept = json.load(open("truth_practice.json"))["kept"]; best = np.array(list(kept.values()), dtype=float)
    def bclues(A, Mb, X, memA):
        aw = sum(1 / math.log(2 + len(out(m))) for m in out(Mb) if X in out(m))
        back = 1.0 if Mb in out(X) else 0.0
        sib = math.log1p(len(inn(Mb) & inn(X))); d = len(inn(X))
        return [aw, back, sib, aw / math.log(2 + d), math.log1p(len(inn(Mb))), 0.0 if Mb in memA else 1.0]
    def tlo(x):
        if x not in index: return set()
        if x not in tl:
            a, b = index[x]; body = raw[a:b].decode("utf-8", "ignore")
            tl[x] = {slug(t) for t in re.findall(r"\[\[(.*?)(?:\|.*?)?\]\]", body) if ":" not in t}
        return tl[x]
    ok = lambda x: not x.startswith("art_") and not any(c.isdigit() for c in x)
    deg0 = {}
    for d, c in g.db.execute("SELECT dst, count(*) FROM links GROUP BY dst"):
        if d in KIND and KIND[d][1] == "func": deg0[KIND[d][0]] = deg0.get(KIND[d][0], 0) + c
    used = {q["A"] for q in ex["one_hop"]} | {q["A"] for q in ex["two_hop"]}
    arts = sorted(n for n in index if n in NAMES and ok(n) and deg0.get(n, 0) >= 50 and n not in used)
    dst_pool = [KIND[d][0] for (d,) in g.db.execute("SELECT dst FROM links") if d in KIND and KIND[d][1] == "func" and ok(KIND[d][0])]
    print(f"{len(arts):,} unused subjects, option pool {len(dst_pool):,}", flush=True)
    def gen_one(rng):
        A = rng.choice(arts)
        if A in used: return None
        LA = tlo(A) & NAMES; Bs = sorted(b for b in LA if ok(b) and b != A)
        if not Bs: return None
        B = rng.choice(Bs); opts = {B}
        while len(opts) < 5:
            X = rng.choice(dst_pool)
            if X != A and X not in tlo(A): opts.add(X)
        o = sorted(opts); rng.shuffle(o); used.add(A); return dict(hop=1, A=A, B=B, options=o, forget=[[A, B]])
    def gen_two(rng):
        A = rng.choice(arts)
        if A in used: return None
        LA = tlo(A) & NAMES; Ms = sorted(m for m in LA if m != A and tlo(m) & NAMES)
        if not Ms: return None
        M = rng.choice(Ms); Bs = sorted(b for b in tlo(M) & NAMES if ok(b) and b != A and b not in LA)
        if not Bs: return None
        B = rng.choice(Bs); reachT = set(LA)
        for m in LA: reachT |= tlo(m) & NAMES
        opts, tries = {B}, 0
        while len(opts) < 5 and tries < 500:
            X = rng.choice(dst_pool); tries += 1
            if X != A and X not in reachT: opts.add(X)
        if len(opts) < 5: return None
        o = sorted(opts); rng.shuffle(o); used.add(A); return dict(hop=2, A=A, M=M, B=B, options=o, forget=[[A, M], [M, B]])
    def views(q):
        FORGET.clear(); FORGET.update(map(tuple, q["forget"]))
        A, B, o = q["A"], q["B"], q["options"]; b = o.index(B)
        sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc)); s2 = sorted(sc, reverse=True)
        reach = [j for j, X in enumerate(o) if reach2(A, X)] if q["hop"] == 2 else []
        pa = reach[0] if len(reach) == 1 else None
        e = dict(q, margin=s2[0] - s2[1], deg=len(inn(A)), path=min(len(reach), 2), agree=int(pa is not None and pa == mp), _sc=sc, _mp=mp, _b=b, _pa=pa)
        e["word"] = word(e); return e
    def acts(e):
        FORGET.clear(); FORGET.update(map(tuple, e["forget"]))
        A, o, sc, mp, b, pa = e["A"], e["options"], e.pop("_sc"), e.pop("_mp"), e.pop("_b"), e.pop("_pa")
        pick = lambda f: f[0] if len(f) == 1 else (max(f, key=lambda j: sc[j]) if f else mp)
        LA, _ = read(A)
        if e["hop"] == 1:
            look = (pick([j for j, X in enumerate(o) if X in LA]) == b, 1)
            e.update(acts=[(mp == b, 0), (mp == b, 0), look, look, look], pathfirst=look); return e
        def lookups(rank):
            bridges = sorted(x for x in LA if x != A and x in NAMES); toread = []
            for X in o:
                for Mb in sorted(bridges, key=lambda Mb: (rank(Mb, X), Mb))[:2]:
                    if Mb not in toread: toread.append(Mb)
            found = set()
            for Mb in toread: found |= {j for j, X in enumerate(o) if X in read(Mb)[0]}
            return pick(sorted(found)) == b, 1 + len(toread)
        look = lookups(lambda Mb, X: -ms(Mb, X))
        memA = out(A)
        truth = (pa == b, 0) if pa is not None else lookups(lambda Mb, X: -float(np.dot(best, bclues(A, Mb, X, memA))))
        allb = sorted(x for x in LA if x != A and x in NAMES); allf = set()
        for Mb in allb: allf |= {j for j, X in enumerate(o) if X in read(Mb)[0]}
        full = (pick(sorted(allf)) == b, 1 + len(allb))
        e.update(acts=[(mp == b, 0), ((pa == b) if pa is not None else (mp == b), 0), truth, look, full],
                 pathfirst=(pa == b, 0) if pa is not None else look); return e
    from collections import Counter
    D1 = Counter(e["word"] for e in R1["events"] if e["split"] == "design")
    rng = random.Random(20261226); prac, have, cands, t0 = [], Counter(), 0, time.time()
    need = lambda: [w for w in set(D1) | set(have) if w not in ROWW and D1[w] + have[w] < MIN_EVENTS]
    misses = 0
    while cands < 12000 and time.time() - t0 < 1800:
        q = gen_two(rng)
        if q is None:
            misses += 1
            if misses > 200000: raise SystemExit("subject pool exhausted")
            continue
        misses = 0
        cands += 1; e = views(q)
        if e["word"] in ROWW: used.discard(e["A"]); continue    # not kept: the subject goes back to the pool
        prac.append(acts(e)); have[e["word"]] += 1
        if cands % 200 == 0 or len(prac) % 10 == 0:
            print(f"practice: {cands:6,} candidates, {len(prac):4d} kept on {len(have)} row-less situations, still short: {len(need())}  ({time.time()-t0:.0f} s)", flush=True)
        if not need() and len(have) >= len([w for w in D1 if w not in ROWW]): break
    print(f"PRACTICE DONE: {cands:,} candidates, {len(prac)} kept, situations {dict(have)}, still short {need()}, {time.time()-t0:.0f} s", flush=True)
    json.dump(prac, open(os.path.join(HERE, "practice.json"), "w"))
    rng = random.Random(20261227); fresh = []; t0 = time.time()
    misses = 0
    while sum(e["hop"] == 1 for e in fresh) < 1000:
        q = gen_one(rng); misses = 0 if q else misses + 1
        if misses > 200000: raise SystemExit("subject pool exhausted")
        if q: fresh.append(acts(views(q)))
    while sum(e["hop"] == 2 for e in fresh) < 500:
        q = gen_two(rng); misses = 0 if q else misses + 1
        if misses > 200000: raise SystemExit("subject pool exhausted")
        if q:
            fresh.append(acts(views(q)))
            if len(fresh) % 100 == 0: print(f"fresh: {len(fresh)}/1500 ({time.time()-t0:.0f} s)", flush=True)
    json.dump(fresh, open(os.path.join(HERE, "fresh.json"), "w"))
    print(f"FRESH DONE: {len(fresh)} questions, {sum(e['word'] not in ROWW for e in fresh)} on round-1 row-less situations ({time.time()-t0:.0f} s)", flush=True)
if MODE == "author":
    raise SystemExit("authoring runs on a private integer program-synthesis engine; the authored law and its rows are in law*.json")
if MODE == "judge":
    def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
    def _eval(expr, x): return s32(eval(expr, {"__builtins__": {}}, {"x": x}))   # int32 law evaluator
    L = json.load(open(os.path.join(HERE, "law2.json"))); law = L["law"]; rw = {w for w, _ in L["rows"]}
    act = lambda w: (lambda v: v if 0 <= v <= 4 else 2)(_eval(law, w))
    def line(nm, O): return f"{nm:22s} right {sum(o[0] for o in O):4d}/{len(O)} ({100*sum(o[0] for o in O)/len(O):5.1f}%)  reads {sum(o[1] for o in O)/len(O):6.2f}"
    old = [e for e in R1["events"] if e["split"] == "sealed"]
    Ro = [e["acts"][act(e["word"])] for e in old]; rerr = sum((not r[0]) and e["acts"][2][0] for r, e in zip(Ro, old))
    v1 = "UNSEEN FIXED" if rerr <= 2 else "UNSEEN FIXED: NOT SHOWN"
    print("================ RE-TEST: round 1's sealed half (SEEN BEFORE) ================")
    print(line("SYSTEM (law 2)", Ro) + f"   routing errors {rerr} (round 1: 16)  -> {v1}")
    F = json.load(open(os.path.join(HERE, "fresh.json")))
    R = [e["acts"][act(e["word"])] for e in F]
    P = {"READ EVERYTHING": [e["acts"][4] for e in F], "PLAIN LOOKUPS": [e["acts"][3] for e in F],
         "PATH-FIRST HYBRID": [e["pathfirst"] for e in F], "MAP ALONE": [e["acts"][0] for e in F]}
    print("\n================ FRESH: 1,500 new questions (never seen), judged once ================")
    print(line("SYSTEM (law 2)", R) + f"   routing errors {sum((not r[0]) and e['acts'][2][0] for r, e in zip(R, F))}")
    res, beaten = {}, []
    for nm, O in P.items():
        more = sum(o[0] and not r[0] for r, o in zip(R, O)); less = sum(r[0] and not o[0] for r, o in zip(R, O)); p = signp(more, less)
        win = sum(map(u, R)) > sum(map(u, O)) and not (more > less and p < 0.05); beaten += [nm] if win else []
        res[nm] = dict(method_more_right=more, system_more_right=less, p=p, beats=win)
        print(line(nm, O) + f"   | it is right where the system is wrong on {more}, the reverse on {less} (p = {p:.2g}) -> {'BEATEN' if win else 'not beaten'}")
    for h in (1, 2):
        k = [i for i, e in enumerate(F) if e["hop"] == h]
        print(f"  hop {h}: system right {sum(R[i][0] for i in k)}/{len(k)}, reads {sum(R[i][1] for i in k)/len(k):.2f}; acts " + ", ".join(f"{ACTS[a]} {sum(act(F[i]['word']) == a for i in k)}" for a in range(5)))
    un = [i for i, e in enumerate(F) if e["word"] not in rw]
    print(f"  fresh questions on situations with no row in law 2: {len(un)}, right {sum(R[i][0] for i in un)}")
    v2 = "BEATS ALL OUTSIDE" if len(beaten) == len(P) else "BEATS ALL OUTSIDE: NOT SHOWN (not beaten: " + ", ".join(n for n in P if n not in beaten) + ")"
    print(f"VERDICTS: {v1};  {v2}")
    json.dump(dict(retest_routing_errors=rerr, v1=v1, v2=v2, fresh=res, unseen=len(un)), open(os.path.join(HERE, "judge2.json"), "w"), indent=1)
