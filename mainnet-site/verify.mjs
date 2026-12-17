// Read-only Bitcoin mainnet reader. Two Esplora views must agree, including
// the entire witness. This is independent provider agreement, not a full node.
import {createHash} from 'node:crypto';
import {existsSync,readFileSync} from 'node:fs';
import {brotliDecompressSync} from 'node:zlib';
import {replay} from './reader.mjs';

const providers = ['https://mempool.space/api', 'https://blockstream.info/api'];
const hash = s => createHash('sha256').update(s).digest('hex');
const hash64 = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);
const template = readFileSync(existsSync('assets/cover.html') ? 'assets/cover.html'
  : new URL('./assets/cover.html',import.meta.url), 'utf8');
if (hash(template) !== '2831a27845884e321a9355bc438b5617d1140429063536234aab3e1054ef9c98') {
  throw Error('Untrusted Bitcoin cover template');
}
const invalid = Symbol('nonconforming');
function expect(ok) { if (!ok) throw invalid; }
function available(ok) { if (!ok) throw Error('Mainnet evidence unavailable or inconsistent'); }

async function get(fetchFn, url, signal, max, missing = false) {
  const response = await fetchFn(url, {signal, redirect:'error', cache:'no-store'});
  if (missing && response.status === 404) {
    await response.body?.cancel();
    return null;
  }
  if (response.status !== 200 || !response.body) {
    await response.body?.cancel();
    available(false);
  }
  const reader = response.body.getReader();
  let bytes = 0;
  const chunks = [];
  for (;;) {
    const {done,value} = await reader.read();
    if (done) break;
    bytes += value.byteLength;
    if (bytes > max) {
      await reader.cancel();
      if (max === 230000) throw invalid;
      available(false);
    }
    chunks.push(value);
  }
  return Buffer.concat(chunks).toString('utf8').trim();
}

// replay() has already validated the exact single-input shape, script literal
// question, program hash and transaction ID. Check the actual skipped envelope
// separately. Render only the locally pinned template after a byte match.
function coverOf(raw, q) {
  const buf = Buffer.from(raw, 'hex');
  expect(buf[158] === 254 && buf.readBigUInt64LE(49) > 0n);
  const leaf = buf.subarray(163, 163 + buf.readUInt32LE(159));
  let i = 0;
  function push() {
    let n = leaf[i++];
    if (n === 76) { n=leaf[i++]; expect(n>=76); }
    else if (n === 77) { n=leaf.readUInt16LE(i); i+=2; expect(n>=256); }
    else expect(n>0 && n<76);
    expect(n<=520 && i+n<=leaf.length);
    const part = leaf.subarray(i, i+n); i+=n;
    return part;
  }
  const tag = x => expect(push().equals(Buffer.from([x])));
  expect(leaf[i++]===0 && leaf[i++]===99 && push().equals(Buffer.from('ord')));
  tag(1);
  const mime=push().toString();
  if (mime==='text/plain;charset=utf-8') {
    expect(leaf[i++]===0 && push().equals(Buffer.from(q)) && leaf[i++]===104);
    return null;
  }
  expect(mime==='text/html;charset=utf-8');
  tag(9); expect(push().equals(Buffer.from('br'))); tag(5);
  const meta=Buffer.concat([Buffer.from(q.length<24?[96+q.length]:[120,q.length]),Buffer.from(q)]);
  expect(push().equals(meta) && leaf[i++]===0);
  const chunks=[];
  while (leaf[i]!==104) {
    expect(chunks.length < 48);
    chunks.push(push());
  }
  const escaped=q.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#x27;");
  const html=template.replace('{{SEED}}',hash(q).slice(0,8).toUpperCase()).replace('{{QUESTION}}',()=>escaped);
  const compressed=Buffer.concat(chunks);
  const {buffer,engine}=brotliDecompressSync(compressed,{maxOutputLength:32000,info:true});
  expect(engine.bytesWritten===compressed.length && buffer.equals(Buffer.from(html)));
  return html;
}

export async function verify(id, fetchFn=fetch, allowTracking=false) {
  if (!hash64(id)) return null;
  const signal=AbortSignal.timeout(9500);
  const pair=(path,limit,missing)=>Promise.all(providers.map(origin=>get(fetchFn,origin+path,signal,limit,missing)));
  const path='/tx/'+id;
  const statuses=await pair(path+'/status',2048,true);
  if (statuses.every(x=>x===null)) return null;
  available(statuses.every(Boolean));
  const [a,b]=statuses.map(x=>JSON.parse(x));
  const pending=a?.confirmed===false && b?.confirmed===false;
  if (pending && !allowTracking) return null;
  if (!pending) {
  available(a?.confirmed===true && b?.confirmed===true);
  const {block_height:height,block_hash:block,block_time:created}=a;
  available(Number.isSafeInteger(height) && height>=709632 && hash64(block) && Number.isSafeInteger(created) && created>=1636860000 &&
    b.block_height===height && b.block_hash===block && b.block_time===created);
  }
  const {block_height:height,block_hash:block,block_time:created}=a;
  let raws;
  try { raws=await pair(path+'/hex',230000,pending); }
  catch(e) { if(e===invalid) return null; throw e; }
  if (raws.every(x=>x===null)) return null;
  available(raws.every(Boolean));
  const [raw,other]=raws.map(x=>x.toLowerCase());
  available(raw===other && /^[a-f0-9]+$/.test(raw) && raw.length%2===0);
  if (raw.length<177942 || raw.length>=230000) return null;
  let parsed,html;
  try {
    parsed=await replay(raw);
    expect(parsed.inscription===id+'i0' && parsed.id===id);
    html=coverOf(raw,parsed.question);
  } catch { return null; }
  // A matching public reveal can be listed before it has a canonical block.
  // Keep answers, inscription content and proof fields behind confirmation.
  if (pending) return {tracking:true,pending:{
    id,question:parsed.question,network:'mainnet',status:'pending',witnessVerified:true
  }};
  const hashes=await pair('/block-height/'+height,128);
  available(hashes.every(x=>x===block));
  const row={...parsed,network:'mainnet',verified:true,status:'confirmed',cover:html!==null,
    created,height,block,bytes:raw.length/2};
  return {row,raw,html};
}

// Missing txs can still return {spent:false} for /outspend/0.
// Only consult the outspend after seeing the actual two-output transaction.
export async function submissionState(parent,id,fetchFn=fetch){
  available(hash64(parent)&&hash64(id)&&parent!==id);
  const signal=AbortSignal.timeout(12500);
  const states=await Promise.all(providers.map(async origin=>{
    const path=origin+'/tx/'+parent;
    const tx=await get(fetchFn,path,signal,16384,true);
    if(tx===null){
      const child=await get(fetchFn,origin+'/tx/'+id,signal,300000,true);
      return child===null?'missing':'unknown';
    }
    const data=JSON.parse(tx);
    available(data?.txid===parent && data.vout?.length===2 && data.vin?.length===1);
    const spend=JSON.parse(await get(fetchFn,path+'/outspend/0',signal,2048));
    if(spend?.spent===false)return 'unspent';
    return spend?.spent===true&&spend.txid===id?'seen':'unknown';
  }));
  return states[0]===states[1]?states[0]:'unknown';
}
