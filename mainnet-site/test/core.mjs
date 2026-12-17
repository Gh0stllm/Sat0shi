// Disposable test signer and isolated Bitcoin Core integration. Never publish
// this file with the web assets. No wallet, network peers or persistent keys.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {schnorr,secp256k1} from '@noble/curves/secp256k1.js';
import {bech32m} from '@scure/base';
import {createHash} from 'node:crypto';
import {outputKey,plan,finalize} from '../psbt.mjs';
import {replay} from '../reader.mjs';
import {withCore} from './engine.mjs';

const h=x=>createHash('sha256').update(x).digest();
const cat=(...xs)=>Buffer.concat(xs);
const hex=s=>Buffer.from(s,'hex');
const str=b=>Buffer.from(b).toString('hex');
const tag=(name,...xs)=>cat(h(name),h(name),...xs);
const money=v=>Math.round(v*100_000_000);

function field(v){
  if(v.length<253)return cat(Buffer.of(v.length),v);
  const n=Buffer.alloc(v.length<=65535?3:5);
  n[0]=n.length===3?253:254;n.writeUIntLE(v.length,1,n.length-1);
  return cat(n,v);
}
function parse(psbt){
  const data=hex(psbt);
  assert.equal(str(data.subarray(0,5)),'70736274ff');
  let pos=5;
  function read(n){assert(pos+n<=data.length);pos+=n;return data.subarray(pos-n,pos);}
  function val(){
    let n=read(1)[0];
    if(n===253)n=read(2).readUInt16LE();
    else if(n===254)n=read(4).readUInt32LE();
    else assert(n!==255);
    return read(n);
  }
  function map(){
    const entries=new Map();
    while(true){
      const key=str(val());
      if(!key)return entries;
      assert(!entries.has(key));entries.set(key,val());
    }
  }
  const unsigned=map().get('00');assert.equal(unsigned[4],1);
  assert.equal(unsigned[41],0);
  const input=map(),sigPos=pos-1;
  for(let i=0;i<unsigned[46];i++)assert.equal(map().size,0);
  assert.equal(pos,data.length);
  return {data,unsigned,input,sigPos};
}

export function mockSigner(){
  const {secretKey}=schnorr.keygen();
  const original=secp256k1.getPublicKey(secretKey,true);
  const publicKey=str(original);
  const n=secp256k1.Point.Fn.ORDER;
  const d=BigInt('0x'+str(secretKey));
  const tweak=BigInt('0x'+str(h(tag('TapTweak',original.slice(1)))));
  assert(tweak<n);
  const tweaked=hex((((original[0]===3?n-d:d)+tweak)%n).toString(16).padStart(64,'0'));
  secretKey.fill(0);
  const q=Buffer.from(schnorr.getPublicKey(tweaked));
  const encode=prefix=>bech32m.encode(prefix,[1,...bech32m.toWords(q)]);
  const address=encode('bc'),regtestAddress=encode('bcrt');
  assert.equal(str(q),outputKey(address,publicKey));
  let closed=false;
  function signPsbt(psbt,options){
    assert(!closed);
    if(options){
      assert.equal(options.autoFinalized,false);
      assert.equal(options.toSignInputs.length,1);
      const item=options.toSignInputs[0];
      assert.equal(item.index,0);assert.equal(item.publicKey,publicKey);
      assert.equal(item.useTweakedSigner,true);
    }
    const {data,unsigned:tx,input,sigPos}=parse(psbt);
    const prev=input.get('01'),tap=[...input.keys()].find(k=>k.startsWith('15'));
    assert.equal(prev.length,43);
    assert(tx.subarray(-36,-4).equals(q));
    let signingField=hex('13'),extension=Buffer.alloc(0);
    if(tap){
      const script=input.get(tap).subarray(0,-1);
      const leafHash=h(tag('TapLeaf',Buffer.of(192),field(script)));
      // UniSat 1.9 cannot discover a tweaked-only leaf using the original
      // untweaked key. Require the exact independently computed leaf hash.
      assert.equal(options.toSignInputs[0].tapLeafHashToSign,str(leafHash));
      assert.equal(input.has('17'),false);
      assert(script.includes(cat(Buffer.of(32),q,Buffer.of(173))));
      signingField=cat(hex('14'),q,leafHash);
      extension=cat(leafHash,hex('00ffffffff'));
    }else{
      assert.equal(options.toSignInputs[0].tapLeafHashToSign,undefined);
      assert(prev.subarray(11).equals(q));
      assert(input.get('17').equals(original.slice(1)));
    }
    // Independent digest from the wallet's PSBT, not plan.sighash.
    const digest=h(tag('TapSighash',hex('0000'),tx.subarray(0,4),tx.subarray(-4),
      h(tx.subarray(5,41)),h(prev.subarray(0,8)),h(prev.subarray(8)),h(tx.subarray(42,46)),
      h(tx.subarray(47,-4)),Buffer.of(tap?2:0,0,0,0,0),extension));
    const sig=schnorr.sign(digest,tweaked);
    assert(schnorr.verify(sig,digest,q));
    return str(cat(data.subarray(0,sigPos),field(signingField),field(sig),data.subarray(sigPos)));
  }
  return {address,publicKey,regtestAddress,signPsbt,destroy(){closed=true;tweaked.fill(0);}};
}

