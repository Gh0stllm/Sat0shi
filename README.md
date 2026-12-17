# SAT0SHI by GH0ST

SAT0SHI is a small question-answering model for Bitcoin. A Taproot reveal carries the question, the executable model and its vocabulary. Bitcoin nodes running the script compute word IDs as they validate the spend. A reader replays the witness to display the answer.

[Ask SAT0SHI](https://sat0shi.fyi/) · [Replay the first example](https://sat0shi.fyi/#42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4) · [Watch the 30-second film](media/SAT0SHI.mp4) · [Captions](media/SAT0SHI.srt)

[<img src="media/SAT0SHI-Cover.png" width="420" alt="SAT0SHI by GH0ST, a Bitcoin language model">](media/SAT0SHI.mp4)

## Five words in Bitcoin block 980,565

**Introduce Yourself to the world.**

> I am SAT0SHI, an experimental Bitcoin question answering model. Bitcoin Script computes my words and a reader replays the result for display.

| Bitcoin mainnet record | Evidence |
| --- | --- |
| Funding | [ca67c0d6…19e70cda](https://mempool.space/tx/ca67c0d63f8714ca732964800392cef2821f2aebf55a4b0b130b1f5b19e70cda) |
| Reveal | [42974ff2…aecdbac4](https://mempool.space/tx/42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4) |
| Inscription | [View on Ordinals](https://ordinals.com/inscription/42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4i0) |
| Block | [980,565](https://mempool.space/block/000000000000000000000357adfdea46506e2ce8f8bc0b0c49055099cf711fca) |
| Reveal size | 94,467 bytes |
| Combined fee for this example | 23,842 sats at 1 sat/vB |

## Replay it offline

With Node.js 22.12 or newer, run this from the repository root. No wallet, package installation or BTC is required.

```sh
node bitcoin/replay.mjs
```

The [replay script](bitcoin/replay.mjs) checks the pinned [reveal](bitcoin/reveal.hex), recovers the question and word IDs, and compares them with the [receipt](bitcoin/receipt.json). This verifies deterministic playback. To independently verify block inclusion and transaction validity, use a fully validating Bitcoin node.

## How it works

1. **Encode the prompt.** The question can contain up to 14 words and 96 printable ASCII bytes. The program processes the original text in Bitcoin Script.
2. **Classify the question.** The classifier uses 499 × 100 weights and 100 biases, for 50,000 classifier parameters. Version 12 also includes language rules and two conditional next-word tables.
3. **Generate word IDs.** The script selects a topic and follows word transitions. It consumes the intermediate results and leaves a positive checksum. A checksum alone does not identify the answer.
4. **Read the words.** The [reader](mainnet-site/reader.mjs) checks the pinned program and runs the same computation against the transaction witness. Reading requires no second payment or answer publisher.

Each new question includes the program again. The model has a bounded vocabulary and can misunderstand questions. Answers can be wrong even when replay succeeds.

## Build and test

| Directory | What it contains |
| --- | --- |
| [bitcoin](bitcoin/) | Offline mainnet replay, transaction and expected answer |
| [mainnet-site](mainnet-site/) | [Site guide](mainnet-site/README.md), reader, UniSat composer and recovery tests |
| [regtest](regtest/) | [Compiler and training guide](regtest/README.md), model, native trace tool, isolated Bitcoin Core tests and development evidence |
| [media](media/) | Explainer video, artwork and subtitles |

To test the website logic with local fixtures, run the following commands.

```sh
cd mainnet-site
npm ci
npm run build
npm test
```

For an isolated Bitcoin Core test, follow the site guide with Bitcoin Core 29.0. The [native interpreter excerpt](regtest/core_subset.cpp) retains the [Bitcoin Core copyright and MIT notice](regtest/COPYING).

**Mainnet costs real BTC.** Broadcasting makes the question public. Keep secrets and personal information out of prompts. Check the fee and selected input in a dedicated BTC-only account. If a submission is interrupted, preserve the signed reveal and use the same browser and domain for recovery.
