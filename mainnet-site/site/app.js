(()=>{
'use strict';
const $ = id => document.getElementById(id);
const all = css => Array.from(document.querySelectorAll(css));
const fmt = n => Number(n).toLocaleString('en-US');
const mobile = matchMedia('(max-width: 900px)');
const validID = id => typeof id==='string' && /^[a-f0-9]{64}$/.test(id);
const create = (tag, text, className) => {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
};
function icon(link) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#' + link);
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}
function copyButton(value, title, withLabel = false) {
  const b = create('button', undefined, withLabel ? '' : 'icon');
  b.title = title;
  b.setAttribute('aria-label', title);
  b.append(icon('copy'));
  if (withLabel) b.append(title);
  b.onclick = async () => {
    try {
      await navigator.clipboard.writeText(value);
      toast('Copied to clipboard');
    } catch {
      toast('Could not copy. Select the text to copy it manually.');
    }
  };
  return b;
}
let toastTimer;
function toast(message) {
  $('toast').textContent = message;
  $('toast').hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 2600);
}
async function api(path, options = {}) {
  const r = await fetch('/api/' + path, {cache:'no-store', signal:AbortSignal.timeout(20000), ...options});
  if (r.status === 429) {
    const seconds = Number(r.headers.get('Retry-After'));
    const wait = seconds > 0 ? Math.ceil(seconds) : 30;
    const error = Error('Too many requests. Try again in ' + wait + ' seconds.');
    error.wait = wait * 1000;
    throw error;
  }
  if (r.status===404)throw Object.assign(Error(path==='lookup'?'No matching SAT0SHI reveal found on Bitcoin mainnet.':'No confirmed SAT0SHI inscription found on Bitcoin mainnet.'),{status:404});
  const data = await r.json().catch(() => { throw Error('The reader is unavailable.'); });
  if (!r.ok) throw Error(data.error || 'Unable to complete request.');
  return data;
}
function drawer(open) {
  const visible = mobile.matches ? open : !document.body.classList.contains('folded');
  document.body.classList.toggle('drawer', mobile.matches && open);
  $('sidebar').inert = !visible;
  $('main').inert = mobile.matches && open;
  $('toggle').setAttribute('aria-expanded', String(visible));
  $('veil').hidden = !mobile.matches || !open;
  if (open && mobile.matches) $('closeSide').focus();
}
function closeDrawer() {
  const wasOpen = !$('veil').hidden;
  drawer(false);
  if (wasOpen) $('toggle').focus();
}
mobile.addEventListener('change', closeDrawer);
$('toggle').onclick = () => {
  if (!mobile.matches) document.body.classList.toggle('folded');
  drawer(true);
};
$('closeSide').onclick = $('veil').onclick = closeDrawer;
$('how').onclick = () => $('guide').showModal();
$('closeGuide').onclick = () => $('guide').close();
$('guide').onclick = e => {
  if (e.target !== $('guide')) return;
  const b = $('guide').getBoundingClientRect();
  if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) $('guide').close();
};
document.addEventListener('keydown', e => {
  if ($('guide').open || $('finder').open) return;
  if (e.key === 'Escape') closeDrawer();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    newQuestion();
  }
});
if (!/mac|iphone|ipad/i.test(navigator.platform)) document.querySelector('kbd').textContent = 'Ctrl K';

let archive=[], current='', timer, generation=0, detail=0, more=false, loadingMore=false, ready=false;
let pending=[], partial=false, pages=1;
const isPending=item=>item?.network==='mainnet' && item.status==='pending' && item.witnessVerified===true &&
  validID(item.id) && typeof item.question==='string' && /^[ -~]{1,96}$/.test(item.question);
const isConfirmed=item=>item?.network==='mainnet' && item.status==='confirmed' && item.verified===true &&
  isIdBlock(item) && item.inscription===item.id+'i0' && typeof item.question==='string' && !!item.question && typeof item.answer==='string' && !!item.answer;
