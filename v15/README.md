# SAT0SHI v15 · Bitcoin regtest

[Core measurements](evidence/summary.json) · [Question and answer pairs](evidence/answers.jsonl) · [Local transaction IDs](evidence/receipts.tsv) · [Reconstruction](evidence/recipe.json)

Bitcoin Core 29 validated 392 signed question pairs with networking disabled. A second node imported all 11 blocks. Every pair used less than 100,000 serialized bytes including funding. The author supplies the question and a program for one expert. There is no answer witness, responder transaction or external inference service. This experiment leaves the public site and mainnet unchanged.

## What runs where

1. A local builder with the trained files proposes a route through 15–22 decisions. Each node tests a disjunction of lexical flags. The funded Taproot output commits to one leaf with a NUMS internal key. This changes the reusable tree in v14 into a fresh commitment per question.
2. The leaf checks the author's signature and requires zero leftover witness inputs. It creates both scratch cells and pushes each printable ASCII byte of the question literally. Up to 14 words, 15 characters each, 96 bytes overall. A different question changes the leaf even when it selects the same expert. The tests include a case-only edit, a changed model digest, a separately funded wrong branch, an injected answer, extra stack data and malformed prompts. Both injection tests include a valid fee-matched control.
3. Script parses the bytes, resolves the expanded spelling dictionary, computes phrase flags and checks every route decision. It constructs 40 hidden flags from groups of 14 terms. The selected classifier contributes 99 signed dot products to the shared lexical scores. For sign vector w and Boolean flags x the contribution is 2 times the signed sum of active flags minus the sum of all signs. Summing the less common sign and using a cached total bounds the number of picks per topic at 20. The test also compiles the direct expression and compares the winning topics.
4. The shared classifier uses sparse weights, a confidence floor and explicit disambiguation rules. The v12 word decoder generates two sequences with at most 24 positions each, including end markers. Script consumes the IDs to compute a checksum. Bitcoin nodes validate execution. A reader repeats it to display the words from the embedded vocabulary.
5. The canonical reader rebuilds the leaf and checks its exact bytes. The version digest commits to the trained artifacts and compiler metadata. Consensus enforces the funded script and the question it contains. Users must independently check that a builder used the published model. Bitcoin has no registry of SAT0SHI versions. Arbitrary scripts can copy a version digest.

## Scaling and accuracy

The training set expands 1,086 short phrases into 1,534,058 unambiguous, distinct feature vectors. The examples are synthetic and share many words. Claude Fable through Orbio contributed design review, additional training phrases and evaluation questions. The classifier uses 524,288 distinct regions with 99 topics and 40 signs each, totaling **2,076,180,480 binary coefficients**. An individual execution uses **3,960** of these signs plus shared code. The model is a narrow Bitcoin question-answering system with a bounded decoder. Parameter count is a poor measure of its language ability.

The M5 Metal kernel compares topic-specific feature frequencies against global frequencies using seven local examples and eight class-wide samples per row. CPU fitting independently reproduced every packed byte. A Python routing check covers one training representative per region. Only the 392 pairs in the receipts file were mined in Core.

| Topic selection | v14 | v15 | v15 with binary bank disabled |
| --- | ---: | ---: | ---: |
| Prior evaluation | 67/99 | 89/99 | 87/99 |
| Prior alternate wording | 60/99 | 83/99 | 85/99 |
| New questions, all | 69/99 | 83/99 | 84/99 |
| New questions, filtered | 60/89 | 73/89 | 74/89 |

Prior sets informed development. The new set was generated after the model was frozen. Three questions repeated prior wording. The filtered set removes feature vectors shared with the v15 training data or previous evaluation questions. Fable saw the short reference answers when writing questions. These are topic matches, with no independent grading of factual accuracy or response completeness. The larger bank changed five decisions on the filtered set and lost one net correct answer. The shared lexical improvements explain most of the gain. Review the mistakes before relying on any answer.

## Size and fees

| Funding + execution | Smallest | Median | Largest |
| --- | ---: | ---: | ---: |
| Serialized bytes | 91,852 | 93,400 | 95,156 |
| Virtual bytes | 23,105 | 23,492 | 23,931 |

The conservative compiler bound is 98,155 bytes for this exact pair format. It counts the longest guard, worst-case sign rows, maximum question length, model tag, authorization and transaction framing. Additional wallet inputs, outputs or artwork would need new measurements. At 1 sat/vB the median pair costs 23,492 sats in fees. [BIP 141](https://bips.dev/141/) defines virtual size.

A separate regtest transaction pair archived the 88,895-byte deterministic training ZIP for 22,617 sats at that fee rate. The program needs external Python and NumPy to reconstruct the model locally. Bitcoin stores the recipe and executes individual question scripts. The ZIP is never executed by Bitcoin. Publishing the raw 259,522,560-byte bank instead would require at least 64,880,640 sats for witness payload alone, plus the router, framing and other files. Neither archive is a prerequisite for a question.

## Reproduce

Use a clean checkout. Python 3.9.6, NumPy 2.0.2, Node 24 and Bitcoin Core 29 were used in the recorded run. Only the optional Metal build needs an Apple GPU. Never fund the fixtures. All keys are disposable.

```sh
python3 -m pip install numpy==2.0.2
(cd ../regtest && npm ci --ignore-scripts && clang++ -std=c++20 -O2 core_subset.cpp -o trace)
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B scale.py
# Optional Apple GPU fit, followed by full CPU verification
swiftc fit.swift -o local-data/fit
local-data/fit
python3 -B verify.py
python3 -B core15.py
python3 -B core15.py "What is Bitcoin mining?"
python3 -B recipe.py
python3 -B recipe.py --rebuild
python3 -B audit15.py
# Prior model artifacts are needed only for the v14 comparison
(cd ../v13 && python3 -B training.py)
(cd ../v14 && python3 -B train14.py)
python3 -B benchmark.py
```

On CPU-only machines skip both Swift commands. The verifier fits the bank itself when no Metal output exists. The archive rebuild requires a fresh local-data/reconstructed folder. The resulting model hash must match the recorded one. Transaction and block IDs vary with the disposable signer. Compact reports go into local-data/results. The saved block files remain local.
