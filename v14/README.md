# SAT0SHI v14 · binary classifiers in Bitcoin Script

**Regtest research build.** One transaction presents one question and one branch of a model committed by Taproot. Bitcoin Script checks the route, computes topic scores and generates word IDs. A reader replays the witness to display them. The transaction supplies no candidate answer. No AI service or responder participates in the spend.

[Measurements](evidence/summary.json) · [Replayed answer pairs](evidence/comparison.jsonl) · [Regtest receipts](evidence/receipts.tsv) · [v13](../v13/README.md)

## What the billion counts

| Component | Measurement |
| --- | ---: |
| Distinct binary classifier matrices | 32,768 |
| Topic rows per matrix | 99 |
| Learned signs per row | 336 |
| Fitted signs across the bank | 1,089,994,752 |
| Signs in one selected matrix | 33,264 |
| Packed sign file | 136,249,344 bytes |
| Signed integer centers, separate | 3,244,032 |
| Sum of all compiled leaf script lengths | 7,932,243,298 bytes |

A sign is one fitted coefficient, either +1 or −1. Only the classifier bank contributes to that billion. The shared v12 classifier, v13 corrections, language decoder, random feature groups, centers and routing predicates are excluded. The model still has the v12 Bitcoin vocabulary and word transition decoder. It has no transformer layers. A billion binary coefficients across many related classifiers says little about the knowledge or reasoning capacity of one reply.

The snapshot contains the source, seeds, hashes and test results. The model is reproducible locally. A test Taproot output commits to a tree. It does not store all 7.93 GB of scripts in Bitcoin. The transaction builder needs a copy of the selected script and its path. Recipients can recover an answer from a confirmed reveal without downloading the entire bank.

## How each branch learns

[Training](train14.py) uses the 91,602 synthetic feature vectors from v13. The first ten routing decisions are inherited. The trainer repeatedly splits the largest remaining bucket with a learned disjunction of word flags. This gives 48 paths of depth 14, 32,624 of depth 15 and 96 of depth 16. Each region has only one to four direct training vectors. To share evidence, each topic draws seven nearby examples in left-to-right leaf order and eight bootstrap examples from its full class. Tree order is a rough neighborhood measure. Resampling creates no new independent supervision.

The encoder builds 336 fixed random groups of 38 observed vocabulary features. It keeps groups with training activation frequencies between 27% and 66%. The binary feature for a group is the OR of its flags. For each region and topic, let c be the number of activations among its 15 samples, p the activation count across the entire corpus and D the corpus size. The fitted coefficient is +1 if cD > 15p, otherwise −1. The training run had zero ties. The center is the rounded signed dot product with the global mean feature vector. Every matrix had a distinct byte digest, although they share substantial training data and many signs. The seeded bootstrap and feature groups contribute to those differences. A second fit reproduced every artifact digest.

Claude Fable 5.2 via Orbio contributed design analysis and the alternate evaluation questions. Model fitting, compilation and all verification ran locally.

## What Bitcoin executes

1. The builder selects a candidate branch from the question. The funded output has a fixed 15-level Taproot tree over the ordered classifier leaves. Its 513-byte control block authenticates membership. The logical routing depth is separate from Taproot depth.
2. The witness contains two empty scratch items, printable ASCII characters, a disposable authorization signature, the selected script and its control block. The script parses up to 14 words and independently checks every routing decision. A correct membership proof for the wrong question path fails.
3. The [compiler](encode14.py) computes the 336 group flags once and caches their sum T. For each topic the direct score is the sum of signed flags minus its center. Let P contain the positions with positive signs. The score before centering is exactly twice the sum over P minus T. If the negative set is smaller, the compiler sums that set instead and negates the result. This skips at least half the per-row additions. Byte masks select short sequences of ordinary OP_PICK and OP_ADD instructions while compiling. Bitcoin never needs a custom opcode or external dictionary.
4. The signed centered score adds or subtracts two points for each absolute threshold reached at 8, 16, 24, 32, 48 and 64. The resulting adjustment is bounded by 12 points. The shared classifier, parent residual, disambiguation and word decoder then finish the answer. The [v12 compiler](../regtest/generate.py) tracks cache offsets through stack reordering. With the cache disabled it reproduces the original v12 program byte for byte.
5. A validating node checks script success. Word IDs are intermediate values. The reader decodes them by repeating the confirmed program. The Bitcoin protocol does not return text from execution.

