// Browser-only BIP86 / BIP371 transaction planning. No network or secret key access.
// The caller must confirm the UTXO, its amount, ownership and lack of inscriptions.
import { schnorr } from '@noble/curves/secp256k1.js';
import { sha256 as H } from '@noble/hashes/sha2.js';
import { bech32m } from '@scure/base';

function check(valid,message='The wallet returned an unexpected transaction or signature.') {
  if (!valid) throw new Error(message);
}
const b=(...values)=>Uint8Array.of(...values);
const text=s=>new TextEncoder().encode(s);
const same=(a,c)=>a?.length===c.length && c.every((n,i)=>a[i]===n);
const str=data=>Array.from(data,n=>n.toString(16).padStart(2,'0')).join('');
function hex(s,max=240000) {
  check(typeof s==='string' && s.length>0 && s.length<=max && !(s.length%2) && /^[a-f0-9]+$/i.test(s));
  const a=new Uint8Array(s.length/2);
  for(let i=0;i<a.length;i++)a[i]=parseInt(s.slice(i*2,i*2+2),16);
  return a;
}
function cat(...parts) {
  const data=new Uint8Array(parts.reduce((n,p)=>n+p.length,0));
  let pos=0;
  for(const p of parts){data.set(p,pos);pos+=p.length;}
  return data;
}
function le(n,size=4) {
  check(Number.isSafeInteger(n) && n>=0 && n<256**size);
  const a=new Uint8Array(size);
  for(let i=0;i<size;i++){a[i]=n%256;n=Math.floor(n/256);}
  return a;
}
const vector=x=>cat(x.length<253?b(x.length):x.length<=65535?cat(b(253),le(x.length,2)):cat(b(254),le(x.length)),x);
const kv=(k,v)=>cat(vector(k),vector(v));
const output=(sats,script)=>cat(le(sats,8),vector(script));
const p2tr=x=>cat(b(81,32),x);
const tag=(name,...parts)=>{const h=H(text(name));return H(cat(h,h,...parts));};
const nums=hex('50929b74c1a04954b78b4b6035e97a5e078a5a0f28ec96d547bfee9ace803ac0');
const pin='397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57';
const magic=hex('70736274ff');
const sequence=hex('fdffffff');
const postage=546;
const maxSats=2100000000000000;
const parts=new WeakMap();

function tweak(x,root=b()) {
  const key=schnorr.utils.lift_x(BigInt('0x'+str(x)));
  const n=BigInt('0x'+str(tag('TapTweak',x,root)));
  check(n<schnorr.Point.Fn.ORDER,'Invalid Taproot tweak.');
  const point=n===0n?key:key.add(schnorr.Point.BASE.multiply(n));
  check(!point.equals(schnorr.Point.ZERO),'Invalid output point.');
  return point.toBytes(true);
}

export function outputKey(address,publicKey) {
  check(typeof publicKey==='string' && /^(02|03)[a-f0-9]{64}$/i.test(publicKey),'A compressed Bitcoin public key is required.');
  const q=tweak(hex(publicKey).subarray(1)).subarray(1);
  check(address===bech32m.encode('bc',[1,...bech32m.toWords(q)]),'Select a matching single-key Bitcoin mainnet Taproot account.');
  return str(q);
}

