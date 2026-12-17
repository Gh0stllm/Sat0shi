import {plan,finalize,outputKey} from './psbt.mjs';
const $=id=>document.getElementById(id);
const panel=$('walletPanel'), resume=$('resumePanel');
const sats=n=>n.toLocaleString('en-US')+' sats';
const key='sat0shi.bitcoin.reveal.v1';
const idOK=id=>typeof id==='string'&&/^[0-9a-f]{64}$/.test(id);
const el=(tag,text,cls)=>{
  const node=document.createElement(tag);node.textContent=text;
  if(cls)node.className=cls;return node;
};
const note=text=>el('p',text);
const title=text=>el('h3',text);
function link(id,text){
  const a=el('a',text);a.href='https://mempool.space/tx/'+id;
  a.target='_blank';a.rel='noreferrer noopener';return a;
}
function check(ok,message){if(!ok)throw Error(message)}
const field=$('prompt'), reviewButton=$('review');
let busy=false, timer;
function lock(on){
  field.readOnly=on;reviewButton.disabled=on||!field.value.trim();
}
function reset(){if(busy)return;panel.hidden=true;panel.replaceChildren();lock(false)}
function render(...children){
  panel.hidden=false;panel.replaceChildren(...children);
  panel.scrollIntoView({block:'nearest'});
}
function row(label,value){
  const out=el('div','','money');out.append(el('span',label),el('b',value));return out;
}
function button(label,action,secondary=false){
  const b=el('button',label,secondary?'secondary':'primary');b.type='button';
  b.onclick=async()=>{
    if(busy)return;
    busy=true;b.disabled=true;
    const target=b.closest('#resumePanel')||panel;
    const original=b.textContent;
    b.textContent='Checking…';
    target.querySelector('.failed')?.remove();
    try{await action(b)}
    catch(e){
      target.append(el('p',e instanceof Error?e.message:'Request cancelled.','failed'));
    }finally{b.textContent=original;b.disabled=false;busy=false}
  };
  return b;
}
function edit(){
  return button('Edit question',()=>{lock(false);panel.hidden=true;panel.replaceChildren();field.focus()},true)
}
async function post(path,data){
  const response=await fetch('/api/'+path,{method:'POST',credentials:'omit',cache:'no-store',redirect:'error',
    signal:AbortSignal.timeout(19000),headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const result=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(result.error||'Bitcoin checks failed. Please try again.');
  return result;
}
function provider(){
  const w=window.unisat;
  check(w?.getChain && w.signPsbt && w.getPublicKey,'Open this site in a browser with the UniSat extension and a Bitcoin Taproot account.');
  return w;
}
async function account(w,existing){
  const chain=await w.getChain();
  check(chain?.enum==='BITCOIN_MAINNET'&&chain.network==='livenet','Select Bitcoin mainnet in UniSat.');
  const [address]=await w.getAccounts(),publicKey=await w.getPublicKey();
  const output=outputKey(address,publicKey);
  if(existing)check(existing.address===address&&existing.publicKey===publicKey,'Account changed. Return to the original wallet or review again.');
  return {address,publicKey,output};
}
function sameCoin(a,b){
  return a.txid===b.txid&&a.vout===b.vout&&a.sats===b.sats&&a.script===b.script&&b.confirmed===true;
}
async function recheck(w,opts){
  await account(w,opts);
  const latest=await post('funding',{address:opts.address});
  check(latest.coins.some(c=>sameCoin(opts.utxo,c))&&opts.rate>=latest.minimumFee,
    'The selected input or minimum relay fee changed. Start a new review.');
  await account(w,opts);
}
// Display only recognized categories and numeric provider codes. Some
// providers echo the entire PSBT in their exception text.
function signingError(err,part) {
  const stage=part.leafHash?'Reveal':'Funding';
  const code=err?.code??err?.error?.code??err?.data?.code;
  const tag=Number.isSafeInteger(code)&&Math.abs(code)<1000000?' ('+code+')':'';
  const text=[err?.message,err?.error?.message,err?.data?.message,typeof err==='string'?err:'']
    .filter(s=>typeof s==='string').map(s=>s.slice(0,512)).join(' ');
  let reason='UniSat could not sign this request. Check the wallet message before trying again.';
  if(/tapLeafHashToSign|no taproot leaf|leaf hash/i.test(text))
    reason='UniSat could not match the Taproot script. Refresh the page and review again.';
  else if(/not supported|unsupported|not implemented/i.test(text))
    reason='This wallet or account does not support the requested Taproot signature.';
  else if(/no input to sign|no signable|can.t sign|cannot sign|public key|pubkey|address mismatch/i.test(text))
    reason='UniSat could not match this input to the selected Taproot key.';
  else if(/too large|size limit|maximum call stack/i.test(text))
    reason='UniSat could not process the size of the signing request.';
  else if(/invalid psbt|parse psbt|decode psbt/i.test(text))
    reason='UniSat could not read the transaction format.';
  else if(/pending|already processing|already open/i.test(text)||code===-32002)
    reason='Another wallet request is open. Check UniSat before retrying.';
  else if(/locked|unlock/i.test(text))reason='UniSat is locked. Unlock it before reviewing.';
  else if(/user rejected|denied|cancell?ed|user reject/i.test(text)||String(code)==='4001')
    reason='Signature declined or cancelled.';
  else if(/disconnected|connection|timeout|timed out|popup|window closed/i.test(text))
    reason='The wallet connection was interrupted. Check for an open request in UniSat.';
  return new Error(stage+' signature'+tag+' · '+reason+' Nothing was broadcast.');
}
async function signature(w,part,opts){
  await account(w,opts);
  let psbt;
  try{psbt=await w.signPsbt(part.psbt,structuredClone(part.options))}
  catch(err){throw signingError(err,part)}
  await account(w,opts);
  try{return {psbt,raw:finalize(part,psbt)}}
  catch{throw Error((part.leafHash?'Reveal':'Funding')+' signature failed transaction verification. Nothing was broadcast.')}
}
function save(record){
  const value=JSON.stringify(record);
  check(!localStorage.getItem(key),'An earlier broadcast needs attention. Check its status first.');
  localStorage.setItem(key,value);
  check(localStorage.getItem(key)===value,'Recovery storage unavailable. Stopped before broadcast.');
}
// A signature is not consent to transmit. Only explicit broadcast buttons
// invoke this relay. Never send signed bytes to the site or to a second relay.
async function submit(raw,expected,stage){
  let res,body;
  try{
    res=await fetch('https://mempool.space/api/tx',{method:'POST',body:raw,
      headers:{'Content-Type':'text/plain'},credentials:'omit',redirect:'error',
      referrerPolicy:'no-referrer',signal:AbortSignal.timeout(20000)});
    body=(await res.text()).trim();
  }catch{throw Error(stage+' submission uncertain. Checking both explorers. Keep this tab open.')}
  if(!res.ok){
    let reason='HTTP '+res.status;
    if(/min relay fee|mempool min fee|insufficient fee/i.test(body))reason='fee below the relay minimum';
    else if(/missing inputs|missingorspent|conflict/i.test(body))reason='input missing or already spent';
    else if(/already in|already known/i.test(body))reason='transaction already known';
    else if(/script-verify|nonstandard|non-mandatory-script/i.test(body))reason='Bitcoin script or relay policy';
    throw Error(stage+' relay response · '+reason+'. Checking Bitcoin before any retry.');
  }
  check(body===expected,stage+' ID was not acknowledged by mempool.space. Check status before retrying.');
}
let pendingCommit=null,reviewingRetry=false;
async function relayPair(tx,reveal,commit){
  reviewingRetry=false;
  pendingCommit={id:tx.commit.id,raw:commit.raw};
  resume.hidden=false;
  resume.replaceChildren(title('Sending funding to Bitcoin…'),note('Keep this tab open.'));
  try{
    await submit(commit.raw,tx.commit.id,'Funding');
    pendingCommit=null;
    resume.replaceChildren(title('Sending the reveal…'),note('Funding accepted. Keep this tab open.'));
    await submit(reveal.raw,tx.reveal.id,'Reveal');
    recovery('Submitted. The question appears in Mempool once both explorers see the reveal.');
  }catch(e){recovery(e.message)}
  window.setTimeout(checkSaved,3500);
}
async function send(w,opts,tx,question,reveal,commit){
  check(navigator.locks,'Use a browser with Web Locks to prevent duplicate broadcasts.');
  await navigator.locks.request(key,async()=>{
    await recheck(w,opts);
    guard(question);
    save({id:tx.reveal.id,parent:tx.commit.id,opts,signed:reveal.psbt});
    field.value='';lock(false);panel.hidden=true;panel.replaceChildren();
    await relayPair(tx,reveal,commit);
  });
}
function receipt(opts,tx){
  const box=el('div','','receipt');
  const amount=el('strong',sats(tx.fee));
  const price=el('div','','price');
  price.append(el('span','Total network fee'),amount,el('small',(tx.fee/1e8).toFixed(8)+' BTC · '+opts.rate+' sat/vB'));
  box.append(price,row('Inscription to '+tx.address.slice(0,7)+'…'+tx.address.slice(-6),sats(tx.postage)));
  return box;
}
function breakdown(opts,tx){
  const box=el('div','','breakdown');
  box.append(row('Funding fee · '+tx.commit.vbytes+' vB',sats(tx.commit.fee)),
    row('Reveal fee · '+tx.reveal.vbytes+' vB',sats(tx.reveal.fee)),
    row('Change to your wallet',sats(tx.change)),el('code',tx.address),
    row('Selected input',sats(opts.utxo.sats)),el('code',opts.utxo.txid+':'+opts.utxo.vout));
  return box;
}
function details(...children){
  const box=el('details','','funding');
  box.append(el('summary','Fee & funding details'),...children);
  return box;
}
function subject(question){return el('blockquote',question,'subject')}
function guard(question){
  check(!localStorage.getItem(key),'An earlier submission is still being checked. Keep its saved reveal.');
  check(field.value.trim()===question,'Question changed. Review it again.');
}
function finalReview(w,opts,tx,reveal,commit){
  const broadcast=button('Broadcast both · '+sats(tx.fee),async b=>{
    b.textContent='Checking input…';
    await send(w,opts,tx,opts.question,reveal,commit);
  });
  render(title('Both signatures verified'),subject(opts.question),receipt(opts,tx),details(breakdown(opts,tx)),
    note('Broadcast sends both transactions through mempool.space and publishes your question permanently. No more UniSat popups. Keep this browser’s data until confirmation.'),
    broadcast,edit());
}
async function signFunding(w,opts,tx,reveal,b){
  b.textContent='Checking funding…';
  await recheck(w,opts);
  guard(opts.question);
  b.textContent='2 of 2 · Approve funding in UniSat';
  const commit=await signature(w,tx.commit,opts);
  finalReview(w,opts,tx,reveal,commit);
}
function configure(w,question,base,info,leaf){
  const keyPos=leaf.length-2*(88971+question.length*2+6+32);
  check(keyPos>0&&leaf.slice(keyPos,keyPos+64)==='00'.repeat(32),'Cover preparation failed.');
  const leafHex=leaf.slice(0,keyPos)+base.output+leaf.slice(keyPos+64);
  const rate=el('input',''),choices=el('select','');
  rate.type='number';rate.id='feeRate';rate.min=String(Math.max(1,Math.ceil(info.minimumFee)));
  rate.max='10000';rate.step='1';rate.value=rate.min;rate.required=true;
  choices.id='fundingCoin';
  const label=el('label','Fee rate in sat/vB');label.htmlFor=rate.id;
  const coinLabel=el('label','BTC-only input');coinLabel.htmlFor=choices.id;
  const quote=el('div',''),extra=el('div','');
  const advanced=details(label,rate,note('30-minute estimate · '+info.halfHourFee+' sat/vB. Confirmation times vary.'),
    coinLabel,choices,extra);
  const hint=note('Approve twice in UniSat. We check the reveal before requesting funding. You choose when to broadcast.');
  let current;
  const sign=button('Sign with UniSat',async b=>{
    check(current&&rate.valueAsNumber===current.opts.rate&&info.coins[choices.value]===current.opts.utxo,'Check the fee and input again.');
    const {opts,tx}=current;
    rate.disabled=choices.disabled=true;
    try{
      await recheck(w,opts);
      guard(question);
      b.textContent='1 of 2 · Approve reveal in UniSat';
      const reveal=await signature(w,tx.reveal,opts);
      b.textContent='Checking the reveal…';
      const decoded=await window.replaySAT0SHI(reveal.raw);
      check(decoded.question===question&&decoded.id===tx.reveal.id&&decoded.inscription===tx.reveal.id+'i0'&&decoded.commit===tx.commit.id,
        'Reveal does not match this question. Funding stopped.');
      try{await signFunding(w,opts,tx,reveal,b)}
      catch(e){
        render(title('Reveal verified'),subject(question),receipt(opts,tx),details(breakdown(opts,tx)),
          note('Only the funding approval remains.'),
          button('Sign funding',c=>signFunding(w,opts,tx,reveal,c)),edit());
        throw e;
      }
    }finally{rate.disabled=choices.disabled=false}
  });
  function update(rebuild){
    current=null;sign.disabled=true;
    extra.replaceChildren();quote.replaceChildren();
    panel.querySelector('.failed')?.remove();
    if(rebuild)choices.replaceChildren();
    const r=rate.valueAsNumber;
    if(!rate.checkValidity()||!Number.isSafeInteger(r)){
      quote.append(note('Enter a whole fee rate from '+rate.min+' to 10,000 sat/vB.'));return;
    }
    const required=pairSize(leaf)*r+1092;
    if(rebuild){
      const coins=info.coins.map((utxo,i)=>({utxo,i})).filter(x=>x.utxo.confirmed===true&&x.utxo.sats>=required)
        .sort((a,b)=>a.utxo.sats-b.utxo.sats);
      for(const {utxo:c,i} of coins)choices.add(new Option(sats(c.sats)+' · '+c.txid.slice(0,8)+'…'+c.txid.slice(-6)+':'+c.vout,i));
    }
    choices.hidden=coinLabel.hidden=!choices.length;
    if(!choices.value){
      quote.append(note('You need one confirmed BTC-only input of at least '+sats(required)+' including postage and change.'));return;
    }
    const opts={...base,leafHex,question,utxo:info.coins[choices.value],rate:r};
    try{
      const tx=plan(opts);
      quote.append(receipt(opts,tx));extra.append(breakdown(opts,tx));
      current={opts,tx};sign.disabled=false;
    }catch(e){quote.append(note(e.message))}
  }
  rate.oninput=()=>update(true);choices.onchange=()=>update(false);
  update(true);
  render(title('Review inscription'),subject(question),quote,advanced,hint,sign,edit());
}
function pairSize(leaf){return 154+Math.ceil((4*94+68+5+leaf.length/2+34)/4)}
async function prepare(question){
  const retry=()=>button('Try again',()=>prepare(question));
  try{
    guard(question);
    render(title('Calculating your fee…'),subject(question));
    const {leafHex}=await post('prepare',{question,key:'00'.repeat(32)});
    check(typeof leafHex==='string'&&/^[0-9a-f]{178000,229999}$/.test(leafHex)&&!(leafHex.length%2),'Invalid cover.');
    if(!window.unisat){
      render(title('Fee preview'),subject(question),
        row('Estimated fee at 1 sat/vB',sats(pairSize(leafHex))),
        note('Open this page with the UniSat extension and a BTC-only Taproot account to see your exact fee.'),
        retry(),edit());
      return;
    }
    const w=provider();
    render(title('Checking UniSat…'),subject(question));
    try{
      if(!(await w.getAccounts())?.length)await w.requestAccounts();
    }catch{throw Error('Could not connect. Unlock UniSat and allow this site to view your address.')}
    const base=await account(w);
    render(title('Checking available BTC…'),subject(question));
    const info=await post('funding',{address:base.address});
    guard(question);
    configure(w,question,base,info,leafHex);
  }catch(e){render(title('Review unavailable'),subject(question),el('p',e.message,'failed'),retry(),edit())}
}
async function review(question){
  if(busy)return;
  busy=true;lock(true);
  try{await prepare(question)}finally{busy=false}
}

function saved(){
  const raw=localStorage.getItem(key);
  if(!raw)return null;
  const r=JSON.parse(raw);
  check(idOK(r.id)&&idOK(r.parent)&&r.opts&&typeof r.signed==='string','Recovery data unreadable.');
  return r;
}
function validated(record){
  const pair=plan(record.opts);
  check(pair.commit.id===record.parent&&pair.reveal.id===record.id,'Recovery transaction mismatch.');
  return {pair,hex:finalize(pair.reveal,record.signed)};
}
function recovery(message='This browser has a signed reveal. Check its status before making another payment.'){
  const r=saved();
  if(!r){resume.hidden=true;return}
  const saveFile=button('Save signed reveal',()=>{
    const {hex}=validated(r);
    const url=URL.createObjectURL(new Blob([hex],{type:'text/plain'}));
    const a=el('a','');a.href=url;a.download=r.id+'-signed-reveal.hex';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),3000);
  },true);
  resume.hidden=false;
  resume.replaceChildren(title('Your Bitcoin submission'),note(message),link(r.parent,'Funding ↗'),link(r.id,'Reveal ↗'),
    button('Check status',()=>checkSaved(true),true),saveFile);
}
async function submission(r){
  const status=await post('submission',{parent:r.parent,id:r.id});
  check(status.parent===r.parent&&status.id===r.id,'Mismatched Bitcoin status.');
  return status.state;
}
function unchanged(r){
  const latest=saved();
  check(latest?.id===r.id&&latest.parent===r.parent&&latest.signed===r.signed,'Submission changed. Check again.');
}
async function verifiedRecord(r){
  const {pair,hex}=validated(r);
  const decoded=await window.replaySAT0SHI(hex);
  check(decoded.question===r.opts.question&&decoded.commit===r.parent&&decoded.id===r.id&&decoded.inscription===r.id+'i0',
    'Saved reveal does not match. Do not fund it.');
  return {pair,hex};
}
async function fundingGuard(w,r){
  unchanged(r);
  await recheck(w,r.opts);
  check(await submission(r)==='missing','Bitcoin status changed. Check status again.');
  await account(w,r.opts);
  unchanged(r);
}
function resumeFunding(r,pair,hex){
  const opts=r.opts;
  const ready=pendingCommit?.id===r.parent;
  recovery('Neither explorer found the transactions. Your signed reveal is saved.');
  resume.append(subject(opts.question),receipt(opts,pair),details(breakdown(opts,pair)));
  function offerBroadcast(w,commit){
    reviewingRetry=true;
    resume.replaceChildren(title('Ready to broadcast'),subject(opts.question),receipt(opts,pair),details(breakdown(opts,pair)),
      note('This sends the original funding and reveal through mempool.space. Your question will be public. No more wallet popups.'),
      button('Broadcast both · '+sats(pair.fee),async()=>{
        await navigator.locks.request(key,async()=>{
          await fundingGuard(w,r);
          await relayPair(pair,{raw:hex},commit);
        });
      }),button('Check status',()=>checkSaved(true),true));
  }
  resume.append(note(ready?'Both signatures are ready in this tab. Review before sending.':
    'The browser saved only the reveal. Sign the identical funding transaction again in UniSat, then choose whether to broadcast.'),
    button(ready?'Review broadcast':'Sign original funding',async b=>{
      const w=provider();
      if(!(await w.getAccounts())?.length)await w.requestAccounts();
      await fundingGuard(w,r);
      if(pendingCommit?.id===r.parent){offerBroadcast(w,pendingCommit);return}
      b.textContent='Approve funding in UniSat';
      const commit=await signature(w,pair.commit,opts);
      unchanged(r);
      pendingCommit={id:r.parent,raw:commit.raw};
      offerBroadcast(w,pendingCommit);
    }));
  resume.append(button('Clear cancelled submission',async()=>{
    await navigator.locks.request(key,async()=>{
      unchanged(r);
      check(await submission(r)==='missing','Bitcoin status changed. Check again.');
      unchanged(r);
      if(confirm('Only clear if UniSat confirms funding was never sent. You need the saved reveal if funding appears later. Have you saved the reveal?')){
        unchanged(r);localStorage.removeItem(key);pendingCommit=null;resume.hidden=true;
      }
    });
  },true));
}
let checking=false;
async function checkSaved(manual=false){
  if(checking||(!manual&&(busy||reviewingRetry)))return;
  reviewingRetry=false;
  clearTimeout(timer);
  checking=true;
  try{
    const r=saved();if(!r)return;
    const state=await submission(r);
    if(saved()?.id!==r.id||(!manual&&busy))return;
    if(state==='missing'||state==='unspent'){
      const {pair,hex}=await verifiedRecord(r);
      if(saved()?.id!==r.id||(!manual&&busy))return;
      if(state==='missing'){resumeFunding(r,pair,hex);return}
      pendingCommit=null;
      recovery('Funding found. Send only the saved reveal through mempool.space. No new funding or signatures.');
      resume.append(subject(r.opts.question),row('Reveal fee',sats(pair.reveal.fee)),el('code',pair.address),
        button('Send signed reveal only',async()=>{
          await navigator.locks.request(key,async()=>{
            unchanged(r);
            check(await submission(r)==='unspent','Funding status changed. Check again.');
            unchanged(r);
            await submit(hex,r.id,'Reveal');
            recovery('Reveal submitted. Waiting for confirmation.');
          });
        }));
      return;
    }
    if(state!=='seen'){
      recovery('Explorers disagree. Keep this tab open and do not pay again.');return;
    }
    pendingCommit=null;
    const result=await post('track',{id:r.id});
    if(saved()?.id!==r.id)return;
    if(result?.id===r.id&&result.verified===true&&result.status==='confirmed'&&result.network==='mainnet'){
      localStorage.removeItem(key);resume.hidden=true;
      await window.refreshArchive?.();
      if(manual||(!field.value&&!busy&&panel.hidden))location.hash=r.id;
    }else {
      recovery('Reveal received. Waiting for Bitcoin confirmation.');
      if(result?.tracking===true)window.refreshArchive?.();
    }
  }catch{if(!resume.hidden&&(manual||!busy))recovery('Could not verify this submission. Keep your saved reveal and check status again.')}
  finally{
    checking=false;
    if(!resume.hidden)timer=setTimeout(()=>{if(!document.hidden&&!busy)checkSaved()},60000);
  }
}
window.satWallet={review,reset,get busy(){return busy}};
try{
  recovery();
  if(!resume.hidden)timer=setTimeout(checkSaved,500);
}catch{
  resume.hidden=false;
  resume.replaceChildren(note('Recovery storage unavailable. Enable site storage before signing.'));
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!resume.hidden&&!busy)checkSaved()});
