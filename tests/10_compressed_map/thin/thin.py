"""HOW THIN CAN FUSED GET, still bit-exact and still answering by unpacking one unit.
Source: fused9.db (394.3 MB: 243,427 pieces + FluidGraph relations as piece numbers, inside SQLite).
Each THIN file is a flat file (no SQLite):
  header (JSON) | zstd dictionary | titles | piece lengths + pieces per unit | relations (order kept) | units
  unit = one piece, or consecutive whole pieces up to a block size (a question unpacks exactly one unit)
Configs (all zstd level 22):
  piece     one piece per unit, 1 MB dictionary trained on every 20th piece
  b64K      64 KB blocks, same dictionary
  b1M       1 MB blocks, no dictionary
  b16M      16 MB blocks, no dictionary
Every file is then read back from disk alone: all units unpacked in order -> sha256 must equal enwik9's (159b8535...),
relations and titles must equal fused9.db's. Then 1,000 random page lookups from the thin file: time and bytes unpacked.
Modes: build (all configs), verify"""
import os, sys, json, time, struct, hashlib, sqlite3, random
from multiprocessing import Pool
from compression import zstd
import numpy as np
DB = os.path.expanduser("~/map_qa_test/fused9/fused9.db")
OUT = os.path.expanduser("~/map_qa_test/fused9/thin")
SHA = "159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc"
CONFIGS = [("piece", 0, True), ("b64K", 1 << 16, True), ("b1M", 1 << 20, False), ("b16M", 1 << 24, False)]
LEVEL, TASKS = 22, 60
_W = {}


def init(dict_bytes):
    _W["d"] = zstd.ZstdDict(dict_bytes).as_digested_dict if dict_bytes else None   # same bytes out, ~26x faster
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    _W["c"] = c
    _W["src"] = zstd.ZstdDict(c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])


def raw(lo, hi):
    c, d = _W["c"], _W["src"]
    return [zstd.decompress(comp, zstd_dict=d) for (comp,) in c.execute("SELECT comp FROM piece WHERE k>=? AND k<? ORDER BY k", (lo, hi))]


def work(job):
    name, unit, use_dict, lo, hi = job
    P = raw(lo, hi)
    groups, cur, size = [], [], 0
    for p in P:
        cur.append(p); size += len(p)
        if unit == 0 or size >= unit:
            groups.append(cur); cur, size = [], 0
    if cur:
        groups.append(cur)
    d = _W["d"] if use_dict else None
    out = []
    for g in groups:
        b = b"".join(g)
        z = zstd.compress(b, level=LEVEL, zstd_dict=d) if d else zstd.compress(b, level=LEVEL)
        assert zstd.decompress(z, zstd_dict=d) == b if d else zstd.decompress(z) == b
        out.append((z, len(g)))
    return lo, [len(p) for p in P], out


def side():
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    titles, rel = [], bytearray()
    for k, t, r in c.execute("SELECT k, title, rel FROM piece ORDER BY k"):
        titles.append(t)
        ids = np.frombuffer(zstd.decompress(r), "<u4") if r else np.zeros(0, "<u4")
        rel += struct.pack("<I", len(ids)) + ids.tobytes()
    return "\n".join(titles).encode(), bytes(rel)


