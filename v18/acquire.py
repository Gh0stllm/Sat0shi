"""Verify immutable data sources before processing. Never execute dataset code."""
import argparse
from pathlib import Path
import json,hashlib,subprocess,concurrent.futures
HOME=Path(__file__).resolve().parent
SOURCES=json.loads((HOME/'sources.json').read_text())
ROOT=HOME/'local-data'/'sources'

def verify(path,item):
    if not path.is_file() or path.stat().st_size!=item['size']:return False
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
    return h.hexdigest()==item['sha256']

def fetch(item):
    ROOT.mkdir(parents=True,exist_ok=True)
    path=ROOT/(item['name']+'.parquet')
    if not verify(path,item):
        url='https://huggingface.co/datasets/{dataset}/resolve/{revision}/{path}'.format(**item)
        tmp=path.with_suffix('.download')
        subprocess.run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--max-time','600','--retry','3',url,'-o',str(tmp)],check=True)
        if not verify(tmp,item):raise ValueError(item['name']+' checksum')
        tmp.replace(path)
    import pyarrow.parquet as pq
    p=pq.ParquetFile(path)
    return dict(group=item['group'],name=path.name,rows=p.metadata.num_rows,bytes=path.stat().st_size,sha256=item['sha256'],columns=p.schema_arrow.names)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('names',nargs='*')
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args()
    selected=[i for i in SOURCES if not args.names or i['name'] in args.names]
    if args.names and len(selected)!=len(set(args.names)):raise ValueError('Unknown source')
    ROOT.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        report=list(pool.map(fetch,selected))
    (ROOT.parent/('subset.json' if args.names else 'verified.json')).write_text(json.dumps(report,indent=2)+'\n')
    print('Verified',len(report),'files,',sum(r['rows'] for r in report),'records')
