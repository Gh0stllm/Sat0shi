"""Compare the grouped reader with the original byte-at-a-time reader.

Run python3 -B test_reader.py after compiling core_subset.cpp as ./trace.
No node or blockchain access. The trace receives raw cells in place of
question byte pushes to exercise even malformed and empty cells.
"""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
import unittest
from unittest.mock import patch

from compile_script import LIMIT, N, emitter, packed
import reader


ORIGINAL = "9e6d5d5a9de7cc5b748150147f52a617d991b49bc1f5e565fee669cf3e68b5a1"


def compile_reader():
    code, op, _, num, pick, drop = emitter()
    reader.emit_reader(N, LIMIT, op, num, pick, drop)
    return bytes(code)


def cases():
    for length in range(98):
        yield (b"aB3eD90 " * 13)[:length]
        yield b" " * length
    for n in range(256):
        yield b"x" + bytes([n]) + b"Y"
    for n in (4, 5, 6, 9, 10, 11, 14, 15, 16):
        yield b"z" * n
        yield b"X" * n + b" " * (96 - n)
        yield b" " * (96 - n) + b"9" * n
    for n in (13, 14, 15):
        yield b" ".join([b"a"] * n)
        yield b" ".join([b"One"] * n).ljust(96, b"!")
    yield b"Hello...BitCoin--12345?  ;;"
    yield b" ".join([b"blocks"] * 13 + [b"today"])
    yield b"0123456789abcde"
    yield b"   allUPPER or lower?   "


def expectation(cells):
    """Return the exact sequence of altstack pops, or None if invalid."""
    if not 1 <= len(cells) <= LIMIT:
        return None
    if any(len(x) != 1 or not 32 <= x[0] <= 126 for x in cells):
        return None
    words = re.findall("[a-z0-9]+", b"".join(cells).decode("ascii").lower())
    if not 1 <= len(words) <= N or any(len(w) > 15 for w in words):
        return None
    return (0,) * (3 * (N - len(words))) + tuple(c for w in words for c in packed(w))


def suffix(chunks):
    # Require exactly the two internal scratch items. Invalid cases impose
    # no checks on emitted chunks, so bad bytes cannot fail only on a mismatch.
    code, op, _, num, _, _ = emitter()
    op(0x74, 0x52, 0x9d, 0x6d)
    for value in chunks or ():
        op(0x6c)
        num(value)
        op(0x88)
    op(0x51)
    return bytes(code)


def trace(program, inputs):
    with NamedTemporaryFile() as script:
        script.write(program)
        script.flush()
        data = "".join("- - " + " ".join(x.hex() or "-" for x in row) + "\n"
                       for row in inputs)
        result = subprocess.run([str(Path(__file__).with_name("trace").resolve()),
                                 script.name, "1"], capture_output=True,
                                input=data.encode(), timeout=10, check=True)
    return [tuple(map(int, row.split()[:2])) for row in result.stdout.splitlines()]


class ReaderTests(unittest.TestCase):
    def test_all_lengths(self):
        with patch.object(reader, "_groups", lambda limit: [1] * limit):
            old = compile_reader()
        self.assertEqual(sha256(old).hexdigest(), ORIGINAL)
        new = compile_reader()
        self.assertLess(len(new), len(old))
        buckets = defaultdict(list)
        samples = [[bytes([x]) for x in q] for q in cases()]
        samples.extend([[b"ab"], [b""], [b"foo", b" ", b"b"], [b"X", b""]])
        for items in samples:
            buckets[expectation(items)].append(items)
        for chunks, inputs in buckets.items():
            checks = suffix(chunks)
            before = trace(old + checks, inputs)
            after = trace(new + checks, inputs)
            self.assertEqual(len(before), len(inputs))
            self.assertEqual(before, after)
            for items, (ok, error) in zip(inputs, after):
                self.assertEqual(ok, int(chunks is not None), (items, error))
        print(f"{len(samples)} reader cases, {len(buckets[None])} rejected, "
              f"{len(old)} -> {len(new)} bytes")


if __name__ == "__main__":
    unittest.main()
