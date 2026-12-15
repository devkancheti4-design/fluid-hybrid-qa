"""ASK the fused enwik9 map plain questions (questions.json: 50 everyday questions whose answer is a page, written with
their accepted answers BEFORE any run). Owner's claim: "it will mostly answer, fast".
HOW IT ANSWERS (one general rule for every question, nothing per question):
  1 the thing asked about = the longest run of the question's words that is a page title in the map (capitalised runs
    not at the start win; else any run, first letter raised); a #REDIRECT page is followed (one more piece)
  2 the relation asked = the question's other words (stop words dropped), matched by their first 5 letters
  3 unpack that page's one piece; the answer = the related page (a [[link]]) on the first line that holds the most
    relation words, nearest after the first relation word; the path = page -> line -> related page
  4 no line holds a relation word = don't know
GRADE: the answer (its redirect followed by the grader, not counted) against the accepted answers.
Modes: run"""
import os, re, sys, json, time, html, sqlite3
from compression import zstd
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.expanduser("~/map_qa_test/fused9/fused9.db")
STOP = set("what who whom which where when why how is was are were the a an of in on at to for by and or did does do "
           "first-ly".split())
STOP.discard("first")
STOP |= {"is", "the", "of", "in", "which", "what", "who", "was", "on"}
LINK = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|[^\]]*)?\]\]")
WORD = re.compile(r"[A-Za-z]+")


class Map:
    def __init__(self):
        self.c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        self.d = zstd.ZstdDict(self.c.execute("SELECT v FROM meta WHERE k='dict'").fetchone()[0])
        self.unpacked = 0

    def find(self, title):
        r = self.c.execute("SELECT k FROM piece WHERE title=?", (title,)).fetchone()
        return r[0] if r else None

    def text(self, k):
        self.unpacked += 1
        (comp,) = self.c.execute("SELECT comp FROM piece WHERE k=?", (k,)).fetchone()
        b = zstd.decompress(comp, zstd_dict=self.d).decode("utf-8", "replace")
        m = re.search(r"<text[^>]*>(.*?)(</text>|$)", b, re.S)
        return html.unescape(m.group(1)) if m else ""

    def page(self, title, hops=2):
        """(title, text) of a page, redirects followed"""
        k = self.find(title)
        if k is None:
            k = self.find(title[:1].upper() + title[1:])
        if k is None:
            return None, None
        t = self.text(k)
        m = re.match(r"\s*#redirect\s*\[\[([^\]\|#]+)", t, re.I)
        if m and hops:
            return self.page(m.group(1).strip(), hops - 1)
        return title, t


def ask(M, q):
    words = q.rstrip("?").split()
    best = None
    for n in range(min(6, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            run = " ".join(words[i:i + n])
            if n == 1 and words[i].lower() in STOP:
                continue
            cap = words[i][:1].isupper() and i > 0
            cand = run if M.find(run) is not None else (run[:1].upper() + run[1:] if M.find(run[:1].upper() + run[1:]) is not None else None)
            if cand is not None:
                key = (cap, n)
                if best is None or key > best[0]:
                    best = (key, cand, set(w.lower() for w in WORD.findall(run)))
    if best is None:
        return None, "no page for any words of the question"
    title, text = M.page(best[1])
    if text is None:
        return None, "page not found"
    rel = [w.lower() for w in WORD.findall(q) if w.lower() not in STOP and w.lower() not in best[2]]
    stems = sorted({w[:5] for w in rel})
    if not stems:
        return None, "no relation words"
    top = None
    for ln, line in enumerate(text.split("\n")):
        toks = [(m.start(), m.group().lower()) for m in WORD.finditer(line)]
        hit = [p for p, t in toks if any(t.startswith(s) for s in stems)]
        if not hit:
            continue
        nhit = len({s for s in stems for _, t in toks if t.startswith(s)})
        links = [(m.start(), m.group(1).strip()) for m in LINK.finditer(line)
                 if ":" not in m.group(1) and m.group(1).strip().lower() != title.lower()]
        if not links:
            continue
        after = [l for l in links if l[0] > hit[0]]
        pick = after[0][1] if after else links[-1][1]
        if top is None or nhit > top[0]:
            top = (nhit, pick, ln, line.strip()[:120])
    if top is None:
        return None, "%s: no line with %s" % (title, stems)
    return top[1], "%s -> line %d '%s' -> %s" % (title, top[2], top[3], top[1])


def norm(s):
    return re.sub(r"[\s_]+", " ", s).strip().lower()


def main():
    Q = json.load(open(os.path.join(HERE, "questions.json")))
    M = Map()
    G = Map()          # the grader's own reader (its unpacks are not counted)
    rows, t_all = [], 0.0
    for q, ok in Q:
        u0 = M.unpacked
        t0 = time.perf_counter()
        a, path = ask(M, q)
        dt = time.perf_counter() - t0
        t_all += dt
        if a is None:
            verdict = "DONT_KNOW"
        else:
            canon = G.page(a)[0] or a
            verdict = "RIGHT" if norm(a) in map(norm, ok) or norm(canon) in map(norm, ok) else "WRONG"
        rows.append(dict(q=q, answer=a, verdict=verdict, ms=1000 * dt, pieces=M.unpacked - u0, path=path))
        print("%-9s %6.2f ms %d pc  %-52s -> %s" % (verdict, 1000 * dt, M.unpacked - u0, q, a), flush=True)
    n = len(rows)
    r = sum(x["verdict"] == "RIGHT" for x in rows); w = sum(x["verdict"] == "WRONG" for x in rows)
    res = dict(questions=n, right=r, wrong=w, dont_know=n - r - w, answered=r + w,
               avg_ms=1000 * t_all / n, avg_pieces=M.unpacked / n, rows=rows)
    json.dump(res, open(os.path.join(HERE, "result.json"), "w"), indent=1)
    print("\nASKED %d: answered %d (right %d, wrong %d), don't know %d | average %.2f ms, %.2f pieces unpacked per question" % (
        n, r + w, r, w, n - r - w, res["avg_ms"], res["avg_pieces"]), flush=True)


if __name__ == "__main__":
    main()
