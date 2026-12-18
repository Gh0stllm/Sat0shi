[![SAT0SHI by GH0ST. A language model inside a Bitcoin transaction.](docs/art/horizon.svg)](https://sat0shi.fyi/)

<p align="center">
  <a href="https://sat0shi.fyi/"><strong>Ask SAT0SHI</strong></a> &nbsp; · &nbsp;
  <a href="https://sat0shi.fyi/#42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4">Replay on mainnet</a> &nbsp; · &nbsp;
  <a href="docs/protocol.md">Technical guide</a> &nbsp; · &nbsp;
  <a href="media/SAT0SHI.mp4">30-second film</a> &nbsp; · &nbsp;
  <a href="media/SAT0SHI.srt">Captions</a>
</p>

# SAT0SHI

SAT0SHI answers short questions about Bitcoin. Each Taproot reveal carries the question, a fixed program and a vocabulary. A Bitcoin node validating the script computes a sequence of word IDs. Anyone can replay the witness to read the answer without paying for a second transaction or waiting for a responder.

## Five words in block 980,565

**Introduce Yourself to the world.**

> I am SAT0SHI, an experimental Bitcoin question answering model. Bitcoin Script computes my words and a reader replays the result for display.

[View the inscription](https://ordinals.com/inscription/42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4i0) · [Funding](https://mempool.space/tx/ca67c0d63f8714ca732964800392cef2821f2aebf55a4b0b130b1f5b19e70cda) · [Reveal](https://mempool.space/tx/42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4) · [Block](https://mempool.space/block/000000000000000000000357adfdea46506e2ce8f8bc0b0c49055099cf711fca) · [Word IDs](bitcoin/receipt.json)

## Verify it on your machine

Clone once. Both checks run offline with Node.js 22.12+ and Python 3.9+. Neither needs a wallet, API key or package installation.

```sh
git clone https://github.com/Gh0stllm/Sat0shi.git
cd Sat0shi
node bitcoin/replay.mjs
python3 bitcoin/inclusion.py
```

| Check | What you can verify |
| --- | --- |
| [Replay](bitcoin/replay.mjs) | The saved reveal computes the question, answer and all 48 positions in the receipt. |
| [Inclusion](bitcoin/inclusion.py) | The transaction and its exact witness match commitments in the pinned header of block **980,565**. |
| [Tamper tests](bitcoin/test_inclusion.py) | Flip one program byte. The transaction ID stays the same, but the witness proof fails. |

The header is a trust assumption. Use your own fully validating Bitcoin node to establish the active chain and validate the spend. [Inspect the three Merkle branches →](docs/protocol.md#what-the-bitcoin-proof-checks)

## From question to answer

![Execution of the 32-byte mainnet prompt through a 50,000-parameter classifier and two 24-step decoding phases. The first three word IDs are 130, 349 and 323.](docs/art/execution.svg)

1. **Parse.** The composer pushes each ASCII byte into the script. The program folds case, splits words and sets binary features. The input limit is 14 words, 15 characters per word and 96 printable ASCII bytes.
2. **Classify.** The classifier has **50,000 parameters** across 499 input features, 100 score columns and their biases. Language rules and decoder tables are additional. The phrase “introduce yourself” activates an explicit introduction rule.
3. **Generate.** Two conditional transition tables produce the next word ID using `OP_PICK`. The script reduces 48 positions to one positive checksum. The reader captures the intermediate IDs and maps them to text.

[Follow the actual stack trace](docs/protocol.md#walk-the-first-sentence) · [Inspect the compiler](regtest/generate.py) · [Read the interpreter](mainnet-site/reader.mjs)

## What fits in the reveal

| Mainnet example | Measurement |
| --- | ---: |
| [Compiled program](regtest/generator.tapscript) | 88,971 bytes |
| Taproot leaf script including the cover, key and prompt | 94,266 bytes |
| [Full reveal](bitcoin/reveal.hex) | 94,467 bytes |
| Reveal weight | 94,749 WU |
| Funding + reveal | 154 + 23,688 vB |
| Combined fee at 1 sat/vB | 23,842 sats |

Each new question carries the program again. The interactive cover and the vocabulary sit in branches that Bitcoin Script skips. The executable classifier and decoder account for most of the program. [See the byte map and fee calculation →](docs/protocol.md#where-the-bytes-go)

## Reproducibility and answer quality

The [local Bitcoin Core runs](regtest/evidence/report.json) cover 43 questions. All **2,064** generated and padded positions matched the independent reference. Separately, **20 of 24** held-out responses passed the project’s [grading rubric](regtest/evidence/grades.json), including 16 of 20 Bitcoin questions and four refusals of unrelated requests.

SAT0SHI has a bounded vocabulary. It can reproduce training text and misunderstand paraphrases. A reproducible answer can still be wrong. [Read the misses and limitations](regtest/README.md#measurements).

## Explore the repository

**[SAT0SHI v18 research build](v18/README.md)** · A full hour of dual B300 tuning and a compact Script student. [All 2,365 local Bitcoin regtest pairs](v18/evidence/regtest.json) measured under 10 KB.

**[SAT0SHI v17 research build](v17/README.md)** · A B300-trained next-word model executed in Bitcoin Script. Both regtest nodes validated all 2,029 question pairs under 10 KB each. [Read the test results and limitations](v17/README.md#training-and-quality).

**[SAT0SHI v16 research build](v16/README.md)** · All 1,528 Bitcoin regtest pairs came in under 10 KB. [See the model, comparisons and limitations](v16/README.md#what-improved).

**[SAT0SHI v15 research build](v15/README.md)** · Prompt-bound Bitcoin Script, 392 regtest question pairs under 100 KB each and a reproducible training archive. [Compare the answers and limitations](v15/README.md#scaling-and-accuracy).

**[SAT0SHI v14 research build](v14/README.md)** · 32,768 routed classifiers share a Bitcoin-specific word decoder. [Read the regtest results](v14/evidence/summary.json) for the one-bit weight counts, size measurements and quality comparison.

**[SAT0SHI v13 research build](v13/README.md)** · 1,024 trained experts, 1,215 Bitcoin Core regtest spends and a [comparison with v12](v13/evidence/comparison.jsonl). The mainnet reader still uses v12.

| Path | Start here |
| --- | --- |
| [bitcoin/](bitcoin/) | Confirmed witness, receipt, [inclusion proof](bitcoin/inclusion.json) and offline checks |
| [regtest/](regtest/README.md) | [Model](regtest/model.json), [training](regtest/learn.py), [compiler](regtest/compile_script.py), native interpreter and isolated Bitcoin Core runs |
| [mainnet-site/](mainnet-site/README.md) | UniSat signing, recovery, Ordinals cover and the verified answer archive |
| [docs/](docs/protocol.md) | Wire format, classifier mathematics, word transitions, verification and [figure source](docs/figures.py) |
| [media/](media/) | [Film](media/SAT0SHI.mp4), [artwork](media/SAT0SHI-Cover.png) and [subtitles](media/SAT0SHI.srt) |

<details>
<summary><strong>Run the tests and rebuild the diagrams</strong></summary>

```sh
python3 bitcoin/test_inclusion.py
python3 docs/figures.py
cd mainnet-site
npm ci
npm run build
npm test
```

For wallet simulations with disposable keys, follow the [browser test instructions](mainnet-site/README.md). For a full local build, follow the [regtest reproduction steps](regtest/README.md#reproduction). The [native interpreter excerpt](regtest/core_subset.cpp) retains the [Bitcoin Core copyright and MIT notice](regtest/COPYING).

</details>

> [!IMPORTANT]
> **Mainnet submissions spend BTC and publish your question.** Keep secrets and personal information out of prompts. Review the fee and selected input in a dedicated BTC-only account. If a submission is interrupted, keep the signed reveal and use the same browser and domain for recovery.
