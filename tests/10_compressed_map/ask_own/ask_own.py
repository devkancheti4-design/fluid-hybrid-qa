"""NEW QUESTIONS IN THE MAP'S OWN TERMS, asked of the fused enwik9 map (fused9.db + FluidGraph's enwik9 map).
Three kinds, 100 each, drawn at random (seed 20261217), none asked before:
  RELATED?  "does page A relate to page B?"        answered from the fused relations only (no piece unpacked)
            50 pairs where A's text links B, 50 where it does not
  LINE      "show the exact line where A relates to B"   unpack A's piece, return the line holding [[B]]
  PATH      "how is page A connected to page C?"   FluidGraph's own path walk; answer = the chain of pages
GRADER (independent of the map): reads enwik9 itself. It finds pages by scanning the raw file for <title>, and checks
  links, lines and every hop of a path against the raw page text. A page = a non-redirect page with no ':' in its title.
Mode: run"""
import os, re, sys, json, time, html, random, sqlite3
import numpy as np
from compression import zstd
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.expanduser("~/map_qa_test/enwik9")
DB = os.path.expanduser("~/map_qa_test/fused9/fused9.db")
FGR = os.path.expanduser("~/map_qa_test/enwik9_full_repo")
LINK = re.compile(r"\[\[([^\]\|#]+)")
SEED = 20261217


def norm(t):
    t = html.unescape(t).replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "art_" + s
    return s[:60]


class Grader:
    """enwik9 itself, no map"""
    def __init__(self):
        self.data = open(SRC, "rb").read()
        self.page = {}
        for m in re.finditer(rb"<title>(.*?)</title>", self.data):
            t = html.unescape(m.group(1).decode("utf-8", "replace"))
            end = self.data.find(b"</page>", m.end())
            body = self.data[m.end(): end if end > 0 else len(self.data)].decode("utf-8", "replace")
            if ":" in t or re.search(r"<text[^>]*>\s*#redirect", body, re.I):
                continue
            self.page.setdefault(t, body)

    def links(self, t):
        return {norm(x) for x in LINK.findall(html.unescape(self.page.get(t, ""))) if ":" not in x} & self.page.keys()

    def line_ok(self, t, line, b):
        body = html.unescape(self.page.get(t, ""))
        return line in body.split("\n") and any(norm(x) == b for x in LINK.findall(line))


class Fused:
    def __init__(self):
        self.c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        self.d = zstd.ZstdDict(self.c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
        self.unpacked = 0

    def k(self, t):
        r = self.c.execute("SELECT k FROM piece WHERE title=?", (t,)).fetchone()
        return r[0] if r else None

    def related(self, a, b):
        ka, kb = self.k(a), self.k(b)
        rel = self.c.execute("SELECT rel FROM piece WHERE k=?", (ka,)).fetchone()[0] if ka is not None else None
        if rel is None or kb is None:
            return False
        return kb in set(np.frombuffer(zstd.decompress(rel), dtype="<u4").tolist())

    def line(self, a, b):
        (comp,) = self.c.execute("SELECT comp FROM piece WHERE title=?", (a,)).fetchone()
        self.unpacked += 1
        text = html.unescape(zstd.decompress(comp, zstd_dict=self.d).decode("utf-8", "replace"))
        for ln in text.split("\n"):
            if any(norm(x) == b for x in LINK.findall(ln)):
                return ln
        return None


def main():
    t0 = time.time()
    G = Grader()
    print("grader read enwik9: %d pages, %.0f s" % (len(G.page), time.time() - t0), flush=True)
    F = Fused()
    from fluidgraph import store, graph
    g = graph.Graph(store.Project(FGR))
    rng = random.Random(SEED)
    titles = sorted(G.page)
    out = dict(RELATED=[], LINE=[], PATH=[])
    # RELATED? and LINE
    pairs = []
    while len(pairs) < 100:
        a = rng.choice(titles); L = sorted(G.links(a))
        if not L:
            continue
        if len(pairs) % 2 == 0:
            pairs.append((a, rng.choice(L), True))
        else:
            b = rng.choice(titles)
            if b != a and b not in L:
                pairs.append((a, b, False))
    for a, b, truth in pairs:
        t = time.perf_counter(); ans = F.related(a, b); dt = time.perf_counter() - t
        out["RELATED"].append(dict(q="does %s relate to %s?" % (a, b), answer=ans, truth=truth, right=ans == truth, ms=1000 * dt, pieces=0))
    lp = []
    while len(lp) < 100:
        a = rng.choice(titles); L = sorted(G.links(a))
        if L:
            lp.append((a, rng.choice(L)))
    for a, b in lp:
        u = F.unpacked; t = time.perf_counter(); ln = F.line(a, b); dt = time.perf_counter() - t
        out["LINE"].append(dict(q="show the line where %s relates to %s" % (a, b), answer=ln, right=ln is not None and G.line_ok(a, ln, b),
                                dk=ln is None, ms=1000 * dt, pieces=F.unpacked - u))
    # PATH
    n = 0
    while n < 100:
        a, c = rng.choice(titles), rng.choice(titles)
        if a == c:
            continue
        try:
            na, nc = g.one(slug(a)), g.one(slug(c))
        except graph.NotFound:
            continue                       # not a page in FluidGraph's map (e.g. a year page): draw again
        if na is None or nc is None or na.name != slug(a) or nc.name != slug(c):
            continue
        n += 1
        t = time.perf_counter(); way, chain = g.path(na, nc, most=6); dt = time.perf_counter() - t
        names = [x.name for x, _, _ in chain]
        rec = dict(q="how is %s connected to %s?" % (a, c), way=way, path=names, ms=1000 * dt, pieces=0)
        if not chain or way != "forward":
            rec.update(dk=True, right=False)
        else:
            T = TL(G)
            hops = list(zip(names, names[1:]))
            ok = names[0] == slug(a) and names[-1] == slug(c) and all(x in T and any(slug(l) == y for l in G.links(T[x])) for x, y in hops)
            rec.update(hops=len(hops), right=ok, dk=False)
        out["PATH"].append(rec)
    res = {}
    for kind, R in out.items():
        r = sum(x["right"] for x in R); dk = sum(bool(x.get("dk")) for x in R)
        res[kind] = dict(asked=len(R), right=r, wrong=len(R) - r - dk, dont_know=dk,
                         avg_ms=sum(x["ms"] for x in R) / len(R), avg_pieces=sum(x["pieces"] for x in R) / len(R))
        print("%-8s asked %3d  right %3d  wrong %3d  don't know %3d  average %.2f ms, %.2f pieces" % (
            kind, len(R), r, len(R) - r - dk, dk, res[kind]["avg_ms"], res[kind]["avg_pieces"]), flush=True)
    for kind in out:
        x = next((x for x in out[kind] if x["right"]), None)
        if x:
            print("  e.g. %s -> %s" % (x["q"], (x.get("answer") if kind != "PATH" else " -> ".join(x["path"])) if kind != "LINE" else x["answer"][:120]), flush=True)
    json.dump(dict(res=res, rows=out), open(os.path.join(HERE, "result.json"), "w"), indent=1)


_TL = [None]


def TL(G):
    if _TL[0] is None:
        _TL[0] = {}
        for t in G.page:
            _TL[0].setdefault(slug(t), t)
    return _TL[0]


if __name__ == "__main__":
    main()
