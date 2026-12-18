# SAT0SHI v13 · Bitcoin Core regtest

A Bitcoin question runs one of 1,024 trained classifiers and a shared two-stage word decoder. The sender supplies no answer. The reader replays the confirmed witness. The live SAT0SHI site continues to use v12.

[Run summary](evidence/summary.json) · [Answer pairs](evidence/comparison.jsonl) · [Regtest transaction IDs](evidence/receipts.tsv) · [Training](training.py) · [Compiler](compiler.py)

## What ran

Two disconnected Bitcoin Core 29 nodes checked 1,215 regtest spends in 33 blocks. The first required standard transaction policy. The second imported each mined block independently. All 1,024 experts handled one training example each for coverage. The other spends cover 43 v12 probes, 46 calibration questions, 99 final questions and three input limits. Coverage examples are excluded from quality scores.

Each of 1,024 deliberately misrouted spends had a valid authorization for the wrong leaf. Core rejected every one. Another 18 controls cover all ten path bits, a broken Merkle proof, scratch cells, an injected item and input limits. See [the harness](regtest.py). Block IDs and signatures vary on each run because the test author key is ephemeral.

## How a question runs

1. A local transaction builder computes the route to fetch one script and its 353-byte control block from a static model bank. The bank is compiled locally and committed under one Taproot output key for the run. Only the selected branch is revealed with each spend. Unused branches cannot be recovered from that root.
2. Bitcoin Script checks the signature and two empty scratch cells. It parses the raw ASCII witness, performs vocabulary and phrase lookup and recomputes the ten routing predicates. Each decision is the OR of a learned group of feature flags. The leaf rejects a wrong turn with OP_NUMEQUALVERIFY. Bitcoin verifies the selected script's membership in the funded tree.
3. A shared v12 linear classifier gives a score for each topic. The selected expert adds signed integer corrections from individual flags and pairs of flags. Each topic correction is clipped to ±24. A score of 64 or above requires a lead of one point, otherwise the v12 five-point margin applies. The original domain filters and disambiguation rules still run.
4. Two conditional transition tables compute 48 word IDs including stop tokens and padding. Bitcoin validates script success. The words are intermediate values, so a reader repeats execution to display them. No responder, online model API or answer transaction participates.
5. The source uses the v12 compiler to record insertion points and checks the unmodified program byte for byte. See [the v12 scoring and decoder design](../docs/protocol.md).

**Regtest only.** These fixtures spend synthetic coinbase outputs directly. Their size excludes a production funding transaction and HTML cover. The authorized spend commits to a prompt digest in an output. Only the reader compares it to the actual witness text. Bitcoin Script does not read that output, so a same-route witness substitution could pass consensus and fail the reader check. This is an outstanding security issue for deployment. Readers must also authenticate the expected model root. No production wallet or inscription flow is included.

## Training and comparison

Claude Fable 5.2 via Orbio contributed design review, synthetic keyword seeds, evaluation questions and a separate blinded grading pass. Training and inference run locally. The seed file contains 495 phrases for 99 topics, of which 489 activated known features. Template expansion, deduplication and removing ambiguous labels yielded 91,602 distinct training vectors. These variations share substantial source material. They are not 91,602 independent human examples.

The balanced tree learns ten binary decisions per path. Each leaf fits a five-pass integer multiclass margin classifier over 83–96 local training vectors. All leaves received updates and all 1,024 resulting coefficient sets differ. Retraining reproduced the model digest recorded in the summary.

| Measurement | v12 | v13 |
|---|---:|---:|
| Expected topic on the 46 calibration questions | 36 | 36 |
| Expected topic on the 99 final questions | 63 | 68 |
| Answers passing blind automated grading on those 99 | 62 | 68 |
| Answers passing after excluding two identical training feature vectors | 60/97 | 66/97 |

The first unbounded expert version scored 34/46 on topic matching. The 46 questions became development data when we adjusted clipping and the lead threshold. The final 99 contain one question per original topic. The same threshold adjustment alone with every expert disabled scored 64/99. Nine answers differed between v12 and v13. This is a small synthetic evaluation by the same model family that proposed the questions. It does not establish a general improvement. V13 can still make serious mistakes, including confusing the Bitcoin pizza purchase with the earlier transfer to Hal Finney.

[Saved grades](grading.jsonl) identify the first anonymous answer presented to the grader. Equal answers were graded once. Each line binds both texts to a hash. The comparison script checks token IDs against an independent Python decoder. The results script verifies archived grades against the exact text pair and checks evaluation answers against the mined run. Generating the grades again would require another external evaluation.

## Size and the billion-weight target

The trained experts contain **892,166 nonzero coefficients** in total. Count the 5,111 shared nonzero classifier weights separately, once. Decoder transitions, routing predicates, biases and duplicate copies of the shared program are excluded. This is a sparse Bitcoin-specific model with a limited word generator.

The median raw test spend was 98,234 bytes. The largest weighed 110,528 WU. In a separate [size experiment](capacity.py), we pooled distinct learned terms and added them in descending order of absolute weight to one leaf. Bitcoin Core accepted 26,530 terms at 399,990 WU and rejected 26,531 at 400,002 WU under standard relay policy. The exact cutoff depends on the terms, prompt and encoding. It is neither a consensus limit nor an accuracy result.

At that measured density, 1,024 equally full experts would contain about 27.2 million coefficients. One billion would need 976,563 per expert at the present count, or about 37,700 branches at the measured density before allowing for deeper guards. The measured model falls far short of that scale. More training data, a more compact executable encoding and additional routing levels would all merit testing before scaling hardware.

## Reproduce

Use Python 3.9 or newer without optimization flags, Node 24, Bitcoin Core 29 and the [v12 interpreter prerequisites](../regtest/README.md). No GPU, wallet, exchange account, live node or Orbio key is needed. From this directory on macOS run the following. On Linux add the OpenSSL development headers and link the interpreter with -lcrypto.

```sh
(cd ../regtest && npm ci --ignore-scripts && clang++ -std=c++20 -O2 core_subset.cpp -o trace)
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B training.py
python3 -B ask_regtest.py "How are Bitcoin transaction hashes combined into one root?"
python3 -B compare.py
python3 -B regtest.py
python3 -B replay.py
python3 -B capacity.py
python3 -B results.py
```

The scripts write to ignored local-data/. The regtest harness uses fresh temporary directories, loopback RPC, disabled wallets and disabled networking. It stores raw blocks locally for replay. A full run requires roughly 150 MB on disk plus temporary node data. Never fund these scripts with real bitcoin.
