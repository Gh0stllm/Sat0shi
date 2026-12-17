const fs=require('node:fs'), assert=require('node:assert/strict');
let chromium;
({chromium}=require('playwright-core'));
const root='http://127.0.0.1:'+Number(process.argv[2])+'/';
const data=JSON.parse(fs.readFileSync(0,'utf8'));
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try {
  const page=await browser.newPage({viewport:{width:768,height:768}});
  page.on('pageerror',e=>console.error('script error',e.message));
  page.on('console',m=>{if(m.type()==='error')console.error('browser error',m.text().slice(0,220))});
  for (const row of data) {
   const uri=root+'content/'+row.id+'i0';
   const r=await page.goto(uri);
   assert.equal(r.status(),200);
   assert.equal((await page.locator('h1').textContent()),row.question);
   const name=row.question.includes('UTXO')?'cover':row.question.length>60?'cover-long':'cover-mining';
   await page.screenshot({path:'evidence/'+name+'.png'});
   const validated=await page.evaluate(async()=>await window.readAnswer());
   assert.equal(validated,row.answer);
   await page.click('#flip');
   await page.waitForSelector('p:visible');
   assert.equal(await page.locator('p').innerText(),row.answer);
   assert(await page.evaluate(()=>document.querySelector('p').offsetHeight<=document.querySelector('section').clientHeight+1));
   if(name==='cover')await page.screenshot({path:'evidence/cover-answer.png'});
   await page.click('#flip');assert(await page.locator('h1').isVisible());
   console.error('passed',name);
  }
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
