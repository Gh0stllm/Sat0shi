// Read-only candidate selection. A Bitcoin UTXO has no native asset flag.
// Intersect independent Esplora views with UniSat's available list and
// protocol balances. Never treat an unsupported response as an empty balance.
import { bech32m } from '@scure/base';
import { schnorr } from '@noble/curves/secp256k1.js';

const uni='https://open-api.unisat.io/v1/indexer';
const mem='https://mempool.space/api';
const blockstream='https://blockstream.info/api';
const integer=(n,min=0,max=Number.MAX_SAFE_INTEGER)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const digest=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x)&&!/^0+$/.test(x);
const key=r=>r.txid+':'+r.vout;
const fields=new Set(['confirmations','txid','vout','satoshi','scriptType','scriptPk','codeType',
  'address','height','idx','isOpInRBF','isSpent','isLowFee','inscriptionsCount','inscriptionsValidCount','inscriptions']);
function check(value) {
  if(!value)throw Error('Could not corroborate mainnet funding data. No input was selected.');
}
function p2tr(address) {
  check(typeof address==='string'&&/^bc1p[0-9a-z]{58}$/.test(address));
  const {prefix,words}=bech32m.decode(address);
  const bytes=bech32m.fromWords(words.slice(1));
  check(prefix==='bc'&&words[0]===1&&bytes.length===32&&bech32m.encode(prefix,words)===address);
  const x=Buffer.from(bytes).toString('hex');
  schnorr.utils.lift_x(BigInt('0x'+x));
  return '5120'+x;
}
function utxos(items) {
  check(Array.isArray(items));
  const byId=new Map();
  for(const r of items){
    check(digest(r?.txid)&&integer(r.vout,0,0xfffffffe)&&integer(r.value,0,2100000000000000)&&
      !byId.has(key(r))&&typeof r.status?.confirmed==='boolean');
    if(r.status.confirmed)check(digest(r.status.block_hash)&&integer(r.status.block_height,1)&&integer(r.status.block_time,1));
    byId.set(key(r),r);
  }
  return byId;
}
function sameBlock(a,b) {
  return a?.confirmed===true&&b?.confirmed===true&&a.block_height===b.block_height&&
    a.block_time===b.block_time&&a.block_hash===b.block_hash;
}
export async function funding(address,fetchFn=fetch){
  const script=p2tr(address);
  const signal=AbortSignal.timeout(16500);
  // Space requests instead of issuing one burst per wallet. If the service
  // cannot confirm a balance, that input must never reach the signing flow.
  let nextRead=0;
  async function pace(){
    const when=Math.max(Date.now(),nextRead);
    nextRead=when+420;
    if(when>Date.now())await new Promise(resolve=>setTimeout(resolve,when-Date.now()));
  }
  async function get(url,max=524288) {
    const read=()=>fetchFn(url,{signal,redirect:'error',cache:'no-store',credentials:'omit'});
    const isAssets=url.startsWith(uni+'/');
    if(isAssets)await pace();
    let res=await read();
    if(isAssets&&res.status===429){
      await res.body?.cancel();
      await new Promise(resolve=>setTimeout(resolve,1500));
      await pace();
      res=await read();
    }
    if(res.status!==200||!res.body){await res.body?.cancel();check(false);}
    const chunks=[];
    for await(const part of res.body){
      max-=part.byteLength;
      check(max>=0);
      chunks.push(part);
    }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  }
  async function index(path){
    const envelope=await get(uni+path);
    check(envelope?.code===0&&envelope.data!=null);
    return envelope.data;
  }
  const path='/address/'+address;
  const [available,first,second,prices,main,tip1,tip2]=await Promise.all([
    index(path+'/available-utxo-data'),get(mem+path+'/utxo'),get(blockstream+path+'/utxo'),
    get(mem+'/v1/fees/recommended',2048),index('/blockchain/info'),
    get(mem+'/blocks/tip/height',32),get(blockstream+'/blocks/tip/height',32)
  ]);
  const {minimumFee,halfHourFee}=prices;
  for(const rate of [minimumFee,halfHourFee]){
    check(typeof rate==='number'&&rate>=0.001&&rate<=10000&&Math.round(rate*1000)/1000===rate);
  }
  check(halfHourFee>=minimumFee&&main.chain==='main'&&digest(main.bestBlockHash)&&
    [main.blocks,tip1,tip2].every(h=>integer(h,709632,4194302))&&
    Math.max(main.blocks,tip1,tip2)-Math.min(main.blocks,tip1,tip2)<=1);
  const tip=Math.min(main.blocks,tip1,tip2);
  const one=utxos(first),two=utxos(second);
  check(available.cursor===0&&Array.isArray(available.utxo)&&available.total===available.utxo.length);
  const seen=new Set(),candidates=[];
  for(const r of available.utxo){
    check(digest(r?.txid)&&integer(r.vout,0,0xfffffffe)&&integer(r.satoshi,0,2100000000000000)&&
      !seen.has(key(r))&&r.address===address&&r.scriptType==='5120'&&r.codeType===9&&r.scriptPk===script&&
      integer(r.confirmations));
    seen.add(key(r));
    if(r.confirmations===0)continue;
    const a=one.get(key(r)),b=two.get(key(r));
    check(a&&b&&a.value===r.satoshi&&b.value===r.satoshi&&sameBlock(a.status,b.status)&&
      r.height===a.status.block_height&&integer(r.height,709632,tip)&&
      // The indexer's block count can point one past the current height.
      // Both explorers must still report this exact unspent outpoint and block.
      r.confirmations>=tip-r.height+1 &&
      r.confirmations<=Math.max(main.blocks,tip1,tip2)-r.height+1);
    if(r.satoshi<600||r.isSpent!==false||r.isOpInRBF!==false||r.isLowFee!==false||
      r.inscriptionsCount!==0||r.inscriptionsValidCount!==0||!Array.isArray(r.inscriptions)||
      r.inscriptions.length||Object.keys(r).some(f=>!fields.has(f)))continue;
    candidates.push(r);
  }
  // The composer accepts one input. Bound third-party lookups for a public
  // request and present only candidates whose full checks have completed.
  candidates.sort((a,b)=>b.satoshi-a.satoshi);
  const checked=await Promise.all(candidates.slice(0,4).map(async r=>{
    const suffix='/utxo/'+r.txid+'/'+r.vout+'/balance';
    const [runes,alkanes,tx]=await Promise.all([
      index('/runes'+suffix),index('/alkanes'+suffix),get(mem+'/tx/'+r.txid,2000000)
    ]);
    check(Array.isArray(runes)&&Array.isArray(alkanes));
    if(runes.length||alkanes.length)return null;
    const out=tx?.vout?.[r.vout];
    check(tx?.txid===r.txid&&Array.isArray(tx.vout)&&sameBlock(tx.status,one.get(key(r)).status)&&
      out?.scriptpubkey===script&&out.scriptpubkey_address===address&&out.scriptpubkey_type==='v1_p2tr'&&
      out.value===r.satoshi&&Array.isArray(tx.vin)&&tx.vin.length>0&&
      tx.vin.every(input=>typeof input.is_coinbase==='boolean'));
    if(tx.vin.some(input=>input.is_coinbase)&&(tx.vin.length!==1||tip-r.height+1<100))return null;
    return {txid:r.txid,vout:r.vout,sats:r.satoshi,confirmed:true,script,address};
  }));
  return {coins:checked.filter(Boolean),minimumFee,halfHourFee};
}
