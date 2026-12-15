# fluid-hybrid-qa

**Relations in the head, a few lookups in the book.**

This repo tests a hybrid way of answering questions about 1 GB of Wikipedia (enwik9) on a laptop CPU, with no GPU and no language model.

- **The map** is what stays in your head after reading a book: who links to whom. It is 1.31 million article-to-article links built with [FluidGraph](https://github.com/devkancheti4-design/fluidgraph), 10.8 MB at 8 bytes per link.
- **The lookups** are re-opening the book at the right page. An index sends you to the one or two 64 KB text blocks holding the article, and you read only those.

Every test below had its pass rule written and sealed (SHA-256 of the script) before it ran. Failures are kept and reported.

## Headline result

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

## Newest result: a routing law (test 9)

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
- **Paths:** in the published seal notes and logs, the home-folder path is shortened. The scripts are byte-identical to the sealed ones; `shasum -a 256 -c` against each `SEAL*.txt` checks this.

## Reproduce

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
