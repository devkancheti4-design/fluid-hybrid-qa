"""ROUTER LAW: ONE routing law over the situation of a question is machine-authored by integer program synthesis; the body executes the act. Questions: the full-map exams (2,000 one-hop + 1,000 two-hop,
full_map_test/exams.json); every act's outcome on every question was measured earlier (full_answer.json, path_answer.json,
truth_practice.json); this test only chooses between them.
SPLIT (seed 20261225): per hop type, shuffle; first half DESIGN (1,000 one-hop + 500 two-hop), second half SEALED.
SITUATION WORD (cheap views only, no text read), thresholds from the DESIGN half per hop type:
  bit 0     HOP     0 one-hop, 1 two-hop
  bits 1-2  PATH    FluidGraph forward walk <= 2 steps: 0 no option reachable, 1 exactly one, 2 two or more (one-hop: 0)
  bits 3-5  CONF    octile of the map's margin (top score - second score), 0 lowest .. 7 highest
  bit 6     AGREE   PATH = 1 and the path's option is the map's pick
  bit 7     DEG     subject's known in-links >= the design median
ACTS (cost = articles read):
  0 SHIP_MAP   map's pick, 0 reads
  1 SHIP_PATH  the path's option if exactly one reachable, else the map's pick, 0 reads
  2 TRUTH      one-hop: read A; two-hop: the truth-practised hybrid (path first; CAVEAT of truth_practice.py applies)
  3 LOOK       one-hop: read A; two-hop: plain hybrid lookups
  4 FULL       one-hop: read A; two-hop: read A and every page it links to
  a law value outside 0..4 -> TRUTH (declared default).
LABEL RULE: per word, the act with the highest mean (right - LAMBDA x reads) over its DESIGN questions, LAMBDA = 0.01 (a read
  must buy more than one right answer per hundred reads); tie -> lower act number; a word becomes a row only with >= 5
  design questions (rarer words: the law decides = where it generalises).
FITS: the authored law is exact on all its rows (asserted).
VERDICTS on the SEALED half (1,500 questions), judged once. Per question utility u = right - 0.01 x reads.
  The router BEATS a policy if its mean u is higher AND a paired sign test on u (router vs policy) gives p < 0.05.
  Policies (each answers every question one way): ALWAYS MAP, MAP WITH PATH (act 1), PATH-FIRST HYBRID (path_answer.py;
  one-hop: read A), ALWAYS TRUTH, ALWAYS LOOK, ALWAYS FULL.
  BEATS ALL if it beats all six; otherwise NOT SHOWN, naming the policies it did not beat.
    python3 -I router.py events   -> events.json        python3 -I router.py author  -> law.json
    python3 -I router.py judge    -> judge.json"""
import sys, os, json, math, random, time
HERE = os.path.dirname(os.path.abspath(__file__))
FM = os.path.join(HERE, "..", "8_full_map")
LAMBDA, MIN_EVENTS = 0.01, 5
ACTS = ("SHIP_MAP", "SHIP_PATH", "TRUTH", "LOOK", "FULL")
def word(e, T):
    h = e["hop"] - 1; th = T[str(e["hop"])]
    conf = sum(e["margin"] >= c for c in th["oct"])
    return h | (e["path"] << 1) | (conf << 3) | (e["agree"] << 6) | (int(e["deg"] >= th["deg"]) << 7)
def u(o): return o[0] - LAMBDA * o[1]
def signp(up, dn):
    m = up + dn
    return min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0
