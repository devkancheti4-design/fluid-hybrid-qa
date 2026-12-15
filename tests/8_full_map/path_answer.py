"""Two-hop, answered by FluidGraph's own path finder first (Graph._walk forward, at most 2 steps: the walk `fluidgraph path` uses).
The 4 wrong options have NO two-step path anywhere in the full text, so a path the map finds is a proof.
MAP (path): one option reachable in 2 steps -> answer it; none -> say 'don't know' (no guessing).
HYBRID (path first): path answer if any; else the same lookups as full_answer.py (read A, then 2 map-chosen bridges per option).
Same 1,000 two-hop questions and map as full_answer.py.
Verdicts (fixed before running):
  PATH EXACT if every path answer is right.
  FEW LOOKUPS if the hybrid gets >= 95% of the full read's right answers (999 in full_answer.py) with <= 11 reads per question."""
import sys
src = open("full_answer.py").read().split("res = {}")[0]
exec(src)
def walk(A, X):
    a, x = node(A), node(X)
    if a is None or x is None: return None
    return g._walk(set(g.starts(a)), set(g.starts(x)), "forward", True, 2)
rows = []; t0 = time.perf_counter()
for i, q in enumerate(ex["two_hop"], 1):
    A, M, B, o = q["A"], q["M"], q["B"], q["options"]; b = o.index(B)
    t = time.perf_counter(); reach = [j for j, X in enumerate(o) if walk(A, X)]; pms = 1000 * (time.perf_counter() - t)
    pa = reach[0] if len(reach) == 1 else None
    if pa is not None:
        chain = walk(A, o[pa]); via = chain[1][0].name if len(chain) > 2 else "-"
        hp, reads, kb, how = pa, 0, 0, f"path A -> {via[:20]} -> it"
    else:
        sc = [ms(A, X) for X in o]; mp = int(np.argmax(sc))
        LA, kb = read(A); reads = 1
        bridges = [x for x in LA if x != A and node(x) is not None]; toread = []
        for X in o:
            for Mb in sorted(bridges, key=lambda Mb: (-ms(Mb, X), Mb))[:2]:
                if Mb not in toread: toread.append(Mb)
        found = set()
        for Mb in toread:
            L, k = read(Mb); reads += 1; kb += k; found |= {j for j, X in enumerate(o) if X in L}
        found = sorted(found); hp = found[0] if len(found) == 1 else (max(found, key=lambda j: sc[j]) if found else mp)
        how = "no path in map -> lookups"
    rows.append(dict(A=A, via=M, B=B, path_answer=pa, path_right=(pa == b) if pa is not None else None, hybrid=hp == b, reads=reads, kb=kb / 1e3, path_ms=pms, how=how))
    pn = sum(r["path_answer"] is not None for r in rows); pr = sum(bool(r["path_right"]) for r in rows); hr = sum(r["hybrid"] for r in rows)
    print(f"[{i:4d}] {A[:22]:>22} -> ? -> {B[:22]:<22} {'RIGHT' if hp == b else 'wrong'} ({how}, {reads} reads) | path answered {pn} ({pr} right)  hybrid {100*hr/i:5.1f}%", flush=True)
pn = sum(r["path_answer"] is not None for r in rows); pr = sum(bool(r["path_right"]) for r in rows); hr = sum(r["hybrid"] for r in rows)
avg = lambda k: sum(r[k] for r in rows) / len(rows)
v1 = "PATH EXACT" if pr == pn else "PATH EXACT: NOT SHOWN"
v2 = "FEW LOOKUPS" if hr >= 0.95 * 999 and max(r["reads"] for r in rows) <= 11 else "FEW LOOKUPS: NOT SHOWN"
print("\n================ RESULT: two-hop, FluidGraph path first ================")
print(f"map by path: answered {pn}/1000, right {pr}, wrong {pn-pr}, said 'don't know' {1000-pn}   ({avg('path_ms'):.1f} ms per question)")
print(f"hybrid (path first, lookups only when no path): {hr}/1000 ({hr/10:.1f}%), {avg('reads'):.1f} reads, {avg('kb'):.0f} KB per question")
print(f"full read (from full_answer.py): 999/1000 with 56 reads per question")
print(f"{v1}   {v2} (hybrid {100*hr/999:.1f}% of full read)")
json.dump(dict(path_answered=pn, path_right=pr, hybrid=hr, reads=avg("reads"), kb=avg("kb"), v1=v1, v2=v2, rows=rows), open("path_answer.json", "w"), indent=1)