function mutate(psbt,offset){
  const changed=hex(psbt);changed[offset]^=1;return str(changed);
}
function checkPart(part,signer){
  if(part.leafHash){
    for(const wrong of [undefined,'ab'.repeat(32)]){
      const options=structuredClone(part.options);
      options.toSignInputs[0].tapLeafHashToSign=wrong;
      assert.throws(()=>signer.signPsbt(part.psbt,options));
    }
  }
  const signed=signer.signPsbt(part.psbt,part.options);
  const raw=finalize(part,signed);
  const {data,unsigned,input}=parse(signed);
  const sigKey=part.leafHash?'14'+outputKey(signer.address,signer.publicKey)+part.leafHash:'13';
  if(part.leafHash){
    // Existing local recovery records can contain the old redundant PSBT key.
    const original=parse(signed);
    const nums=hex([...input.keys()].find(k=>k.startsWith('15'))).subarray(2);
    const addKey=value=>str(cat(original.data.subarray(0,original.sigPos),
      field(Buffer.of(23)),field(value),original.data.subarray(original.sigPos)));
    assert.equal(finalize(part,addKey(nums)),raw);
    assert.throws(()=>finalize(part,addKey(Buffer.alloc(32))));
  }
  const sig=input.get(sigKey);
  assert(schnorr.verify(sig,hex(part.sighash),hex(outputKey(signer.address,signer.publicKey))));
  assert.equal(str(h(h(unsigned)).reverse()),part.id);
  for(const offset of [unsigned.byteOffset-data.byteOffset+47,input.get('01').byteOffset-data.byteOffset,sig.byteOffset-data.byteOffset]){
    assert.throws(()=>finalize(part,mutate(signed,offset)));
  }
  assert.throws(()=>finalize(part,part.psbt));
  assert.throws(()=>finalize(part,signed+'00'));
  if(part.leafHash){
    const script=input.get([...input.keys()].find(k=>k.startsWith('15')));
    assert.throws(()=>finalize(part,mutate(signed,script.byteOffset-data.byteOffset+10)));
  }
  return raw;
}

