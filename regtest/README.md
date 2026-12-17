# SAT0SHI v12

A small, Bitcoin-specific, deterministic question answering model, an Ordinals inscription composer and a replay reader for isolated Bitcoin Core regtest. See the [mainnet reader](../mainnet-site/) for live Bitcoin. There is no responder key, AI API or answer transaction.

[Open the portable card](SAT0SHI-card.html) in a modern browser. It includes a real regtest reveal for the mining fee question and a small helper for offline playback. The [exact inscribed HTML](evidence/inscribed.html) uses the Ordinals viewer's [recursive transaction endpoint](https://docs.ordinals.com/inscriptions/recursion.html) instead. The [raw reveal](evidence/sample.hex) can also be opened with **Read file**.

## Open the app

Follow the reproduction steps below and start the local server with `python3 -B server.py`. Open <http://127.0.0.1:18452/> if needed. Keep the local server running during use. It binds to loopback and owns an isolated regtest node with a disabled wallet and external networking disabled. The test blocks and fees have no monetary value. Never send real BTC to a test address. Test signers are disposable and their keys are discarded. The app cannot sign on mainnet.

1. Type an English Bitcoin question, up to 14 alphanumeric words, 15 characters per word and 96 printable ASCII bytes. Punctuation separates words.
2. Review the complete size and fee estimate at 1 test sat/vB. **Inscribe** sends a commit and a reveal to the isolated regtest node.
3. **Pending** means the reveal is waiting for a block. The app mines a local block about ten seconds after the first submission in a group. This timing says nothing about Bitcoin mainnet.
4. Open a confirmed item. The reader checks the program, replays the words and compares two independent implementations. **Open cover** displays the interactive HTML. **Raw reveal** downloads its transaction. The question archive supports search, pending and confirmed filters, and a JSON export in the help menu.
5. The sidebar distinguishes app submissions from the 43 earlier benchmark questions. Those tests ran on another isolated chain, with ordinary scripts and no Ordinals envelope. Earlier text inscriptions retain their original content. New app submissions include the HTML cover.

The local archive is plaintext in `local-data/history.sqlite`. It survives browser reloads, browser changes and service restarts. Core keeps the actual transactions in `local-data/core`. The index can recover confirmed questions from those files and pending questions if Core retained them. Stop the app before copying that folder for a backup. The archive is a history, and a new answer uses only its own question. It gives the model no personal memory or access to previous answers. Never enter passwords, keys or private data.

## What runs during a spend

The reveal exposes the literal question, the fixed program, and the display dictionary. A signature authorizes the spend. The script checks that there are no additional inputs on the stack. It parses raw ASCII, folds case, splits words, performs dictionary lookup, makes phrase and word flags, computes integer classifier scores, applies disambiguation rules and then generates word IDs.

The original 50,000 classifier parameters consist of a sparse 499 by 100 weight matrix plus 100 biases. v12 adds explicit language rules and two learned conditional next-word tables. The 50,000 figure describes only the classifier. The script selects a successor for every word state using the topic and cues. Each OP_PICK consumes the previous word ID to find the next ID. Each of two phases allows 24 steps including the required end marker and padding. Repeated words may occupy different states. The script consumes all 48 positions and leaves one positive checksum. That checksum alone cannot uniquely identify or authenticate an answer.

