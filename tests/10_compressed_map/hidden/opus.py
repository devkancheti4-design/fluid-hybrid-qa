"""OPUS 5.5 on the same 200 hidden-link questions (test.json, same options in the same order).
Two arms, both through `claude -p --model claude-opus-5-5 --effort high`, no tools, empty working folder, 25 or fewer
questions per call, scoring told to Opus: +1 right, -1 wrong, 0 for '?':
  MEMORY   title of page A + the 5 option titles; answer from what it knows
  READING  the same + page A's wiki text with the hidden link cut out exactly as the reasoner sees it
           (the <text> part; capped at 40,000 characters, the count of capped pages is printed)
The reasoner also used FluidGraph's relations of every page, which cannot be given to Opus whole.
Modes: memory, reading, judge"""
import os, re, sys, json, time, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LT = "ABCDE"
CAP = 40000


def cut_text(M, q):
    import hidden as H, ask_arch as A
    text = M.text(q["a"])
    bt = A.norm(M.title[q["truth"]])
    cut = H.SPAN.sub(lambda m: "" if A.norm(m.group(1)) == bt else m.group(0), text)
    m = re.search(r"<text[^>]*>(.*?)(</text>|$)", cut, re.S)
    return m.group(1) if m else cut


def run(mode):
    import hidden as H
    M = H.Map()
    T = json.load(open(os.path.join(HERE, "test.json")))
    rule = ("Scoring: +1 for a right answer, -1 for a wrong one, 0 for '?'. Reply with one line per question: its number and "
            "one letter A-E, or '?' if you are not sure, like '7 C' or '8 ?', and nothing else.")
    system = ("You answer multiple-choice questions about the links in English Wikipedia articles as they were in the March 2006 "
              "snapshot (enwik9). For each question exactly one of the five options is a page the article links to; the other four "
              "are pages it does not link to. " + rule)
    if mode == "reading":
        system += (" Each question includes the article's wiki text with the answer's link removed (link and label); "
                   "use it as evidence.")
    capped = 0
    items = []
    for i, q in enumerate(T):
        opts = "\n".join("%s) %s" % (LT[j], M.title[o]) for j, o in enumerate(q["options"]))
        s = "%d. Which of these does the article \"%s\" link to?\n%s" % (i + 1, q["title"], opts)
        if mode == "reading":
            t = cut_text(M, q)
            if len(t) > CAP:
                t = t[:CAP]; capped += 1
            s += "\nARTICLE TEXT (answer's link removed):\n<<<\n%s\n>>>" % t
        items.append(s)
    batches, cur, size = [], [], 0
    for i, s in enumerate(items):
        if cur and (len(cur) >= 25 or size + len(s) > 120000):
            batches.append(cur); cur, size = [], 0
        cur.append(i); size += len(s)
    batches.append(cur)
    print("%s: %d questions in %d calls, %d texts capped at %d characters" % (mode, len(items), len(batches), capped, CAP), flush=True)
    out, cost, secs, tok = {}, 0.0, 0.0, 0
    for n, b in enumerate(batches):
        t0 = time.time()
        with tempfile.TemporaryDirectory(prefix="hidden_") as empty:
            r = subprocess.run(["claude", "-p", "--model", "claude-opus-5-5", "--tools", "", "--effort", "high", "--system-prompt", system,
                                "--output-format", "json", "--no-session-persistence", "\n\n".join(items[i] for i in b)],
                               capture_output=True, text=True, cwd=empty, timeout=3600)
        d = json.loads(r.stdout or "{}")
        if d.get("is_error") or d.get("subtype") != "success":
            raise SystemExit("claude -p failed: %s" % (d.get("result") or r.stderr)[-300:])
        used = sorted(d.get("modelUsage") or {}); assert any(m.startswith("claude-opus-5-5") for m in used), used
        for m in re.finditer(r"^\s*(\d+)\s*[.):\-]?\s*([A-E?])(?![\w])", d.get("result") or "", re.M):
            out[int(m.group(1))] = m.group(2)
        cost += d.get("total_cost_usd") or 0.0; secs += time.time() - t0; u = d.get("usage") or {}
        tok += sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        print("OPUS %s call %d/%d: %d answers, $%.2f, %.0f s, %s input tokens" % (mode, n + 1, len(batches), len(out), cost, secs, format(tok, ",")), flush=True)
    json.dump(dict(answers={str(k): v for k, v in out.items()}, cost=cost, seconds=secs, tokens=tok, capped=capped),
              open(os.path.join(HERE, "opus_%s.json" % mode), "w"), indent=1)


def judge():
    T = json.load(open(os.path.join(HERE, "test.json")))
    J = json.load(open(os.path.join(HERE, "judge.json")))
    print("HIDDEN LINK, same 200 fresh questions, 5 options (random 20%):")
    law = J["res"]["law"]
    print("  %-22s right %3d  wrong %3d  don't know %3d   right - wrong %+4d   $0, 2.7 ms per question" % ("REASONER (law)", law[1], law[2], law[0], law[1] - law[2]))
    picks = {"law": [r["law"] for r in J["rows"]]}
    for mode in ("memory", "reading"):
        O = json.load(open(os.path.join(HERE, "opus_%s.json" % mode)))
        right = wrong = dk = 0; mine = []
        for i, q in enumerate(T):
            a = O["answers"].get(str(i + 1))
            if a in (None, "?"):
                dk += 1; mine.append(None)
            elif q["options"][LT.index(a)] == q["truth"]:
                right += 1; mine.append(True)
            else:
                wrong += 1; mine.append(False)
        picks[mode] = mine
        print("  %-22s right %3d  wrong %3d  don't know %3d   right - wrong %+4d   $%.2f, %.1f s per question, %s input tokens" % (
            "OPUS " + mode.upper(), right, wrong, dk, right - wrong, O["cost"], O["seconds"] / len(T), format(O["tokens"], ",")))
    # head to head on utility per question (law vs each Opus arm)
    lawu = [0 if r["law"] is None else (1 if r["law"] == r["truth"] else -1) for r in J["rows"]]
    for mode in ("memory", "reading"):
        ou = [0 if x is None else (1 if x else -1) for x in picks[mode]]
        w = sum(a > b for a, b in zip(lawu, ou)); l = sum(a < b for a, b in zip(lawu, ou))
        from math import comb
        n = w + l; p = sum(comb(n, k) for k in range(min(w, l) + 1)) / 2 ** n * 2 if n else 1.0
        print("  reasoner vs OPUS %-8s question by question: reasoner better on %d, Opus better on %d (sign test p %.3g)" % (mode.upper(), w, l, min(1.0, p)))


if __name__ == "__main__":
    judge() if sys.argv[1] == "judge" else run(sys.argv[1])