export async function testCore(){
  const {buildLeaf}=await import('../leaf.mjs');
  const signer=mockSigner();
  try {
    return await withCore(async rpc=>{
      const {address,publicKey,regtestAddress}=signer;
      const question='How do Bitcoin nodes verify transactions and secure the blockchain from double spending attacks?';
      const leafHex=buildLeaf(question,outputKey(address,publicKey));
      const blocks=await rpc('generatetoaddress',101,regtestAddress);
      const cb=(await rpc('getblock',blocks[0],2)).tx[0];
      const coin=cb.vout.find(o=>o.scriptPubKey.address===regtestAddress);
      const utxo={txid:cb.txid,vout:coin.n,sats:money(coin.value),confirmed:true,script:coin.scriptPubKey.hex};
      const args={address,publicKey,leafHex,utxo,rate:1};
      assert.throws(()=>plan({...args,address:regtestAddress}));
      assert.throws(()=>plan({...args,utxo:{...utxo,confirmed:false}}));
      assert.throws(()=>plan({...args,utxo:{...utxo,sats:546}}));
      assert.throws(()=>plan({...args,utxo:{...utxo,script:'5120'+'00'.repeat(32)}}));
      assert.throws(()=>plan({...args,leafHex:mutate(leafHex,hex(leafHex).length-1)}));
      const guard=hex(leafHex).indexOf(hex('20'+outputKey(address,publicKey)+'ad74009d0000'));
      assert(guard>0);assert.throws(()=>plan({...args,leafHex:mutate(leafHex,guard+1)}));
      const pair=plan(args);
      assert.equal(pair.commit.vbytes,154);assert.equal(pair.postage,546);
      assert.equal(pair.fee+pair.change+pair.postage,utxo.sats);
      const boundary=pair.fee+2*546;
      assert.equal(plan({...args,utxo:{...utxo,sats:boundary}}).change,546);
      assert.throws(()=>plan({...args,utxo:{...utxo,sats:boundary-1}}));
      const decimal=plan({...args,rate:1.25});
      for(const p of [decimal.commit,decimal.reveal])assert.equal(p.fee,Math.ceil(1.25*p.vbytes));
      // Collect and verify the reveal signature first.
      const raw=checkPart(pair.reveal,signer);
      const parent=checkPart(pair.commit,signer);
      const results=await rpc('testmempoolaccept',[parent,raw]);
      assert.equal(results.length,2);
      for(const [i,part] of [pair.commit,pair.reveal].entries()){
        const res=results[i];
        assert.equal(res.allowed,true,res['reject-reason']);
        assert.equal(res.vsize,part.vbytes);
        assert.equal(money(res.fees.base),part.fee);
        assert.equal(res.txid,part.id);
      }
      assert.equal(await rpc('sendrawtransaction',parent),pair.commit.id);
      assert.equal(await rpc('sendrawtransaction',raw),pair.reveal.id);
      const [tip]=await rpc('generatetoaddress',1,regtestAddress);
      const block=await rpc('getblock',tip,2);
      assert.equal(block.tx.length,3);
      const [,fund,answer]=block.tx;
      assert.equal(fund.hex,parent);assert.equal(answer.hex,raw);
      assert.equal(money(fund.vout[0].value),pair.postage+pair.reveal.fee);
      assert.equal(money(fund.vout[1].value),pair.change);
      assert.equal(money(answer.vout[0].value),pair.postage);
      assert.equal(fund.vout[1].scriptPubKey.address,regtestAddress);
      assert.equal(answer.vout[0].scriptPubKey.address,regtestAddress);
      assert.equal(answer.vin[0].txid,fund.txid);assert.equal(answer.vin[0].vout,0);
      assert(await rpc('verifychain',4,0));
      const result=await replay(answer.hex);
      assert.equal(result.id,answer.txid);assert.equal(result.question,question);
      assert.equal(result.inscription,answer.txid+'i0');
      assert.equal(result.tokens.flat().length,48);
      return {network:'regtest',core:(await rpc('getnetworkinfo')).subversion,
        height:block.height,txs:2,rate:pair.rate,fee:pair.fee,postage:pair.postage,
        change:pair.change,commitVbytes:fund.vsize,revealVbytes:answer.vsize,
        mempool:true,verifychain:true,replay:true,mutationsRejected:true,answer:result.answer};
    });
  }finally{signer.destroy();}
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)console.log(JSON.stringify(await testCore(),null,2));
