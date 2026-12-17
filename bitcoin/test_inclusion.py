"""Offline negative controls for the published Bitcoin witness."""
from copy import deepcopy
import json
import unittest

from inclusion import HERE, build, parse, verify


def flip(hex_text):
    return bytes([int(hex_text[:2], 16) ^ 1]).hex() + hex_text[2:]


class InclusionTests(unittest.TestCase):
    def setUp(self):
        self.raw = bytes.fromhex((HERE/'reveal.hex').read_text())
        self.proof = json.loads((HERE/'inclusion.json').read_text())

    def test_receipt(self):
        receipt = json.loads((HERE/'receipt.json').read_text())
        tx = verify(self.proof, self.raw)
        self.assertEqual(tx['txid'][::-1].hex(), receipt['id'])
        self.assertEqual(tx['inputs'][0][0], bytes.fromhex(receipt['commit'])[::-1]+bytes(4))
        self.assertEqual(len(tx['raw']), receipt['bytes'])
        self.assertEqual(tx['base'], 94)
        self.assertEqual(list(map(len, tx['stacks'][0])), [64, 94266, 33])
        self.assertEqual(int.from_bytes(tx['outputs'][0][0], 'little'), 546)
        program = (HERE.parent/'mainnet-site/assets/program.bin').read_bytes()
        self.assertTrue(tx['stacks'][0][1].endswith(program))
        self.assertEqual(program, (HERE.parent/'regtest/generator.tapscript').read_bytes())
        self.assertEqual(sum((i+1)*n for i,n in enumerate(sum(receipt['tokens'], [])))+1, 159205)

    def test_witness_only_mutation(self):
        # Flip a byte inside the generator, preserving every non-witness field.
        original = parse(self.raw)
        changed = bytearray(self.raw)
        changed[-100] ^= 1
        modified = parse(bytes(changed))
        self.assertEqual(original['txid'], modified['txid'])
        self.assertNotEqual(original['wtxid'], modified['wtxid'])
        with self.assertRaisesRegex(ValueError, 'witness commitment failed'):
            verify(self.proof, bytes(changed))

    def test_paths_and_position(self):
        for name in ('reveal_path', 'witness_path', 'coinbase_path'):
            with self.subTest(name=name):
                p = deepcopy(self.proof)
                p[name][0] = flip(p[name][0])
                with self.assertRaises(ValueError):
                    verify(p, self.raw)
        with self.assertRaises(ValueError):
            verify(dict(self.proof, index=self.proof['index'] ^ 1), self.raw)

    def test_header_and_coinbase(self):
        for name in ('header', 'coinbase'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify({**self.proof, name:flip(self.proof[name])}, self.raw)
        with self.assertRaises(ValueError):
            build(bytes(80), self.raw)

    def test_truncated_and_extra_data(self):
        for raw in (self.raw[:-1], self.raw + bytes(1)):
            with self.assertRaises(ValueError):
                verify(self.proof, raw)


if __name__ == '__main__':
    unittest.main()
