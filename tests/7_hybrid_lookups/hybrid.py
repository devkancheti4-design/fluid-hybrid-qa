"""Hybrid test: map + a few lookups, on the SAME 2,000 exam questions as truth_practice_curve (same seed, same options).
Store: the map's links (10.5 MB at 8 B/link) + an index (article -> byte range, 8 B/article) + enwik9 cut into 64 KB blocks,
each compressed with zlib level 9 (stand-in compressor; size reported).
HYBRID answer: the index says which blocks hold the subject article; decompress only those, read the article's own links.
  One option appears -> pick it. Several -> map score among them. None -> map's pick.
MAP ALONE: full map (100%), weights practised in truth_practice_curve (30,000 practice).
FULL SCAN: no index; decompress blocks from the start until the article is found (timed on the first 20 questions);
  it reads the same article text, so its answers equal the hybrid's by construction.
Verdicts (fixed before running):
  HYBRID BEATS MAP if hybrid right > map right on the 2,000, sign test p < 0.01.
  FEW LOOKUPS if hybrid reads at least 100x fewer bytes per question than the full scan."""
import sqlite3, random, math, json, sys, time, re, zlib, os
import numpy as np
DB, WIKI, STORE = sys.argv[1], sys.argv[2], sys.argv[3]
SEED = 20261219
rng = random.Random(SEED)
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
ids = {v: k for k, v in names.items()}
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
eset = set(edges); indeg0 = {}
for s, d in edges: indeg0[d] = indeg0.get(d, 0) + 1
ok = lambda x: not names[x].startswith("art_") and not any(c.isdigit() for c in names[x])
pool = [e for e in edges if indeg0.get(e[0], 0) >= 50 and ok(e[0]) and ok(e[1])]
dst_pool = [d for _, d in edges if ok(d)]
def options(A, B):
    opts = {B}
    while len(opts) < 5:
        X = rng.choice(dst_pool)
        if X != A and (A, X) not in eset: opts.add(X)
    opts = sorted(opts, key=lambda x: names[x]); rng.shuffle(opts); return opts
picked = rng.sample(pool, 32000)
exam = [(A, B, options(A, B)) for A, B in picked[:2000]]
hs = set(picked)
out, inn, indeg = {}, {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, set()).add(d); inn.setdefault(d, set()).add(s); indeg[d] = indeg.get(d, 0) + 1
W = np.array(json.load(open(sys.argv[4]))["results"][-1]["weights"])   # full map, 30,000 practice
def clues(A, X):
    aw = sum(1 / math.log(2 + len(out.get(M, ()))) for M in out.get(A, ()) if X in out.get(M, ()))
    back = 1.0 if A in out.get(X, ()) else 0.0
    sib = math.log1p(sum(1 for M in inn.get(A, ()) if X in out.get(M, ())))
    return [aw, back, sib, math.log1p(indeg.get(X, 0)), aw / math.log(2 + indeg.get(X, 0))]
def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip()); s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit(): s = "art_" + s
    return s[:60]

print("building store: index + 64 KB zlib blocks ...", flush=True)
t = time.perf_counter()
raw = open(WIKI, "rb").read()
import html
index = {}
for m in re.finditer(rb"<title>(.*?)</title>.*?<text[^>]*>(.*?)</text>", raw, re.S):
    title = html.unescape(m.group(1).decode("utf-8", "ignore")).strip()
    if ":" in title: continue
    body = m.group(2)
    if body.lstrip()[:9].lower() == b"#redirect": continue
    fn = slug(title)
    if fn in ids and fn not in index: index[fn] = (m.start(2), m.end(2))
BS = 65536; offs = [0]
with open(STORE, "wb") as f:
    for i in range(0, len(raw), BS):
        c = zlib.compress(raw[i:i + BS], 9); f.write(c); offs.append(offs[-1] + len(c))