const isIdBlock=item=>validID(item.id)&&validID(item.block)&&Number.isSafeInteger(item.height)&&item.height>=709632;
function renderArchive(){
  const list=$('archive'), pos=$('history').scrollTop, text=$('lookup').value.trim().toLowerCase();
  const waiting=pending.filter(item=>item.question.toLowerCase().includes(text)||item.id.includes(text));
  const count=n=>ready?fmt(n)+(more||partial?'+':''):'—';
  $('pendingTotal').textContent=(text?fmt(waiting.length)+' / ':'')+count(pending.length);
  const pool=document.createDocumentFragment();
  for(const item of waiting){
    const a=create('a');
    a.href='https://mempool.space/tx/'+item.id;
    a.target='_blank';
    a.rel='noopener noreferrer';
    a.title='View pending reveal on mempool.space · '+item.id;
    const meta=create('div',undefined,'row-meta');
    meta.append(create('span','Pending','state'),create('span',item.id.slice(0,6)+'…'+item.id.slice(-6)+' ↗'));
    a.append(create('div',item.question,'summary'),meta);
    pool.append(a);
  }
  if(!ready)pool.append(create('p',$('reload').hidden?'Checking Bitcoin…':'Mempool unavailable'));
  else if(!waiting.length)pool.append(create('p',text?'No pending matches':more||partial?'No pending questions in these results':'No pending questions'));
  if(partial)pool.append(create('p','Some reveals could not be checked. Retrying…'));
  $('mempool').replaceChildren(pool);
  const shown=archive.filter(item=>!text||[item.question,item.answer,item.id,item.inscription,item.block,item.height].some(v=>String(v).toLowerCase().includes(text)));
  $('total').textContent=(text?fmt(shown.length)+' / ':'')+count(archive.length);
  const content=document.createDocumentFragment();
  for(const item of shown){
    const a=create('a');
    a.href='#'+item.id;
    a.title=item.question;
    if(item.id===current)a.setAttribute('aria-current','page');
    a.onclick=()=>{closeDrawer();if(item.id===current)read(item.id)};
    const meta=create('div',undefined,'row-meta');
    meta.append(create('span','Confirmed','state confirmed'),create('span','#'+fmt(item.height)));
    a.append(create('div',item.question,'summary'),meta);
    content.append(a);
  }
  if(!shown.length){
    const empty=create('div',undefined,'empty');
    empty.append(icon(text?'search':'block'));
    if(text)empty.append(create('strong','No confirmed matches'));
    else if(more||partial)empty.append(create('p','No confirmed questions in these results.'));
    else if(ready)empty.append(create('strong','No confirmed questions yet'),create('p','SAT0SHI inscriptions appear here after Bitcoin confirms their reveal transaction.'));
    else empty.append(create('p',$('reload').hidden?'Loading archive…':'The archive is unavailable.'));
    content.append(empty);
  }
  if(more){
    const b=create('button',loadingMore?'Loading…':'Load earlier','new earlier');
    b.disabled=loadingMore;
    b.onclick=()=>refresh(true);
    content.append(b);
  }
  list.replaceChildren(content);
  $('history').scrollTop=pos;
}
$('lookup').oninput=()=>{$('history').scrollTop=0;renderArchive()};
async function refresh(earlier=false){
  clearTimeout(timer);
  if(document.hidden)return;
  const run=++generation;
  loadingMore=earlier;
  if(earlier)renderArchive();
  let delay=60000;
  try{
    // Refresh all loaded pages together so an older pending reveal can migrate.
    const rows=new Map();
    let next='', incomplete=false, loaded=0;
    const wanted=pages+(earlier?1:0);
    do{
      const data=await api('questions'+(next?'?before='+next:''));
      if(run!==generation)return;
      if(data.network!=='mainnet'||!Array.isArray(data.items)||!Array.isArray(data.pending))throw Error('Cannot verify Bitcoin questions.');
      for(const item of data.pending)if(isPending(item))rows.set(item.id,item);
      for(const item of data.items)if(isConfirmed(item))rows.set(item.id,item);
      incomplete ||= data.unavailable>0;
      loaded++;
      next=data.more&&validID(data.before)&&next!==data.before?data.before:'';
    }while(next && loaded<wanted);
    pages=loaded;
    more=!!next;
    partial=incomplete;
    archive=[...rows.values()].filter(isConfirmed);
    pending=[...rows.values()].filter(isPending);
    if(pending.length||partial)delay=20000;
    ready=true;
    $('connection').textContent='Bitcoin mainnet';
    $('connection').className='state confirmed';
    $('reload').hidden=true;
    $('height').textContent='Ordinals';
  }catch(e){
    if(run!==generation)return;
    delay=e.wait||30000;
    $('connection').textContent='Archive offline';
    $('connection').className='state failed';
    $('height').textContent='';
    $('reload').hidden=false;
    archive=[];pending=[];partial=false;ready=false;more=false;
    if(earlier)toast(e.message);
  }finally{
    if(run===generation){
      loadingMore=false;
      renderArchive();
      if(!document.hidden)timer=setTimeout(()=>refresh(),delay);
    }
  }
}
window.refreshArchive=()=>refresh();
$('reload').onclick=window.refreshArchive;
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(timer);else refresh()});

