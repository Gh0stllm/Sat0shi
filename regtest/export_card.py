"""Create a portable local replay using the *actual* HTML and raw test reveal.
The appended offline helper and raw file are for this download only.
"""
from pathlib import Path
import json,re,sys
from urllib.request import build_opener,ProxyHandler
from wire import HERE
from wire_auth import check
import cover
opener=build_opener(ProxyHandler({}))
def get(path):
    with opener.open('http://127.0.0.1:18452/'+path,timeout=10) as response:
        return response.read()
def main():
    identifier=json.loads((HERE/'evidence/browser.json').read_text())['txid']
    check(re.fullmatch('[0-9a-f]{64}',identifier),'id')
    record=json.loads(get('api/questions/'+identifier))
    check(record['verified'] and record['status']=='confirmed' and record['cover'],'no confirmed cover')
    raw=json.loads(get('r/tx/'+identifier))
    check(re.fullmatch('[0-9a-f]{180000,230000}',raw),'transaction encoding')
    body=get('content/'+identifier+'i0')
    check(body==cover.body(record['question'].encode('ascii')),'cover changed')
    (HERE/'evidence/inscribed.html').write_bytes(body)
    (HERE/'evidence/sample.hex').write_text(raw+'\n')
    script="""<script>
    // This portable copy has the raw test transaction attached for offline replay.
    window.readAnswer=async()=>{
      const r=await window.replaySAT0SHI('RAW');
      if(r.id!=='ID'||r.question!==document.getElementById('question').textContent)throw Error('Wrong reveal');
      return r.answer;
    };
    </script>""".replace('RAW',raw).replace('ID',identifier)
    (HERE/'SAT0SHI-card.html').write_bytes(body+script.encode())
    print(identifier,record['question'])
if __name__=='__main__':main()
