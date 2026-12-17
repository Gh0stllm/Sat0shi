// Node 22.12+ with no packages, wallet, network calls or signing operations.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {replay} from '../mainnet-site/reader.mjs';

const read = name => readFileSync(new URL(name,import.meta.url),'utf8');
const raw = read('reveal.hex').trim();
const receipt = JSON.parse(read('receipt.json'));
const reveal = '42974ff23368536ca369ba0adc81f6d1f7159a31fa832a84d246b4c7aecdbac4';
const funding = 'ca67c0d63f8714ca732964800392cef2821f2aebf55a4b0b130b1f5b19e70cda';
assert.equal(createHash('sha256').update(raw).digest('hex'),'85bd069c24c9b8cbe75dca191228ae527123e8de6e22f2f10ec666fef420aeb4');
assert.equal(raw.length,94467*2);
const result = await replay(raw);
assert.equal(result.id,reveal);
assert.equal(result.commit,funding);
assert.equal(result.inscription,reveal+'i0');
for(const key of ['question','answer','tokens','id','commit','inscription'])assert.deepEqual(result[key],receipt[key]);
console.log(result.question);
console.log(result.answer);
console.log('Replayed inscription',result.inscription);
