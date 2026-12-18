# SAT0SHI v16 · compact Bitcoin question answering

**Bitcoin Core 29 regtest only.** The builder selects a spelling page and proposes one expert. Bitcoin Script checks the spelling and route, scores all 99 topics and walks two word graphs. Each signed execution includes the selected model code and its display vocabulary. A reader repeats the computation to display the words. No answer transaction, external model service or supplied answer is involved.

[Measurements](evidence/summary.json) · [Local receipts](evidence/receipts.tsv) · [Score checks](evidence/scores.json) · [Answers and misses](evidence/answers.jsonl) · [Archive test](evidence/recipe.json)

## Signed size

All counts include a one-input funding transaction and a one-input execution transaction, with signatures, control blocks and the actual original question. KB means 1,000 bytes. The measurements exclude the optional reconstruction archive. No art or additional wallet inputs were used.

| Corpus | Pairs | Min bytes | Median bytes | Max bytes |
|---|---:|---:|---:|---:|
| Original v15 run | 392 | 91,852 | 93,400 | 95,156 |
| v16 on those same inputs | 392 | 2,676 | 5,306 | 8,901 |
| v16 including new questions and controls | 504 | 2,676 | 5,286.5 | 9,593 |
| v16 synthetic size stress | 1,024 | 5,357 | 6,836 | 9,990 |

The matched median fell by 94.3%. At 1 sat/vB the matched median fee is 1,469 sats across the pair. All tested inputs fit under 10 KB. There is no proof of that bound for every possible input. Extensions, other input types or change outputs can increase size.

## What improved

The exact [v15 classifier bank](../v15/README.md) remains pinned. There are 524,288 experts, each with 99 rows of 40 binary signs, for 2,076,180,480 signs in all. One question uses the equivalent of 3,960 signs from one expert. The rest stay in the builder's local model. The new shared classifier adds discriminative combinations of terms and weights lexical evidence more strongly. The decoder still has a bounded vocabulary and subject matter.

| Correct topic selections | v15 | v16 | v16 without the signs |
|---|---:|---:|---:|
| Prior labeled examples used during development | 299/343 | 330/343 | 329/343 |
| New synthetic questions | 80/99 | 90/99 | 90/99 |
| New after feature-overlap filtering | 62/78 | 70/78 | 70/78 |

Claude Fable via Orbio reviewed the design and supplied additional training cues and evaluation questions. The new questions were produced from the 99 reference topic descriptions after the lexical changes. The filtered comparison drops matches to v15 training vectors and prior tests under the original feature map. It cannot exclude semantic overlap. Results measure topic selection only. The lexical changes explain the improvement. The test found no net accuracy benefit from the signs on the new set. The model still mistakes questions about coin mixing for multisig and can answer unrelated questions incorrectly. Read the paired responses before interpreting these counts.

## Execution and trust

1. **Binding.** The author signs a per-question Taproot leaf with a NUMS internal key. The signature check and empty-stack guard precede the literal question. Up to 96 printable ASCII bytes, 14 alphanumeric words, 15 bytes each. Core rejected substitutions, including a case-only change through the same expert, a wrong route in a newly funded script, extra stack data and an injected answer. The malformed input controls use a fixed valid page with a mismatching literal. The builder separately rejects out-of-format questions.
2. **Spelling pages.** The builder scans the input, chooses spelling alternatives and selects a candidate path through the original router. Script checks every literal position against the compiled page, including separators, and computes Boolean flags for spellings, aliases, phrases and inhibitions. It checks every decision on the proposed path. The builder must have the full model. The reader re-creates the canonical script to authenticate the model version. Bitcoin enforces the funded leaf, not the publisher's choice of software.
3. **Scores.** For each topic, Script computes twice the shared lexical score plus the signed feature sum. Each binary flag contributes its sign multiplied by twice the flag minus one. The constant negative sum of signs folds into the bias. The compiler groups variable flags in fours and shares all eight polarity sums with the first sign positive. A negative first sign simply subtracts the opposite sum. Fixed zero flags need no runtime pick. An independent observer checked all **151,272** pre-selection scores against direct dense multiplication. The best score must reach 92 and lead by at least three points. Script also resolves competing meanings.
4. **Word generation.** Conservative per-topic bounds remove unreachable decoder branches. All 99 score calculations stay in Script. On unusually wide pages the compiler retries with an additional presence check on a fixed subset of lexical flags. Script enforces those assumptions. The selected transition table contains both reachable alternatives for conditional transitions. Local state numbers keep the table small. OP_PICK uses the last state to select each next word. The script consumes one topic tag and 47 word positions including end padding in its checksum. The signed leaf carries a compressed label dictionary. The reader maps the replayed IDs to text without a model API.
5. **Counterexample to a fixed answer.** “What does node mean?” and “What does code mean?” used the same byte-identical program after the bound inputs, including the same expert and vocabulary. They produced different answers. Every one of the 1,528 confirmed answers matched the independent dense reference. Bitcoin validates script success. It does not attest factual correctness or return a chat transcript from its RPC.

## Reproduce

The recorded environment used Python 3.9.6, NumPy 2.0.2, Node 24, clang++ and Bitcoin Core 29. Use the existing v15 artifacts or reconstruct locally with the CPU trainer. These scripts only use disposable fixtures in disconnected regtest nodes. Never fund them.

```sh
python3 -m pip install numpy==2.0.2
(cd ../regtest && npm ci --ignore-scripts && clang++ -std=c++20 -O2 core_subset.cpp -o trace)
# For a fresh checkout without the v15 bank
(cd ../v15 && python3 -B scale.py && python3 -B verify.py)
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B core16.py
python3 -B benchmark.py
python3 -B audit.py
python3 -B core16.py "What is Bitcoin mining?"
python3 -B archive16.py
```

Two walletless nodes mine and revalidate the suite with network activity disabled. The local receipts change with the disposable signer. Results go under local-data/results. The separate archive fixture stores an allowlisted 102,297-byte ZIP of reconstruction code and inputs for 25,987 sats at 1 sat/vB. It verified readback and loaded the v16 compiler with the previously reconstructed CPU bank after matching its source files. A fresh checkout rebuilds that bank locally. The archive needs Python and NumPy outside Bitcoin. Publishing it is optional.
