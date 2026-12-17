'use strict';
const $ = id => document.getElementById(id);
const all = css => Array.from(document.querySelectorAll(css));
const fmt = n => Number(n).toLocaleString('en-US');
const mobile = matchMedia('(max-width: 900px)');
const validID = id => /^[a-f0-9]{64}$/.test(id);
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
  const data = await r.json().catch(() => { throw Error('The local reader is unavailable.'); });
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
  if ($('guide').open) return;
  if (e.key === 'Escape') closeDrawer();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    newQuestion();
  }
});
if (!/mac|iphone|ipad/i.test(navigator.platform)) document.querySelector('kbd').textContent = 'Ctrl K';

let archive = [], scope = 'all', current = '', lastList = '', loadIndex = 0, timer;
let detailIndex = 0, detailSignature = '', waiting = false;
const statusLabel = state => ({confirmed:'Confirmed',pending:'Pending',failed:'Failed'})[state] || 'Unknown';
function badge(state) {
  return create('span', statusLabel(state), 'state ' + state);
}
function renderArchive() {
  const text = $('lookup').value.toLowerCase().trim();
  const showing = archive.filter(item => (scope === 'all' || scope === item.status) &&
    (!text || [item.question,item.answer,item.id,item.commit,item.inscription,item.block,item.height]
      .some(field => String(field || '').toLowerCase().includes(text))));
  $('total').textContent = text || scope !== 'all' ? showing.length + ' / ' + archive.length : fmt(archive.length);
  const pending = archive.filter(i => i.status === 'pending').length;
  $('pendingCount').textContent = pending ? fmt(pending) : '';
  const list = $('archive');
  const pos = list.scrollTop, focus = list.contains(document.activeElement) && document.activeElement.hash;
  const frag = document.createDocumentFragment();
  for (const item of showing) {
    const link = create('a');
    link.href = '#' + item.id;
    link.title = item.question;
    if (item.id === current) link.setAttribute('aria-current', 'page');
    const meta = create('div', undefined, 'row-meta');
    const detail = [];
    if (item.source === 'test') detail.push('Test');
    if (item.height != null) detail.push('#' + fmt(item.height));
    else if (item.created) detail.push(new Date(item.created * 1000).toLocaleTimeString([], { hour:'2-digit', minute:'2-digit' }));
    meta.append(badge(item.status), create('span', detail.join(' · ')));
    link.append(create('div', item.question, 'summary'), meta);
    link.onclick = () => {
      closeDrawer();
      if (current === item.id) {
        $('area').scrollTop = 0;
        read(item.id);
      }
    };
    frag.append(link);
  }
  if (!showing.length) {
    const message = text ? 'No matches in this view.' : scope === 'pending' ? 'No pending questions.' :
      scope === 'confirmed' ? 'No confirmed questions yet.' : 'Your first inscription will appear here.';
    frag.append(create('p', message, 'empty'));
  }
  list.replaceChildren(frag);
  list.scrollTop = pos;
  if (focus) Array.from(list.children).find(el => el.hash === focus)?.focus({preventScroll:true});
}
function filter(value) {
  scope = value;
  for (const b of all('[data-scope]')) b.setAttribute('aria-pressed', String(scope === b.dataset.scope));
  $('archive').scrollTop = 0;
  renderArchive();
}
for (const b of all('[data-scope]')) b.onclick = () => filter(b.dataset.scope);
$('lookup').oninput = () => filter(scope);

async function refresh() {
  clearTimeout(timer);
  const i = ++loadIndex;
  try {
    const data = await api('questions');
    if (i !== loadIndex) return;
    $('height').textContent = 'Block #' + fmt(data.height);
    $('connection').textContent = 'Local node';
    $('connection').className = 'state confirmed';
    $('reload').hidden = true;
    const sig = JSON.stringify(data.items);
    if (sig !== lastList) {
      archive = data.items;
      lastList = sig;
      renderArchive();
    }
    if (current && !waiting) {
      const row = archive.find(item => item.id === current);
      if (row && key(row) !== detailSignature) read(current);
    }
  } catch {
    if (i !== loadIndex) return;
    $('connection').textContent = 'Offline';
    $('connection').className = 'state failed';
    $('height').textContent = '';
    $('reload').hidden = false;
    if (!lastList) $('archive').replaceChildren(create('p','Cannot reach the local node.','empty'));
  } finally {
    if (i === loadIndex) timer = setTimeout(refresh, document.hidden ? 15000 : archive.some(x => x.status === 'pending') ? 1800 : 5000);
  }
}
$('reload').onclick = refresh;
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });

let quote = null, quoteVersion = 0, debounce, submitting = false, retry = null;
const prompt = $('prompt');
function showError(text) {
  $('inputError').textContent = text;
  $('inputError').hidden = !text;
}
function updateQuote(immediate = false) {
  const version = ++quoteVersion;
  clearTimeout(debounce);
  const q = prompt.value.trim(), words = q.match(/[a-z0-9]+/gi) || [];
  const bytes = new TextEncoder().encode(q).length;
  $('words').textContent = words.length + ' / 14 words';
  $('bytes').textContent = bytes + ' / 96 bytes';
  $('words').classList.toggle('failed', words.length > 14);
  $('bytes').classList.toggle('failed', bytes > 96);
  let error = '';
  if (q) {
    if (/[^ -~]/.test(q)) error = 'Use one line of printable ASCII text. Replace curly quotes and symbols.';
    else if (!/[a-z]/i.test(q)) error = 'Include an English word in your question.';
    else if (words.length > 14 || bytes > 96) error = 'Use up to 14 words and 96 ASCII characters.';
    else if (words.some(w => w.length > 15)) error = 'Each word can have up to 15 letters or digits.';
  }
  prompt.setAttribute('aria-invalid', String(!!error));
  showError(error);
  $('inscribe').disabled = true;
  $('quote').hidden = !q || !!error;
  $('quote').textContent = '';
  quote = null;
  if (error || !q) return;
  $('quote').textContent = 'Checking transaction size…';
  debounce = setTimeout(async () => {
    try {
      const data = await api('quote?question=' + encodeURIComponent(q));
      if (version !== quoteVersion) return;
      quote = {q, ...data};
      $('quote').replaceChildren(create('span','HTML cover included'), create('span',fmt(data.bytes) + ' bytes'),
        create('span',fmt(data.vbytes) + ' vB'), create('strong',fmt(data.fee) + ' test sats'));
      $('inscribe').disabled = submitting;
    } catch (e) {
      if (version !== quoteVersion) return;
      $('quote').hidden = true;
      showError(e.message + ' Edit your question to check again.');
    }
  }, immediate ? 0 : 240);
}
prompt.oninput = () => updateQuote();
prompt.onkeydown = event => {
  if (event.key === 'Enter' && !event.isComposing) {
    event.preventDefault();
    if ($('inscribe').disabled) {
      if (prompt.value.trim() && !submitting) updateQuote(true);
    } else $('questionForm').requestSubmit();
  }
};
for (const button of all('.suggestions button')) button.onclick = () => {
  if (submitting) return;
  prompt.value = button.textContent;
  updateQuote(true);
  prompt.focus();
};

