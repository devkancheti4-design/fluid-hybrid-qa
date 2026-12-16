# fluid-hybrid-qa

**All of enwik9 (the 1 GB Hutter Prize file) in one 283.5 MB file that answers questions without unpacking the rest.**

To get one page, it unpacks only that page, about 4 KB, in 0.03 ms. Unpacking every page gives back the original 1 GB bit for bit. Inside the same file are the links between pages. A small law reasons over those links to answer questions no page states. Everything runs on a laptop CPU, with no GPU and no language model (0 tokens).

Every test here had its pass rule written and sealed (SHA-256 of the script) before it ran. Failures are kept and reported.

## Newest result: one file, all of enwik9 (test 10)

### Size and speed

| | Size | Get one page | Bytes handled to get one page | Whole 1 GB back | Bit-exact |
|---|---|---|---|---|---|
| enwik9, raw | 1,000.0 MB | 112 ms (scan, no index) | 562 MB read | 0.3 s | (it is the original) |
| enwik9.zip (the official download) | 322.6 MB | 575 ms (unzip from the start) | 555 MB unpacked | 1.2 s | yes |
| **Thin map (this repo)** | **283.5 MB** | **0.03 ms** | **4.1 KB unpacked** | 6.1 s | **yes** |

What the 283.5 MB holds:

| Part | Size |
|---|---|
| 243,427 page pieces, each compressed on its own (zstd level 22, shared dictionary) | 276.2 MB |
| Relations: 2,088,197 links between pages, stored as piece numbers | 4.0 MB |
| Titles | 1.4 MB |
| zstd dictionary (1 MiB, trained on every 20th piece) | 1.0 MB |
| Piece lengths, unit sizes and header | 0.9 MB |

- **Every page:** all 243,427 pages were asked for by title, in random order. Each took 0.032 ms and unpacked 4.1 KB, and together they rebuilt enwik9 exactly (SHA-256 `159b8535…aa3744bc`).
- **Memory:** 135 MB of RAM to answer one page, 240 MB for path questions.
- **Smaller still, if slower:** packing pages into 16 MB blocks gives 246.9 MB, but each answer then unpacks 14 MB (58 ms). All four sizes tried are in `thin/result.json`.
- **Not a size record:** the Hutter Prize record compresses enwik9 to about 100 MB (July 2026), so this file is much bigger. It is built for answering from the compressed form, not for the smallest size.

### Questions asked of the file alone

A separate grader checks every answer against the raw 1 GB text. The grader never uses the map.

| Question (new questions, drawn at random) | Right | Wrong | Don't know | Time |
|---|---|---|---|---|
| Does page A link to page B? (100) | 100 | 0 | 0 | 0.06 ms |
| Show the exact line where A links to B (100) | 100 | 0 | 0 | 0.07 ms |
| How is page A connected to page C? (100) | 91 | 0 | 9 | 17 ms |

The same 300 questions were asked of raw enwik9 and of enwik9.zip. Both got the first two kinds 100 of 100, slower. On paths they got 98, because they parse the whole 1 GB first (7–8 s); 2 path questions have no chain at all. The 9 "don't know" answers are where the map's 3-level search ran out. It never gave a wrong chain.

### Reasoning over the relations, 0 tokens