def build():
    os.makedirs(OUT, exist_ok=True)
    N = sqlite3.connect("file:%s?mode=ro" % DB, uri=True).execute("SELECT count(*) FROM piece").fetchone()[0]
    t = time.time()
    titles, rel = side()
    T = zstd.compress(titles, level=LEVEL); R = zstd.compress(rel, level=LEVEL)
    print("titles %.2f MB -> %.2f MB, relations %.2f MB -> %.2f MB (%.0f s)" % (len(titles) / 1e6, len(T) / 1e6, len(rel) / 1e6, len(R) / 1e6, time.time() - t), flush=True)
    init(None)
    t = time.time()
    samples = []
    for lo in range(0, N, 20):
        samples += raw(lo, lo + 1)
    D = zstd.train_dict(samples, 1 << 20).dict_content
    print("dictionary 1 MB trained on %d pieces, %.0f s" % (len(samples), time.time() - t), flush=True)
    cuts = [N * i // TASKS for i in range(TASKS + 1)]
    for name, unit, use_dict in CONFIGS:
        t = time.time()
        jobs = [(name, unit, use_dict, cuts[i], cuts[i + 1]) for i in range(TASKS)]
        with Pool(10, initializer=init, initargs=(D if use_dict else None,)) as pool:
            res = sorted(pool.map(work, jobs))
        plen = [x for _, pl, _ in res for x in pl]
        units = [u for _, _, out in res for u in out]
        L = zstd.compress(np.array(plen, "<u4").tobytes() + np.array([n for _, n in units], "<u4").tobytes(), level=LEVEL)
        Z = b"".join(z for z, _ in units)
        U = zstd.compress(np.array([len(z) for z, _ in units], "<u4").tobytes(), level=LEVEL)
        Dd = D if use_dict else b""
        sec = [("dict", Dd), ("titles", T), ("lengths", L), ("unit_sizes", U), ("relations", R), ("units", Z)]
        head = json.dumps(dict(name=name, unit=unit, level=LEVEL, pieces=N, units=len(units),
                               sections=[(s, len(b)) for s, b in sec])).encode()
        path = os.path.join(OUT, "fused9_%s.thin" % name)
        with open(path, "wb") as f:
            f.write(struct.pack("<I", len(head)) + head)
            for _, b in sec:
                f.write(b)
        print("%-6s %7.2f MB  (units %7.2f MB, %d units, %.0f s)" % (name, os.path.getsize(path) / 1e6, len(Z) / 1e6, len(units), time.time() - t), flush=True)


class Thin:
    def __init__(self, path):
        f = open(path, "rb"); self.f = f
        (n,) = struct.unpack("<I", f.read(4)); self.h = json.loads(f.read(n))
        sec = {}
        for s, ln in self.h["sections"]:
            sec[s] = (f.tell(), ln); f.seek(ln, 1)
        rd = lambda s: (f.seek(sec[s][0]), f.read(sec[s][1]))[1]
        D = rd("dict"); self.d = zstd.ZstdDict(D) if D else None
        self.titles = zstd.decompress(rd("titles")).decode().split("\n")
        N = self.h["pieces"]
        lens = np.frombuffer(zstd.decompress(rd("lengths")), "<u4")
        self.plen, self.per = lens[:N].astype(np.int64), lens[N:].astype(np.int64)
        usz = np.frombuffer(zstd.decompress(rd("unit_sizes")), "<u4").astype(np.int64)
        self.uoff = sec["units"][0] + np.concatenate([[0], np.cumsum(usz)])
        self.unit_of = np.repeat(np.arange(len(self.per)), self.per)
        first = np.concatenate([[0], np.cumsum(self.per)])[:-1]
        pstart = np.concatenate([[0], np.cumsum(self.plen)])
        self.inner = pstart[:-1] - pstart[first[self.unit_of]]
        self.rel_raw = zstd.decompress(rd("relations"))
        self.k = {}
        for i, t in enumerate(self.titles):
            self.k.setdefault(t, i)

    def unit(self, u):
        self.f.seek(self.uoff[u]); z = self.f.read(self.uoff[u + 1] - self.uoff[u])
        return zstd.decompress(z, zstd_dict=self.d) if self.d else zstd.decompress(z)

    def page(self, title):
        k = self.k[title]; b = self.unit(self.unit_of[k]); i = self.inner[k]
        return b[i:i + self.plen[k]], len(b)


def verify():
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    _, rel = side()
    titles = [t for (t,) in c.execute("SELECT title FROM piece ORDER BY k")]
    src = zstd.ZstdDict(c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
    rng = random.Random(20261215); ask = rng.sample(range(len(titles)), 1000)
    rows = []
    for name, _, _ in CONFIGS:
        path = os.path.join(OUT, "fused9_%s.thin" % name)
        t = time.time(); th = Thin(path); load = time.time() - t
        t = time.time(); h = hashlib.sha256(); n = 0
        for u in range(len(th.per)):
            b = th.unit(u); h.update(b); n += len(b)
        whole = time.time() - t
        exact = h.hexdigest() == SHA and n == 10 ** 9
        same = th.rel_raw == rel and th.titles == titles
        ms = by = 0; ok = 0
        for k in ask:
            t = time.perf_counter(); p, ub = th.page(titles[k]); ms += time.perf_counter() - t; by += ub
            (comp,) = c.execute("SELECT comp FROM piece WHERE k=?", (k,)).fetchone()
            ok += p == zstd.decompress(comp, zstd_dict=src)
        r = dict(name=name, MB=os.path.getsize(path) / 1e6, bit_exact=exact, relations_titles_same=same, load_s=load,
                 whole_s=whole, answer_ms=1000 * ms / 1000, unpacked_KB=by / 1000 / 1e3, pages_right=ok)
        rows.append(r)
        print("%-6s %7.2f MB  bit-exact %s  relations+titles same %s  load %.1f s  whole 1 GB %.1f s  answer %.2f ms, unpacks %.0f KB  pages %d/1000" % (
            name, r["MB"], exact, same, load, whole, r["answer_ms"], r["unpacked_KB"], ok), flush=True)
    json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "result.json"), "w"), indent=1)


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else verify()
