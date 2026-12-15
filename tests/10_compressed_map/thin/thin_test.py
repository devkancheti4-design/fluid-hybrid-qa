"""TEST OF THE CHOSEN THIN FILE (fused9_piece.thin, 283.5 MB: one piece per unit, zstd-22, 1 MB dictionary).
The thin file alone answers (no fused9.db, no FluidGraph db, no enwik9):
  1 the same 300 questions as ask_arch (RELATED, LINE, PATH) with the same methods as ask_arch's FUSED arm,
    graded by ask_own.Grader on raw enwik9; zip and raw results are taken from ask_arch/result.json (same questions)
  2 every one of the 243,427 pages asked by its title in random order (seed 20261218) and put in place:
    the result must be enwik9 bit-exact
Modes: run, grade"""
import os, sys, json, time, random, hashlib, struct, resource
import numpy as np
from compression import zstd
HERE = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.join(os.path.dirname(HERE), "ask_arch")
sys.path[:0] = [HERE, ARCH]
import ask_arch as A
from thin import Thin, SHA
PATH = os.path.expanduser("~/map_qa_test/fused9/thin/fused9_piece.thin")


class ThinArm(A.Fused):
    def __init__(self):
        t = time.time()
        self.th = Thin(PATH)
        self.open_s = time.time() - t
        th = self.th
        self.bytes = self.pieces = 0
        N = len(th.titles)
        raw = np.frombuffer(th.rel_raw, "<u4")
        self.roff = np.zeros(N, np.int64); self.rlen = np.zeros(N, np.int64)
        i = 0
        for k in range(N):
            n = int(raw[i]); self.roff[k] = i + 1; self.rlen[k] = n; i += 1 + n
        self.relarr = raw
        self.N, self.title = N, th.titles

    def k(self, t):
        return self.th.k.get(t)

    def piece(self, k):
        b = self.th.unit(self.th.unit_of[k]); i = self.th.inner[k]
        p = b[i:i + self.th.plen[k]]
        self.bytes += len(p); self.pieces += 1
        return p

    def body(self, k):
        return A.body_of(self.piece(k).decode("utf-8", "replace"))

    def rel(self, k):
        return set(self.relarr[self.roff[k]:self.roff[k] + self.rlen[k]].tolist())

    def load(self):
        t = time.time()
        self.tk = {}
        for k, ti in enumerate(self.title):
            self.tk.setdefault(A.norm(ti), k)
        S = np.repeat(np.arange(self.N, dtype=np.int64), self.rlen)
        D = np.delete(self.relarr, self.roff - 1).astype(np.int64)   # drop the per-page counts, keep the ids in order
        self.src, self.dst = S, D
        return time.time() - t

    def whole(self):
        h = hashlib.sha256(); n = 0
        for u in range(len(self.th.per)):
            b = self.th.unit(u); h.update(b); n += len(b)
        return n, h.hexdigest()


def run():
    arm = ThinArm()
    Q = A.questions()
    rows, st = dict(RELATED=[], LINE=[], PATH=[]), dict(open_s=arm.open_s)
    for name in ("RELATED", "LINE"):
        for a, b in Q[name]:
            b0 = arm.bytes; t = time.perf_counter()
            ans = arm.related(a, b) if name == "RELATED" else arm.line(a, b)
            rows[name].append(dict(a=a, b=b, answer=ans, ms=1000 * (time.perf_counter() - t), bytes=arm.bytes - b0))
    st["one_page_peak_MB"] = A.peak()
    t = time.time(); n, sha = arm.whole()
    st.update(whole_s=time.time() - t, whole_bytes=n, whole_sha=sha)
    st["path_load_s"] = arm.load()
    for a, c in Q["PATH"]:
        b0 = arm.bytes; t = time.perf_counter(); ch = arm.path(a, c)
        rows["PATH"].append(dict(a=a, b=c, answer=ch, ms=1000 * (time.perf_counter() - t), bytes=arm.bytes - b0))
    st["path_peak_MB"] = A.peak()
    # every page by its title, random order, put in place
    th = arm.th
    order = list(range(arm.N)); random.Random(20261218).shuffle(order)
    start = np.concatenate([[0], np.cumsum(th.plen)])
    out = bytearray(int(start[-1])); asked = 0; ms = 0.0; by = 0
    t0 = time.time()
    for k in order:
        t = time.perf_counter()
        kk = th.k[arm.title[k]]                        # asked by its title
        p = arm.piece(kk) if kk == k else arm.piece(k) # a title shared with an earlier page: asked by position
        ms += time.perf_counter() - t; by += len(p); asked += 1
        out[start[k]:start[k] + len(p)] = p
    st.update(all_pages=asked, all_avg_ms=1000 * ms / asked, all_avg_KB=by / asked / 1e3,
              all_total_s=time.time() - t0, all_bit_exact=hashlib.sha256(out).hexdigest() == SHA and len(out) == 10 ** 9,
              dup_titles=sum(1 for k in range(arm.N) if th.k[arm.title[k]] != k), all_peak_MB=A.peak())
    json.dump(dict(stages=st, rows=rows), open(os.path.join(HERE, "answers_thin.json"), "w"), indent=1)
    print(json.dumps(st), flush=True)


