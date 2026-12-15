"""FUSED on enwik9: one map, then ask it for every piece of information until enwik9 is rebuilt bit-exact.
ONE MAP (fused9.db, one SQLite file):
  pieces     enwik9 cut at every page start ("  <page>"); piece 0 = the site header. Every byte is in exactly one piece.
             Each piece compressed alone, lvs's store method: zstd level 19 + one shared 64 KB dictionary (trained on
             every 20th piece), so any piece is unpacked without unpacking the rest.
  map        title -> piece number -> byte offset; the page's FluidGraph relations (enwik9_full_repo, 2.09M links) stored
             as the piece numbers of the related pages.
ASK: one question per page, "what does the page <title> say?" (the header: "what is the site header?"), all of them,
  in a seeded random order. Each answer = the map finds the piece, unpacks that piece only. The answers are written at
  the offsets the map gives; when every question is answered, the rebuilt bytes are compared with enwik9.
Modes: build | ask"""
import sys, os, re, html, json, time, random, sqlite3, hashlib
import numpy as np
from multiprocessing import Pool
from compression import zstd
SRC = os.path.expanduser("~/map_qa_test/enwik9")
FG = os.path.expanduser("~/map_qa_test/enwik9_full_repo/.fluidgraph/graph.db")
OUTDIR = os.path.expanduser("~/map_qa_test/fused9")
DB = os.path.join(OUTDIR, "fused9.db")
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 20261215
_D = [None]


def slug(name):      # the enwik9_full_repo builder's slug
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "art_" + s
    return s[:60]


def init(d):
    _D[0] = zstd.ZstdDict(d)


def comp(chunk):
    return [zstd.compress(b, level=19, zstd_dict=_D[0]) for b in chunk]


def build():
    t0 = time.time()
    os.makedirs(OUTDIR, exist_ok=True)
    data = open(SRC, "rb").read()
    starts = [0] + [m.start() + 1 for m in re.finditer(rb"\n  <page>", data)]
    ends = starts[1:] + [len(data)]
    pieces = [data[a:b] for a, b in zip(starts, ends)]
    assert b"".join(pieces) == data
    titles = ["(site header)"]
    for p in pieces[1:]:
        m = re.search(rb"<title>(.*?)</title>", p)
        titles.append(html.unescape(m.group(1).decode("utf-8", "replace")) if m else "")
    print("pieces %d, %.0f s" % (len(pieces), time.time() - t0), flush=True)
    d = zstd.train_dict(pieces[::20], 65536)
    raw = d.dict_content
    chunks = [pieces[i:i + 2000] for i in range(0, len(pieces), 2000)]
    with Pool(10, initializer=init, initargs=(raw,)) as P:
        comps = [c for part in P.map(comp, chunks) for c in part]
    print("compressed %s bytes -> %s bytes (+%d dict), %.0f s" % (
        format(len(data), ","), format(sum(map(len, comps)), ","), len(raw), time.time() - t0), flush=True)
    # FluidGraph relations -> piece numbers (the builder's rule: first non-redirect page per slug, no ':' titles)
    s2k = {}
    for k in range(1, len(pieces)):
        t = titles[k]
        if not t or ":" in t:
            continue
        body = pieces[k]
        tm = re.search(rb"<text[^>]*>", body)
        if tm and body[tm.end():tm.end() + 20].lstrip().lower().startswith(b"#redirect"):
            continue
        s2k.setdefault(slug(t), k)
    g = sqlite3.connect("file:%s?mode=ro" % FG, uri=True)
    name = {i: n for i, n in g.execute("SELECT id, name FROM defs")}
    outs, nrel = {}, 0
    for s, dst in g.execute("SELECT src, dst FROM links"):
        a, b = s2k.get(name.get(s)), s2k.get(name.get(dst))
        if a and b and a != b:
            outs.setdefault(a, set()).add(b); nrel += 1
    print("relations: %d of FluidGraph's links resolved to pieces, on %d pages; %.0f s" % (nrel, len(outs), time.time() - t0), flush=True)
    if os.path.exists(DB):
        os.remove(DB)
    c = sqlite3.connect(DB)
    c.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY, v BLOB);"
                    "CREATE TABLE piece(k INTEGER PRIMARY KEY, title TEXT, off INTEGER, len INTEGER, comp BLOB, rel BLOB);"
                    "CREATE INDEX piece_title ON piece(title);")
    for k, (t, a, cb) in enumerate(zip(titles, starts, comps)):
        r = outs.get(k)
        rb = zstd.compress(np.array(sorted(r), dtype="<u4").tobytes()) if r else None
        c.execute("INSERT INTO piece VALUES(?,?,?,?,?,?)", (k, t, a, len(pieces[k]), cb, rb))
    c.execute("INSERT INTO meta VALUES('dict', ?)", (raw,))
    c.execute("INSERT INTO meta VALUES('source', ?)", (json.dumps(dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())),))
    c.commit(); c.close()
    print("FUSED9 MAP: %s %.1f MB; %d pieces; build %.0f s" % (DB, os.path.getsize(DB) / 1e6, len(pieces), time.time() - t0), flush=True)


