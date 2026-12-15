"""FLUIDGRAPH ANSWERS: the fused enwik9 map answers questions from FluidGraph's relations; a machine-authored law (integer program synthesis) is the law that
says which relation answers the question.
  1 PAGE ASKED ABOUT  the longest run of the question's words that is a page title (capitalised runs not at the start
                      win, then longer, then later); title lookup exact, then first letter raised, then any case; a
                      #REDIRECT is followed; a disambiguation page is replaced by "run (w)" for a question word w if
                      that page exists
  2 CANDIDATES        that page's FluidGraph relations, in their order in the page, the first 30
  3 SITUATION of each candidate X (7 bits): rank of X in the order (0,1,2,3-5,6-10,11-20,21+), X links back to the page,
                      the line of the page where X is linked holds a question word, X is the first link after that word,
                      one of X's own relations starts with a question word (5 letters; e.g. Painting for 'painted')
  4 LAW               level 0..3 per situation, machine-authored by integer program synthesis (private engine)
                      from PRACTICE; the answer = the highest level (ties: earlier rank); top level
                      < 1 = don't know
PRACTICE (never the test): enwik9's own infobox lines "| field = [[X]]" -> "what is the <field> of <page>?" with truth X,
  pages named in any test question excluded, one field per page, 4,000 sampled (seed 20261216); in half of them the
  field's line is removed from the page text first, so the law also learns pages where no line names the relation.
  Level = lift of truth share over the practice base rate: >= 4b -> 3, >= 2b -> 2, >= b -> 1; rows need >= 3 events.
TEST: fresh.json, 50 new questions written with their answers before any of this was built (sha256 0b0431e6...).
Modes: practice | author | judge"""
import os, re, sys, json, time, html, random, sqlite3
from collections import defaultdict
from compression import zstd
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.expanduser("~/map_qa_test/fused9/fused9.db")
FG = os.path.expanduser("~/map_qa_test/enwik9_full_repo/.fluidgraph/graph.db")
STOP = set("what who whom which where when why how is was are were the a an of in on at to for by and or did does do "
           "this that it its".split())
LINK = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|[^\]]*)?\]\]")
WORD = re.compile(r"[A-Za-z]+")
LEVELS, MIN_EVENTS, TOPN, NPRACTICE, SEED = ((4.0, 3), (2.0, 2), (1.0, 1)), 3, 30, 4000, 20261216


def slug(name):      # the enwik9_full_repo builder's slug
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "art_" + s
    return s[:60]


def rank_bucket(i):
    return 0 if i == 0 else 1 if i == 1 else 2 if i == 2 else 3 if i <= 5 else 4 if i <= 10 else 5 if i <= 20 else 6