The answer is removed from the page, and the law has to work it out from the remaining links. Each law is a single integer expression, machine-authored by integer program synthesis from practice questions only. Each test used 200 new questions, graded once. Opus 5.5 (Anthropic's frontier model) answered the same questions as a reference: once from memory, and once also given the page text with the answer removed.

| Test | Law (right / wrong / don't know) | Opus 5.5 from memory | Opus 5.5 + page text |
|---|---|---|---|
| **Inference:** "Is place X in country Y?" Every mention of the country is cut from X's page. | **182 / 11 / 7** (94% right when it answers), 0.8 ms, $0 | 194 / 4 / 2, $0.18 | 198 / 1 / 1, $4.29 |
| **Hidden link:** "Which of these 5 pages does A link to?" The real link is cut. | **146 / 10 / 44**, 2.7 ms, $0 | 172 / 20 / 8, $0.41 | 199 / 1 / 0, $4.78 |

- **Opus is better at both.** Question by question, Opus from memory beat the law 15 to 2 on inference (p = 0.002) and 41 to 20 on hidden links (p = 0.01).
- **What the law does well:** it costs nothing, runs in about a millisecond, and says "don't know" when it lacks evidence. On hidden links it made fewer wrong answers than Opus from memory (10 against 20).
- **Real example:** "Is Rákoskeresztúr in Hungary?" Hungary is cut from the page, but the page still links to Budapest, which relates to Hungary. The law says yes.
- **Sizes:** the inference law is 316 characters and the hidden-link law 481.

### Everyday English questions: weak

Asked 50 plain questions ("Who invented the steam engine?"), the map got 17 right, 25 wrong and 8 "don't know" with one general rule. With a machine-authored law choosing among FluidGraph's relations, it got 16 right, 29 wrong and 5 "don't know". The facts are in the file. The weak step is turning English words into the right relation.

### How the file is made

1. [FluidGraph](https://github.com/devkancheti4-design/fluidgraph) maps every link between enwik9 pages (test 8's map: 2,088,197 links; the 3,991 links held out for test 8's exams are not in it).
2. `fused9/fused9.py` cuts enwik9 at every page start into 243,427 pieces, compresses each piece on its own and stores the relations as piece numbers. The result is one SQLite file of 394.3 MB.
3. `thin/thin.py` rewrites that as a flat file at zstd level 22: 283.5 MB.

All of test 10 is in [tests/10_compressed_map](tests/10_compressed_map), one folder per step:

| Folder | What it tests | Result |
|---|---|---|
| `fused9` | Build the fused map; ask for every page until enwik9 is rebuilt | 394.3 MB, bit-exact, 1.00 piece per question |
| `ask9`, `ask9b` | Everyday English questions | 17 / 25 / 8, then 16 / 29 / 5 (weak) |
| `ask_own` | 300 questions in the map's own terms (relations only, then hybrid) | Relations only 74 / 26 / 0 on "related?" (all 26 were false "no"). Hybrid: 100, 100, 90 / 0 / 10 |
| `ask_arch` | Fused map vs zip vs raw, same 300 questions | See the size table; 0 wrong anywhere; 91 paths vs 98 (missed its prediction of 95) |
| `thin` | How small, still bit-exact; then the 300 questions again | 283.5 MB, all predictions held |
| `hidden` | Hidden link, against Opus 5.5 | Law 146 / 10 / 44; Opus wins |
| `infer` | Inference, against Opus 5.5 | Law 182 / 11 / 7; Opus wins |

### Reproduce test 10

You need Python 3.14 (for its built-in `compression.zstd`), about 4 GB of free disk and 4 GB of RAM. The scripts expect their data in `~/map_qa_test`.

```bash
pip install fluidgraph numpy
mkdir -p ~/map_qa_test && cd ~/map_qa_test
curl -LO http://mattmahoney.net/dc/enwik9.zip && unzip enwik9.zip   # keep the zip: the zip arm uses it
```

Build the relations (test 8's map, about 3 minutes). Run this from the repo root:

```bash
cd tests/8_full_map && python3 build_full_map.py ~/map_qa_test/enwik9 ~/map_qa_test/enwik9_full_repo ../../build_enwik9_repo.py && fluidgraph build ~/map_qa_test/enwik9_full_repo
```

Build the fused map and the thin file, then check them (about 4 and 8 minutes):

```bash
cd tests/10_compressed_map
python3 -I fused9/fused9.py build && python3 -I fused9/fused9.py ask
python3 -I thin/thin.py build && python3 -I thin/thin.py verify
```

Ask the questions:

```bash
python3 -I ask_own/ask_hybrid.py
python3 -I ask_arch/ask_arch.py arm fused && python3 -I ask_arch/ask_arch.py arm zip && python3 -I ask_arch/ask_arch.py arm raw && python3 -I ask_arch/ask_arch.py grade
python3 -I thin/thin_test.py run && python3 -I thin/thin_test.py grade
python3 -I infer/infer.py scan && python3 -I infer/infer.py test && python3 -I infer/infer.py judge
python3 -I hidden/hidden.py test && python3 -I hidden/hidden.py judge
```

- **The laws are given.** The step that authors each law runs on a private engine, so each `law.json` holds the authored law and the rows it was authored from. The `practice` modes rebuild those rows; the `judge` modes grade with a 32-bit integer evaluator included in the script.
- **The Opus arms are optional and cost money.** They need the Claude Code CLI: `hidden/opus.py memory|reading|judge` and `infer/infer.py opus_memory|opus_text`, about $5 each with page text.

## Earlier tests (1–9): a small map plus a few lookups

The earlier tests used a map of the links only (8 bytes per link) and read text blocks when needed.

### Test 7: map + lookups

The same 2,000 questions were asked three ways. Each question is "Article A links to which of these 5 pages?", so a blind guess gets 20%.

| | Right | Text read per question | Time per question |
|---|---|---|---|
| Map alone (memory) | 77.3% | none | ~0.1 ms |
| **Map + lookups (hybrid)** | **97.9%** | **34 KB (1–2 blocks)** | **0.5 ms** |
| Full scan of the text, no map | same answers as the hybrid | 94 MB | 279 ms |

- **Same answers as reading the whole text,** with 2,763 times fewer bytes read.
- **Better than the map alone:** the hybrid was right on 412 questions the map got wrong, and wrong on none it got right (sign test p = 1.9e-124).
- **Where the 42 misses came from:** two options were both real links in the article. For example, California's article really does link to Alaska. The map keeps only each article's first 20 links, so the answer key could not know about the second link.
- **Size:** 352 MB in total. That is the map (10.8 MB), the index (1.2 MB) and the text blocks (340 MB, compressed with zlib level 9 as a stand-in compressor).
- **Limit:** every question here can be answered from one article. Questions that need two articles combined are tested in tests 8 and 9.

### Test 9: a routing law

The routing law is one piece of the system. It reads only cheap signs of a question, before reading any text: is it one-hop or two-hop, did FluidGraph's path walk find an option, how sure is the map, and how well known is the subject. Then it decides which part answers: the map, the path, or a few lookups. The law is one integer expression of 339 characters, machine-authored by integer program synthesis from practice questions only.

On 1,500 new questions (1,000 one-hop, 500 two-hop) it was judged once, against rules sealed before the run:

| | Right | Articles read per question |
|---|---|---|
| **System (routing law + its parts)** | **99.8%** | **1.48** |
| Read everything | 100% | 19.23 |
| Plain lookups | 95.5% | 3.17 |
| Path first, then lookups | 95.9% | 1.89 |
| Map alone | 76.1% | 0 |

- **Beats all four outside methods.** Against reading everything it has the same accuracy (3 questions against 0, p = 0.25) with 13x fewer reads.
- **Practice fixed its blind spots.** The first law (round 1) made 16 routing errors, all in situations it had never practised. Round 2 practised those situations on 765 new questions, and the errors fell to 0.
- **Size:** the law is 339 characters. The map is 2.09 million links: 16.7 MB at 8 bytes per link (FluidGraph's own database is 621 MB). The text is 340 MB with zlib, or about 185 MB with FluidCompressor (estimated from a 50-block sample, 5.42x).
- **Caveat:** the 1,500 new questions were made by making the map forget each question's own links, not by rebuilding the map. That makes the "forgotten link" signal sharper than ordinary forgetting would.

## All tests, in the order they were run

| # | Question | Result | Folder |
|---|---|---|---|
| 1 | Can the map work out links it was never given? (2,000 hidden links, ranked among 153,874 articles) | **PASS**: correct link in its top 10 for 26.1%, against 8.0% for a popularity guess and 0.0065% for random (389 vs 27, p = 2.6e-83) | [tests/1_unseen_links](tests/1_unseen_links) |
| 2 | Does practice make it better? (perceptron learner) | **FAIL**: 3.4% against 24.4% before practice. The learner's weights swung on every miss and never settled. | [tests/2_practice_perceptron_FAILED](tests/2_practice_perceptron_FAILED) |
| 3 | Does practice make it better? (steady learner: best of 215 weightings on 5,000 practice links) | **PASS**: 33.6% against 24.0% in the top 10 on 2,000 fresh links (228 vs 37, p = 9.6e-35) | [tests/3_practice_steady](tests/3_practice_steady) |
| 4 | Does it reject false facts? | **Numbers PASS**: caught 507 of 507 false number facts (Collatz steps, primes, products) and rejected 0 of 493 true ones, by computing. **Word links FAIL**: it caught 21.1% of fake links and wrongly flagged 9.5% of real ones. | [tests/4_false_facts](tests/4_false_facts) |
| 5 | Human against map: 10 multiple-choice questions | **Map 9/10, human 4/10.** The human got 3/3 on known topics and 1/7 on unknown ones. Asked again, the map gave the same answer. After 0.6 s of practice it got 10/10, and on 1,000 fresh questions it went from 766 to 819 right (p = 3.2e-11). | [tests/5_human_vs_map](tests/5_human_vs_map) |
| 6 | More true links and more practice: what happens? | **Both PASS.** True links matter most: 25% of the links gives 43.9%, 100% gives 77.3%. Practice adds about 5 points, then levels off. | [tests/6_truth_x_practice](tests/6_truth_x_practice) |
| 7 | Map + a few lookups (the headline) | **PASS**: 97.9%, the same answers as a full scan, with 2,763 times fewer bytes read | [tests/7_hybrid_lookups](tests/7_hybrid_lookups) |
| 8 | Full map (every link, exam links held out) and two-hop questions (A links to M, M links to the answer, both links hidden) | **One-hop PASS**: map 74.5%, hybrid 100% (33 KB read). **Two-hop**: map 62.0%, lookups 82.6% (7.4 reads), reading everything 99.9% (56 reads); FEW LOOKUPS **FAIL**. FluidGraph's path walk answered 438 of 1,000 and was right on all 438 (PATH EXACT **PASS**). After practising on the text, 99.8% at 2.9 reads (FEW LOOKUPS **PASS**, with a caveat in its docstring). | [tests/8_full_map](tests/8_full_map) |
| 9 | A routing law that decides, per question, which part answers | Round 1: 98.8% at 1.57 reads, 16 routing errors on unpractised situations. Round 2, after practising them: **BEATS ALL OUTSIDE PASS** (99.8% at 1.48 reads on 1,500 new questions) and **UNSEEN FIXED PASS** (16 errors to 0 on round 1's questions, seen before). | [tests/9_routing_law](tests/9_routing_law) |
| 10 | One compressed file for all of enwik9: does it give back every page exactly, answer questions without unpacking the rest, and reason over its relations? | **283.5 MB, bit-exact, 0.03 ms per page** (zip 322.6 MB, 575 ms). Questions from the file alone 100, 100, 91 of 100 with 0 wrong. Reasoning: inference 182 / 11 / 7 and hidden link 146 / 10 / 44 at 0 tokens; **Opus 5.5 wins both**. Everyday English questions weak (16–17 of 50). | [tests/10_compressed_map](tests/10_compressed_map) |

### Test 6 in full

Each row uses the same 2,000 exam questions, never practised on.

| True links kept | Size | Right, no practice | Right, after 30,000 practice questions | Practice time | Time per answer |
|---|---|---|---|---|---|
| 25% | 2.6 MB | 40.9% | 43.9% | 1.1 s | 0.03 ms |
| 50% | 5.3 MB | 56.5% | 62.7% | 2.0 s | 0.05 ms |
| 75% | 7.9 MB | 66.8% | 72.0% | 2.8 s | 0.07 ms |
| 100% | 10.5 MB | 72.4% | 77.3% | 3.6 s | 0.09 ms |

## Notes on fairness

- **Hidden links:** every exam link was removed from the map before the map answered, and practice links were always kept separate from exam links.
- **Seeds:** all random choices use fixed seeds, so a re-run gives the same questions.
- **Test 1:** the database open mode was changed once before any run, and the script resealed. Both hashes are kept.
- **Test 4:** the first run crashed in the final printout (a variable name clash). One name was fixed, the script resealed and re-run on the same seed. The crashed log is kept.
- **Test 5:** the "hub" clue was designed after seeing the map's one miss (Andy Warhol). That is why the fair check is the fresh 1,000-question exam, not the 10 questions.
- **Decoys:** in the multiple-choice tests, the 4 wrong options are popular pages that A does not link to in the map. A few are real links beyond the map's first 20, as test 7 shows.
- **Test 9:** its script was resealed twice before any complete run: a slow helper, then a hang when the pool of unused subjects ran out. Both were my bugs, and both are logged in its SEAL.txt. The published `router.py` and `router2.py` are redacted copies: the authoring step runs on a private engine and is removed. The law evaluator is replaced by a two-line int32 one, checked equal on all 256 situation words.
- **Test 10:** four scripts are redacted copies, so they do not match their sealed hashes: `hidden/hidden.py`, `hidden/opus.py`, `infer/infer.py` and `ask9b/ask9b.py`. The authoring step (private engine) is removed, and the law evaluator is replaced by a 32-bit one included in the script. It was checked equal to the original on 140,002 inputs per law. Re-run from this repo, the `judge` steps reproduce `hidden/judge.json` and `infer/judge.json` byte for byte, and `ask9b`'s answers identically; only its timings differ. Every other test 10 script matches its seal.
- **Test 10 relations:** they come from test 8's map, which holds out the 3,991 links used by test 8's exams. The text pieces are complete, which is why the rebuild is bit-exact.
- **Paths:** in the published seal notes and logs, the home-folder path is shortened. The scripts are byte-identical to the sealed ones; `shasum -a 256 -c` against each `SEAL*.txt` checks this.

## Reproduce tests 1–9

You need enwik9 (from the Hutter Prize page; [enwik9.zip](http://mattmahoney.net/dc/enwik9.zip), about 300 MB) and Python 3 with numpy.

```bash
pip install fluidgraph numpy
python3 build_enwik9_repo.py
fluidgraph build enwik9_repo
```

`build_enwik9_repo.py` turns each article into a small Python module whose imports are its first 20 wiki links. `fluidgraph build` then turns those modules into the map, `enwik9_repo/.fluidgraph/graph.db`. The map used here had 153,874 articles and 1,345,547 links; the first 16 hex characters of its SHA-256 are `445ea03c19e0e196`.

Each test runs from its own folder and takes the map path as its first argument:

```bash
cd tests/1_unseen_links && python3 relation_test.py ../../enwik9_repo/.fluidgraph/graph.db result.json
```

Test 7 also needs the enwik9 file, a path for the block store, and test 6's `curve.json`:

```bash
cd tests/7_hybrid_lookups && python3 hybrid.py ../../enwik9_repo/.fluidgraph/graph.db ../../enwik9 /tmp/enwik9_blocks.zl ../6_truth_x_practice/curve.json
```

Tests 8 and 9 use the full map: `tests/8_full_map/build_full_map.py` writes `enwik9_full_repo` (every link, with the exam links held out), then run `fluidgraph build enwik9_full_repo`. Test 9 can re-judge from the saved data alone: `cd tests/9_routing_law && python3 router2.py judge`.

## Earlier demo

`benchmark.py` is an earlier 20-question demo whose questions were picked by hand. It reported "Map-only 9/20, hybrid 19/20". The sealed, random-question tests above replace it.
