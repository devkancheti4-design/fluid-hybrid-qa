"""COMPLETE FUSED ARCHITECTURE vs ZIP vs RAW 1 GB on the same 300 questions as ask_own / ask_hybrid.
Each arm holds only its own file and runs in its own process (peak RAM is its own). No index is built ahead for any arm.
  FUSED  fused9.db (394 MB): compressed pieces + fused relations (FluidGraph's relations stored as piece numbers).
         FluidGraph's own 625 MB database is NOT used.
         RELATED  relations say yes -> yes; else unpack A's piece and look for [[B]]
         LINE     unpack A's piece, return the line holding [[B]]
         PATH     backward from C over the fused relations (in memory, 3 levels), forward from A over the links in the
                  pieces (unpacked as needed, at most 400) until the two sides meet
  ZIP    enwik9.zip (322.6 MB): one page = unzip from the start until the page is reached.
         PATH = unzip everything, read every page's links, exact shortest chain from both ends
  RAW    enwik9 (1,000 MB): one page = scan the file for the page's <title>.
         PATH = read every page's links, exact shortest chain from both ends
  WHOLE  every arm streams the whole 1 GB back; sha256 compared with the raw file's
PATH question: a forward chain A -> ... -> C, every hop a link in the page text (grader: ask_own.Grader on raw enwik9).
Modes: arm fused|zip|raw ; grade"""
import os, re, sys, json, time, html, hashlib, resource, sqlite3, zipfile
import numpy as np
from compression import zstd
HERE = os.path.dirname(os.path.abspath(__file__))
OWN = os.path.join(os.path.dirname(HERE), "ask_own")
SRC = os.path.expanduser("~/map_qa_test/enwik9")
ZIP = os.path.expanduser("~/map_qa_test/enwik9.zip")
DB = os.path.expanduser("~/map_qa_test/fused9/fused9.db")
LINK = re.compile(r"\[\[([^\]\|#]+)")
REDIR = re.compile(r"<text[^>]*>\s*#redirect", re.I)
DEPTH_B, CAP = 3, 400


def norm(t):
    t = html.unescape(t).replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def body_of(page_text):
    """the page after </title>, unescaped (the grader's view of a page)"""
    i = page_text.find("</title>")
    return html.unescape(page_text[i + 8:] if i >= 0 else page_text)


def links(body):
    return list(dict.fromkeys(norm(x) for x in LINK.findall(body) if ":" not in x))


def line_with(body, b):
    for ln in body.split("\n"):
        if any(norm(x) == b for x in LINK.findall(ln)):
            return ln
    return None


def questions():
    R = json.load(open(os.path.join(OWN, "result_hybrid.json")))["rows"]
    return dict(RELATED=[re.fullmatch(r"does (.*) relate to (.*)\?", x["q"]).groups() for x in R["RELATED"]],
                LINE=[re.fullmatch(r"show the line where (.*) relates to (.*)", x["q"]).groups() for x in R["LINE"]],
                PATH=[re.fullmatch(r"how is (.*) connected to (.*)\?", x["q"]).groups() for x in R["PATH"]])


def level(mask, frm, to, par):
    """one breadth-first level over edges frm -> to from the nodes in mask; par[new] = the node it was reached from"""
    sel = mask[frm]
    cand, via = to[sel], frm[sel]
    keep = par[cand] == -1
    cand, via = cand[keep], via[keep]
    u, i = np.unique(cand, return_index=True)
    par[u] = via[i]
    m = np.zeros(len(mask), bool)
    m[u] = True
    return m, u