def ask():
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    d = zstd.ZstdDict(c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
    src = json.loads(c.execute("SELECT v FROM meta WHERE k='source'").fetchone()[0])
    rows = c.execute("SELECT k, title FROM piece").fetchall()
    # the questions: by title; a title that names several pages is asked with its piece number too
    count = {}
    for k, t in rows:
        count[t] = count.get(t, 0) + 1
    Q = [("what is the site header?" if k == 0 else "what does the page %s%s say?" % (t, "" if count[t] == 1 else " (#%d)" % k), t, k)
         for k, t in rows]
    random.Random(SEED).shuffle(Q)
    out = bytearray(src["bytes"])
    filled = 0
    unpacked = 0
    nbytes = 0
    t0 = time.time()
    for n, (q, t, k) in enumerate(Q):
        if count[t] == 1:
            r = c.execute("SELECT k, off, len, comp FROM piece WHERE title=?", (t,)).fetchone()
        else:
            r = c.execute("SELECT k, off, len, comp FROM piece WHERE k=?", (k,)).fetchone()
        b = zstd.decompress(r[3], zstd_dict=d)
        unpacked += 1
        nbytes += len(b)
        assert len(b) == r[2]
        out[r[1]:r[1] + r[2]] = b
        filled += r[2]
        if n % 50000 == 0:
            print("  asked %d/%d  %.1f s" % (n, len(Q), time.time() - t0), flush=True)
    secs = time.time() - t0
    sha = hashlib.sha256(out).hexdigest()
    exact = sha == src["sha256"] and bytes(out) == open(SRC, "rb").read()
    res = dict(questions=len(Q), pieces_unpacked=unpacked, avg_pieces_per_question=unpacked / len(Q),
               avg_bytes_per_question=nbytes / len(Q), avg_ms_per_question=1000 * secs / len(Q), secs=secs,
               bytes_filled=filled, source_bytes=src["bytes"], sha256_rebuilt=sha, sha256_enwik9=src["sha256"], bit_exact=exact,
               map_mb=os.path.getsize(DB) / 1e6, duplicate_titles=sum(v for v in count.values() if v > 1))
    json.dump(res, open(os.path.join(HERE, "result.json"), "w"), indent=1)
    print(json.dumps(res, indent=1), flush=True)
    # one question, with its relations
    k, t = next((k, t) for k, t in rows if t == "Anarchism")
    rel = c.execute("SELECT rel FROM piece WHERE k=?", (k,)).fetchone()[0]
    ks = np.frombuffer(zstd.decompress(rel), dtype="<u4")[:8] if rel else []
    print("\nASK: what does the page Anarchism say?  -> piece %d unpacked (1 lookup); its relations point to pieces of: %s" % (
        k, ", ".join(c.execute("SELECT title FROM piece WHERE k=?", (int(x),)).fetchone()[0] for x in ks)), flush=True)


if __name__ == "__main__":
    build() if sys.argv[1] == "build" else ask()
