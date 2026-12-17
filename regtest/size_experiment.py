"""Data-only experiment. No produced bytes are Script, witness or instructions.

Pack exactly the spelling map, ordered feature names, sparse integer classifier
and thresholds. Verify an inverse that never consults the model. Decoder cost,
ASCII parser, feature rules and all answer generation data are excluded.
This measured payload is neither a transaction size nor a theoretical bound.
"""
from hashlib import sha256
import json
import lzma
from os.path import commonprefix
from pathlib import Path
import struct

from compile_script import dictionary, read


FILTERS = [dict(id=lzma.FILTER_LZMA2, preset=6, lc=0, pb=0)]
HEADER = struct.Struct(">HHBHHbbbB")
SEED = 1 << 32


def occupancy(widths, ncols, data=None, rows=None):
    """Encode or decode the nonzero positions using integer ANS.

    For each row, estimate presence from remaining slots to fill and the
    column's frequency relative to the remaining columns. The decoder learns
    the frequencies as it goes. A fixed cap leaves mass for rare omissions.
    """
    history = [2] * ncols
    cells = []
    events = []
    state = int.from_bytes(data, "big") if data is not None else SEED
    for i in sorted(range(len(widths)), key=widths.__getitem__):
        present = {j for j, _ in rows[i]} if rows is not None else None
        left, total = widths[i], sum(history)
        for j, count in enumerate(history):
            if not left:
                break
            if left == ncols - j:
                hit = True
            else:
                yes = min(count * left, total - max(1, total // 8))
                hit = j in present if present is not None else state % total < yes
                freq, start = (yes, 0) if hit else (total - yes, yes)
                if present is not None:
                    events.append((freq, start, total))
                else:
                    q, r = divmod(state, total)
                    state = q * freq + r - start
            if hit:
                history[j] += 1
                left -= 1
                cells.append((i, j))
            total -= count
        assert left == 0
    # Stable sort by column. Within each column, prefer shorter rows first.
    cells.sort(key=lambda ij: ij[1])
    if rows is None:
        assert state == SEED
        return cells
    for freq, start, total in reversed(events):
        q, r = divmod(state, freq)
        state = q * total + r + start
    return cells, state.to_bytes((state.bit_length() + 7) // 8, "big")


def spellings(vocab, mapping):
    groups = []
    for word in vocab + sorted(set(mapping.values()) - set(vocab)):
        assert mapping[word] == word
        group = word
        for alias in sorted(a for a, w in mapping.items() if w == word and a != w):
            prefix = len(commonprefix([word, alias]))
            # One marker 17..32 stores how many characters to cut at the end.
            group += chr(17 + len(word) - prefix) + alias[prefix:]
        groups.append(group)
    return b"|".join(group.encode("ascii") for group in groups)


def parse_spellings(blob, nrows):
    words, mapping = [], {}
    for group in blob.decode("ascii").split("|"):
        parts = []
        for c in group:
            if 17 <= ord(c) <= 32:
                parts.append(parts[0][:len(parts[0]) - (ord(c) - 17)])
            elif parts:
                parts[-1] += c
            else:
                parts.append(c)
        words.append(parts[0])
        for spelling in parts:
            mapping[spelling] = parts[0]
    return words[:nrows], mapping


def encode(m):
    rows, bias = m["rows"], m["bias"]
    widths = bytes(map(len, rows))
    cells, positions = occupancy(widths, len(bias), rows=rows)
    table = [dict(row) for row in rows]
    weights = [table[i][j] for i, j in cells]
    assert all(4 <= abs(x) <= 127 for x in weights)
    body = (bytes((128 if x < 0 else 0) + abs(x) - 4 for x in weights)
            + widths + bytes(2 * abs(x) - (x < 0) for x in bias)
            + spellings(m["vocab"], m["mapping"]))
    packed = lzma.compress(body, format=lzma.FORMAT_RAW, filters=FILTERS)
    header = HEADER.pack(len(rows), len(bias), m["labels"], len(cells), len(positions),
                         m["margin"], m["floor"], m["fallback"], m["scale"])
    return header + positions + packed


def decode(blob):
    n, k, labels, count, size, margin, floor, fallback, scale = HEADER.unpack_from(blob)
    start = HEADER.size + size
    body = lzma.decompress(blob[start:], format=lzma.FORMAT_RAW, filters=FILTERS)
    widths = body[count:count+n]
    cells = occupancy(widths, k, data=blob[HEADER.size:start])
    assert len(cells) == count
    rows = [[] for _ in range(n)]
    for (i, j), x in zip(cells, body[:count]):
        rows[i].append([j, (-1 if x >= 128 else 1) * (4 + x % 128)])
    bias = [-(x // 2) - 1 if x % 2 else x // 2 for x in body[count+n:count+n+k]]
    vocab, mapping = parse_spellings(body[count+n+k:], n)
    return dict(rows=rows, bias=bias, vocab=vocab, mapping=mapping, labels=labels,
                margin=margin, floor=floor, fallback=fallback, scale=scale)


def main():
    model = read()
    data = {k: model[k] for k in ("vocab", "rows", "bias", "labels", "margin",
                                  "floor", "fallback", "scale")}
    data["mapping"] = dictionary(model)
    payload = encode(data)
    restored = decode(payload)
    if restored != data:
        raise ValueError("failed exact classifier and dictionary round trip")
    canonical = json.dumps(restored, separators=(",", ":"), sort_keys=True).encode()
    result = {
        "scope": "Data only. Excludes executable code, parsing, feature rules and answer generation.",
        "warning": "This is not an executable script, a transaction size or a size lower bound.",
        "spellings": len(data["mapping"]), "features": len(data["vocab"]),
        "parameters_including_zeros_and_bias": (1 + len(data["rows"])) * len(data["bias"]),
        "nonzero_matrix_entries": sum(map(len, data["rows"])),
        "canonical_sha256": sha256(canonical).hexdigest(),
        "exact_round_trip": True, "payload_bytes": len(payload),
        "payload_sha256": sha256(payload).hexdigest()
    }
    report = json.dumps(result, indent=2) + "\n"
    Path(__file__).with_suffix(".json").write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()