## Evidence and limits

| Check | Observed |
| --- | ---: |
| Local instrumented interpreter, one representative per classifier | 32,768 scripts |
| Centered topic scores checked against direct integer products | 3,244,032 |
| Core 29 regtest transactions mined on node A and imported on node B | 1,215 in 83 blocks |
| Distinct v14 heads mined | 1,141 |
| Misdirected branches rejected, plus additional invalid controls | 1,024 + 23 |
| Fresh Core reimport and witness replay | 1,215 |
| Median raw test spend | 242,425 bytes |
| Median virtual size | 60,709 vB |
| Largest observed transaction | 257,068 WU |

The full-bank check uses the [standalone interpreter](stream.cpp) with an observation hook. It tests one training representative per route and checks the actual Script score for every class against NumPy. The Core sample covers all 1,024 v13 parent regions, the v12 probes, v13 development and final questions and three boundary inputs. Its fixtures spend synthetic coinbase outputs directly. No production funding transaction or Ordinals cover is included. Test IDs belong to a private regtest chain and will change on a fresh run.

Across 287 matched programs, compact execution code saved **28.967%** in total versus a direct v14 sign-by-sign encoding. Both produced identical word ID sequences. Median program lengths were 237,566 and 332,959 bytes respectively. The v13 median raw spend was 98,234 bytes. V14 costs considerably more space per answer despite its more efficient weight encoding.

| Expected-topic matches | v13 | v14 |
| --- | ---: | ---: |
| Original 99 | 68 | 67 |
| Alternate 99 | 60 | 60 |
| Alternate excluding training or prior feature-vector overlaps | 48/86 | 48/86 |

These are topic labels, not independent factual grades. Only four of 287 answer texts changed. V14 corrected a miner-tip question but selected the genesis hash for a Merkle tree question. The additional binary weights did not demonstrate an accuracy gain. Alternate questions were evaluated through the local interpreter only.

**Do not fund these scripts.** The v13 prompt-binding limitation remains. The reader checks a signed output digest against the witnessed prompt. Script cannot inspect that output. A same-route replacement prompt can pass consensus but fail the reader. A deployment also needs an authenticated model commitment and a reliable way to obtain the selected leaf. Mainnet, the public reader and real wallets were left unchanged.

## Reproduce

The recorded build used Python 3.9.6, NumPy 2.0.2, a C++20 compiler, Node 24 and Bitcoin Core 29 on Apple Silicon. Use a little-endian machine. On Linux install the OpenSSL development headers and link both C++ commands with -lcrypto. Run from this directory with a dedicated Python environment, assertions enabled and enough space for the generated model, temporary nodes and test blocks.

```sh
python3 -m pip install numpy==2.0.2
(cd ../regtest && npm ci --ignore-scripts && clang++ -std=c++20 -O2 core_subset.cpp -o trace)
(cd ../v13 && python3 -B training.py)
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B train14.py
clang++ -std=c++20 -O2 stream.cpp -o local-data/stream
python3 -B audit14.py
python3 -B compare14.py
python3 -B core14.py
python3 -B replay14.py
python3 -B report14.py
```

For an individual question, use `python3 -B core14.py "What does a Bitcoin wallet manage for its owner?"` after training. Each run creates fresh isolated nodes and a disposable signer, hashes the entire tree and mines locally. No Orbio key, GPU, real wallet or live node is required. The scripts write generated artifacts to ignored local-data/. Check local-data/results/ for the regenerated report.