// Require the author key precisely after the skipped, canonical inscription.
// A substring match could accidentally find a different key in the cover.
function checkLeaf(leaf,q) {
  const end=leaf.length-88971;
  check(end>0 && str(H(leaf.subarray(end)))===pin,'Unrecognized SAT0SHI program.');
  let i=0;
  function push() {
    let n=leaf[i++];
    if(n===76){n=leaf[i++];check(n>=76);}
    else if(n===77){n=leaf[i++]+256*leaf[i++];check(n>=256);}
    else check(n>0 && n<76);
    check(n<=520 && i+n<=end);i+=n;return leaf.subarray(i-n,i);
  }
  check(leaf[i++]===0 && leaf[i++]===99 && same(push(),text('ord')) && same(push(),b(1)));
  const mime=push();
  let question;
  if(same(mime,text('text/html;charset=utf-8'))){
    check(same(push(),b(9)) && same(push(),text('br')) && same(push(),b(5)));
    const meta=push(), offset=meta[0]===120?2:1;
    question=meta.subarray(offset);
    check(question.length<24?offset===1&&meta[0]===96+question.length:offset===2&&meta[1]===question.length);
    check(leaf[i++]===0);
    let bytes=0, chunks=0;
    while(leaf[i]!==104){bytes+=push().length;check(++chunks<=48);}
    check(bytes>0 && bytes<24000);
  } else {
    check(same(mime,text('text/plain;charset=utf-8')) && leaf[i++]===0);
    question=push();
  }
  check(leaf[i++]===104 && same(push(),q),'The reveal signer differs from your Bitcoin address.');
  check(same(leaf.subarray(i,i+6),hex('ad74009d0000')));i+=6;
  check(question.length>0 && question.length<=96);
  for(const c of question)check(c>=32 && c<=126 && leaf[i++]===1 && leaf[i++]===c);
  const words=String.fromCharCode(...question).match(/[a-z0-9]+/gi);
  check(i===end && words?.length>0 && words.length<=14 && words.every(w=>w.length<=15));
  return String.fromCharCode(...question);
}

function makePart({prev,index,value,script,outputs,internal,q,publicKey,leaf,leafHash,control,expectedFee}) {
  const outpoint=cat(hex(prev).reverse(),le(index));
  const outs=cat(...outputs.map(o=>output(o.sats,o.script)));
  const unsigned=cat(le(2),b(1),outpoint,b(0),sequence,b(outputs.length),outs,le(0));
  const fee=value-outputs.reduce((n,o)=>n+o.sats,0);
  const weight=4*unsigned.length+68+(leaf?vector(leaf).length+vector(control).length:0);
  const vbytes=Math.ceil(weight/4);
  check(weight<=400000 && fee===expectedFee && fee>0,'Fee or transaction size changed.');
  const utxo=output(value,script);
  const digest=tag('TapSighash',b(0,0),le(2),le(0),H(outpoint),H(le(value,8)),H(vector(script)),
    H(sequence),H(outs),b(leaf?2:0),le(0),leaf?cat(leafHash,hex('00ffffffff')):b());
  // UniSat identifies a BIP86 input by its internal key. Our reveal instead
  // spends the one Tapscript in its control block and signs with the wallet's
  // tweaked key Q. Pin that exact leaf for the wallet's script/key checks.
  const input=cat(kv(b(1),utxo),leaf
    ?kv(cat(b(21),control),cat(leaf,b(192)))
    :kv(b(23),internal));
  const psbt=cat(magic,kv(b(0),unsigned),b(0),input,new Uint8Array(outputs.length+1));
  const signingInput={index:0,publicKey,disableTweakSigner:false,useTweakedSigner:true};
  if(leaf)signingInput.tapLeafHashToSign=str(leafHash);
  const options={autoFinalized:false,toSignInputs:[signingInput]};
  const item=Object.freeze({id:str(H(H(unsigned)).reverse()),psbt:str(psbt),fee,weight,vbytes,options,
    sighash:str(digest),...(leaf?{leafHash:str(leafHash)}:{})});
  parts.set(item,{unsigned,psbt,digest,q,leaf,control,leafHash,outputCount:outputs.length});
  return item;
}