const field=$('prompt'), review=$('review');
let busy=false;
function showError(message){
  $('inputError').textContent=message;
  $('inputError').hidden=!message;
}
function validate(){
  const q=field.value.trim(),words=q.match(/[a-z0-9]+/gi)||[],bytes=new TextEncoder().encode(q).length;
  $('words').textContent=words.length+' / 14 words';
  $('bytes').textContent=bytes+' / 96 bytes';
  $('words').classList.toggle('failed',words.length>14);
  $('bytes').classList.toggle('failed',bytes>96);
  let problem='';
  if(q){
    if(/[^ -~]/.test(q))problem='Use printable ASCII on one line. Replace curly quotes and symbols.';
    else if(!/[a-z]/i.test(q))problem='Include an English word in your question.';
    else if(words.length>14||bytes>96)problem='Use up to 14 words and 96 ASCII characters.';
    else if(words.some(w=>w.length>15))problem='Each word can have up to 15 letters or digits.';
  }
  field.setAttribute('aria-invalid',String(!!problem));
  showError(problem);
  review.disabled=!!problem||!q||busy||field.readOnly||field.disabled;
  return review.disabled?'':q;
}
function locked(){return busy||field.readOnly||field.disabled||window.satWallet?.busy===true}
field.oninput=()=>{
  if(locked())return;
  window.satWallet?.reset?.();
  validate();
};
field.onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing){
    e.preventDefault();
    if(!e.repeat&&!review.disabled&&!locked())$('questionForm').requestSubmit();
  }
};
$('questionForm').onsubmit=async e=>{
  e.preventDefault();
  if(locked()||review.disabled)return;
  const q=validate();
  if(!q)return;
  if(typeof window.satWallet?.review!=='function'){showError('The wallet is unavailable. Refresh before reviewing.');return;}
  busy=true;
  field.disabled=true;
  review.disabled=true;
  review.firstElementChild.textContent='Reviewing…';
  try{await window.satWallet.review(q)}
  catch{if($('walletPanel').hidden)showError('Wallet review was interrupted. Check UniSat before retrying.')}
  finally{
    busy=false;
    field.disabled=false;
    review.disabled=locked();
    review.firstElementChild.textContent='Review fee';
  }
};
function newQuestion(){
  closeDrawer();
  if(!locked()){
    window.satWallet?.reset?.();
    field.value='';
    validate();
  }
  if(current)location.hash='ask';else if(!locked())field.focus();
}
$('ask').onclick=newQuestion;
document.querySelector('.brand').onclick=closeDrawer;

