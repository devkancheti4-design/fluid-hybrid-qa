"""Human vs map, 10 questions. Each: an article A and 5 pages; exactly one is a real link from A (hidden from the map),
4 are decoys (popular pages A does not link to). The map answers now with test 3's weights; its picks and the key are
written to sealed files and NOT shown. The human answers in chat, saying 'know' or 'don't know' per topic."""
import sqlite3, random, math, json, sys
DB, SEED = sys.argv[1], 20261218
rng = random.Random(SEED)
con = sqlite3.connect(f"file:{DB}?immutable=1", uri=True)
names = dict(con.execute("SELECT id, name FROM defs WHERE kind='func'"))
edges = sorted({(s, d) for s, d in con.execute("SELECT src, dst FROM links") if s in names and d in names and s != d})
eset = set(edges); indeg = {}
for s, d in edges: indeg[d] = indeg.get(d, 0) + 1
ok = lambda x: not names[x].startswith("art_") and not any(c.isdigit() for c in names[x])
pool = [e for e in edges if indeg.get(e[0], 0) >= 50 and ok(e[0]) and ok(e[1])]
qs = rng.sample(pool, 10); hs = set(qs)
out, inn = {}, {}
for s, d in edges:
    if (s, d) in hs: continue
    out.setdefault(s, set()).add(d); inn.setdefault(d, set()).add(s)
dst_pool = [d for _, d in edges if ok(d)]
def score(A, X):
    aw = sum(1 / math.log(2 + len(out.get(M, ()))) for M in out.get(A, ()) if X in out.get(M, ()))
    back = 1 if A in out.get(X, ()) else 0
    sib = sum(1 for M in inn.get(A, ()) if X in out.get(M, ()))
    return 3 * aw + 3 * back + math.log1p(sib) + 0.1 * math.log1p(indeg.get(X, 0) - ((A, X) in hs))
lines, key, picks = [], {}, {}
for i, (A, B) in enumerate(qs, 1):
    opts = {B}
    while len(opts) < 5:
        X = rng.choice(dst_pool)
        if X != A and (A, X) not in eset: opts.add(X)
    opts = sorted(opts, key=lambda x: names[x]); rng.shuffle(opts)
    letters = "abcde"
    key[i] = letters[opts.index(B)]
    picks[i] = letters[max(range(5), key=lambda j: score(A, opts[j]))]
    lines.append(f"{i:2d}. {names[A].replace('_', ' ')} links to which page?   " + "   ".join(f"{letters[j]}) {names[x].replace('_', ' ')}" for j, x in enumerate(opts)))
open("questions.txt", "w").write("\n".join(lines) + "\n")
json.dump(key, open("key.json", "w")); json.dump(picks, open("map_answers.json", "w"))
print("\n".join(lines))
