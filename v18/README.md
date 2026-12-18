# SAT0SHI v18 · GPU training and Bitcoin Script distillation

A two-GPU run fine-tuned the text component of [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) and distilled a small word model for Bitcoin Script. The two models have different jobs. The larger one answers prompts on a GPU. Bitcoin Core executes the compact student on **disconnected regtest**. No responder, live network transaction or mainnet funds were involved.

[Training and evaluation](evidence/training.json) · [Data sources](SOURCES.md) · [Student weights](student/decoder.json) · [Bitcoin results](evidence/regtest.json) · [Receipts](evidence/receipts.tsv) · [Answers and misses](evidence/answers.jsonl)

## What the hour accomplished

Two NVIDIA B300 SXM6 PC devices ran data-parallel training under PyTorch 2.8.0+cu129 for 3,600.105 seconds, including the first backward kernel warmup. The timer excludes model downloads, initial evaluation, validation pauses and distillation. Each of 15,929 updates combined 16 samples per GPU. The 1,891,262,272 parameters of the assembled text model include 9,437,184 trainable rank-16 LoRA parameters in the MLP projections. The pretrained weights stayed frozen.

| Measure | Result |
|---|---:|
| Verified raw rows in 59 files | 5,506,642 |
| Training rows after filtering and quotas | 566,289 |
| Draws with replacement | 509,728 |
| Distinct sampled row IDs | 312,198 |
| Nonpadding tokens including prompts, formatting and answers | 189,003,250 |
| Supervised answer tokens including end markers | 110,961,698 |

Distinct row IDs count shard and row position. The same text can occur in different shards. The fact-reading task includes the passage at inference time. Its score cannot establish factual recall without context.

## Checkpoint selection

A small fixed validation sample every ten minutes selected step 5,088 at about 20 minutes using the mean of five source losses. Both that checkpoint and the final checkpoint were saved. A second comparison used 1,000 held-out examples after excluding the checkpoint-selection rows. The small Bitcoin Script subset had no additional held-out rows available. Entries are mean answer-token negative log likelihood, lower is better. These numbers do not measure code execution, factual accuracy or safety.

| Held-out examples | Base | Selected | Full hour |
|---|---:|---:|---:|
| Coding, 384 | 0.4014 | 0.1785 | 0.1701 |
| General conversations, 384 | 1.2192 | 0.8486 | 0.8212 |
| Reading comprehension, 116 | 1.1662 | 0.2183 | 0.2136 |
| Bitcoin, 116 | 2.9600 | 2.5832 | 2.6642 |

[Training evidence](evidence/training.json) includes sample hashes and checkpoint fingerprints. The selected checkpoint had the best Bitcoin result in this comparison. The final checkpoint did better on the other three sources. Both adapters are kept locally. Neither the upstream 2B weights nor the training datasets are distributed here.

## From the GPU to Bitcoin Script

1. The two B300s split 518 prompts and generated 8,578 answer tokens with the selected adapter. Bitcoin prompts included public factual references from v17. A reference was also supplied for Kerala's capital after a wrong answer in an early run. New question variants came from Claude Fable via Orbio.
2. The format filter accepted 515 responses. A review caught issues such as Python range endpoints and the direction of heat transfer during evaporation. [35 explicit topic corrections](corrections.json) changed the labels for 71 rows. The [527-row student corpus](student/corpus.json) contains 444 exact matches to the selected teacher output, 71 reviewed rows, nine retained controls and three fallback rows. This is supervised sequence distillation with corrections.
3. CUDA fit the quantized autoregressive [v17 decoder](../v17/fit.py) on 7,045 next-word targets. The final model hash binds the [reviewed checkpoint](student/distill.json), model code, vocabulary cues and existing v17 pin. A local builder specializes each question into a committed Tapscript. The v17 binary bank routes Bitcoin subjects. Handwritten term rules select among 56 coding and 56 general topics. This is a limited 213-topic system including controls. It cannot reproduce unrestricted 2B generation or run arbitrary code.
4. Bitcoin Script verifies the prompt and route, evaluates remaining choices, and walks generated word states. The reader checks the canonical program and replays it to show the answer. External software is required to build and display a transaction. No separate answer transaction or inference service is needed. Bitcoin consensus validates the submitted program, while the reader checks which model it represents.

## Regtest results

Two walletless Bitcoin Core 29 nodes validated four blocks and 2,365 pairs. Every decoded answer matched local reference inference. Twelve negative controls were rejected. The byte counts cover both complete signed transactions and their witnesses. They exclude the reusable local compiler, full router bank, artwork and extra wallet inputs.

| Suite | Pairs | Median bytes | Maximum bytes |
|---|---:|---:|---:|
| Prior suite | 2,029 | 4,514 | 9,995 |
| New coding and general prompts | 336 | 1,950 | 4,013 |
| Combined | 2,365 | 4,021 | 9,995 |

All tested pairs were under 10,000 bytes. The largest leaves five bytes of headroom. There is no universal size guarantee. The median pair was 1,147 virtual bytes.

On the 99 earlier Bitcoin evaluation questions the intended topic was selected 90 times. For the third wording of each new subject, coding matched 51 of 56 and general knowledge matched 54 of 56. These are development results since routing checks were run during implementation. Topic matches are not answer grades. For example, the student can misidentify a request to append an item as a request for a list definition, and a generated answer incorrectly limits Python lambdas to one parameter. See the [complete comparison](evidence/answers.jsonl).

## Reproducing the student checks

From this folder, use Python 3.9 with NumPy 2.0.2, Node 24, clang++ and Bitcoin Core 29 binaries. Follow [v17 setup](../v17/README.md#reproduce) to build the trace reader and v15 bank first. The published student and the CPU reference decoder allow regtest checks without renting GPUs.

```sh
(cd ../v17 && python3 -B fit.py)
export SATOSHI_BIN=/path/to/bitcoin-29.0/bin
python3 -B core18.py "Who created Bitcoin?"
python3 -B core18.py
python3 -B verify18.py core
```

Receipts use disposable test keys and will differ on each run. Do not fund these fixtures.

## Training files

The run used the official Runpod PyTorch 2.8 image with CUDA 13.2 and the CUDA 12.9 assembler for Triton on the B300. The [launcher](start.sh) includes the preparation-directory and assembler fixes discovered during startup. It downloads the base model and 8.29 GB of pinned data and starts a timed two-GPU job. Running it on paid hardware incurs charges. The recorded run had all shards ready before the first update. Precompute them first to avoid dependence on network speed. Training is time-based and floating-point results can vary.

The adapter loader in [ask_teacher.py](ask_teacher.py) expects the recorded local adapter and the model snapshot from [fetch_model.py](fetch_model.py) on a CUDA host. The Mac stores the adapters only. For distillation generate local-data/requests.json using student_inputs.py in the prepared CPU checkout. Copy this file as requests.json and the v17 fit.py into the GPU job directory. After training run student.sh, then refit.py to apply the reviewed labels. The final files are in local-data/out/reviewed. The independent comparison uses eval.sh best and teacher_eval.py 1 final. The [verifier](verify18.py) checks local adapter hashes, finite tensors, sample agreement, training duration and token accounting.