class Brain:
    def __init__(self):
        self.c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        self.d = zstd.ZstdDict(self.c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
        self.lower = {}
        for k, t in self.c.execute("SELECT k, title FROM piece ORDER BY k"):
            self.lower.setdefault(t.lower(), k)
        self.g = sqlite3.connect("file:%s?mode=ro" % FG, uri=True)
        self.id = {n: i for i, n in self.g.execute("SELECT id, name FROM defs")}
        self.nm = {i: n for n, i in self.id.items()}
        self.outc = {}
        self.unpacked = 0

    def find(self, t):
        for x in (t, t[:1].upper() + t[1:]):
            r = self.c.execute("SELECT k FROM piece WHERE title=?", (x,)).fetchone()
            if r:
                return r[0]
        return self.lower.get(t.lower())

    def raw(self, k):
        self.unpacked += 1
        (comp,) = self.c.execute("SELECT comp FROM piece WHERE k=?", (k,)).fetchone()
        return zstd.decompress(comp, zstd_dict=self.d).decode("utf-8", "replace")

    def text(self, k):
        b = self.raw(k)
        m = re.search(r"<text[^>]*>(.*?)(</text>|$)", b, re.S)
        t = re.search(r"<title>(.*?)</title>", b)
        return (html.unescape(t.group(1)) if t else ""), (html.unescape(m.group(1)) if m else "")

    def outs(self, name):
        if name not in self.outc:
            i = self.id.get(name)
            seen, out = set(), []
            if i is not None:
                for (d,) in self.g.execute("SELECT dst FROM links WHERE src=? ORDER BY line", (i,)):
                    n = self.nm.get(d)
                    if n and n not in seen:
                        seen.add(n); out.append(n)
            self.outc[name] = out
        return self.outc[name]

    def resolve(self, q):
        words = q.rstrip("?").split()
        best = None
        for n in range(min(6, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                ws = words[i:i + n]
                if all(w.lower() in STOP for w in ws):
                    continue
                run = " ".join(ws)
                k = self.find(run)
                if k is None:
                    continue
                key = (ws[0][:1].isupper() and i > 0, n, i)
                if best is None or key > best[0]:
                    best = (key, run, k)
        if best is None:
            return None
        run, k = best[1], best[2]
        title, text = self.text(k)
        for _ in range(2):
            m = re.match(r"\s*#redirect\s*\[\[([^\]\|#]+)", text, re.I)
            if not m:
                break
            k2 = self.find(m.group(1).strip())
            if k2 is None:
                break
            title, text = self.text(k2)
        if re.search(r"\{\{\s*(disambig|dab|hndis|geodis)|may refer to", text, re.I):
            for w in [w.lower() for w in WORD.findall(q) if w.lower() not in STOP]:
                k3 = self.find("%s (%s)" % (run, w))
                if k3 is not None:
                    title, text = self.text(k3)
                    break
        runw = {w.lower() for w in WORD.findall(run)}
        rel = [w.lower() for w in WORD.findall(q) if w.lower() not in STOP and w.lower() not in runw]
        return dict(title=title, text=text, rel=rel)

    def situation(self, title, text, rel):
        E = slug(title)
        cands = self.outs(E)[:TOPN]
        stems = sorted({w[:5] for w in rel if len(w) >= 3})
        lines = text.split("\n")
        first_line = {}
        for ln, line in enumerate(lines):
            for m in LINK.finditer(line):
                s = slug(m.group(1))
                first_line.setdefault(s, ln)
        rows = []
        for i, X in enumerate(cands):
            recip = E in self.outs(X)
            lw = nr = 0
            ln = first_line.get(X)
            if ln is not None and stems:
                line = lines[ln]
                toks = [(m.start(), m.group().lower()) for m in WORD.finditer(line)]
                hit = [p for p, t in toks if any(t.startswith(s) for s in stems)]
                if hit:
                    lw = 1
                    after = [slug(m.group(1)) for m in LINK.finditer(line) if m.start() > hit[0] and ":" not in m.group(1)]
                    nr = int(bool(after) and after[0] == X)
            tf = int(any(p.lower().startswith(s) for o in self.outs(X) for p in o.split("_") for s in stems))
            w = rank_bucket(i) | (int(recip) << 3) | (lw << 4) | (nr << 5) | (tf << 6)
            rows.append((X, w))
        return rows


def test_runs():
    """every run of words in every test question (fresh and the first 50): practice never uses those pages"""
    out = set()
    for f in (os.path.join(HERE, "fresh.json"), os.path.join(os.path.dirname(HERE), "ask9", "questions.json")):
        for q, _ in json.load(open(f)):
            ws = q.rstrip("?").split()
            for n in range(1, 7):
                for i in range(len(ws) - n + 1):
                    out.add(" ".join(ws[i:i + n]).lower())
    return out


FIELD = re.compile(r"^\s*\|\s*([A-Za-z_ ]{3,40}?)\s*=\s*\[\[([^\]\|#]+)")


def main():
    mode = sys.argv[1]
    if mode == "practice":
        t0 = time.time()
        B = Brain()
        excl = test_runs()
        n = B.c.execute("SELECT count(*) FROM piece").fetchone()[0]
        pool = []
        for k in range(1, n):
            title, text = B.text(k)
            if not title or ":" in title or title.lower() in excl or re.match(r"\s*#redirect", text, re.I):
                continue
            fields = []
            for ln, line in enumerate(text.split("\n")):
                m = FIELD.match(line)
                if m and ":" not in m.group(2):
                    fw = [w for w in re.findall(r"[a-z]+", m.group(1).lower()) if w not in STOP and len(w) >= 3]
                    if fw:
                        fields.append((ln, fw, slug(m.group(2))))
            if fields:
                pool.append((k, fields))
            if k % 50000 == 0:
                print("  read %d/%d pages, %d with infobox links, %.0f s" % (k, n, len(pool), time.time() - t0), flush=True)
        rng = random.Random(SEED)
        rng.shuffle(pool)
        ev, reach, tried = [], 0, 0
        for k, fields in pool:
            if len(ev) >= NPRACTICE:
                break
            ln, fw, X = rng.choice(fields)
            mask = rng.random() < 0.5
            title, text = B.text(k)
            tried += 1
            if X not in B.outs(slug(title))[:TOPN]:
                continue
            reach += 1
            if mask:
                L = text.split("\n"); del L[ln]; text = "\n".join(L)
            rows = B.situation(title, text, fw)
            ev.append(dict(page=title, rel=fw, truth=X, masked=mask, rows=[(x, w, x == X) for x, w in rows]))
            if len(ev) % 500 == 0:
                print("  practice %d (%.0f s)" % (len(ev), time.time() - t0), flush=True)
        json.dump(ev, open(os.path.join(HERE, "practice.json"), "w"))
        print("PRACTICE: %d questions (%d tried; truth among the first %d relations in %d), %.0f s" % (
            len(ev), tried, TOPN, reach, time.time() - t0), flush=True)

    if mode == "author":
        E = json.load(open(os.path.join(HERE, "practice.json")))
        n, t = defaultdict(int), defaultdict(int)
        for e in E:
            for x, w, tr in e["rows"]:
                n[w] += 1; t[w] += tr
        base = sum(t.values()) / sum(n.values())
        lvl = lambda p: next((v for th, v in LEVELS if p >= th * base), 0)
        rows = [(w, lvl(t[w] / n[w])) for w in sorted(n) if n[w] >= MIN_EVENTS]
        print("base %.4f; words %d, rows %d: levels %s" % (base, len(n), len(rows), {v: sum(r[1] == v for r in rows) for v in range(4)}), flush=True)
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
        B = Brain()
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ask9"))
        import ask9 as OLD
        M = OLD.Map()
        Q = json.load(open(os.path.join(HERE, "fresh.json")))
        res = defaultdict(int); out = []
        tt = 0.0
        for q, ok in Q:
            okset = {slug(a) for a in ok}
            u0 = B.unpacked; t0 = time.perf_counter()
            R = B.resolve(q)
            picks = {}
            if R:
                rows = B.situation(R["title"], R["text"], R["rel"])
                for name, f in (("law", law), ("table", lambda w: table.get(w, 0))):
                    if rows:
                        j = max(range(len(rows)), key=lambda j: (f(rows[j][1]), -j))
                        picks[name] = rows[j][0] if f(rows[j][1]) >= 1 else None
                        if name == "law":
                            lvl, rk, why = f(rows[j][1]), j, rows[j][1]
                    else:
                        picks[name] = None
            dt = time.perf_counter() - t0; tt += dt
            a_old, _ = OLD.ask(M, q)
            picks["old rule"] = slug(a_old) if a_old else None
            for name in ("law", "table", "old rule"):
                p = picks.get(name)
                v = "dk" if p is None else ("right" if p in okset else "wrong")
                res[name + "_" + v] += 1
            v = "DONT_KNOW" if picks.get("law") is None else ("RIGHT" if picks["law"] in okset else "WRONG")
            path = ("%s -> relation #%d (situation %d, level %d) -> %s" % (R["title"], rk + 1, why, lvl, picks["law"])) if R and picks.get("law") else (R["title"] if R else "-")
            out.append(dict(q=q, verdict=v, answer=picks.get("law"), path=path, ms=1000 * dt, pieces=B.unpacked - u0,
                            truth_in_candidates=bool(R) and any(x in okset for x, _ in (B.situation(R["title"], R["text"], R["rel"]) if R else []))))
            print("%-9s %5.1f ms %d pc  %-46s %s" % (v, 1000 * dt, B.unpacked - u0, q[:46], path[:90]), flush=True)
        n = len(Q)
        json.dump(dict(res=res, rows=out, avg_ms=1000 * tt / n), open(os.path.join(HERE, "judge.json"), "w"), indent=1)
        for name in ("law", "table", "old rule"):
            print("%-10s right %2d  wrong %2d  don't know %2d" % (name, res[name + "_right"], res[name + "_wrong"], res[name + "_dk"]), flush=True)
        print("FluidGraph answers: average %.1f ms, %.2f pieces per question; truth among the page's first %d relations: %d of %d" % (
            1000 * tt / n, B.unpacked / n, TOPN, sum(o["truth_in_candidates"] for o in out), n), flush=True)


if __name__ == "__main__":
    main()
