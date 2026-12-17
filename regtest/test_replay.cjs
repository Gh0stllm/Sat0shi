// Validate the JS reader across all stored reveals including the inscription path.
const assert=require('node:assert/strict');
global.window=global;
require('./web/replay.js');
const base='http://127.0.0.1:'+Number(process.argv[2]||18452)+'/api/questions';
(async()=>{
  let count=0, inscribed=0;
  for(const row of (await (await fetch(base)).json()).items){
    if(row.status!=='confirmed')continue;
    const text=(await (await fetch(base+'/'+row.id+'/raw')).text()).trim();
    const details=await (await fetch(base+'/'+row.id)).json();
    const replay=await replaySAT0SHI(text);
    for (const k of ['commit','inscription','id','question','answer','tokens'])assert.deepEqual(replay[k],details[k],k);
    await assert.rejects(()=>replaySAT0SHI(text.slice(0,-132)+'ffff'+text.slice(-128)));
    await assert.rejects(()=>replaySAT0SHI(text.slice(0,-20)));
    if(row.inscription){
      inscribed++;
      const question=Buffer.from(row.question).toString('hex');
      await assert.rejects(()=>replaySAT0SHI(text.replace(question,'21'+question.slice(2))));
    }
    count++;
  }
  console.log(JSON.stringify({all_matches:count,inscribed,rejected_program_mutations:count,rejected_truncations:count,rejected_body_changes:inscribed}));
  assert(count>=43);
})().catch(err=>{console.error(err);process.exitCode=1});
