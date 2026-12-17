// Offline service contract test. Provider responses are simulated, never live.
import assert from 'node:assert/strict';
import {handle} from '../functions/sat.mjs';
import {mockSigner} from './core.mjs';
import {plan,finalize,outputKey} from '../psbt.mjs';
import {buildLeaf,body} from '../leaf.mjs';
import {replay} from '../reader.mjs';

const question='Why do nodes check blocks?';
const signer=mockSigner();
const {address,publicKey}=signer;
const leafHex=buildLeaf(question,outputKey(address,publicKey));
const options={address,publicKey,leafHex,question,utxo:{txid:'ab'.repeat(32),vout:1,sats:100000},rate:1};
assert.throws(()=>plan({...options,question:'Another question'}));
const {reveal}=plan(options);
const id=reveal.id,raw=finalize(reveal,signer.signPsbt(reveal.psbt,reveal.options));
signer.destroy();
const block='00'.repeat(30)+'1122';
let state='unconfirmed',ids=null;
const db=()=>({
 get:async()=>structuredClone(ids),
 getWithMetadata:async()=>ids?{data:structuredClone(ids),etag:'version1'}:null,
 setJSON:async(name,data)=>{assert.equal(name,'index');ids=structuredClone(data);return {modified:true}}
});
const initialFetch=globalThis.fetch;
globalThis.fetch=async path=>{
 const url=new URL(path);
 assert.ok(['mempool.space','blockstream.info'].includes(url.host));
 if(url.pathname==='/api/tx/'+id+'/status')return Response.json(['confirmed','reorg'].includes(state)?{confirmed:true,block_height:900000,block_hash:block,block_time:1780000000}:{confirmed:false});
 if(url.pathname==='/api/tx/'+id+'/hex'){
   if(state==='dropped')return new Response(null,{status:404});
   if(state==='split'&&url.host==='blockstream.info')return new Response('ff'+raw.slice(2));
   if(state==='invalid')return new Response('ff'+raw.slice(2));
   return new Response(raw);
 }
 if(url.pathname==='/api/block-height/900000')return new Response(state==='reorg'?'11'.repeat(32):block);
 throw Error('Unknown endpoint');
};
async function request(p,post){
 const r=new Request('https://sat0shi.fyi/'+p,post?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(post)}:{});
 return handle(r,db);
}
async function archive(){return (await (await request('api/questions')).json()).items;}
try{
 const preview=(host,origin)=>handle(new Request(host+'/api/prepare',{method:'POST',headers:{'content-type':'application/json',origin},body:JSON.stringify({question,key:'00'.repeat(32)})}),db);
 for(const host of ['https://sat0shi.fyi','https://www.sat0shi.fyi','https://sat0shi.arq.fyi','https://sat0shi-fyi.netlify.app']){
   assert.equal((await preview(host,host)).status,200);
   assert.equal((await preview(host,'https://example.org')).status,403);
 }
 assert.equal((await preview('https://other.arq.fyi','https://other.arq.fyi')).status,403);
 assert.equal((await request('api/questions',{question})).status,405);
 state='invalid';
 assert.equal((await request('api/lookup',{id})).status,404);
 assert.equal(ids,null);
 state='unconfirmed';
 const lookup=await request('api/lookup',{id});
 assert.equal(lookup.status,202);
 const pending={id,network:'mainnet',question,status:'pending',witnessVerified:true};
 assert.deepEqual(await lookup.json(),{tracking:true,...pending});
 assert.equal((await request('api/track',{id})).status,202);
 assert.deepEqual(ids,[id]);
 const pool=async()=> (await (await request('api/questions')).json()).pending;
 assert.deepEqual(await pool(),[pending]);
 assert.equal((await archive()).length,0);
 assert.equal((await request('api/questions/'+id)).status,404);
 assert.equal((await request('r/tx/'+id)).status,404);
 assert.equal((await request('content/'+id+'i0')).status,404);
 assert.equal((await request('api/questions/'+id+'/raw')).status,404);
 state='split';
 await assert.rejects(pool());
 state='dropped';
 assert.deepEqual(await pool(),[]);
 state='confirmed';
 assert.deepEqual(await pool(),[]);
 assert.equal((await request('api/lookup',{id})).status,200);
 assert.equal((await archive()).length,1);
 const item=await (await request('api/questions/'+id)).json();
 assert.equal(item.answer,(await replay(raw)).answer);
 assert.equal(item.question,question);
 assert.equal(await (await request('content/'+id+'i0')).text(),body(question));
 assert.equal(await (await request('r/tx/'+id)).json(),raw);
 state='reorg';
 await assert.rejects(archive());
 await assert.rejects(request('api/questions/'+id));
 console.log('Passed pending → confirmed → reorg, exact HTML, raw reveal, replay, rejected prompt substitution and old submission route.');
}finally{globalThis.fetch=initialFetch}
