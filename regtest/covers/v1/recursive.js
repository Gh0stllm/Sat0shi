
window.readAnswer=async()=>{
 const m=location.pathname.match(/\/([a-f0-9]{64})i0\/?$/);
 if(!m)throw Error('Open the confirmed inscription.');
 const response=await fetch('/r/tx/'+m[1],{credentials:'omit'});
 if(!response.ok)throw Error('Reveal unavailable');
 const record=await window.replaySAT0SHI(await response.json());
 if(record.id!==m[1]||record.question!==document.getElementById('question').textContent)throw Error('Question mismatch');
 return record.answer;
};
