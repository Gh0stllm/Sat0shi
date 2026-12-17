// Run from mainnet-site with node test/browser.mjs. Isolated Chrome profile,
// in-memory Bitcoin fixtures and a disposable signer. No real wallet or RPC.
import {strict as assert} from 'node:assert';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {chromium} from 'playwright-core';
import {mockSigner} from './core.mjs';
import {buildLeaf} from '../leaf.mjs';
import {outputKey,plan} from '../psbt.mjs';
import {replay} from '../reader.mjs';

const origin='https://sat0shi.invalid';
const signer=mockSigner();
const {address,publicKey}=signer;
const coin={txid:'01'.repeat(32),vout:1,sats:100000,confirmed:true,script:'5120'+outputKey(address,publicKey),address};
const larger={...coin,txid:'02'.repeat(32),sats:175000};
const dust={...coin,txid:'03'.repeat(32),sats:1500};
const question='How does a Bitcoin miner work?';
const expected=plan({address,publicKey,question,utxo:coin,rate:1,leafHex:buildLeaf(question,outputKey(address,publicKey))});
const sha=b=>createHash('sha256').update(b).digest();
function txid(raw){
  // Single input, empty scriptSig, one or two P2TR outputs.
  const b=Buffer.from(raw,'hex');
  assert.equal(b.readUInt16BE(4),1);
  assert.equal(b[6],1);
  assert.equal(b[43],0);
  const count=b[48];assert([1,2].includes(count));
  const end=49+43*count;
  for(let pos=49;pos<end;pos+=43)assert.equal(b[pos+8],34);
  const stripped=Buffer.concat([b.subarray(0,4),b.subarray(6,end),b.subarray(-4)]);
  return sha(sha(stripped)).reverse().toString('hex');
}
const base={network:'mainnet',verified:true,block:'88'.repeat(32),height:925000,question:'Invisible',answer:'Forbidden'};
const rejected=['pending','testnet','unverified'].map((reason,i)=>{
  const id=String(i+1).repeat(64);
  return {...base,id,inscription:id+'i0',network:reason==='testnet'?'testnet':'mainnet',
    status:reason==='pending'?'pending':'confirmed',verified:reason!=='unverified'};
});
const assets=new Set(['index.html','wallet.js','app.js','replay.js','wallet.css','style.css','horizon.svg','mark.svg']);
const csp=readFileSync('site/_headers','utf8').match(/Content-Security-Policy: (.*)/)[1];
let signed=0,prepared=0,funding=0,tracked=0,permit=false,confirmed=false,item;
let found;
const sent=[],errors=[];
let attemptsToRelay=0,allowRecovery=false,ambiguous=false;
const recoveryTest=process.env.SAT0SHI_RECOVERY==='1';
const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-extensions','--host-resolver-rules=MAP * ~NOTFOUND']});
const context=await browser.newContext({serviceWorkers:'block',viewport:{width:1440,height:920}});
try{
  await context.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname;
    const json=data=>route.fulfill({json:data});
    try{
      if(url.href==='https://mempool.space/api/tx'){
        assert(permit);assert(signed===4||signed===5);assert(sent.length<2);
        assert.equal(req.method(),'POST');
        const raw=req.postData(),id=txid(raw);
        const prev=Buffer.from(raw,'hex').subarray(7,39).reverse().toString('hex');
        assert.equal(prev,sent.length?sent[0].id:coin.txid);
        assert.equal(id,sent.length?expected.reveal.id:expected.commit.id);
        attemptsToRelay++;
        if(recoveryTest&&[1,3].includes(attemptsToRelay))return route.abort();
        sent.push({id,raw});
        return route.fulfill({body:id,headers:{'Access-Control-Allow-Origin':'*'}});
      }
      assert.equal(url.origin,origin);
      if(req.method()==='GET'){
        const file=path==='/'?'index.html':path.slice(1);
        if(assets.has(file))return route.fulfill({path:'site/'+file,headers:file==='index.html'?{'Content-Security-Policy':csp}:{}});
        if(path==='/favicon.ico')return route.fulfill({status:204});
        if(path==='/api/questions'){
          const pending=tracked&&!confirmed?[{id:item.id,question,network:'mainnet',status:'pending',witnessVerified:true}]:[];
          if(found)pending.push(found);
          return json({network:'mainnet',items:confirmed?[item,...rejected]:rejected,pending:[...pending,...rejected],more:false});
        }
        if(confirmed&&path==='/api/questions/'+item.id)return json(item);
        if(confirmed&&path==='/api/questions/'+item.id+'/raw')return route.fulfill({body:sent[1].raw,contentType:'text/plain'});
      }
      assert.equal(req.method(),'POST');
      const data=req.postDataJSON();
      if(path==='/api/lookup'){
        assert.equal(data.id,'ef'.repeat(32));
        found={id:data.id,question:'What is <script> in Bitcoin?',network:'mainnet',status:'pending',witnessVerified:true};
        return route.fulfill({status:202,json:{tracking:true,...found}});
      }
      if(path==='/api/prepare'){
        assert.deepEqual(data,{question,key:'00'.repeat(32)});prepared++;
        return json({leafHex:buildLeaf(data.question,data.key)});
      }
      if(path==='/api/funding'){
        assert.deepEqual(data,{address});funding++;
        return json({coins:[larger,dust,coin],minimumFee:1,halfHourFee:2});
      }
      if(path==='/api/submission'){
        assert.deepEqual(data,{id:expected.reveal.id,parent:expected.commit.id});
        return json({...data,state:ambiguous?'unknown':['missing','unspent','seen'][sent.length]});
      }
      if(path==='/api/track'){
        assert.equal(sent.length,2);assert.deepEqual(data,{id:sent[1].id});
        tracked++;return json(confirmed?item:{tracking:true});
      }
      assert.fail('Unexpected route '+path);
    }catch(e){errors.push(e);await route.abort();}
  });
  await context.exposeBinding('signFixture',(_,psbt,options)=>{
    assert.equal(sent.length,0);
    const part=!allowRecovery&&signed%2===0?expected.reveal:expected.commit;
    assert.equal(psbt,part.psbt,'Unexpected transaction or signing order');
    const result=signer.signPsbt(psbt,options);
    signed++;
    return result;
  });
  await context.addInitScript(({address,publicKey})=>{
    window.calls=[];
    window.steps=[];
    window.connected=true;
    const wallet={
      getChain:async()=>window.correctChain?{enum:'BITCOIN_MAINNET',network:'livenet'}:{enum:'BITCOIN_TESTNET',network:'testnet'},
      getAccounts:async()=>window.connected?[address]:[],
      requestAccounts:async()=>{
        if(window.denyConnect)throw {code:4001,message:'User rejected the request'};
        window.connected=true;return [address];
      },
      getPublicKey:async()=>publicKey,
      signPsbts:async()=>{throw Error('Native batch signing is forbidden')},
      signPsbt:async(psbt,options)=>{
        const stage=options.toSignInputs[0].tapLeafHashToSign?'reveal':'funding';
        window.steps.push(stage);
        if(window.failNext?.stage===stage){
          const error=window.failNext;window.failNext=null;throw error;
        }
        if(window.invalidReveal&&stage==='reveal')return psbt;
        return window.signFixture(psbt,options);
      },pushTx:()=>{throw Error("Unexpected wallet broadcast")}
    };
    window.unisat=Object.fromEntries(Object.entries(wallet).map(([name,fn])=>[name,(...args)=>{
      window.calls.push(name);return fn(...args);
    }]));
  },{address,publicKey});
  const page=await context.newPage();
  page.on('pageerror',e=>errors.push(e));
  page.setDefaultTimeout(5000);
  const panel=page.locator('#walletPanel');
  const click=name=>panel.getByRole('button',{name}).click();
  const sign=panel.getByRole('button',{name:'Sign with UniSat'});
  const attempts=()=>page.evaluate(()=>window.steps);
  const count=name=>page.evaluate(method=>window.calls.filter(x=>x===method).length,name);
  async function observeReplay(){
    await page.evaluate(()=>{
      const replay=window.replaySAT0SHI;
      window.replaySAT0SHI=async raw=>{
        const result=await replay(raw);
        window.steps.push('replay complete');
        return result;
      };
    });
  }
  try{
    await page.goto(origin);
    await page.waitForSelector('#connection.confirmed',{state:'attached'});
    assert.equal(await page.locator('#archive a').count(),0);
    assert.match(await page.locator('.empty strong').innerText(),/No confirmed/);
    await page.click('#toggle');
    await page.click('#find');
    await page.fill('#identifier','ef'.repeat(32)+'i0');
    await page.click('#lookupButton');
    await page.locator('#mempool a').waitFor();
    assert.equal(await page.locator('#mempool .summary').innerText(),found.question);
    assert.equal(await page.locator('#mempool script').count(),0);
    assert.equal(await page.locator('#archive a').count(),0);
    found=null;
    await page.evaluate(()=>window.refreshArchive());
    assert.equal(await page.locator('#mempool a').count(),0);
    for(const [width,height] of [[1440,920],[375,812]]){
      await page.setViewportSize({width,height});
      assert(await page.locator('#prompt').isVisible());
      assert(await page.locator('#review').isDisabled());
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.fill('#prompt',question);assert.equal(prepared,0);
    assert.deepEqual(await page.evaluate(()=>window.calls),[],'No wallet probes on load or during typing');
    await page.click('#review');
    await panel.getByText('Select Bitcoin mainnet in UniSat.').waitFor();
    assert.deepEqual([prepared,funding,signed,sent.length],[1,0,0,0]);
    await page.evaluate(()=>window.correctChain=true);
    await click('Try again');
    await panel.getByText('Total network fee').first().waitFor();
    assert.deepEqual([prepared,funding,signed,sent.length],[2,1,0,0]);
    assert.equal(await count('requestAccounts'),0,'Already connected');
    assert(await page.locator('#review').isDisabled());
    const summary=panel.locator('summary').filter({hasText:'Fee & funding details'});
    const rate=panel.locator('#feeRate'),input=panel.locator('#fundingCoin');
    if(!await rate.isVisible())await summary.click();
    const selected=()=>input.locator('option:checked').textContent();
    assert.equal(await rate.inputValue(),'1');
    assert.equal(await input.locator('option').count(),2,'Exclude the undersized input');
    assert.match(await selected(),/100,000|01010101/,'Select smallest eligible input even if unsorted');
    await input.selectOption({index:1});
    assert.match(await selected(),/175,000|02020202/);
    for(const invalid of ['0','1.5','10001','100']){
      await rate.fill(invalid);
      assert(!await sign.isVisible()||await sign.isDisabled(),'Do not sign invalid or unaffordable rates');
    }
    await rate.fill('5');
    assert.equal(await input.locator('option').count(),1);
    assert.match(await selected(),/175,000|02020202/);
    await rate.fill('1');
    await input.selectOption({index:0});
    await summary.click();
    assert.equal(await count('signPsbt'),0);
    await observeReplay();
    await page.evaluate(()=>window.failNext={stage:'reveal',code:-32602,message:'specialized leaves require an explicit tapLeafHashToSign DO_NOT_RENDER_RAW_PAYLOAD'});
    await sign.click();
    await panel.getByText(/Reveal signature.*could not match the Taproot script/).waitFor();
    assert(!(await panel.innerText()).includes('DO_NOT_RENDER_RAW_PAYLOAD'));
    assert.deepEqual([signed,sent.length],[0,0]);
    assert.deepEqual(await attempts(),['reveal']);
    await page.evaluate(()=>window.invalidReveal=true);
    await sign.click();
    await panel.getByText(/Reveal signature failed transaction verification/).waitFor();
    assert.deepEqual(await attempts(),['reveal','reveal'],'Unsigned PSBT must stop funding');
    await page.evaluate(()=>{
      window.invalidReveal=false;
      window.failNext={stage:'funding',code:4001,message:'User rejected the request DO_NOT_RENDER_RAW_PAYLOAD'};
    });
    await sign.click();
    await panel.getByText(/Funding signature.*declined or cancelled/).waitFor();
    assert(!(await panel.innerText()).includes('DO_NOT_RENDER_RAW_PAYLOAD'));
    assert.deepEqual(await attempts(),['reveal','reveal','reveal','replay complete','funding']);
    assert.deepEqual([signed,sent.length],[1,0]);
    await click('Sign funding');
    await panel.getByText('Both signatures verified').waitFor();
    assert.deepEqual([signed,sent.length],[2,0]);
    assert.deepEqual(await attempts(),['reveal','reveal','reveal','replay complete','funding','funding']);
    assert.equal(await count('signPsbts'),0);
    assert.equal(await count('pushTx'),0);
    assert.equal(await count('requestAccounts'),0);

    // Discard the unbroadcast pair. Exercise first-time connection and the
    // uninterrupted path, with both prompts triggered by a single site click.
    await page.reload();
    await page.evaluate(()=>{window.correctChain=true;window.connected=false;window.denyConnect=true});
    assert.deepEqual(await page.evaluate(()=>window.calls),[]);
    await page.fill('#prompt',question);
    await page.click('#review');
    await panel.getByRole('button',{name:'Try again'}).waitFor();
    assert.equal(await count('requestAccounts'),1);
    assert.deepEqual(await attempts(),[]);
    await page.evaluate(()=>window.denyConnect=false);
    await click('Try again');
    await sign.waitFor();
    assert.equal(await count('requestAccounts'),2);
    await observeReplay();
    for(const [width,height] of [[1440,920],[735,923],[375,812],[320,680]]){
      await page.setViewportSize({width,height});
      await page.waitForFunction(()=>innerWidth>900||document.getElementById('sidebar').getBoundingClientRect().right<=0);
      assert(await panel.locator('details').evaluate(d=>!d.open));
      assert(await panel.evaluate(p=>p.scrollWidth<=p.clientWidth),'Review must fit '+width);
      assert(await sign.isVisible());
      if(process.env.SAT0SHI_REVIEW_SHOTS)await page.screenshot({path:'/tmp/sat0shi-review-'+width+'.png'});
    }
    await page.setViewportSize({width:375,height:812});
    await sign.click();
    await panel.getByText('Both signatures verified').waitFor();
    assert.deepEqual(await attempts(),['reveal','replay complete','funding']);
    assert.deepEqual([signed,sent.length],[4,0]);
    assert.equal(await count('signPsbts'),0);
    assert.equal(await count('pushTx'),0);
    assert.match(await panel.getByRole('button',{name:/Broadcast both/}).innerText(),
      new RegExp(expected.fee.toLocaleString('en-US')+' sats'));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    permit=true;await click('Broadcast both');
    if(recoveryTest){
      const resume=page.locator('#resumePanel');
      const check=async()=>resume.getByRole('button',{name:'Check status'}).click();
      await resume.getByText(/Funding submission uncertain/).waitFor();
      assert.equal(sent.length,0);
      ambiguous=true;await check();
      await resume.getByText(/Explorers disagree/).waitFor();
      assert.equal(await resume.locator('button.primary').count(),0);
      ambiguous=false;await check();
      await resume.getByText('Review broadcast').waitFor();
      await page.reload();
      await page.evaluate(()=>window.correctChain=true);
      allowRecovery=true;
      await resume.getByRole('button',{name:'Sign original funding'}).click();
      await resume.getByText('Ready to broadcast').waitFor();
      assert.deepEqual(await attempts(),['funding']);
      assert.equal(sent.length,0);assert.equal(signed,5);
      await resume.getByRole('button',{name:/Broadcast both/}).click();
      await resume.getByText(/Reveal submission uncertain/).waitFor();
      await check();
      assert.equal(sent.length,1);
      await resume.getByRole('button',{name:'Send signed reveal only'}).click();
      await resume.getByText(/Reveal submitted/).waitFor();
      assert.equal(attemptsToRelay,4);
    }else await page.locator('#resumePanel').getByText(/Submitted\. The question/).waitFor();
    assert.equal(sent.length,2);
    item={...base,...await replay(sent[1].raw),status:'confirmed',cover:false,bytes:sent[1].raw.length/2};
    assert.equal(item.question,question);assert.equal(item.id,sent[1].id);
    await page.reload();
    await page.locator('#resumePanel').getByText(/Waiting for Bitcoin confirmation/).waitFor();
    assert.equal(await page.locator('#archive a').count(),0);
    await page.setViewportSize({width:375,height:812});
    await page.click('#toggle');
    const link=page.locator('#mempool a');
    await link.waitFor();
    assert.equal(await link.count(),1);
    assert.equal(await link.locator('.summary').innerText(),question);
    assert.equal(await link.getAttribute('href'),'https://mempool.space/tx/'+item.id);
    assert.equal(await page.locator('#pendingTotal').innerText(),'1');
    await page.fill('#lookup','unrelated');
    assert.equal(await link.count(),0);
    await page.fill('#lookup','miner');
    assert.equal(await link.count(),1);
    await page.fill('#lookup','');
    await page.click('#closeSide');
    confirmed=true;
    await page.locator('#resumePanel').getByRole('button',{name:'Check status'}).click();
    await page.locator('#resumePanel').waitFor({state:'hidden'});
    await page.setViewportSize({width:1440,height:920});
    await page.locator('#archive a').waitFor();
    assert.equal(await link.count(),0);
    assert.equal(await page.locator('#pendingTotal').innerText(),'0');
    const autoReader=page.url().endsWith('#'+item.id);
    assert(autoReader,'Manual confirmation must open the reader');
    await page.locator('#reader .verified').waitFor();
    assert.equal(await page.locator('#archive a').count(),1);
    assert.equal(await page.locator('#reader h1').innerText(),question);
    assert.deepEqual([signed,sent.length,tracked],[recoveryTest?5:4,2,2]);
    assert.equal(await page.evaluate(()=>localStorage.getItem('sat0shi.bitcoin.reveal.v1')),null);
    assert.deepEqual(errors,[]);
    console.log({offline:true,autoReader,desktop:true,mobile:true,wrongChainRejected:true,archiveFiltered:true,signed,simulatedBroadcasts:sent.length,tracked,verifiedReplay:true});
  }catch(e){
    console.error(errors,await page.locator('#walletPanel,#resumePanel,#reader').allTextContents());throw e;
  }
}finally{
  signer.destroy();await browser.close();
}
