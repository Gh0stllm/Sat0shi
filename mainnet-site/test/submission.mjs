import assert from 'node:assert/strict';
import {submissionState} from '../verify.mjs';
const id='01'.repeat(32),parent='02'.repeat(32);
let n=0;
function provider(state,other=state){
  return async url=>{
    const s=url.includes('blockstream')?other:state;
    if(url.endsWith('/outspend/0')){
      n++;
      return Response.json(s==='seen'?{spent:true,txid:id}:s==='other'?{spent:true,txid:parent}:{spent:false});
    }
    if(s==='down')return new Response('',{status:503});
    if(url.endsWith(parent)&&!['missing','inconsistent'].includes(s))return Response.json({txid:parent,vin:[{}],vout:[{},{}]});
    if(url.endsWith(id)&&s==='inconsistent')return Response.json({txid:id});
    return new Response('Transaction not found',{status:404});
  };
}
assert.equal(await submissionState(parent,id,provider('missing')),'missing');
assert.equal(n,0);
for(const s of ['unspent','seen','other','inconsistent']){
 assert.equal(await submissionState(parent,id,provider(s)),['other','inconsistent'].includes(s)?'unknown':s);
 assert.equal(await submissionState(parent,id,provider(s,'missing')),'unknown');
}
await assert.rejects(submissionState(parent,id,provider('down')));
console.log('Full funding lookup, missing tx, ambiguous outspend, provider mismatch, outage and child ID checks passed.');
