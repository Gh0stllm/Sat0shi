"""Build or verify a SAT0SHI inclusion proof against a pinned Bitcoin header.

Python 3.9+. No network or third-party dependencies. All branch hashes use
internal byte order. Display hashes use the usual reversed order.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOCK = '000000000000000000000357adfdea46506e2ce8f8bc0b0c49055099cf711fca'
REVEAL = '42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4'
ZERO = bytes(32)
PREFIX = bytes.fromhex('6a24aa21a9ed')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def hash256(data):
    return sha256(sha256(data).digest()).digest()


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, size):
        start = self.pos
        self.pos += size
        require(self.pos <= len(self.data), 'truncated payload')
        return self.data[start:self.pos]

    def count(self):
        tag = self.take(1)[0]
        if tag < 253:
            return tag
        size, minimum = {253: (2, 253), 254: (4, 65536), 255: (8, 2**32)}[tag]
        value = int.from_bytes(self.take(size), 'little')
        require(minimum <= value <= len(self.data), 'invalid CompactSize')
        return value

    def vector(self):
        return self.take(self.count())

    def transaction(self):
        start = self.pos
        version = self.take(4)
        witness = self.data[self.pos:self.pos + 2] == b'\x00\x01'
        if witness:
            self.take(2)
        body = self.pos
        inputs = [(self.take(36), self.vector(), self.take(4)) for _ in range(self.count())]
        outputs = [(self.take(8), self.vector()) for _ in range(self.count())]
        require(inputs and outputs, 'empty inputs or outputs')
        core = self.data[body:self.pos]
        stacks = [[self.vector() for _ in range(self.count())] for _ in inputs] if witness else []
        lock = self.take(4)
        raw = self.data[start:self.pos]
        stripped = version + core + lock
        return dict(raw=raw, txid=hash256(stripped), wtxid=hash256(raw),
                    base=len(stripped), inputs=inputs, outputs=outputs, stacks=stacks)


def parse(raw):
    reader = Reader(raw)
    tx = reader.transaction()
    require(reader.pos == len(raw), 'trailing bytes')
    return tx


def branch(layer, index):
    path = []
    while len(layer) > 1:
        if len(layer) % 2:
            layer = layer + [layer[-1]]
        path.append(layer[index ^ 1].hex())
        layer = [hash256(a + b) for a, b in zip(layer[::2], layer[1::2])]
        index //= 2
    return path


def root(leaf, path, index):
    require(type(index) is int and index >= 0 and 0 < len(path) <= 32, 'invalid branch')
    for sibling in path:
        other = bytes.fromhex(sibling)
        require(len(other) == 32, 'invalid sibling')
        leaf = hash256(other + leaf if index & 1 else leaf + other)
        index //= 2
    require(index == 0, 'invalid index')
    return leaf


def build(block, raw):
    reader = Reader(block)
    header = reader.take(80)
    require(hash256(header)[::-1].hex() == BLOCK, 'wrong source block')
    txs = [reader.transaction() for _ in range(reader.count())]
    require(reader.pos == len(block), 'trailing block data')
    hits = [i for i, tx in enumerate(txs) if tx['raw'] == raw]
    require(len(hits) == 1 and hits[0] > 0, 'reveal missing or duplicated')
    index = hits[0]
    ids = [tx['txid'] for tx in txs]
    witnesses = [ZERO] + [tx['wtxid'] for tx in txs[1:]]
    return dict(header=header.hex(), index=index, coinbase=txs[0]['raw'].hex(),
                coinbase_path=branch(ids, 0), reveal_path=branch(ids, index),
                witness_path=branch(witnesses, index))


def verify(proof, raw):
    header = bytes.fromhex(proof['header'])
    require(len(header) == 80 and hash256(header)[::-1].hex() == BLOCK, 'wrong block header')
    tx = parse(raw)
    require(tx['txid'][::-1].hex() == REVEAL, 'wrong reveal txid')
    index = proof['index']
    require(index > 0, 'coinbase cannot be the reveal')
    paths = [proof[k] for k in ('coinbase_path', 'reveal_path', 'witness_path')]
    require(len(set(map(len, paths))) == 1, 'inconsistent branch depth')
    require(root(tx['txid'], paths[1], index) == header[36:68], 'reveal branch failed')
    cb = parse(bytes.fromhex(proof['coinbase']))
    require(len(cb['inputs']) == 1 and cb['inputs'][0][0] == ZERO + b'\xff'*4, 'wrong coinbase input')
    require(root(cb['txid'], paths[0], 0) == header[36:68], 'coinbase branch failed')
    require(len(cb['stacks']) == 1 and len(cb['stacks'][0]) == 1, 'wrong coinbase witness')
    reserved = cb['stacks'][0][0]
    require(len(reserved) == 32, 'wrong reserved value')
    # BIP 141 uses the highest matching output index.
    commitments = [s[6:38] for _, s in cb['outputs'] if len(s) >= 38 and s.startswith(PREFIX)]
    witness_root = root(tx['wtxid'], paths[2], index)
    require(commitments and hash256(witness_root + reserved) == commitments[-1],
            'witness commitment failed')
    return tx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-block', type=Path, help='compare against a local raw block in binary format')
    args = parser.parse_args()
    raw = bytes.fromhex((HERE/'reveal.hex').read_text())
    proof = json.loads((HERE/'inclusion.json').read_text())
    tx = verify(proof, raw)
    if args.from_block:
        require(build(args.from_block.read_bytes(), raw) == proof, 'proof differs from block')
    weight = 3 * tx['base'] + len(raw)
    print('Block   ', BLOCK)
    print('TXID    ', tx['txid'][::-1].hex())
    print('WTXID   ', tx['wtxid'][::-1].hex())
    print('Position', proof['index'], '(zero-based)')
    print('Weight  ', weight, 'WU /', (weight+3)//4, 'vB')
    print('Verified transaction and witness inclusion against the pinned header.')


if __name__ == '__main__':
    main()
