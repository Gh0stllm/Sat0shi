# SAT0SHI v17 · Autoregressive Bitcoin Script

**Research build on disconnected Bitcoin Core 29 regtest.** Two nodes validated 2,029 commitment and execution pairs in four mined blocks. Every decoded answer matched the full local reference. Twelve malformed cases were rejected. No responder, external answer or mainnet funds were involved.

[Regtest results](evidence/summary.json) · [Transaction IDs](evidence/receipts.tsv) · [Answers and misses](evidence/answers.jsonl) · [B300 run](evidence/b300.txt) · [Training duration](evidence/duration.json)

## Measured size

Each measurement includes the complete signed funding and reveal transactions, both witnesses, original question, control block, vocabulary and specialized executable model. Decimal KB. The reusable builder, full bank and training data stay local. No extra inputs, inscription artwork or archive transactions are included.

| Questions | Pairs | Median bytes | Maximum bytes | Median vB |
|---|---:|---:|---:|---:|
| Entire run | 2,029 | 4,578 | 9,994 | 1,287 |
| v16 suite | 1,528 | 6,705 | 9,994 | 1,818.5 |
| Synthetic size stress, included above | 1,024 | 8,328.5 | 9,994 | 2,224.5 |
| Final evaluation | 99 | 2,882 | 4,851 | 863 |

All measured pairs were below 10,000 bytes. The maximum leaves six bytes of headroom. This is an empirical result for this fixture. Other inputs or wallet layouts could exceed the target.

## What runs where

1. A local builder selects a spelling page and proposes an expert from the [v15 bank](../v15/README.md) of 2,076,180,480 binary signs. It specializes a program using available words, static bounds and the trained model. The bank is a routed topic classifier. The new language model is much smaller. No new billion-parameter dense model was trained.
2. The commitment fixes a Taproot leaf. The spending script checks literal characters, candidate spellings, word features and the proposed route. It scores possible topics using shared signed products, lexical features and the inherited rules. Rows whose upper bound is too low to change either the winner or its acceptance margin are omitted. Some pages resolve entirely through rules or default cases.
3. The [student](fit.py) predicts words autoregressively. Training uses teacher forcing and per-topic softmax cross entropy. For suffix state s, word w and binary query vector x with an intercept, the logit is B[s,w] + clip(U[s,w] · x, 0, 2). The observed suffix graph must be acyclic and terminate within 47 steps. After scaling by 16 and rounding, a candidate may be removed if its best possible logit is strictly below another candidate's lower bound. The [refinement](refine.py) reuses the learned scores and limits continuations to those observed after up to three previous words, or a longer suffix when the fitted model requires one. This reduces broken sentence joins and restricts novelty.
4. [Tapscript](model17.py) computes surviving conditional scores and the winning transitions in the selected topic. Singleton transitions are constants. Repeated OP_PICK uses the previous generated state to select the next word until the end marker. A checksum consumes the trace. Bitcoin validates execution and commits the witness. The displayed answer requires deterministic replay by a reader. It is not emitted as a separate Bitcoin output.
5. The reader rebuilds the canonical leaf, checks the version and maps traced state IDs to words. Bitcoin consensus alone does not enforce membership in a global SAT0SHI model. A different builder could commit a different script. Canonical model checks belong to readers. The test covers only this regtest implementation.

## Training and quality

Claude Fable 5.2 through Orbio supplied 299 question and answer examples from public Bitcoin topic descriptions plus lexical cues. Four local control pairs bring the total to 303, with 3,698 next-word targets including end markers. This is sequence distillation from generated text. The teacher's internal logits and weights are unavailable. The original router is reused. Only the new decoder was fitted on the B300. The quantized output SHA-256 matched the Mac CPU build before longer-context refinement.

The 99 development questions informed feature selection. A second set of 99 synthetic questions was generated after the model was fixed. Fourteen overlapped earlier question text exactly. On the remaining 85, v17 selected the intended topic 76 times and v16 did so 75 times. Seven v17 replies differed from every training answer. Topic selection alone cannot establish factual accuracy. For example, a question about where Bitcoin was announced returned a definition of a public key. This is a narrow, highly imitative Bitcoin language model with limited generalization.

A [separate automatic review](evidence/grades.tsv) by Claude Fable 5.2 through Orbio compared both answers without version labels, alternating order by zero-based question index. The reviewer saw the question and topic reference. It awarded a pass for a direct, grammatical, correct answer covering the requested detail. Across 99 questions it passed 87 v17 replies and 88 v16 replies. On the 85 remaining after exact overlap filtering the counts were 73 and 74. The same teacher family supplied the data and the grading. These judgments can be wrong and provide no evidence of an overall accuracy gain.

Running 112, 448 and 1,792 optimizer steps on the Mac produced 233 exact matches to 303 training responses at every setting. Zero of 99 development answers changed. All extra fits used temporary directories and left the signed test model untouched.

## Reproduce

Use Python 3.9, NumPy 2.0.2, Node 24, clang++ and the Bitcoin Core 29 binaries. Run from this directory with disposable regtest fixtures only.

```sh
(cd ../regtest && npm ci --ignore-scripts && clang++ -std=c++20 -O2 core_subset.cpp -o trace)
# Only when the shared v15 bank is absent
(cd ../v15 && python3 -B scale.py && python3 -B verify.py)
python3 -B prepare.py
python3 -B fit.py
# Alternatively run fit.py --gpu with CUDA PyTorch
python3 -B duration.py
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B core17.py
python3 -B report17.py
python3 -B core17.py "How does Bitcoin work?"
```

Receipts vary with each temporary signer. Generated files stay in local-data. The public receipts are local regtest identifiers and have no public explorer links.
