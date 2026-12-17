import {getStore} from '@netlify/blobs';
import {verify,submissionState} from '../verify.mjs';
import {buildLeaf,validate} from '../leaf.mjs';
import {funding} from '../funding.mjs';

const origins=new Set(['https://sat0shi.fyi','https://sat0shi.arq.fyi','https://www.sat0shi.fyi','https://sat0shi-fyi.netlify.app']);
const headers={'cache-control':'no-store','x-content-type-options':'nosniff','referrer-policy':'no-referrer'};
const reply=(body,status=200)=>Response.json(body,{status,headers});
const fail=(error,status)=>reply({error},status);
const missing=()=>fail('No confirmed SAT0SHI inscription found on Bitcoin mainnet.',404);
const valid=id=>typeof id==='string'&&/^[0-9a-f]{64}$/.test(id);
const frame="default-src 'none'; img-src 'self' data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; form-action 'none'; base-uri 'none'";
const getDB=()=>getStore({name:'sat0shi-bitcoin-mainnet-v12',consistency:'strong'});

// This index contains only public transaction IDs. No answers or drafts are stored.
// Recheck the canonical block and witness when displaying a record.
async function list(db){
  const ids=(await db.get('index',{type:'json'}))??[];
  if(!Array.isArray(ids)||!ids.every(valid))throw Error('Invalid index');
  return ids;
}
async function register(db,id){
  for(let i=0;i<5;i++){
    const current=await db.getWithMetadata('index',{type:'json'});
    const ids=current?.data??[];
    if(ids.includes(id))return;
    const options=current?{onlyIfMatch:current.etag}:{onlyIfNew:true};
    if((await db.setJSON('index',[id,...ids],options)).modified)return;
  }
  throw Error('Index contention');
}
const reads=new Map();
async function record(id){
  let promise=reads.get(id);
  if(!promise){
    promise=verify(id,fetch,true);
    reads.set(id,promise);
    try {await promise;}finally{reads.delete(id)}
  }
  return promise;
}
const confirmed=r=>r?.row?.verified===true && r.row.network==='mainnet' && r.row.status==='confirmed';
export async function handle(req,db=getDB) {
  const url=new URL(req.url);
  const path=url.pathname.replace(/^\/(?:\.netlify\/functions\/sat|api)\//,'/');
  if(req.method==='GET'&&path==='/health')return reply({network:'mainnet',version:12,archive:'confirmed',signing:'UniSat'});
  if(req.method==='POST'){
    if(!['/lookup','/prepare','/funding','/track','/submission'].includes(path))return fail('Use the current Bitcoin mainnet reader.',405);
    const origin=req.headers.get('origin');
    if(!origins.has(url.origin)||(origin&&origin!==url.origin)||req.headers.get('sec-fetch-site')==='cross-site')return fail('Use the SAT0SHI site.',403);
    if(!/^application\/json(?:;|$)/i.test(req.headers.get('content-type')||''))return fail('JSON required.',415);
    if(Number(req.headers.get('content-length'))>1024)return fail('Request too large.',413);
    const input=await req.text();
    if(input.length>1024)return fail('Request too large.',413);
    let data;
    try {data=JSON.parse(input)}catch{return fail('Invalid request.',400)}
    if(path==='/prepare'){
      if(!validate(data?.question)||typeof data?.key!=='string'||!/^[0-9a-f]{64}$/.test(data.key))return fail('Check your question or Taproot account.',400);
      return reply({leafHex:buildLeaf(data.question,data.key)});
    }
    if(path==='/funding'){
      if(typeof data?.address!=='string'||!/^bc1p[a-z0-9]{58}$/.test(data.address))return fail('Use a Bitcoin mainnet Taproot address.',400);
      try{return reply(await funding(data.address))}
      catch{return fail('Could not verify spendable BTC with the Bitcoin and asset indexers. No input selected.',503)}
    }
    if(!valid(data?.id))return fail('Enter a reveal transaction ID.',400);
    if(path==='/submission'){
      if(!valid(data.parent)||data.parent===data.id)return fail('Invalid funding ID.',400);
      return reply({id:data.id,parent:data.parent,state:await submissionState(data.parent,data.id)});
    }
    const entry=await record(data.id);
    if(!entry)return fail('No matching SAT0SHI reveal found on Bitcoin mainnet.',404);
    if(entry.tracking && entry.pending){
      await register(db(),data.id);
      return reply({tracking:true,...entry.pending},202);
    }
    if(!confirmed(entry))return missing();
    await register(db(),data.id);
    return reply(entry.row);
  }
  if(req.method!=='GET')return fail('Method unavailable.',405);
  if(path==='/questions'){
    const cursor=url.searchParams.get('before');
    const ids=await list(db());
    if(cursor&&(!valid(cursor)||!ids.includes(cursor)))return fail('Invalid archive cursor.',400);
    const start=cursor?ids.indexOf(cursor)+1:0;
    const page=ids.slice(start,start+8);
    const items=[],pending=[];
    const results=await Promise.allSettled(page.map(id=>record(id)));
    let unavailable=0;
    for(const result of results){
      if(result.status!=='fulfilled'){unavailable++;continue}
      if(result.value?.pending){pending.push(result.value.pending);continue}
      if(!confirmed(result.value))continue;
      const {tokens,...item}=result.value.row;
      items.push(item);
    }
    if(unavailable && !items.length && !pending.length)throw Error('Evidence unavailable');
    return reply({network:'mainnet',items,pending,more:start+page.length<ids.length,before:page.at(-1)||null,unavailable});
  }
  const match=/^\/questions\/([0-9a-f]{64})(\/raw)?$/.exec(path)||
    /^\/content\/([0-9a-f]{64})i0$/.exec(path)||/^\/r\/tx\/([0-9a-f]{64})$/.exec(path);
  if(!match || !(await list(db())).includes(match[1]))return missing();
  const entry=await record(match[1]);
  if(!confirmed(entry))return missing();
  if(path.startsWith('/content/'))return entry.html?new Response(entry.html,{headers:{...headers,'content-type':'text/html; charset=utf-8','content-security-policy':frame}}):missing();
  if(path.startsWith('/r/tx/'))return reply(entry.raw);
  if(match[2])return new Response(entry.raw,{headers:{...headers,'content-type':'text/plain; charset=utf-8'}});
  return reply(entry.row);
}
export default async function sat(req){
  try{return await handle(req)}
  catch{return fail('Bitcoin mainnet checks are temporarily unavailable. Try again shortly.',503)}
}