const finder=$('finder');
$('find').onclick=()=>{
  $('findError').hidden=true;
  finder.showModal();
  $('identifier').focus();
};
$('closeFind').onclick=()=>finder.close();
$('lookupForm').onsubmit=async e=>{
  e.preventDefault();
  if($('lookupButton').disabled)return;
  const id=$('identifier').value.trim().toLowerCase().replace(/i0$/,'');
  $('findError').hidden=true;
  $('lookupButton').disabled=true;
  $('identifier').readOnly=true;
  $('lookupButton').textContent='Checking Bitcoin…';
  try{
    if(!validID(id))throw Error('Use a 64-character transaction ID or the inscription ID ending in i0.');
    const item=await api('lookup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})});
    if(isPending(item)&&item.id===id){
      if(finder.open){
        finder.close();
        document.body.classList.remove('folded');
        drawer(true);
        $('lookup').value='';
        $('history').scrollTop=0;
        toast('Reveal found in the Bitcoin mempool.');
      }
      await refresh();
      return;
    }
    if(!isConfirmed(item)||item.id!==id)throw Error('This inscription could not be verified on Bitcoin mainnet.');
    refresh();
    if(finder.open){
      finder.close();
      if(current===id)read(id);else location.hash=id;
    }
  }catch(e){
    $('findError').textContent=e.message;
    $('findError').hidden=false;
  }finally{
    $('lookupButton').disabled=false;
    $('identifier').readOnly=false;
    $('lookupButton').textContent='Find inscription';
  }
};
function entry(label, value, copy = false) {
  const row = create('div'), data = create('dd');
  data.append(create('span',value));
  if (copy) data.append(copyButton(value,'Copy ' + label.toLowerCase()));
  row.append(create('dt',label),data);
  return row;
}
function result(item) {
  const card = create('section',undefined,'result');
  const heading = create('h2','SAT0SHI · v12','label');
  const mark = create('img');
  mark.src = '/mark.svg';
  mark.alt = '';
  heading.prepend(mark);
  card.append(heading);
  if (item.status === 'confirmed' && item.verified === true && item.answer) {
    heading.append(copyButton(item.answer,'Copy answer'));
    card.append(create('p', item.answer));
    const seal = create('span','Verified by browser replay','verified');
    seal.prepend(icon('check'));
    card.append(seal);
    if (Array.isArray(item.tokens) && item.tokens.length) {
      const debug = create('details');
      debug.append(create('summary','Execution word IDs'));
      const runs = Array.isArray(item.tokens[0]) ? item.tokens : [item.tokens];
      for (const run of runs) debug.append(create('p',run.join(' ')));
      card.append(debug);
    }
  }
  return card;
}
function receipt(item) {
  const list = create('dl');
  if (item.inscription) list.append(entry('Inscription ID', item.inscription, true));
  if (item.commit) list.append(entry('Commit TX', item.commit, true));
  list.append(entry('Reveal TX',item.id,true));
  if (item.block) list.append(entry('Block hash',item.block,true));
  if (item.created) list.append(entry('Recorded',new Date(item.created * 1000).toLocaleString()));
  list.append(entry('Reveal size',fmt(item.bytes)+' bytes'));
  const actions = create('div',undefined,'actions');
  const raw = create('a','Raw reveal');
  raw.prepend(icon('download'));
  raw.href = '/api/questions/' + item.id + '/raw';
  raw.download = item.id + '.hex';
  const ask = create('button','Ask another');
  ask.prepend(icon('plus'));
  ask.onclick = newQuestion;
  if(item.cover && item.verified) {
    const open=create('a','Open cover');
    open.prepend(icon('block'));
    open.href='/content/'+item.inscription;
    open.target='_blank';open.rel='noopener';
    actions.append(open);
  }
  for(const [label,href] of [['Bitcoin transaction','https://mempool.space/tx/'+item.id],['Ordinals','https://ordinals.com/inscription/'+item.inscription]]){
    const external=create('a',label);external.href=href;external.prepend(icon('up'));external.target='_blank';external.rel='noopener noreferrer';actions.append(external);
  }
  if(item.status==='confirmed')actions.append(raw);
  actions.append(copyButton(location.href,'Copy link',true),ask);
  return [create('h2','Transaction details','label'),list,actions];
}
async function read(id){
  const request=++detail;
  $('reader').replaceChildren(create('p','Checking the Bitcoin transaction…','empty'));
  try{
    const item=await api('questions/'+id);
    if(request!==detail||id!==current)return;
    if(!isConfirmed(item)||item.id!==id||!validID(item.commit))throw Error('Cannot verify this mainnet inscription.');
    const raw=await fetch('/api/questions/'+id+'/raw',{cache:'no-store',signal:AbortSignal.timeout(20000)});
    if(!raw.ok)throw Error('Reveal unavailable. Try again in a moment.');
    const replay=await window.replaySAT0SHI(await raw.text());
    if(request!==detail||id!==current)return;
    if(['id','commit','question','answer','tokens','inscription'].some(k=>JSON.stringify(replay[k])!==JSON.stringify(item[k])))throw Error('Browser replay differed from the recorded answer. Answer withheld.');
    const line=create('div',undefined,'eyebrow');
    line.append(create('span','Confirmed','state confirmed'),create('span','Block #'+fmt(item.height)),create('span','Bitcoin mainnet'));
    const top=create('div',undefined,'read-top');
    const written=create('div',undefined,'answer-text');
    written.append(create('h1',replay.question),result(item));
    if(item.cover===true){
      const art=create('iframe');
      art.title='Interactive inscription cover';
      art.src='/content/'+item.inscription;
      top.classList.add('has-cover');
      top.append(art);
    }
    top.append(written);
    $('reader').replaceChildren(line,top,...receipt(item));
  }catch(error){
    if(request!==detail||current!==id)return;
    if(error.status===404){
      history.replaceState(null,'','#ask');
      route();
      toast('No confirmed mainnet inscription found for that link.');
      return;
    }
    const fail=create('div',error.message,'fail');
    const retry=create('button','Try again');
    retry.onclick=()=>read(id);
    fail.append(retry);
    $('reader').replaceChildren(fail);
  }
}
function route(){
  closeDrawer();
  const hash=location.hash.slice(1).toLowerCase().replace(/i0$/,'');
  current=validID(hash)?hash:'';
  $('page').textContent=current?'Answer reader':'New question';
  $('reader').hidden=!current;
  $('compose').hidden=!!current;
  $('area').scrollTop=0;
  document.title='SAT0SHI · '+$('page').textContent+' · Bitcoin mainnet';
  if(current)read(current);
  else if(hash==='ask'&&!mobile.matches&&!locked())field.focus({preventScroll:true});
  renderArchive();
}
window.addEventListener('hashchange',route);
validate();
route();
refresh();
})();
