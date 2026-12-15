"""INFERENCE TEST: "Is place X in country Y?" answered yes / no / don't know by the machine-authored reasoner on the
thin enwik9 map, with every direct statement of the answer hidden, so the answer has to be inferred from relations.
Countries: the article pages linked from "List of countries by population" plus every page with {{Infobox Country}},
  minus 9 non-countries (April, July, Central Intelligence Agency, European Union, List of countries by continent, List
  of national capitals, Special Administrative Region, The World Factbook, United Nations member states).
  ("United States" is not a page in enwik9: the 1 GB cut ends before it, so it cannot be asked.)
Truth: X's first sentence says it is a place ("is a city / town / village / municipality / ... in ...") and links
  exactly one country Y (redirects followed). That sentence is the answer key; the reasoner never reads it.
Hidden for every question about X: every link from X to Y (redirects followed) and every plain mention of Y's title in
  X's text. The relations X -> Y and Y -> X are never read.
Questions: 50% "Is X in Y?" (yes), 50% "Is X in Z?" (no), Z another country. Countries drawn uniformly (those with
  >= 3 places), then a place in it. Test 200 (seed 20261223), practice 4,000 on other places (seed 20261224).
Evidence for (X, Q) over all countries c, from X's hidden text and the relations:
  e1[c] = X's visible links that relate to c     e2[c] = X's visible links that c relates to
  e4[c] = pages relating to X that relate to c
Situation word = r(e1) | r(e2)<<2 | r(e4)<<4, r = 0 none, 1 some but not the top country, 2 top shared, 3 top alone.
Label: share of yes among practice questions with that word: >= 0.85 -> 2 (yes), <= 0.15 -> 1 (no), else 0 (don't
  know); MIN_EVENTS 5. ANSWER is machine-authored by integer program synthesis (private engine). Act: 2 yes, 1 no, 0 don't know.
Arms: LAW, its TABLE, 'e1 rule' (yes if Q alone on top of e1, no if e1 = 0, else don't know), coin, OPUS 5.5 from
  memory (title and question only), OPUS 5.5 + the same hidden text.
Modes: scan, test, practice, author, opus_memory, opus_text, judge"""
import os, re, sys, json, time, random, subprocess, tempfile
from collections import defaultdict, Counter
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "hidden"))
import hidden as H
A = H.A
NOT = {"April", "July", "Central Intelligence Agency", "European Union", "List of countries by continent",
       "List of national capitals", "Special Administrative Region", "The World Factbook", "United Nations member states"}
PLACE = re.compile(r"\b(is|was) (a|an|the)\b[^.]{0,120}?\b(city|town|village|municipality|commune|borough|township|county|district|"
                   r"province|region|state|suburb|settlement|community|capital|island|port|parish|department|prefecture|oblast|"
                   r"canton|hamlet|locality|area)\b")
LINKSPAN = re.compile(r"\[\[([^\]\|#]+)(?:#[^\]\|]*)?(?:\|([^\]]*))?\]\]")
LEVELS, MIN_EVENTS = (0.85, 0.15), 5


def textpart(body):
    m = re.search(r"<text[^>]*>(.*?)(</text>|$)", body, re.S)
    return m.group(1) if m else body


