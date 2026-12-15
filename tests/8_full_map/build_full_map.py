"""Build the FULL enwik9 map with FluidGraph: the owner's build_enwik9_repo.py, unchanged except
  (1) no 20-link cap: every valid wiki link of an article becomes an import + call;
  (2) exam links held out: chosen first (fixed seed) from the full-text link graph, then left out of the modules,
      so FluidGraph never sees them.
Exams written to exams.json: 2,000 one-hop questions ('A links to which of 5?') and 1,000 two-hop questions
('which of 5 can you reach from A in two steps?'); decoys checked against the FULL text, so every key is exact.
Then run:  fluidgraph build OUTDIR"""
import re, os, sys, math, hashlib, html, time, random, json
WIKI, OUTDIR, SEED = sys.argv[1], sys.argv[2], 20261221
src = open(sys.argv[3]).read()                       # the owner's builder: reuse its helpers verbatim
helpers = src.split('print("Pass 1')[0].replace('os.makedirs("enwik9_repo", exist_ok=True)', '')
exec(helpers)                                         # STOP, MONTHS, slug, is_date_or_number_hub, semantic_vec_64, iter_articles
t0 = time.time()
valid = set(); bodies_links = {}
for raw_title, body in iter_articles(WIKI):
    if ":" in raw_title: continue
    fn = slug(raw_title)
    if not is_date_or_number_hub(fn): valid.add(fn)
print(f"pass 1: {len(valid):,} titles ({time.time()-t0:.0f}s)", flush=True)
links, written = {}, set()
for raw_title, body in iter_articles(WIKI):
    if ":" in raw_title: continue
    fn = slug(raw_title)
    if fn not in valid or fn in written: continue
    if body.lstrip().lower().startswith("#redirect"): continue
    written.add(fn)
    seen, ls = set(), []
    for m in re.findall(r"\[\[(.*?)(?:\|.*?)?\]\]", body):
        if ":" in m: continue
        l = slug(m)
        if l in valid and l != fn and l not in seen: seen.add(l); ls.append(l)
    links[fn] = ls
nl = sum(len(v) for v in links.values())
print(f"pass 2: {len(links):,} articles, {nl:,} links in the full text ({time.time()-t0:.0f}s)", flush=True)
# ---- exams from the full graph ----
rng = random.Random(SEED)
outs = {a: set(v) for a, v in links.items()}
indeg = {}
for a, v in links.items():
    for b in v: indeg[b] = indeg.get(b, 0) + 1
ok = lambda x: not x.startswith("art_") and not any(c.isdigit() for c in x)
arts = sorted(a for a in links if indeg.get(a, 0) >= 50 and ok(a) and links[a])
dst_pool = [b for a in sorted(links) for b in links[a] if ok(b)]
one, two, hidden, usedA = [], [], set(), set()
while len(one) < 2000:
    A = rng.choice(arts)
    if A in usedA: continue
    B = rng.choice(links[A])
    if not ok(B) or (A, B) in hidden: continue
    opts = {B}
    while len(opts) < 5:
        X = rng.choice(dst_pool)
        if X != A and X not in outs[A]: opts.add(X)
    o = sorted(opts); rng.shuffle(o); one.append(dict(A=A, B=B, options=o)); hidden.add((A, B)); usedA.add(A)
while len(two) < 1000:
    A = rng.choice(arts)
    if A in usedA: continue
    Ms = [m for m in links[A] if m in links and links[m]]
    if not Ms: continue
    M = rng.choice(Ms)
    Bs = [b for b in links[M] if ok(b) and b != A and b not in outs[A]]
    if not Bs: continue
    B = rng.choice(Bs)
    reach = set(outs[A])
    for m in outs[A]: reach |= outs.get(m, set())
    opts, tries = {B}, 0
    while len(opts) < 5 and tries < 500:
        X = rng.choice(dst_pool); tries += 1
        if X != A and X not in reach: opts.add(X)
    if len(opts) < 5: continue
    o = sorted(opts); rng.shuffle(o); two.append(dict(A=A, M=M, B=B, options=o)); hidden |= {(A, M), (M, B)}; usedA.add(A)
json.dump(dict(seed=SEED, one_hop=one, two_hop=two, hidden=sorted(hidden), full_links=nl), open("exams.json", "w"))
print(f"exams: {len(one)} one-hop, {len(two)} two-hop; {len(hidden):,} links held out", flush=True)
# ---- write modules exactly as the owner's builder, minus the cap and the held-out links ----
os.makedirs(OUTDIR, exist_ok=True); count = 0; done = set()
for raw_title, body in iter_articles(WIKI):
    if ":" in raw_title: continue
    fn = slug(raw_title)
    if fn not in links or fn in done: continue
    if body.lstrip().lower().startswith("#redirect"): continue
    done.add(fn)
    ls = [l for l in links[fn] if (fn, l) not in hidden]
    clean = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    clean = html.unescape(clean)
    clean = re.sub(r"\{\{.*?\}\}|<.*?>|[^a-zA-Z\s]", " ", clean).lower()
    tokens = [w for w in clean.split() if len(w) > 2 and w not in STOP]
    hex_v = semantic_vec_64(tokens)
    top_kw = "_".join(list(dict.fromkeys(tokens))[:6])
    imp = "\n".join(f"from {c} import {c}" for c in ls)
    calls = "\n    ".join(f"{c}()" for c in ls) if ls else "pass"
    with open(f"{OUTDIR}/{fn}.py", "w", encoding="utf-8") as out:
        out.write(f'{imp}\ndef {fn}(v="{hex_v}_{top_kw}"):\n    {calls}\n')
    count += 1
print(f"wrote {count:,} modules to {OUTDIR} ({time.time()-t0:.0f}s)", flush=True)
