# SAT0SHI v18 training sources

The [dataset manifest](sources.json) pins file revisions, byte lengths and SHA-256 digests. These counts describe the verified source files and the filtered training pool. The optimization loop samples that pool with replacement. No raw datasets are included in this repository.

| Source | Raw rows | Eligible training rows | Sampling probability |
|---|---:|---:|---:|
| [NVIDIA OpenCodeInstruct](https://huggingface.co/datasets/nvidia/OpenCodeInstruct) | 5,000,000 | 300,000 | 34% |
| [Hugging Face SmolTalk, Smol-Magpie-Ultra](https://huggingface.co/datasets/HuggingFaceTB/smoltalk) | 409,537 | 180,000 | 36% |
| [SQuAD, Rajpurkar and coauthors](https://huggingface.co/datasets/rajpurkar/squad) | 87,599 | 80,000 | 21% |
| [Bitcoin Stack Exchange via HuggingFaceH4](https://huggingface.co/datasets/HuggingFaceH4/stack-exchange-preferences) | 9,306 | 6,096 | 8.5% |
| [İsmail Taşdelen, Bitcoin Script QA](https://huggingface.co/datasets/ismailtasdelen/bitcoin-script-qa) | 200 | 193 | 0.5% |

The source terms and attribution requirements remain with the linked dataset cards. OpenCodeInstruct uses [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). SQuAD and the Stack Exchange compilation list [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Individual Stack Exchange posts are credited in the original archive. The Script dataset lists MIT. Consult SmolTalk's component terms before redistribution. Qwen Team's [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B) snapshot is pinned in [teacher.json](teacher.json). The upstream model lists [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0).

The loader selects the first user and assistant exchange in each retained general chat, conditions SQuAD answers on the supplied passage, selects a preferred community answer for Bitcoin, and requires a reported average test score of at least 0.9 for code. No dataset programs or unit tests are executed. It excludes long examples and filters obvious contact, URL and key-like strings. This heuristic cannot guarantee removal of all personal information or eliminate inaccurate advice. Per-shard quotas can introduce source-order bias. Prompt hashes determine train/validation split and remove exact normalized question duplicates within each shard.

[Claude Fable through Orbio](../v17/README.md) supplied the earlier Bitcoin reference material and new alternative prompt wordings. The first new phrasing joins the teacher requests. The second is reserved for testing the compact student's routing and replies.