class World:
    def __init__(self):
        self.M = M = H.Map()
        S = json.load(open(os.path.join(HERE, "scan.json")))
        self.redir = {int(k): v for k, v in S["redir"].items()}
        self.countries = S["countries"]
        self.places = S["places"]

    def res(self, name):
        k = self.M.tk.get(A.norm(name))
        for _ in range(3):
            if k is None or k not in self.redir:
                return k
            k = self.redir[k]
        return k

    def hidden(self, x, y):
        """X's text with Y hidden: links resolving to Y cut out (with label), plain mentions of Y's title removed"""
        M = self.M
        t = M.text(x)
        t = LINKSPAN.sub(lambda m: "" if self.res(m.group(1)) == y else m.group(0), t)
        yt = M.title[y]
        return re.sub(r"(?<!\w)" + re.escape(yt) + r"(?!\w)", "", t)

    def evidence(self, x, y_hidden):
        M = self.M
        t = self.hidden(x, y_hidden)
        vis = set()
        for m in LINKSPAN.finditer(t):
            k = self.res(m.group(1))
            if k is not None and k != x:
                vis.add(k)
        C = self.cset
        e1, e2, e4 = Counter(), Counter(), Counter()
        for L in vis:
            for c in M.out_rel(L).tolist():
                if c in C:
                    e1[c] += 1
            for c in M.in_rel(L).tolist():
                if c in C:
                    e2[c] += 1
        for P in M.in_rel(x).tolist():
            for c in M.out_rel(P).tolist():
                if c in C:
                    e4[c] += 1
        return e1, e2, e4, t

    @property
    def cset(self):
        if not hasattr(self, "_c"):
            self._c = set(self.countries)
        return self._c


def r(cnt, q):
    v = cnt.get(q, 0)
    if v == 0:
        return 0
    top = max(cnt.values())
    if v < top:
        return 1
    return 2 if sum(1 for x in cnt.values() if x == top) > 1 else 3


def word(e, q):
    e1, e2, e4 = e[:3]
    return r(e1, q) | r(e2, q) << 2 | r(e4, q) << 4


def make(W, rng, n, avoid):
    by = defaultdict(list)
    for x, y in W.places:
        if x not in avoid:
            by[y].append(x)
    pool = sorted(c for c in by if len(by[c]) >= 3)
    Q, used = [], set()
    while len(Q) < n:
        y = rng.choice(pool); x = rng.choice(by[y])
        if x in used:
            continue
        used.add(x)
        yes = len(Q) % 2 == 0
        q = y if yes else rng.choice([c for c in pool if c != y])
        Q.append(dict(x=x, y=y, q=q, yes=yes))
    rng.shuffle(Q)
    return Q


