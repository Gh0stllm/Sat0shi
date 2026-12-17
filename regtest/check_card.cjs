const fs=require('node:fs'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url');
let chromium;
({chromium}=require('playwright-core'));
(async()=>{
  const browser=await chromium.launch({headless:true,channel:'chrome'});
  try{
    const expected=JSON.parse(fs.readFileSync('evidence/browser.json'));
    const page=await browser.newPage({viewport:{width:680,height:680},offline:true});
    const external=[];page.on('request',r=>{if(!r.url().startsWith('file:'))external.push(r.url())});
    await page.goto(pathToFileURL(process.cwd()+'/SAT0SHI-card.html').href);
    assert.equal(await page.locator('#question').textContent(),expected.question);
    await page.screenshot({path:'evidence/portable.png'});
    await page.click('#flip');await page.waitForSelector('p:visible');
    assert.equal(await page.locator('p').innerText(),expected.answer);
    assert.deepEqual(external,[]);
    console.log('OK • offline question and reply',expected.txid);
  } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