$('questionForm').onsubmit = async event => {
  event.preventDefault();
  const question = prompt.value.trim();
  if (submitting || !quote || quote.q !== question || $('inscribe').disabled) return;
  if (retry?.question !== question) retry = { question, requestId:crypto.randomUUID() };
  submitting = true;
  prompt.readOnly = true;
  $('inscribe').disabled = true;
  $('inscribe').firstElementChild.textContent = 'Inscribing…';
  showError('');
  try {
    const item = await api('questions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(retry)});
    if (!validID(item.id)) throw Error('No transaction ID returned.');
    retry = null;
    $('lookup').value = '';
    archive = [item, ...archive.filter(row => row.id !== item.id)];
    lastList = '';
    filter('all');
    prompt.value = '';
    updateQuote();
    location.hash = item.id;
    refresh();
  } catch (e) {
    showError(e.message + ' Check the archive before retrying.');
    refresh();
  } finally {
    submitting = false;
    prompt.readOnly = false;
    $('inscribe').disabled = !quote;
    $('inscribe').firstElementChild.textContent = 'Inscribe';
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
  } else if (item.status === 'pending') {
    const state = create('span','Watching local blocks','verified pending');
    state.prepend(icon('clock'));
    card.append(create('p','Waiting for the reveal to confirm. The reader will replay its script as soon as it lands in a block.'), state);
  } else {
    card.append(create('p',item.error || 'The reader could not verify this answer.', 'failed'));
    const again = create('button','Refresh status');
    again.onclick = () => read(item.id);
    card.append(again);
  }
  return card;
}
function receipt(item) {
  const list = create('dl');
  if (item.inscription) list.append(entry('Inscription ID', item.inscription, true));
  else if (item.source === 'test') list.append(entry('Format','Tapscript test · No inscription'));
  if (item.commit) list.append(entry('Commit TX', item.commit, true));
  list.append(entry('Reveal TX',item.id,true));
  if (item.block) list.append(entry('Block hash',item.block,true));
  if (item.created) list.append(entry('Recorded',new Date(item.created * 1000).toLocaleString()));
  list.append(entry('Total size',fmt(item.bytes) + ' bytes · ' + fmt(item.vbytes) + ' vB'),
    entry('Total fee',fmt(item.fee) + ' test sats'));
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
  actions.append(raw,copyButton(location.href,'Copy local link',true),ask);
  return [create('h2','Transaction details','label'),list,actions];
}
const key = row => [row.status,row.block,row.height,row.error].join('/');
async function read(id) {
  const i = ++detailIndex;
  waiting = true;
  try {
    const item = await api('questions/' + id);
    if (i !== detailIndex || current !== id) return;
    if (item.id !== id) throw Error('Reader returned a different transaction.');
    if (item.status === 'confirmed') {
      const r = await fetch('/api/questions/' + id + '/raw', {cache:'no-store',signal:AbortSignal.timeout(12000)});
      if (!r.ok) throw Error('Reveal unavailable. Reopen this record to try again.');
      const replay = await window.replaySAT0SHI(await r.text());
      if (i !== detailIndex || current !== id) return;
      if (!item.verified || ['id','commit','question','answer','tokens','inscription'].some(k => JSON.stringify(replay[k]) !== JSON.stringify(item[k]))) {
        throw Error('Local replay differed from the recorded answer. Answer withheld.');
      }
      item.answer = replay.answer;
      item.tokens = replay.tokens;
    }
    const line = create('div',undefined,'eyebrow');
    line.append(badge(item.status));
    if (item.height != null) line.append(create('span','Block #' + fmt(item.height)));
    line.append(create('span',item.source === 'test' ? 'Test run · Separate regtest' : 'Bitcoin regtest'));
    const top=create('div',undefined,'read-top');
    const written=create('div',undefined,'answer-text');
    written.append(create('h1',item.question),result(item));
    if (item.cover && item.verified) {
      const art=create('iframe');
      art.title='Interactive inscription cover';
      art.src='/content/'+item.inscription;
      top.classList.add('has-cover');
      top.append(art);
    }
    top.append(written);
    $('reader').replaceChildren(line,top,...receipt(item));
    detailSignature = key(item);
  } catch (e) {
    if (i !== detailIndex || current !== id) return;
    const error = create('div',e.message,'fail');
    const retryButton = create('button','Try again');
    retryButton.onclick = () => read(id);
    error.append(retryButton);
    $('reader').replaceChildren(error);
    detailSignature = '';
  } finally {if (i === detailIndex) waiting = false;}
}
function newQuestion() {
  closeDrawer();
  if (current) location.hash = 'ask';
  else { if (!submitting) {prompt.value = ''; updateQuote();} prompt.focus(); }
}
$('ask').onclick = newQuestion;
document.querySelector('.brand').onclick = closeDrawer;
function route() {
  closeDrawer();
  const hash = location.hash.slice(1);
  current = validID(hash) ? hash : '';
  $('page').textContent = current ? 'Answer reader' : 'New question';
  $('reader').hidden = !current;
  $('compose').hidden = !!current;
  $('area').scrollTop = 0;
  detailSignature = '';
  document.title = 'SAT0SHI · ' + $('page').textContent + ' · Regtest';
  if (current) {
    $('reader').replaceChildren(create('p','Opening local inscription…','empty'));
    read(current);
  } else if (hash === 'ask' && !mobile.matches) prompt.focus({preventScroll:true});
  if (lastList || archive.length) renderArchive();
}
window.addEventListener('hashchange',route);
updateQuote();
route();
refresh();

$('closeFile').onclick=()=>$('replayDialog').close();
$('readFile').onclick=()=>$('localFile').click();
$('localFile').onchange=async ()=>{
  const file=$('localFile').files[0];
  if(!file)return;
  $('localFile').value='';
  const box=$('fileResult');
  box.replaceChildren(create('p','Reading local reveal…'));
  $('replayDialog').showModal();
  try {
    if(file.size>230000)throw Error('Invalid size');
    const res=await window.replaySAT0SHI(await file.text());
    box.replaceChildren(create('h3',res.question),create('p',res.answer),create('code',res.id));
  } catch {
    box.replaceChildren(create('p','Select a complete SAT0SHI v12 raw reveal saved as a .hex file.','failed'));
  }
};
$('export').onclick=()=>{
  const items=archive.map(row=>({...row}));
  const url=URL.createObjectURL(new Blob([JSON.stringify({network:'regtest',questions:items},null,2)],{type:'application/json'}));
  const link=create('a');link.href=url;link.download='SAT0SHI-v12-archive.json';link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
};