# ---------------------------------------------------------------- FUSED
class Fused:
    def __init__(self):
        self.c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        self.d = zstd.ZstdDict(self.c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
        self.bytes = self.pieces = 0
        self.loaded = False

    def k(self, t):
        r = self.c.execute("SELECT k FROM piece WHERE title=?", (t,)).fetchone()
        return r[0] if r else None

    def body(self, k):
        (comp,) = self.c.execute("SELECT comp FROM piece WHERE k=?", (k,)).fetchone()
        b = zstd.decompress(comp, zstd_dict=self.d)
        self.bytes += len(b); self.pieces += 1
        return body_of(b.decode("utf-8", "replace"))

    def rel(self, k):
        r = self.c.execute("SELECT rel FROM piece WHERE k=?", (k,)).fetchone()
        return set(np.frombuffer(zstd.decompress(r[0]), "<u4").tolist()) if r and r[0] else set()

    def related(self, a, b):
        ka, kb = self.k(a), self.k(b)
        if ka is None:
            return None
        if kb is not None and kb in self.rel(ka):
            return True
        return b in links(self.body(ka))

    def line(self, a, b):
        ka = self.k(a)
        return None if ka is None else line_with(self.body(ka), b)

    def load(self):
        """the fused relations, reversed, in memory; titles for naming chains"""
        t = time.time()
        N = self.c.execute("SELECT max(k) FROM piece").fetchone()[0] + 1
        self.title = [None] * N; self.tk = {}
        S, D = [], []
        for k, ti, rel in self.c.execute("SELECT k, title, rel FROM piece"):
            self.title[k] = ti
            self.tk.setdefault(norm(ti), k)
            if rel:
                d = np.frombuffer(zstd.decompress(rel), "<u4").astype(np.int64)
                S.append(np.full(len(d), k, np.int64)); D.append(d)
        self.src, self.dst = np.concatenate(S), np.concatenate(D)
        self.N = N; self.loaded = True
        return time.time() - t

    def path(self, a, c):
        ka, kc = self.tk.get(norm(a)), self.tk.get(norm(c))
        if ka is None or kc is None:
            return None
        nxt = np.full(self.N, -1, np.int64); nxt[kc] = kc
        m = np.zeros(self.N, bool); m[kc] = True
        for _ in range(DEPTH_B):                       # backward from C: who relates to C, and to them ...
            m, u = level(m, self.dst, self.src, nxt)
            if not len(u):
                break

        def tail(y):
            out = [y]
            while out[-1] != kc:
                out.append(int(nxt[out[-1]]))
            return out
        if nxt[ka] != -1:
            return [norm(self.title[x]) for x in tail(ka)]
        parent, frontier, looks = {ka: None}, [ka], 0
        while frontier and looks < CAP:                 # forward from A over the pieces' links
            new = []
            for x in frontier:
                if looks >= CAP:
                    break
                b = self.body(x); looks += 1
                if REDIR.search(b):
                    continue
                for name in links(b):
                    y = self.tk.get(name)
                    if y is None or y in parent:
                        continue
                    parent[y] = x
                    if nxt[y] != -1:
                        head = [y]
                        while parent[head[-1]] is not None:
                            head.append(parent[head[-1]])
                        return [norm(self.title[z]) for z in head[::-1][:-1] + tail(y)]
                    new.append(y)
            frontier = new
        return None

    def whole(self):
        h = hashlib.sha256(); n = 0
        for (comp,) in self.c.execute("SELECT comp FROM piece ORDER BY k"):
            b = zstd.decompress(comp, zstd_dict=self.d); h.update(b); n += len(b)
        return n, h.hexdigest()


# ---------------------------------------------------------------- ZIP and RAW (same code, different byte stream)
def chunks(kind):
    if kind == "raw":
        with open(SRC, "rb") as f:
            while True:
                ch = f.read(1 << 24)
                if not ch:
                    return
                yield ch
    else:
        with zipfile.ZipFile(ZIP) as z, z.open("enwik9") as f:
            while True:
                ch = f.read(1 << 22)
                if not ch:
                    return
                yield ch


def esc(t):
    return t.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


class Stream:
    def __init__(self, kind):
        self.kind = kind; self.bytes = 0; self.loaded = False

    def page(self, t):
        marker = ("<title>%s</title>" % esc(t)).encode()
        buf = b""; it = chunks(self.kind)
        for ch in it:
            self.bytes += len(ch)
            buf = buf[-len(marker):] + ch
            i = buf.find(marker)
            if i >= 0:
                p = buf[i:]
                while b"</page>" not in p:
                    ch = next(it); self.bytes += len(ch); p += ch
                return body_of(p[:p.index(b"</page>")].decode("utf-8", "replace"))
        return None

    def related(self, a, b):
        p = self.page(a)
        return None if p is None else b in links(p)

    def line(self, a, b):
        p = self.page(a)
        return None if p is None else line_with(p, b)

    def load(self):
        """read every page's links (the grader's pages: no ':' in the title, not a redirect)"""
        t = time.time()
        ids, is_page, L, P = {}, [], [], []
        def nid(name):
            i = ids.get(name)
            if i is None:
                i = ids[name] = len(is_page); is_page.append(False)
            return i
        buf = b""
        TITLE = re.compile(rb"<title>(.*?)</title>")
        for ch in chunks(self.kind):
            buf += ch; pos = 0
            while True:
                j = buf.find(b"</page>", pos)
                if j < 0:
                    break
                pg = buf[pos:j]; pos = j + 7
                m = TITLE.search(pg)
                if not m:
                    continue
                ti = html.unescape(m.group(1).decode("utf-8", "replace"))
                body = html.unescape(pg[m.end():].decode("utf-8", "replace"))
                if ":" in ti or REDIR.search(body):
                    continue
                i = nid(ti)
                if is_page[i]:
                    continue
                is_page[i] = True
                P.append(i); L.append(np.array([nid(x) for x in links(body)], np.int64))
            buf = buf[pos:]
        is_page = np.array(is_page)
        src = np.repeat(np.array(P, np.int64), [len(x) for x in L]); dst = np.concatenate(L)
        keep = is_page[dst]
        self.src, self.dst, self.N = src[keep], dst[keep], len(is_page)
        self.ids, self.name = ids, {v: k for k, v in ids.items()}
        self.loaded = True
        return time.time() - t

    def path(self, a, c):
        """exact shortest forward chain, searched from both ends; None = no chain exists"""
        ka, kc = self.ids.get(a), self.ids.get(c)
        if ka is None or kc is None:
            return None
        fp = np.full(self.N, -1, np.int64); bp = np.full(self.N, -1, np.int64); fp[ka] = ka; bp[kc] = kc
        fm = np.zeros(self.N, bool); fm[ka] = True; bm = np.zeros(self.N, bool); bm[kc] = True
        meet = ka if ka == kc else None
        while meet is None and fm.any() and bm.any():
            if fm.sum() <= bm.sum():
                fm, u = level(fm, self.src, self.dst, fp)
            else:
                bm, u = level(bm, self.dst, self.src, bp)
            both = u[(fp[u] != -1) & (bp[u] != -1)]
            if len(both):
                meet = int(both[0])
        if meet is None:
            return None
        head = [meet]
        while head[-1] != ka:
            head.append(int(fp[head[-1]]))
        tail = [meet]
        while tail[-1] != kc:
            tail.append(int(bp[tail[-1]]))
        return [self.name[x] for x in head[::-1] + tail[1:]]

    def whole(self):
        h = hashlib.sha256(); n = 0
        for ch in chunks(self.kind):
            h.update(ch); n += len(ch)
        return n, h.hexdigest()


# ---------------------------------------------------------------- run one arm
def arm(kind):
    Q = questions()
    A = Fused() if kind == "fused" else Stream(kind)
    rows, stages = dict(RELATED=[], LINE=[], PATH=[]), {}
    for name in ("RELATED", "LINE"):
        for a, b in Q[name]:
            b0 = A.bytes; t = time.perf_counter()
            ans = A.related(a, b) if name == "RELATED" else A.line(a, b)
            rows[name].append(dict(a=a, b=b, answer=ans, ms=1000 * (time.perf_counter() - t), bytes=A.bytes - b0))
    stages["one_page_peak_MB"] = peak()
    t = time.time(); n, sha = A.whole()
    stages.update(whole_s=time.time() - t, whole_bytes=n, whole_sha=sha, whole_peak_MB=peak())
    stages["path_load_s"] = A.load()
    for a, c in Q["PATH"]:
        b0 = A.bytes; t = time.perf_counter(); ch = A.path(a, c)
        rows["PATH"].append(dict(a=a, b=c, answer=ch, ms=1000 * (time.perf_counter() - t), bytes=A.bytes - b0))
    stages["path_peak_MB"] = peak()
    json.dump(dict(stages=stages, rows=rows), open(os.path.join(HERE, "answers_%s.json" % kind), "w"), indent=1)
    print(kind, json.dumps(stages), flush=True)


def grade():
    sys.path.insert(0, OWN)
    from ask_own import Grader
    G = Grader()
    size = dict(fused=os.path.getsize(DB), zip=os.path.getsize(ZIP), raw=os.path.getsize(SRC))
    res = {}
    raw = json.load(open(os.path.join(HERE, "answers_raw.json")))
    nochain = {(r["a"], r["b"]) for r in raw["rows"]["PATH"] if r["answer"] is None}
    for kind in ("fused", "zip", "raw"):
        R = json.load(open(os.path.join(HERE, "answers_%s.json" % kind)))
        st, out = R["stages"], {}
        for name, rows in R["rows"].items():
            right = wrong = dk = 0
            for r in rows:
                a, b, x = r["a"], r["b"], r["answer"]
                if name == "RELATED":
                    ok = None if x is None else (x == (b in G.links(a)))
                elif name == "LINE":
                    ok = None if x is None else G.line_ok(a, x, b)
                else:
                    ok = None if x is None else (x[0] == a and x[-1] == b and all(y in G.links(z) for z, y in zip(x, x[1:])))
                if ok is None:
                    dk += 1
                elif ok:
                    right += 1
                else:
                    wrong += 1
            out[name] = dict(right=right, wrong=wrong, dont_know=dk, ms=sum(r["ms"] for r in rows) / len(rows),
                             KB=sum(r["bytes"] for r in rows) / len(rows) / 1e3)
        res[kind] = dict(questions=out, stages=st, size_MB=size[kind] / 1e6)
    print("PATH questions with no forward chain at all (raw's exhaustive search): %d" % len(nochain))
    ref = res["raw"]["stages"]["whole_sha"]
    print("%-6s %8s | %-28s | %-28s | %-34s | %s" % ("arm", "storage", "RELATED right/wrong/dk  ms", "LINE right/wrong/dk  ms",
                                                    "PATH right/wrong/dk  ms (+load s)", "whole 1 GB back"))
    for kind, r in res.items():
        q, s = r["questions"], r["stages"]
        f = lambda n: "%3d/%d/%-3d %8.2f ms %7.0f KB" % (q[n]["right"], q[n]["wrong"], q[n]["dont_know"], q[n]["ms"], q[n]["KB"])
        print("%-6s %6.1f MB | %s | %s | %s (+%.1f s) | %.1f s, %s" % (kind, r["size_MB"], f("RELATED"), f("LINE"), f("PATH"),
              s["path_load_s"], s["whole_s"], "bit-exact" if s["whole_sha"] == ref else "DIFFERENT"))
        print("       peak RAM: one page %.0f MB, whole file %.0f MB, paths %.0f MB" % (s["one_page_peak_MB"], s["whole_peak_MB"], s["path_peak_MB"]))
    json.dump(dict(res=res, nochain=sorted(nochain)), open(os.path.join(HERE, "result.json"), "w"), indent=1)


if __name__ == "__main__":
    arm(sys.argv[2]) if sys.argv[1] == "arm" else grade()