def main(mode):
    if mode == "scan":
        M = H.Map(); t0 = time.time()
        k = M.tk["List of countries by population"]
        C = {c for c in M.links(M.text(k)) if M.rlen[c] > 0 and M.title[c] not in NOT}
        redir = {}
        texts = {}
        for kk in range(M.N):
            b = M.text(kk)
            m = re.match(r"\s*#redirect\s*\[\[([^\]\|#]+)", textpart(b), re.I)
            if m:
                tg = M.tk.get(A.norm(m.group(1)))
                if tg is not None:
                    redir[kk] = tg
            elif M.rlen[kk] > 0 and re.search(r"\{\{\s*Infobox[ _]Country", b, re.I):
                C.add(kk)
        def res(name):
            k = M.tk.get(A.norm(name))
            for _ in range(3):
                if k is None or k not in redir:
                    return k
                k = redir[k]
            return k
        places = []
        for x in range(M.N):
            if M.rlen[x] == 0 or x in C or x in redir:
                continue
            tx = textpart(M.text(x))
            lead = next((ln for ln in tx.split("\n") if "'''" in ln and (" is " in ln or " was " in ln)), None)
            if not lead:
                continue
            first = lead.split(". ")[0]
            plain = LINKSPAN.sub(lambda m: m.group(2) or m.group(1), first)
            if not PLACE.search(plain):
                continue
            ys = {res(m.group(1)) for m in LINKSPAN.finditer(first)} & C
            if len(ys) == 1:
                places.append((x, ys.pop()))
        json.dump(dict(countries=sorted(C), redir={str(k): v for k, v in redir.items()}, places=places), open(os.path.join(HERE, "scan.json"), "w"))
        cnt = Counter(y for _, y in places)
        print("scan: %d countries, %d redirects, %d places with one country in the first sentence, %d countries with >= 3 places, %.0f s" % (
            len(C), len(redir), len(places), sum(1 for c in cnt if cnt[c] >= 3), time.time() - t0))
        print("most places:", [(M.title[c], n) for c, n in cnt.most_common(12)])
        return
    W = World(); M = W.M
    if mode == "test":
        T = make(W, random.Random(20261223), 200, set())
        json.dump(T, open(os.path.join(HERE, "test.json"), "w"), indent=0)
        print("test: %d questions, %d yes, %d countries asked about" % (len(T), sum(q["yes"] for q in T), len({q["q"] for q in T})))
    if mode == "practice":
        T = json.load(open(os.path.join(HERE, "test.json")))
        t0 = time.time()
        P = make(W, random.Random(20261224), 4000, {q["x"] for q in T})
        n, yes = defaultdict(int), defaultdict(int)
        for i, q in enumerate(P):
            w = word(W.evidence(q["x"], q["y"]), q["q"])
            n[w] += 1; yes[w] += q["yes"]
            if (i + 1) % 1000 == 0:
                print("  practice %d (%.0f s)" % (i + 1, time.time() - t0), flush=True)
        json.dump(dict(n=n, yes=yes), open(os.path.join(HERE, "practice.json"), "w"))
        print("practice: %d questions, %d words, %.0f s" % (len(P), len(n), time.time() - t0))
    if mode == "author":
        P = json.load(open(os.path.join(HERE, "practice.json")))
        n = {int(k): v for k, v in P["n"].items()}; yes = {int(k): v for k, v in P["yes"].items()}
        lab = lambda p: 2 if p >= LEVELS[0] else (1 if p <= LEVELS[1] else 0)
        rows = [(w, lab(yes[w] / n[w])) for w in sorted(n) if n[w] >= MIN_EVENTS]
        print("words %d, rows %d: yes %d, no %d, don't know %d" % (len(n), len(rows), sum(x[1] == 2 for x in rows),
              sum(x[1] == 1 for x in rows), sum(x[1] == 0 for x in rows)), flush=True)
        raise SystemExit("authoring runs on a private integer program-synthesis engine; the authored law and its rows are in law.json")
    if mode in ("opus_memory", "opus_text"):
        T = json.load(open(os.path.join(HERE, "test.json")))
        rule = ("Scoring: +1 for a right answer, -1 for a wrong one, 0 for '?'. Reply with one line per question: its number and "
                "'yes', 'no' or '?', like '7 yes', and nothing else.")
        system = "You answer yes/no questions about where places are, as of March 2006. " + rule
        if mode == "opus_text":
            system += (" Each question includes the place's Wikipedia article (March 2006) with some links and words removed; "
                       "use it as evidence.")
        items = []
        for i, q in enumerate(T):
            s = "%d. Is %s in %s?" % (i + 1, M.title[q["x"]], M.title[q["q"]])
            if mode == "opus_text":
                tx = textpart(W.hidden(q["x"], q["y"]))[:40000]
                s += "\nARTICLE:\n<<<\n%s\n>>>" % tx
            items.append(s)
        batches, cur, size = [], [], 0
        for i, s in enumerate(items):
            if cur and (len(cur) >= 25 or size + len(s) > 120000):
                batches.append(cur); cur, size = [], 0
            cur.append(i); size += len(s)
        batches.append(cur)
        out, cost, secs, tok = {}, 0.0, 0.0, 0
        for nb, b in enumerate(batches):
            t0 = time.time()
            with tempfile.TemporaryDirectory(prefix="infer_") as empty:
                rr = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--tools", "", "--effort", "high", "--system-prompt", system,
                                     "--output-format", "json", "--no-session-persistence", "\n\n".join(items[i] for i in b)],
                                    capture_output=True, text=True, cwd=empty, timeout=3600)
            d = json.loads(rr.stdout or "{}")
            if d.get("is_error") or d.get("subtype") != "success":
                raise SystemExit("claude -p failed: %s" % (d.get("result") or rr.stderr)[-300:])
            used = sorted(d.get("modelUsage") or {}); assert any(m.startswith("claude-opus-5-5") for m in used), used
            for m in re.finditer(r"^\s*(\d+)\s*[.):\-]?\s*(yes|no|\?)", d.get("result") or "", re.M | re.I):
                out[int(m.group(1))] = m.group(2).lower()
            cost += d.get("total_cost_usd") or 0.0; secs += time.time() - t0; u = d.get("usage") or {}
            tok += sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            print("%s call %d/%d: %d answers, $%.2f, %.0f s, %s input tokens" % (mode, nb + 1, len(batches), len(out), cost, secs, format(tok, ",")), flush=True)
        json.dump(dict(answers={str(k): v for k, v in out.items()}, cost=cost, seconds=secs, tokens=tok), open(os.path.join(HERE, mode + ".json"), "w"), indent=1)
    if mode == "judge":
        def s32(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v
        def _eval(expr, x):   # int32 law evaluator: wraps after every operation, as C does
            import ast
            OP = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.BitAnd: lambda a, b: a & b,
                  ast.BitOr: lambda a, b: a | b, ast.BitXor: lambda a, b: a ^ b, ast.LShift: lambda a, b: a << (b & 31),
                  ast.RShift: lambda a, b: a >> (b & 31)}
            def ev(n):
                if isinstance(n, ast.Name): return s32(x)
                if isinstance(n, ast.Constant): return s32(n.value)
                if isinstance(n, ast.UnaryOp):
                    v = ev(n.operand); return s32(-v if isinstance(n.op, ast.USub) else ~v if isinstance(n.op, ast.Invert) else v)
                return s32(OP[type(n.op)](ev(n.left), ev(n.right)))
            return ev(ast.parse(expr, mode="eval").body)
        Lw = json.load(open(os.path.join(HERE, "law.json")))
        table = dict((w, v) for w, v in Lw["rows"])
        law = lambda w: (lambda v: v if 0 <= v <= 2 else 0)(_eval(Lw["law"], s32(w)))
        T = json.load(open(os.path.join(HERE, "test.json")))
        OP = {m: json.load(open(os.path.join(HERE, m + ".json"))) for m in ("opus_memory", "opus_text") if os.path.exists(os.path.join(HERE, m + ".json"))}
        arms = ["law", "table", "e1 rule", "coin"] + list(OP)
        res = {a: [0, 0, 0] for a in arms}; rows = []; ms = 0.0; rng = random.Random(9)
        for i, q in enumerate(T):
            t0 = time.perf_counter()
            e = W.evidence(q["x"], q["y"]); w = word(e, q["q"]); v = law(w)
            ms += time.perf_counter() - t0
            say = {"law": {2: "yes", 1: "no"}.get(v), "table": {2: "yes", 1: "no"}.get(table.get(w, 0))}
            say["e1 rule"] = "yes" if (w & 3) == 3 else ("no" if (w & 3) == 0 else None)
            say["coin"] = rng.choice(["yes", "no"])
            for m, O in OP.items():
                a = O["answers"].get(str(i + 1)); say[m] = a if a in ("yes", "no") else None
            truth = "yes" if q["yes"] else "no"
            for a in arms:
                res[a][0 if say[a] is None else (1 if say[a] == truth else 2)] += 1
            rows.append(dict(q="Is %s in %s?" % (M.title[q["x"]], M.title[q["q"]]), truth=truth, word=w, law=say["law"],
                             opus_memory=say.get("opus_memory"), opus_text=say.get("opus_text")))
        print("INFERENCE: 'Is place X in country Y?', %d fresh questions (100 yes, 100 no), direct statements hidden:" % len(T))
        for a in arms:
            dk, right, wrong = res[a]
            extra = ""
            if a in OP:
                extra = "   $%.2f, %s input tokens" % (OP[a]["cost"], format(OP[a]["tokens"], ","))
            elif a == "law":
                extra = "   $0, %.1f ms per question" % (1000 * ms / len(T))
            print("  %-12s right %3d  wrong %3d  don't know %3d   right - wrong %+4d%s" % (a, right, wrong, dk, right - wrong, extra))
        for x in rows[:8]:
            print("  e.g. %s  truth %s; reasoner %s; Opus memory %s; Opus + text %s" % (x["q"], x["truth"], x["law"] or "?", x["opus_memory"], x["opus_text"]))
        json.dump(dict(res=res, rows=rows), open(os.path.join(HERE, "judge.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