MODE = sys.argv[1]
if MODE == "events":
    os.chdir(FM)
    sys.argv = ["full_answer.py", os.path.join(HERE, "..", "..", "enwik9_full_repo"), os.path.join(HERE, "..", "..", "enwik9"),
                os.path.join(HERE, "..", "6_truth_x_practice", "curve.json"), "exams.json"]
    exec(open("full_answer.py").read().split("res = {}")[0])
    FA, PA, TP = (json.load(open(f)) for f in ("full_answer.json", "path_answer.json", "truth_practice.json"))
    def walk(A, X):
        a, x = node(A), node(X)
        if a is None or x is None: return None
        return g._walk(set(g.starts(a)), set(g.starts(x)), "forward", True, 2)
    EV = []
    for i, q in enumerate(ex["one_hop"]):
        A, B, o = q["A"], q["B"], q["options"]; b = o.index(B)
        sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc)); s2 = sorted(sc, reverse=True)
        r = FA["one"][i]; assert (mp == b) == r["map"] and r["A"] == A
        look = (bool(r["hybrid"]), 1)
        EV.append(dict(hop=1, q=i, margin=s2[0] - s2[1], deg=len(inn(A)), path=0, agree=0,
                       acts=[(mp == b, 0), (mp == b, 0), look, look, look], pathfirst=look))
    for i, q in enumerate(ex["two_hop"]):
        A, B, o = q["A"], q["B"], q["options"]; b = o.index(B)
        sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc)); s2 = sorted(sc, reverse=True)
        r, pr, tr = FA["two"][i], PA["rows"][i], TP["rows"][i]
        assert (mp == b) == r["map"] and r["A"] == pr["A"] == tr["A"] == A
        reach = [j for j, X in enumerate(o) if walk(A, X)]; pa = reach[0] if len(reach) == 1 else None
        assert (pa is None) == (pr["path_answer"] is None)
        EV.append(dict(hop=2, q=i, margin=s2[0] - s2[1], deg=len(inn(A)), path=min(len(reach), 2), agree=int(pa is not None and pa == mp),
                       acts=[(mp == b, 0), ((pa == b) if pa is not None else (mp == b), 0), (bool(tr["right"]), tr["reads"]),
                             (bool(r["hybrid"]), r["reads"]), (bool(r["full"]), r["full_reads"])],
                       pathfirst=(bool(pr["hybrid"]), pr["reads"])))
    rng = random.Random(20261225); T = {}
    for h in (1, 2):
        idx = [k for k, e in enumerate(EV) if e["hop"] == h]; rng.shuffle(idx)
        for n, k in enumerate(idx): EV[k]["split"] = "design" if n < len(idx) // 2 else "sealed"
        D = [EV[k] for k in idx[:len(idx) // 2]]
        ms_ = sorted(e["margin"] for e in D); dg = sorted(e["deg"] for e in D)
        T[str(h)] = dict(oct=[ms_[len(ms_) * k // 8] for k in range(1, 8)], deg=dg[len(dg) // 2])
    for e in EV: e["word"] = word(e, T)
    json.dump(dict(thresholds=T, events=EV), open(os.path.join(HERE, "events.json"), "w"))
    print(f"events: {len(EV)} ({sum(e['split'] == 'design' for e in EV)} design, {sum(e['split'] == 'sealed' for e in EV)} sealed); "
          f"{len({e['word'] for e in EV if e['split'] == 'design'})} design words", flush=True)
if MODE == "author":
    raise SystemExit("authoring runs on a private integer program-synthesis engine; the authored law and its rows are in law*.json")
if MODE == "judge":
    def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
    def _eval(expr, x): return s32(eval(expr, {"__builtins__": {}}, {"x": x}))   # int32 law evaluator
    E = [e for e in json.load(open(os.path.join(HERE, "events.json")))["events"] if e["split"] == "sealed"]
    L = json.load(open(os.path.join(HERE, "law.json"))); law = L["law"]; rowwords = {w for w, _ in L["rows"]}
    act = lambda w: (lambda v: v if 0 <= v <= 4 else 2)(_eval(law, w))
    R = [e["acts"][act(e["word"])] for e in E]
    P = {"ALWAYS MAP": [e["acts"][0] for e in E], "MAP WITH PATH": [e["acts"][1] for e in E], "PATH-FIRST HYBRID": [e["pathfirst"] for e in E],
         "ALWAYS TRUTH": [e["acts"][2] for e in E], "ALWAYS LOOK": [e["acts"][3] for e in E], "ALWAYS FULL": [e["acts"][4] for e in E]}
    def line(nm, O):
        return f"{nm:18s} right {sum(o[0] for o in O):4d}/{len(O)} ({100*sum(o[0] for o in O)/len(O):5.1f}%)  reads {sum(o[1] for o in O)/len(O):6.2f}  utility {sum(map(u, O))/len(O):.4f}"
    print("================ SEALED HALF (1,500 questions, judged once) ================")
    print(line("ROUTER (law)", R))
    out, beaten = {}, []
    for nm, O in P.items():
        up = sum(u(a) > u(b) for a, b in zip(R, O)); dn = sum(u(a) < u(b) for a, b in zip(R, O)); p = signp(up, dn)
        win = sum(map(u, R)) > sum(map(u, O)) and up > dn and p < 0.05; beaten += [nm] if win else []
        out[nm] = dict(up=up, down=dn, p=p, beats=win)
        print(line(nm, O) + f"   | router better on {up}, worse on {dn}, p = {p:.2g}  -> {'BEATEN' if win else 'not beaten'}")
    for h in (1, 2):
        Eh = [k for k, e in enumerate(E) if e["hop"] == h]
        print(f"  hop {h}: router right {sum(R[k][0] for k in Eh)}/{len(Eh)}, reads {sum(R[k][1] for k in Eh)/len(Eh):.2f}; acts " +
              ", ".join(f"{ACTS[a]} {sum(act(E[k]['word']) == a for k in Eh)}" for a in range(5)))
    unseen = [k for k, e in enumerate(E) if e["word"] not in rowwords]
    print(f"  questions on words with no design row (the law's own generalisation): {len(unseen)}, right {sum(R[k][0] for k in unseen)}")
    v = "BEATS ALL" if len(beaten) == len(P) else "BEATS ALL: NOT SHOWN (not beaten: " + ", ".join(n for n in P if n not in beaten) + ")"
    print(f"VERDICT: {v}")
    json.dump(dict(verdict=v, policies=out, unseen=len(unseen)), open(os.path.join(HERE, "judge.json"), "w"), indent=1)