Bitcoin [Tapscript validation](https://bips.dev/342/) checks successful execution. A node performing full script validation computes these IDs but does not expose a text response or store a transcript of intermediate values. Readers replay the confirmed witness with the display vocabulary to recover the text, without another transaction. The native reader uses a restricted Bitcoin Core interpreter excerpt. The browser has a separate implementation restricted to the pinned program. Neither interpreter replaces Core for transaction validation. Reading a detached hex file cannot prove inclusion or verify its signature.

The HTML, artwork, full browser replay code and question travel in a Brotli-compressed [Ordinals envelope](https://docs.ordinals.com/inscriptions.html). The metadata and executable prompt must agree. The application's Core reader also checks the exact HTML against the frozen template in `covers/v1`. The cover reads only its own transaction through `/r/tx/<txid>`. Use a viewer with recursion, Brotli delivery and script support. Rendering the artwork and displaying answers happen in a browser. The envelope itself is skipped during Script execution. Scripts in downloaded HTML should only be opened from trusted sources.

## Measurements

| Test | Result |
|---|---|
| Frozen Tapscript | 88,971 bytes |
| Full script SHA-256 | `397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57` |
| Classifier dictionary | 1,075 input spellings |
| Output vocabulary | 966 distinct word forms, previously 30 |
| Core benchmark | 43 accepted on both local peers, reimported into a fresh Core node |
| Independent reference | 2,064 of 2,064 generated and padded positions matched |
| Answers in 43 runs | 16–28 words, median 23, previously at most six steps |
| New answers | 13 of 43 differed from every complete training pair, including 2 of 24 held-out |
| Held-out grading | 20 of 24 vs 2 of 24 on the earlier six-step generator |
| Bitcoin questions within that set | 16 of 20 passed |
| Unrelated questions within that set | All four correctly declined |
| Commit and reveal without Ordinals in benchmark | 89,472–89,634 serialized bytes |
| Three actual HTML inscriptions | 94,587–94,869 serialized bytes, 23,821–23,891 vB |
| Increment over the text envelope | 5,119–5,157 bytes |

**The 10 KB target was missed.** The scoring code alone takes 31,533 bytes. A separate [data-only compression experiment](size_experiment.json) packed classifier input data into 9,253 bytes. That representation excludes the executable parser, scoring code, decoder and display data. Bitcoin Script cannot directly run that compressed representation. No amortized or virtual byte figure stands in for the full wire size.

This is bounded generation. The learned tables and 101 topic contexts produced 362 distinct answers when all 4,664 topic and relevant cue combinations were enumerated. Some combinations may be unreachable from natural language. There is no general-purpose reasoning or arbitrary vocabulary. Many answers reproduce training text. In the held-out questions the model missed the purpose of difficulty adjustment, rejection of an invalid block, a double-spend paraphrase, and what a wallet manages. Verify technical advice independently.

The test questions and rubrics were written before the program was frozen. A separate AI grader scored pairs in randomized order against the rubrics. Response length makes the versions easy to distinguish. This small comparison is a development check, with no claim of general accuracy. The prior generator was replayed locally. The 24 new v12 answers were mined on regtest. The earlier examples and challenge CSVs were used during development and excluded from the held-out metric.

## Reproduction

Use Python 3.9+, Node 24, a C++20 compiler and Bitcoin Core 29.0. Put bitcoind on PATH or set SATOSHI_BIN to its bin directory. For a fresh checkout, install the pinned Node dependency with `npm install --ignore-scripts`. To compile the reader on macOS run the first line below. On Linux add `-lcrypto` and install the OpenSSL development headers.

```sh
clang++ -std=c++20 -O2 core_subset.cpp -o trace
python3 -B generate.py
python3 -B test_reader.py
python3 -B verify.py --trace
python3 -B audit.py
python3 -B test_history.py
python3 -B inscribe.py --self-test --ord /path/to/ord
python3 -B server.py
```

Use `python3 -B run.py fresh-trial` for a new two-peer test and `python3 -B verify.py --trace fresh-trial` to inspect its results. Each fresh run has different test signatures. Use `python3 -B controls.py` for additional isolated negative controls. Only these instrumented scripts inject or assert answer IDs. To exercise Chrome use Playwright Core with local Chrome and run `python3 -B test_ordinal_viewer.py /path/to/ord` or `node browser_test.cjs` for the running local service. The browser test adds a regtest question. Run `node test_replay.cjs` to compare the current archive and `node check_card.cjs` to check the portable card offline. The evidence files record a specific run and these development tests may overwrite screenshots. The source package excludes the local index, running node, cookies and compiled programs.

## Evidence

- [All questions, answers and word traces](evidence/verified.json) and [two-node receipts](evidence/report.json)
- [Held-out answers, grading and size breakdown](evidence/audit.json)
- [Core negative controls](evidence/controls.json) and [independent browser replay](evidence/replay.json)
- [Ord 0.29.2 verification](evidence/ord.json), [browser test](evidence/browser.json) and [persistence checks](evidence/persistence.json)
- [App preview](evidence/answer.png), [front](evidence/cover.png) and [reverse](evidence/cover-answer.png)
