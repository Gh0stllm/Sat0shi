const window={};
// Independent, bounded replay of the pinned post-authorization program.
// Core handles authorization, transaction validity and inclusion separately.
(() => {
'use strict';
const pin='397f07ba66dd6b80f0d6e9b7e4287185151cd6e75fd3a01907c9d34925a6de57';
const hex = v => Array.from(v,b=>b.toString(16).padStart(2,'0')).join('');
const utf8 = bytes => new TextDecoder('utf-8',{fatal:true}).decode(bytes);
const sha = async data => new Uint8Array(await crypto.subtle.digest('SHA-256',data));
function check(ok) { if(!ok) throw Error('The reveal failed the v12 replay checks.'); }
function cursor(data) {
  let i=0;
  function take(len){
    check(Number.isInteger(len) && len>=0 && i+len<=data.length);
    const result=data.subarray(i,i+len); i+=len;return result;
  }
  const byte=()=>take(1)[0];
  function size(){
    const b=byte();
    if(b<253)return b;
    check(b!==255);
    const n=take(b===253?2:4).reduceRight((s,v)=>s*256+v,0);
    check(n>=(b===253?253:65536));return n;
  }
  function push(op=byte()){
    check(op>0&&op<=77);
    const n=op<=75?op:op===76?byte():byte()+256*byte();
    check(n<=520);return take(n);
  }
  return {take,byte,size,push,pos:()=>i,left:()=>data.length-i};
}
// All operations in this pinned program work with minimal numeric encodings
// after printable raw characters have been consumed. OP_SIZE touches only them.
function evaluate(reader,chars) {
  const s=[0,0,...chars], alt=[], conditions=[];
  let skipped=0, sequence;
  function pop(){check(s.length);return s.pop();}
  function pair(op){const b=pop(),a=pop();s.push(+op(a,b));}
  while(reader.left()){
    const op=reader.byte();
    if(op>0 && op<=77) {
      const b=reader.push(op);
      if(skipped)continue;
      check(b.length>0 && b.length<=5);
      let n=b[b.length-1]&127;
      for(let j=b.length-2;j>=0;j--)n=n*256+b[j];
      s.push(b[b.length-1]&128?-n:n);
      continue;
    }
    if(op===99 || op===100){
      let yes=false;
      if(!skipped){const v=pop();check(v===0||v===1);yes=(v===1)===(op===99);}
      if(!yes)skipped++;
      conditions.push(yes);continue;
    }
    if(op===103 || op===104){
      check(conditions.length);
      const was=conditions.pop();if(!was)skipped--;
      if(op===103){conditions.push(!was);if(was)skipped++;}
      continue;
    }
    if(skipped)continue;
    if(op===0 || op===79 || (op>=81 && op<=96)){s.push(op===0?0:op-80);continue;}
    switch(op){
      case 0x69:check(pop());break;
      case 0x6b:alt.push(pop());break;
      case 0x6c:
        if(reader.left()===240 && alt.length===48)sequence=alt.slice();
        check(alt.length);s.push(alt.pop());break;
      case 0x6d:pop();pop();break;
      case 0x6e:case 0x6f:{const n=op===110?2:3;check(s.length>=n);s.push(...s.slice(-n));break;}
      case 0x72:{const a=pop(),b=pop(),c=pop(),d=pop();s.push(b,a,d,c);break;}
      case 0x73:if(s.at(-1))s.push(s.at(-1));break;
      case 0x74:s.push(s.length);break;
      case 0x75:pop();break;
      case 0x76:check(s.length);s.push(s.at(-1));break;
      case 0x78:check(s.length>=2);s.push(s.at(-2));break;
      case 0x79:case 0x7a:{
        const n=pop();check(n>=0 && n<s.length);
        s.push(op===0x79?s.at(-1-n):s.splice(-1-n,1)[0]);break;
      }
      case 0x7b:check(s.length>=3);s.push(s.splice(-3,1)[0]);break;
      case 0x7c:{const a=pop(),b=pop();s.push(a,b);break;}
      case 0x7d:{const a=pop(),b=pop();s.push(a,b,a);break;}
      case 0x82:check(s.at(-1)>=32 && s.at(-1)<=126);s.push(1);break;
      case 0x87:case 0x9c:pair((a,b)=>a===b);break;
      case 0x8b:s.push(pop()+1);break;
      case 0x8c:s.push(pop()-1);break;
      case 0x8f:s.push(-pop());break;
      case 0x91:s.push(+!pop());break;
      case 0x92:s.push(+!!pop());break;
      case 0x93:pair((a,b)=>a+b);break;
      case 0x94:pair((a,b)=>a-b);break;
      case 0x9a:pair((a,b)=>!!(a&&b));break;
      case 0x9b:pair((a,b)=>!!(a||b));break;
      case 0x9d:check(pop()===pop());break;
      case 0x9f:pair((a,b)=>a<b);break;
      case 0xa0:pair((a,b)=>a>b);break;
      case 0xa2:pair((a,b)=>a>=b);break;
      case 0xa3:pair(Math.min);break;
      case 0xa4:pair(Math.max);break;
      case 0xa5:{const max=pop(),min=pop(),a=pop();s.push(+(min<=a&&a<max));break;}
      default:check(false);
    }
    check(s.length+alt.length<=1000);
  }
  check(!conditions.length && !alt.length && s.length===1 && sequence);
  check(s[0]===sequence.reduce((v,w,i)=>v+w*(1+i),1));
  return [sequence.slice(0,24),sequence.slice(24)];
}
async function replay(raw) {
  raw=raw.trim();
  check(raw.length>=177942 && raw.length<230000 && !(raw.length%2) && /^[a-f0-9]+$/i.test(raw));
  const data=Uint8Array.from(raw.match(/../g),v=>parseInt(v,16));
  const tx=cursor(data);
  check(hex(tx.take(7))==='02000000000101');
  const commit=hex(tx.take(32).slice().reverse());
  check(hex(tx.take(10))==='0000000000fdffffff01');
  tx.take(8);check(hex(tx.take(3))==='225120');
  const receiver=tx.take(32);
  const end=tx.pos();
  check(tx.size()===3 && tx.size()===64);
  tx.take(64);const leaf=cursor(tx.take(tx.size()));
  check(tx.size()===33 && [192,193].includes(tx.byte()));
  check(hex(tx.take(32))==='50929b74c1a04954b78b4b6035e97a5e078a5a0f28ec96d547bfee9ace803ac0');
  check(hex(tx.take(4))==='00000000' && !tx.left());
  const stripped=new Uint8Array([...data.slice(0,4),...data.slice(6,end),0,0,0,0]);
  const id=hex((await sha(await sha(stripped))).reverse());
  let body=null;
  if(leaf.left()>0){
    const op=leaf.byte();
    if(op===0){
      check(leaf.byte()===99 && utf8(leaf.push())==='ord' && hex(leaf.push())==='01');
      const mime=utf8(leaf.push());
      if(mime==='text/plain;charset=utf-8'){
        check(leaf.byte()===0);body=utf8(leaf.push());check(leaf.byte()===104);
      }else{
        check(mime==='text/html;charset=utf-8' && hex(leaf.push())==='09' && utf8(leaf.push())==='br' && hex(leaf.push())==='05');
        const meta=leaf.push();
        const off=meta[0]===120?2:1;
        check((off===2?meta[1]:meta[0]-96)===meta.length-off);
        body=utf8(meta.slice(off));check(leaf.byte()===0);
        let n=0;
        for(let op=leaf.byte();op!==104;op=leaf.byte())n+=leaf.push(op).length;
        check(n>0 && n<24000);
      }
      check(leaf.byte()===32);
    }else check(op===32);
  }
  check(hex(leaf.take(32))===hex(receiver) && hex(leaf.take(6))==='ad74009d0000');
  const chars=[];
  while(leaf.left()>88971){
    check(leaf.byte()===1);const c=leaf.byte();check(c>=32 && c<127);chars.push(c);
  }
  check(chars.length>0 && chars.length<=96);
  const question=String.fromCharCode(...chars);check(body===null||question===body);
  const program=leaf.take(88971);
  check(hex(await sha(program))===pin);
  const vm=cursor(program);
  check(vm.byte()===0 && vm.byte()===99);
  const chunks=[];
  for(let op=vm.byte();op!==104;op=vm.byte())chunks.push(vm.push(op));
  const stream=new Blob(chunks).stream().pipeThrough(new DecompressionStream('deflate'));
  const labels=await new Response(stream).json();
  const tokens=evaluate(vm,chars);
  const answer=tokens.map((ids,i)=>{
    check(ids[0] && ids.includes(0) && ids.slice(ids.indexOf(0)).every(t=>!t));
    const text=ids.filter(Boolean).map(n=>{check(n>=2&&labels[i][n]);return labels[i][n]}).join(' ');
    return text[0].toUpperCase()+text.substring(1);
  }).join(' ');
  return {id,commit,question,answer,tokens,inscription:body===null?null:id+'i0'};
}
window.replaySAT0SHI=replay;
})();

export const replay=window.replaySAT0SHI;
