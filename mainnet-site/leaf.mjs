// Pure construction of a v12 script for a Bitcoin Taproot output key.
// No signing or storage. The caller owns both the return address and change.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {brotliCompressSync,constants} from 'node:zlib';
const template=readFileSync('assets/cover.html','utf8');
const code=readFileSync('assets/program.bin');
const PIN = '397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57';

const bytes = (...a) => Buffer.from(a);
const hex = h => Buffer.from(h, 'hex');
const join = (...parts) => Buffer.concat(parts);
const sha = data => createHash('sha256').update(data).digest();
const le16 = n => bytes(n & 255, n >>> 8);
function check(ok, message) {
  if (!ok) throw new Error(message);
}

function push(data) {
  const n = data.length;
  check(n >= 1 && n <= 520, 'Invalid data push');
  const prefix = n < 76 ? bytes(n) : n <= 255 ? bytes(76, n) : join(bytes(77), le16(n));
  return join(prefix, data);
}

function prepare(question, code, html) {
  check(typeof question === 'string' && question.length <= 96 &&
    !/[^ -~]/.test(question) && /[A-Za-z]/.test(question), 'Invalid question');
  const words = question.match(/[a-zA-Z0-9]+/g);
  check(words.length <= 14 && words.every(w => w.length <= 15), 'Question exceeds word limit');
  check(Buffer.isBuffer(code) && code.length === 88971 && sha(code).toString('hex') === PIN, 'Unexpected program');
  check(Buffer.isBuffer(html) && html.length > 0 && html.length <= 32000, 'Invalid HTML cover');
  const q = Buffer.from(question, 'ascii');
  const compressed = brotliCompressSync(html, { params: { [constants.BROTLI_PARAM_QUALITY]: 9 } });
  check(compressed.length < 24000, 'Cover exceeds size limit');
  const metadata = join(q.length < 24 ? bytes(0x60 + q.length) : bytes(0x78, q.length), q);
  const chunks = [];
  for (let i = 0; i < compressed.length; i += 520) chunks.push(push(compressed.subarray(i, i + 520)));
  const envelope = join(bytes(0, 0x63), push(Buffer.from('ord')),
    push(bytes(1)), push(Buffer.from('text/html;charset=utf-8')),
    push(bytes(9)), push(Buffer.from('br')), push(bytes(5)), push(metadata),
    bytes(0), ...chunks, bytes(0x68));
  // The model reads literal ASCII bytes as one-byte stack items.
  const chars = Buffer.alloc(q.length * 2, 1);
  for (let i = 0; i < q.length; ++i) chars[2 * i + 1] = q[i];
  return pub => join(envelope, push(pub), hex('ad74009d0000'), chars, code);
}

export function body(q) {
  const esc=q.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#x27;");
  return template.replace('{{SEED}}',sha(q).toString("hex").slice(0,8).toUpperCase()).replace('{{QUESTION}}',()=>esc);
}
export function validate(q){
  if(typeof q!=='string'||q!==q.trim()||q.length>96||/[^ -~]/.test(q)||!/[a-z]/i.test(q))return false;
  const w=q.match(/[a-z0-9]+/gi);return w.length<=14&&w.every(x=>x.length<=15);
}

check(sha(template).toString('hex')==='2831a27845884e321a9355bc438b5617d1140429063536234aab3e1054ef9c98','Unexpected cover');
export function buildLeaf(q,outputKey) {
  check(validate(q) && typeof outputKey==='string' && /^[a-f0-9]{64}$/.test(outputKey),'Invalid question or address');
  return prepare(q,code,Buffer.from(body(q)))(hex(outputKey)).toString('hex');
}