def grade():
    sys.path.insert(0, A.OWN)
    from ask_own import Grader
    G = Grader()
    R = json.load(open(os.path.join(HERE, "answers_thin.json")))
    out = {}
    for name, rows in R["rows"].items():
        right = wrong = dk = 0
        for r in rows:
            a, b, x = r["a"], r["b"], r["answer"]
            if x is None:
                dk += 1; continue
            if name == "RELATED":
                ok = x == (b in G.links(a))
            elif name == "LINE":
                ok = G.line_ok(a, x, b)
            else:
                ok = x[0] == a and x[-1] == b and all(y in G.links(z) for z, y in zip(x, x[1:]))
            right += ok; wrong += not ok
        out[name] = dict(right=right, wrong=wrong, dont_know=dk, ms=sum(r["ms"] for r in rows) / len(rows),
                         KB=sum(r["bytes"] for r in rows) / len(rows) / 1e3)
    old = json.load(open(os.path.join(ARCH, "result.json")))["res"]
    st = R["stages"]
    print("%-14s %8s | %-26s | %-26s | %-30s | %s" % ("", "storage", "RELATED r/w/dk  ms", "LINE r/w/dk  ms", "PATH r/w/dk  ms (+load)", "whole 1 GB"))
    f = lambda q: "%3d/%d/%-2d %9.2f ms" % (q["right"], q["wrong"], q["dont_know"], q["ms"])
    print("%-14s %6.1f MB | %s | %s | %s (+%.1f s) | %.1f s %s" % ("THIN (chosen)", os.path.getsize(PATH) / 1e6, f(out["RELATED"]), f(out["LINE"]),
          f(out["PATH"]), st["path_load_s"] + st["open_s"], st["whole_s"], "bit-exact" if st["whole_sha"] == SHA else "DIFFERENT"))
    for kind in ("fused", "zip", "raw"):
        o = old[kind]; q = o["questions"]; s = o["stages"]
        print("%-14s %6.1f MB | %s | %s | %s (+%.1f s) | %.1f s bit-exact" % (kind, o["size_MB"], f(q["RELATED"]), f(q["LINE"]), f(q["PATH"]), s["path_load_s"], s["whole_s"]))
    print("THIN peak RAM: one page %.0f MB, paths %.0f MB, all pages %.0f MB (holds the 1 GB output)" % (st["one_page_peak_MB"], st["path_peak_MB"], st["all_peak_MB"]))
    print("ALL PAGES one by one, by title, random order: %d asked, %.3f ms and %.1f KB per page, %.1f s total, rebuilt enwik9 bit-exact: %s (%d pages share a title with an earlier page, asked by position)" % (
        st["all_pages"], st["all_avg_ms"], st["all_avg_KB"], st["all_total_s"], st["all_bit_exact"], st["dup_titles"]))
    json.dump(dict(thin=out, stages=st), open(os.path.join(HERE, "result_test.json"), "w"), indent=1)


if __name__ == "__main__":
    run() if sys.argv[1] == "run" else grade()
