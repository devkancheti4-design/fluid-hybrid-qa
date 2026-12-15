"""HIDDEN LINK: the machine-authored reasoner infers a link it cannot see, on the thin enwik9 map (fused9_piece.thin).
Question: page A with one real link A -> B cut out of A's text (link, label and all). Five options = B + 4 decoys.
  Decoys: pages two steps from A (a page A still links to relates to them) that A does NOT link to anywhere in its real
  text. Options shuffled. "Which of these does A link to?"  Answer one option, or don't know.
Evidence per option O, from the map only (nothing reads the cut link):
  f1 = how many of A's visible links relate to O        (FluidGraph relations, reversed)
  f3 = how many pages relate to both A and O             (FluidGraph relations, reversed)
  f2 = O's page links to A                               (O's piece unpacked)
  f4 = O's title appears in A's prose outside any link   (A's cut piece)
Situation word (6 bits) = r(f1) | r(f3)<<2 | f2<<4 | f4<<5, where r(x) = 0 none, 1 some but not the top of the five,
  2 top but shared, 3 top alone.
Practice: 4,000 questions on pages never used by the test (seed 20261219). Label = lift over the base rate (>=4b 3,
  >=2b 2, >=b 1, else 0), MIN_EVENTS 3. ANSWER is machine-authored by integer program synthesis over every word seen (private engine).
Act: answer the option with the highest level if it is alone at that level and the level >= 2; else don't know.
Test: 200 fresh questions (seed 20261220), written before practice. Arms: LAW, its TABLE, 'f1 top alone',
  'f3 top alone' (answer the option alone at the top of that one evidence, else don't know), RANDOM guess.
Modes: test, practice, author, judge"""
import os, re, sys, json, time, random
from collections import defaultdict
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "thin"), os.path.join(os.path.dirname(HERE), "ask_arch")]
from thin import Thin
import ask_arch as A
THIN = os.path.expanduser("~/map_qa_test/fused9/thin/fused9_piece.thin")
LEVELS, MIN_EVENTS, NPRACTICE, NTEST = ((4.0, 3), (2.0, 2), (1.0, 1)), 3, 4000, 200
SPAN = re.compile(r"\[\[([^\]\|#]+)[^\]]*\]\]")


class Map:
    def __init__(self):
        self.th = th = Thin(THIN)
        self.N, self.title = len(th.titles), th.titles
        raw = np.frombuffer(th.rel_raw, "<u4")
        self.roff = np.zeros(self.N, np.int64); self.rlen = np.zeros(self.N, np.int64)
        i = 0
        for k in range(self.N):
            n = int(raw[i]); self.roff[k] = i + 1; self.rlen[k] = n; i += 1 + n
        self.raw = raw
        dst = np.delete(raw, self.roff - 1).astype(np.int64)
        src = np.repeat(np.arange(self.N), self.rlen)
        o = np.argsort(dst, kind="stable")
        self.isrc, cnt = src[o], np.bincount(dst, minlength=self.N)
        self.ioff = np.concatenate([[0], np.cumsum(cnt)])
        self.tk = {}
        for k, t in enumerate(self.title):
            self.tk.setdefault(A.norm(t), k)

    def out_rel(self, k):
        return self.raw[self.roff[k]:self.roff[k] + self.rlen[k]]

    def in_rel(self, k):
        return self.isrc[self.ioff[k]:self.ioff[k + 1]]

    def text(self, k):
        b = self.th.unit(self.th.unit_of[k]); i = self.th.inner[k]
        return A.body_of(b[i:i + self.th.plen[k]].decode("utf-8", "replace"))

    def links(self, text):
        out = []
        for name in A.links(text):
            k = self.tk.get(name)
            if k is not None:
                out.append(k)
        return out


def make(M, rng, n, avoid):
    """n questions on article pages not in avoid"""
    Q, used = [], set()
    arts = np.nonzero(M.rlen > 0)[0]
    while len(Q) < n:
        a = int(rng.choice(arts))
        if a in avoid or a in used:
            continue
        text = M.text(a)
        if A.REDIR.search(text):
            continue
        real = set(M.links(text))
        cand = [k for k in real if M.rlen[k] > 0 and k != a]
        if len(real) < 10 or not cand:
            continue
        b = rng.choice(sorted(cand))
        bt = A.norm(M.title[b])
        cut = SPAN.sub(lambda m: "" if A.norm(m.group(1)) == bt else m.group(0), text)
        vis = set(M.links(cut))
        if b in vis:
            continue                                  # B still linked another way (spelling); skip
        two = set()
        for l in vis:
            two.update(M.out_rel(l).tolist())
        two = sorted(k for k in two if k not in real and k != a and M.rlen[k] > 0)
        if len(two) < 4:
            continue
        opts = rng.sample(two, 4) + [b]
        rng.shuffle(opts)
        used.add(a)
        Q.append(dict(a=a, title=M.title[a], truth=b, options=opts))
    return Q