store_mb = offs[-1] / 1e6; build_s = time.perf_counter() - t
map_mb = len(edges) * 8 / 1e6; index_mb = len(index) * 8 / 1e6
print(f"store built in {build_s:.0f} s: map {map_mb:.1f} MB + index {index_mb:.1f} MB ({len(index):,} articles) + text blocks {store_mb:.1f} MB  vs raw enwik9 {len(raw)/1e6:.0f} MB\n", flush=True)
del raw
fh = open(STORE, "rb")
def block(i): fh.seek(offs[i]); return zlib.decompress(fh.read(offs[i + 1] - offs[i]))
def article(fn):
    a, b = index[fn]; bl = range(a // BS, (b - 1) // BS + 1)
    data = b"".join(block(i) for i in bl); base = bl[0] * BS
    return data[a - base:b - base].decode("utf-8", "ignore"), len(bl), sum(offs[i + 1] - offs[i] for i in bl)
def text_links(body): return {slug(m) for m in re.findall(r"\[\[(.*?)(?:\|.*?)?\]\]", body) if ":" not in m}

rows = []; L = "abcde"
for i, (A, B, o) in enumerate(exam, 1):
    V = np.array([clues(A, X) for X in o]); s = V @ W; mp = int(np.argmax(s))
    t = time.perf_counter()
    if names[A] in index:
        body, nb, nbytes = article(names[A]); tl = text_links(body)
        hit = [j for j, X in enumerate(o) if names[X] in tl]
    else: nb = nbytes = 0; hit = []
    hp = hit[0] if len(hit) == 1 else (max(hit, key=lambda j: s[j]) if hit else mp)
    how = "text: one" if len(hit) == 1 else (f"text: {len(hit)} -> map" if hit else "not in text -> map")
    ms = 1000 * (time.perf_counter() - t)
    b = o.index(B)
    rows.append(dict(A=names[A], B=names[B], map_right=mp == b, hybrid_right=hp == b, how=how, blocks=nb, bytes=nbytes, ms=ms))
    hr = sum(r["hybrid_right"] for r in rows); mr = sum(r["map_right"] for r in rows)
    print(f"[{i:4d}] {names[A][:26]:<26} -> {names[o[hp]][:26]:<26} {'RIGHT' if hp == b else 'wrong'}  ({how}, {nb} block{'s' if nb != 1 else ''}, {nbytes/1e3:.0f} KB, {ms:.1f} ms) | hybrid {100*hr/i:5.1f}%  map {100*mr/i:5.1f}%", flush=True)

print("\nfull scan (no index) on the first 20 questions ...", flush=True)
nblocks = len(offs) - 1; fs = []
for A, B, o in exam[:20]:
    t = time.perf_counter(); a, _ = index.get(names[A], (0, 0)); read = 0
    for i in range(nblocks):
        read += offs[i + 1] - offs[i]; blk = block(i)
        if i * BS + len(blk) > a: break
    fs.append((read, time.perf_counter() - t))
fs_bytes = sum(r for r, _ in fs) / len(fs); fs_s = sum(x for _, x in fs) / len(fs)
hy_bytes = sum(r["bytes"] for r in rows) / len(rows); hy_ms = sum(r["ms"] for r in rows) / len(rows)
hr = sum(r["hybrid_right"] for r in rows); mr = sum(r["map_right"] for r in rows)
up = sum(r["hybrid_right"] and not r["map_right"] for r in rows); dn = sum(r["map_right"] and not r["hybrid_right"] for r in rows); m = up + dn
p = min(1.0, 2 * sum(math.comb(m, j) for j in range(min(up, dn) + 1)) / 2 ** m) if m else 1.0
v1 = "HYBRID BEATS MAP" if hr > mr and p < 0.01 else "HYBRID BEATS MAP: NOT SHOWN"
v2 = "FEW LOOKUPS" if fs_bytes >= 100 * hy_bytes else "FEW LOOKUPS: NOT SHOWN"
print("\n================ RESULT (2,000 questions) ================")
print(f"map alone   {mr}/2000 ({100*mr/2000:.1f}%)   reads 0 text bytes")
print(f"hybrid      {hr}/2000 ({100*hr/2000:.1f}%)   reads {hy_bytes/1e3:.0f} KB compressed per question, {hy_ms:.2f} ms")
print(f"full scan   same answers as hybrid       reads {fs_bytes/1e6:.0f} MB compressed per question, {fs_s*1000:.0f} ms (first 20)")
print(f"how hybrid answered: " + ", ".join(f"{k} {sum(r['how'].startswith(k) for r in rows)}" for k in ("text: one", "text: 2", "text: 3", "not in text")))
print(f"{v1} (+{up} / -{dn}, p = {p:.2g})   {v2} ({fs_bytes/max(hy_bytes,1):.0f}x fewer bytes)")
print(f"store: map {map_mb:.1f} MB + index {index_mb:.1f} MB + text blocks {store_mb:.1f} MB = {map_mb+index_mb+store_mb:.1f} MB")
json.dump(dict(map_right=mr, hybrid_right=hr, p=p, up=up, down=dn, hybrid_kb=hy_bytes/1e3, hybrid_ms=hy_ms, scan_mb=fs_bytes/1e6, scan_ms=fs_s*1000,
               map_mb=map_mb, index_mb=index_mb, store_mb=store_mb, v1=v1, v2=v2, rows=rows), open("hybrid.json", "w"), indent=1)
