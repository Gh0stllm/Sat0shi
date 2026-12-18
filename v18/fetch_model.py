"""Fetch an immutable, safetensors-only Qwen snapshot. No HF credentials."""
from pathlib import Path
import hashlib,json,subprocess,concurrent.futures,sys
from acquire import HOME

MODEL=HOME/'local-data'/'base'
def download(item):
    path=MODEL/item['path']
    def ok(p):
        if not p.exists() or p.stat().st_size!=item['size']:return False
        h=hashlib.sha256() if len(item['digest'])==64 else hashlib.sha1(('blob %d\0'%item['size']).encode())
        with p.open('rb') as f:
            for chunk in iter(lambda:f.read(4194304),b''):h.update(chunk)
        return h.hexdigest()==item['digest']
    if ok(path):return
    tmp=path.with_suffix('.part-'+path.name)
    u='https://huggingface.co/{repo}/resolve/{revision}/'.format(**manifest)+path.name
    subprocess.run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--retry','3','--max-time','600',u,'-o',str(tmp)],check=True)
    if not ok(tmp):raise ValueError(item['path'])
    tmp.replace(path)
manifest=json.loads((HOME/'teacher.json').read_text())
if __name__=='__main__':
    MODEL.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        list(pool.map(download,(f for f in manifest['files'] if len(sys.argv)==1 or f['path'] in sys.argv[1:])))
    print('model files verified')