def evidence(M, q):
    a = q["a"]; text = M.text(a)
    bt = A.norm(M.title[q["truth"]])
    cut = SPAN.sub(lambda m: "" if A.norm(m.group(1)) == bt else m.group(0), text)   # the question as the reasoner sees it
    vis = set(M.links(cut))
    prose = SPAN.sub(" ", cut)
    ina = set(M.in_rel(a).tolist())
    F = []
    for o in q["options"]:
        io = M.in_rel(o).tolist()
        f1 = sum(1 for x in io if x in vis)
        f3 = sum(1 for x in io if x in ina)
        f2 = int(a in set(M.links(M.text(o))))
        t = M.title[o]
        f4 = int(len(t) > 2 and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", prose) is not None)
        F.append((f1, f3, f2, f4))
    return F


def r(v, i):
    top = max(v)
    if v[i] == 0:
        return 0
    if v[i] < top:
        return 1
    return 2 if v.count(top) > 1 else 3


def words(F):
    f1 = [x[0] for x in F]; f3 = [x[1] for x in F]
    return [r(f1, i) | r(f3, i) << 2 | F[i][2] << 4 | F[i][3] << 5 for i in range(len(F))]


def act(levels):
    top = max(levels)
    return levels.index(top) if top >= 2 and levels.count(top) == 1 else None


def main(mode):
    M = Map()
    if mode == "test":
        Q = make(M, random.Random(20261220), NTEST, set())
        json.dump(Q, open(os.path.join(HERE, "test.json"), "w"), indent=0)
        print("test: %d questions written" % len(Q))
    if mode == "practice":
        T = json.load(open(os.path.join(HERE, "test.json")))
        t0 = time.time()
        Q = make(M, random.Random(20261219), NPRACTICE, {q["a"] for q in T})
        ev = [dict(q, words=words(evidence(M, q))) for q in Q]
        json.dump(ev, open(os.path.join(HERE, "practice.json"), "w"))
        print("practice: %d questions, %.0f s" % (len(ev), time.time() - t0))
    if mode == "author":
        E = json.load(open(os.path.join(HERE, "practice.json")))
        n, t = defaultdict(int), defaultdict(int)
        for e in E:
            for o, w in zip(e["options"], e["words"]):
                n[w] += 1; t[w] += o == e["truth"]
        base = sum(t.values()) / sum(n.values())
        lvl = lambda p: next((v for th, v in LEVELS if p >= th * base), 0)
        rows = [(w, lvl(t[w] / n[w])) for w in sorted(n) if n[w] >= MIN_EVENTS]
        print("base %.4f; words %d, rows %d: levels %s" % (base, len(n), len(rows), {v: sum(x[1] == v for x in rows) for v in range(4)}), flush=True)
        raise SystemExit("authoring runs on a private integer program-synthesis engine; the authored law and its rows are in law.json")
    if mode == "judge":
        def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
        def _eval(expr, x):   # int32 law evaluator: wraps after every operation, as C does
            import ast
            OP = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.BitAnd: lambda a, b: a & b,
                  ast.BitOr: lambda a, b: a | b, ast.BitXor: lambda a, b: a ^ b, ast.LShift: lambda a, b: a << (b & 31),
                  ast.RShift: lambda a, b: a >> (b & 31)}
            def ev(n):
                if isinstance(n, ast.Name): return s32(x)
                if isinstance(n, ast.Constant): return s32(n.value)
                if isinstance(n, ast.UnaryOp):
                    v = ev(n.operand); return s32(-v if isinstance(n.op, ast.USub) else ~v if isinstance(n.op, ast.Invert) else v)
                return s32(OP[type(n.op)](ev(n.left), ev(n.right)))
            return ev(ast.parse(expr, mode="eval").body)
        Lw = json.load(open(os.path.join(HERE, "law.json")))
        table = dict((w, v) for w, v in Lw["rows"])
        law = lambda w: (lambda v: v if 0 <= v <= 3 else 0)(_eval(Lw["law"], s32(w)))
        T = json.load(open(os.path.join(HERE, "test.json")))
        rng = random.Random(7)
        res = {k: [0, 0, 0] for k in ("law", "table", "f1 top alone", "f3 top alone", "random")}
        rows, ms = [], 0.0
        for q in T:
            t0 = time.perf_counter()
            F = evidence(M, q); W = words(F)
            pick = {"law": act([law(w) for w in W])}
            ms += time.perf_counter() - t0
            pick["table"] = act([table.get(w, 0) for w in W])
            pick["f1 top alone"] = next((i for i, w in enumerate(W) if w & 3 == 3), None)
            pick["f3 top alone"] = next((i for i, w in enumerate(W) if (w >> 2) & 3 == 3), None)
            pick["random"] = rng.randrange(5)
            for k, i in pick.items():
                res[k][0 if i is None else (1 if q["options"][i] == q["truth"] else 2)] += 1
            rows.append(dict(page=q["title"], truth=M.title[q["truth"]], options=[M.title[o] for o in q["options"]], evidence=F, words=W,
                             law=None if pick["law"] is None else M.title[q["options"][pick["law"]]]))
        print("HIDDEN LINK, %d fresh questions, 5 options each (random = 20%%):" % len(T))
        for k, (dk, right, wrong) in res.items():
            print("  %-13s right %3d  wrong %3d  don't know %3d   right - wrong %+4d" % (k, right, wrong, dk, right - wrong))
        print("  reasoner: %.1f ms per question" % (1000 * ms / len(T)))
        for x in rows[:6]:
            print("  e.g. %s: hidden link %s; law says %s" % (x["page"], x["truth"], x["law"] or "don't know"))
        json.dump(dict(res=res, rows=rows), open(os.path.join(HERE, "judge.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