export function plan({address,publicKey,utxo,rate,leafHex,question}) {
  const q=hex(outputKey(address,publicKey)),dest=p2tr(q);
  check(utxo && typeof utxo.txid==='string' && /^[0-9a-f]{64}$/i.test(utxo.txid) &&
    !/^0+$/.test(utxo.txid) && Number.isInteger(utxo.vout) && utxo.vout>=0 && utxo.vout<0xffffffff &&
    Number.isSafeInteger(utxo.sats) && utxo.sats>0 && utxo.sats<=maxSats,'Select one confirmed Bitcoin input.');
  for(const confirmed of [utxo.confirmed,utxo.status?.confirmed])check(confirmed===undefined || confirmed===true,'Funding is unconfirmed.');
  if(utxo.address!==undefined)check(utxo.address===address,'Funding address mismatch.');
  for(const s of [utxo.script,utxo.scriptpubkey,utxo.scriptPubKey])if(s!==undefined)check(s===str(dest),'Funding script mismatch.');
  check(typeof rate==='number' && Number.isFinite(rate) && rate>0 && Number.isSafeInteger(Math.round(rate*1000)) &&
    Math.round(rate*1000)/1000===rate,'Use a positive fee rate with up to three decimal places.');
  const cost=v=>Number((BigInt(v)*BigInt(Math.round(rate*1000))+999n)/1000n);
  const leaf=hex(leafHex,230000), original=checkLeaf(leaf,q);
  check(question===undefined||question===original,'The transaction changed your question.');
  const leafHash=tag('TapLeaf',b(192),vector(leaf));
  const point=tweak(nums,leafHash);
  const control=cat(b(192|(point[0]&1)),nums);
  const funding=p2tr(point.subarray(1));
  const commitFee=cost(154),revealFee=cost(Math.ceil((4*94+68+vector(leaf).length+vector(control).length)/4));
  const required=postage+revealFee,fee=commitFee+revealFee;
  const change=utxo.sats-required-commitFee;
  check(Number.isSafeInteger(change) && change>=546,'Select a larger confirmed input to keep at least 546 sats in change.');
  const commit=makePart({prev:utxo.txid,index:utxo.vout,value:utxo.sats,script:dest,
    outputs:[{sats:required,script:funding},{sats:change,script:dest}],internal:hex(publicKey).subarray(1),
    q,publicKey,expectedFee:commitFee});
  const reveal=makePart({prev:commit.id,index:0,value:required,script:funding,outputs:[{sats:postage,script:dest}],
    internal:nums,q,publicKey,leaf,leafHash,control,expectedFee:revealFee});
  return Object.freeze({commit,reveal,postage,change,fee,rate,address});
}

// Decode a canonical PSBT v0. Only a single matching signature may be added.
// Any extra final witness, unsigned mutation, unexpected key or duplicate fails.
function maps(data,count) {
  check(same(data.subarray(0,5),magic));
  let pos=5;
  function take(n) {
    check(n>=0 && pos+n<=data.length);pos+=n;return data.subarray(pos-n,pos);
  }
  function field() {
    let n=take(1)[0];
    if(n===253 || n===254){
      const large=n===254;
      n=take(large?4:2).reduceRight((a,v)=>a*256+v,0);
      check(n>=(large?65536:253));
    }else check(n!==255);
    return take(n);
  }
  const result=[];
  for(let i=0;i<count;i++){
    const m=new Map();
    for(;;){
      const k=field();if(!k.length)break;
      check(k.length<=65 && m.size<6);
      const key=str(k);check(!m.has(key));m.set(key,field());
    }
    result.push(m);
  }
  check(pos===data.length);
  return result;
}
export function finalize(part,signedPsbtHex) {
  const state=parts.get(part);
  check(state,'Rebuild the original plan before checking a saved signature.');
  const {unsigned,psbt,q,digest,leaf,control,leafHash,outputCount}=state;
  const expected=maps(psbt,outputCount+2);
  const signed=maps(hex(signedPsbtHex),outputCount+2);
  const key=leaf?'14'+str(q)+str(leafHash):'13';
  const sig=signed[1].get(key);
  check(sig?.length===64,'The wallet must return an unfinalized Taproot signature with default sighash.');
  signed[1].delete(key);
  // Earlier saved reveals also carried the optional PSBT_IN_TAP_INTERNAL_KEY.
  // Accept only the exact fixed key already in the checked control block.
  if(leaf && signed[1].has('17')){
    check(same(signed[1].get('17'),nums)&&same(control.subarray(1),nums));
    signed[1].delete('17');
  }
  for(let i=0;i<expected.length;i++) {
    check(signed[i].size===expected[i].size);
    for(const [k,v] of expected[i])check(same(signed[i].get(k),v));
  }
  check(schnorr.verify(sig,digest,q),'Invalid signature for this exact transaction.');
  const witness=leaf?cat(b(3),vector(sig),vector(leaf),vector(control)):cat(b(1),vector(sig));
  const raw=cat(unsigned.subarray(0,4),b(0,1),unsigned.subarray(4,-4),witness,unsigned.subarray(-4));
  check(unsigned.length*3+raw.length===part.weight);
  return str(raw);
}
