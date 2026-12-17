[← SAT0SHI](../README.md) · [Mainnet replay](https://sat0shi.fyi/#42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4) · [Raw transaction](../bitcoin/reveal.hex) · [Receipt](../bitcoin/receipt.json)

# Inside a SAT0SHI reveal

A SAT0SHI question uses a funding transaction and a reveal. The funding transaction commits to a Taproot script. The reveal spends output zero, making the prompt, classifier, decoder and display data available together. The signed inputs contain no proposed answer. Nodes executing the script derive the word IDs themselves.

This guide follows the [confirmed example](https://mempool.space/tx/42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4) at zero-based transaction index **2,654** in block **980,565**. All byte offsets below are zero-based. Ranges exclude their right endpoint.

[Encoding](#where-the-bytes-go) · [Classifier](#score-the-question) · [Decoder](#walk-the-first-sentence) · [Witness proof](#what-the-bitcoin-proof-checks) · [Reproduction](#rebuild-the-evidence)

## Where the bytes go

The 94,467-byte reveal has one input and one output. Its witness has three elements in order, a 64-byte signature, a 94,266-byte script and a 33-byte control block. The compact length fields and SegWit framing are separate. [BIP 341](https://bips.dev/341/) specifies how a verifier checks the script’s commitment to the spent output.

| Byte range in the reveal | Bytes | Contents |
| --- | ---: | --- |
| `[0, 92)` | 92 | Version, marker and flag, input and output |
| `[92, 158)` | 66 | Witness item count, signature length and signature |
| `[158, 163)` | 5 | CompactSize script length, `fe 3a 70 01 00` |
| `[163, 5,355)` | 5,192 | Ordinals envelope with prompt metadata and Brotli-compressed HTML |
| `[5,355, 5,394)` | 39 | X-only key push, signature check, stack-depth guard and two scratch cells |
| `[5,394, 5,458)` | 64 | 32 literal characters, each preceded by a one-byte push opcode |
| `[5,458, 94,429)` | 88,971 | Frozen v12 program |
| `[94,429, 94,463)` | 34 | Control block length and control block |
| `[94,463, 94,467)` | 4 | Lock time |

The [leaf builder](../mainnet-site/leaf.mjs) places the [Ordinals envelope](https://docs.ordinals.com/inscriptions.html) in an unexecuted `OP_FALSE OP_IF … OP_ENDIF` branch. The program separately carries zlib-compressed display labels in another skipped branch. The browser reads those labels. Bitcoin Script operates on integers.

The executable prefix looks like this, with the first three characters expanded.

```text
20 <32-byte key> ad    push key, OP_CHECKSIGVERIFY
74 00 9d               OP_DEPTH OP_0 OP_NUMEQUALVERIFY
00 00                  two scratch cells
01 49 01 6e 01 74 …    push "I", "n", "t", … as individual bytes
<88,971-byte program>
```

The guard requires an empty stack after signature verification. The sender cannot append a precomputed word sequence as extra stack arguments. The pinned [reader](../mainnet-site/reader.mjs) also checks that the prompt in metadata agrees with the executable character pushes.

![Program layout. The classifier uses 31,533 bytes, the dictionary 16,664, and the two transition tables with their walks use 22,529 bytes.](art/program.svg)

The chart groups the compiler’s [measured sections](../regtest/evidence/audit.json). Its top strip shows the serialized order. The lower bars compare each section with the largest one. The classifier alone accounts for about 35.4% of program bytes.

### Fee calculation

The stripped reveal is 94 bytes. Under [BIP 141](https://bips.dev/141/), its weight is three times the stripped size plus the complete size.

```text
Reveal weight      3 × 94 + 94,467        = 94,749 WU
Reveal vsize       ceil(94,749 / 4)        = 23,688 vB
Funding vsize                               154 vB
Total at 1 sat/vB  23,688 + 154            = 23,842 sats
```

The [funding transaction](https://mempool.space/tx/ca67c0d63f8714ca732964800392cef2821f2aebf55a4b0b130b1f5b19e70cda) put 24,234 sats in output zero. The reveal returned 546 sats to the inscription owner and paid the remaining 23,688 sats as its fee. Future prompts can change the cover length and the fee quote.

## Score the question

The parser accepts up to 14 words, each with at most 15 letters or digits. The [dictionary compiler](../regtest/compile_script.py) folds aliases and packs lookup keys. The [feature stage](../regtest/features.py) computes word flags and phrase conditions.

For binary features $x_i$, the [scoring stage](../regtest/scoring.py) evaluates 100 integer scores.

$$
s_j = b_j + \sum_{i=0}^{498} W_{ij}x_i
$$

The [model](../regtest/model.json) has 49,900 weight positions and 100 biases. Only 5,111 weights are nonzero. The compiler groups equal magnitudes and subtracts negative flags from positive flags. Short addition chains and shared partial sums implement constant scaling. The serialized program does not carry a dense floating-point matrix.

The first 99 columns compete for the topic. The last supplies a binary detail flag. A winning score below 1 or a lead below 5 selects the fallback topic. The generator applies further rules, including a dedicated introduction condition. For this exact question the words **introduce yourself** trigger that condition. The answer therefore illustrates both explicit routing and learned transitions.

## Walk the first sentence

The [training code](../regtest/learn.py) builds two conditional next-word tables from 184 training pairs. The first has 677 states and the second has 904. A state can have a default successor, a topic-specific successor and higher-priority cue overrides. A repeated word can have several IDs.

The compiler specializes the table for the selected topic and cues. State 1 starts each phase. Each step uses `OP_PICK` to look up the next state, `OP_DUP` to retain it for the next step and `OP_TOALTSTACK` to record the emitted ID. State 0 ends a phase and maps to itself for padding.

```text
phase 1   1 → 130 → 349 → 323 → 25 → 436 → 3 → 560 → 354 → 517 → 0 …
          I am SAT0SHI, an experimental Bitcoin question answering model.
phase 2   1 → 32 → 381 → 501 → 671 → 899 → 3 → 4 → 746 → 769 → 2 → 118 → 28 → 539 → 0 …
```

The two vocabularies differ. ID 3 means **Bitcoin** in phase one and **and** in phase two. The reader must decode each sequence with its own labels. This example has 9 and 13 nonzero positions, followed by 15 and 11 zeros respectively.

The [compiler](../regtest/generate.py) emits 24 steps per phase, including a mandatory end marker. The final reduction consumes all 48 IDs and leaves one positive integer. For this receipt the result is

$$
C = 1 + \sum_{i=0}^{47}(i+1)t_i = 159205.
$$

Different sequences can share a checksum. The replay tool compares every ID with the receipt. [BIP 342](https://bips.dev/342/) defines script success. A validating node does not publish the intermediate words through a Bitcoin RPC.

## What the Bitcoin proof checks

A TXID excludes witness bytes. A one-byte change to the program can leave the TXID unchanged. The WTXID includes the witness. The [negative test](../bitcoin/test_inclusion.py) flips a program byte and demonstrates that the TXID still matches while the witness commitment fails.

The [proof file](../bitcoin/inclusion.json) stores an 80-byte header, the coinbase transaction, the reveal index and three 12-level Merkle branches. The full block is unnecessary for routine verification.

| Branch | Starting value | Required match |
| --- | --- | --- |
| Reveal | Double SHA-256 of the stripped reveal | Header transaction root |
| Coinbase | Double SHA-256 of the stripped coinbase at index zero | Same header root |
| Witness | Double SHA-256 of the complete reveal | Witness root, then the commitment in the authenticated coinbase |

For the witness tree, the coinbase leaf is 32 zero bytes. At each level the low bit of the position determines which sibling goes first. An odd final node is duplicated. The verifier double-hashes the witness root concatenated with the 32-byte coinbase witness reserved value. It compares that digest with the highest-index matching `6a24aa21a9ed` coinbase output, following [BIP 141](https://bips.dev/141/).

Branch hashes use internal byte order. The following identifiers use explorer display order.

```text
Block   000000000000000000000357adfdea46506e2ce8f8bc0b0c49055099cf711fca
TXID    42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4
WTXID   755d5f3de3ea1bbf346d80f53dcc679659adf0ad7af49c060008b419d03269e1
```

**Scope.** The proof binds bytes to a pinned block header. It assumes the header belongs to the active chain. It does not check cumulative work, validate signatures, verify the funding output or establish that an answer is factually correct. Use a fully validating node for Bitcoin consensus checks.

## Rebuild the evidence

Run from the repository root. These checks use only the published data and standard libraries.

```sh
node bitcoin/replay.mjs
python3 bitcoin/inclusion.py
python3 bitcoin/test_inclusion.py
python3 docs/figures.py
```

To compare all three branches against your own Bitcoin Core node, use a node holding block 980,565. The commands below read the active block and write only a temporary local copy. Compare the reported block hash with the one above.

```sh
block=$(bitcoin-cli getblockhash 980565)
printf '%s\n' "$block"
raw=$(mktemp)
bitcoin-cli getblock "$block" 0 | python3 -c 'import sys; sys.stdout.buffer.write(bytes.fromhex(sys.stdin.read()))' > "$raw"
python3 bitcoin/inclusion.py --from-block "$raw"
```

To check compiler reproducibility without overwriting the checked-in artifacts, run this from the repository root.

```sh
cd regtest
python3 -B - <<'PY'
from pathlib import Path
from generate import build
import json
parts = {}
program = build(stats=parts)
assert program == Path('generator.tapscript').read_bytes()
assert program == Path('../mainnet-site/assets/program.bin').read_bytes()
assert parts == json.loads(Path('evidence/audit.json').read_text())['parts']
print(len(program), 'bytes, all sections matched')
PY
```

The [regtest guide](../regtest/README.md) covers the independent native interpreter, isolated peers, controls and grading. The [site guide](../mainnet-site/README.md) covers the signing and recovery flow.
