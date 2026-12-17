"""Local-only inscription browser. The HTTP service never generates an answer."""
import cover
import argparse, json, mimetypes, os, re, signal, sqlite3, threading, time, uuid, webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from ask import PIN
from inscribe import chain, envelope, quote
from verify import verify, display
from wire import HERE, H
from wire_auth import check

FIELDS='id question status answer created height commit bytes vbytes fee error inscription block source cover'.split()
def public(record):
    return {k:record.get(k) for k in FIELDS}

def prompt(text):
    if not isinstance(text,str) or not re.search('[a-zA-Z]', text) or not text.isascii():
        raise ValueError('Include an English word and use printable ASCII.')
    q=text.encode()
    envelope(q)
    return q

class History:
    def __init__(self,connection,engine,code,tests):
        self.db,self.engine,self.code,self.tests=connection,engine,code,tests
        self.lock=threading.RLock()
        self.db.execute('CREATE TABLE IF NOT EXISTS ledger(txid TEXT PRIMARY KEY, request TEXT UNIQUE, record TEXT NOT NULL)')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.next_block=None
        # The database is an index. Reconcile it with accepted witnesses.
        for test in tests.values():
            self.update(test,source='test')
        live=set()
        for rec in engine.recover():
            live.add(rec['id'])
            self.update(rec)
        for rec in self.rows():
            if rec['source']=='user' and rec['id'] not in live:
                self.unavailable(rec)
        if any(row['status']=='pending' for row in self.rows()):
            self.next_block=time.monotonic()+10

    def rows(self):
        return [json.loads(s) for (s,) in self.db.execute('SELECT record FROM ledger ORDER BY rowid DESC')]

    def store(self,rec,request=None):
        with self.db:
            self.db.execute('INSERT INTO ledger VALUES (?,?,?) ON CONFLICT(txid) DO UPDATE SET record=excluded.record',
                            (rec['id'],request,json.dumps(public(rec))))
    def unavailable(self,rec):
        rec.update(status='failed',answer=None,height=None,block=None,error='Cannot verify this reveal against the local chain. Reopen to retry.')
        self.store(rec)
    def update(self,record,source='user'):
        row=public(record)
        existing=self.db.execute('SELECT record FROM ledger WHERE txid=?',(row['id'],)).fetchone()
        row.update(source=source,status='pending',verified=False,error=None,answer=None)
        if existing:
            row['created']=json.loads(existing[0])['created']
        if row['height'] is not None:
            ids,answer=display(record['post'],self.code)
            row.update(status='confirmed',answer=answer,tokens=ids,verified=True)
        self.store(row)
        return row

    def enqueue(self,text,key):
        q=prompt(text)
        if not isinstance(key,str) or str(uuid.UUID(key))!=key:
            raise ValueError('A unique request ID is required.')
        with self.lock:
            seen=self.db.execute('SELECT record FROM ledger WHERE request=?',(key,)).fetchone()
            if seen:
                entry=json.loads(seen[0])
                check(entry['question']==text,'This request ID belongs to a different question.')
                return entry
            rec=self.engine.submit(q,self.code)
            rec.update(question=text,created=int(time.time()),status='pending',source='user')
            self.store(rec,key)
            if self.next_block is None:
                self.next_block=time.monotonic()+10
            return public(rec)

    def tick(self):
        with self.lock:
            if self.next_block is None or time.monotonic()<self.next_block:return
            self.next_block=time.monotonic()+10
            self.engine.mine()
            more=False
            for entry in self.rows():
                if entry['status']=='pending':
                    try:
                        row=self.update(self.engine.get(entry['id']))
                        more |= row['status']=='pending'
                    except (RuntimeError,ValueError,OSError,IndexError):
                        self.unavailable(entry)
            if not more:self.next_block=None

    def listing(self):
        with self.lock:
            rows=self.rows()
            # Questions from the running app come first. Keep the separate
            # benchmark in its original order, including unrelated controls.
            rows=[r for r in rows if r['source']=='user']+[r for r in reversed(rows) if r['source']=='test']
            return dict(height=self.engine.height(),items=rows)

    def detail(self,txid,raw=False):
        with self.lock:
            if not self.db.execute('SELECT 1 FROM ledger WHERE txid=?',(txid,)).fetchone():
                raise KeyError
            source='test' if txid in self.tests else 'user'
            try:
                rec=self.tests[txid] if source=='test' else self.engine.get(txid)
                return rec['raw'] if raw else self.update(rec,source)
            except (ValueError,RuntimeError,OSError,IndexError):
                item=json.loads(self.db.execute('SELECT record FROM ledger WHERE txid=?',(txid,)).fetchone()[0])
                self.unavailable(item)
                if raw:raise KeyError
                return item

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,content,status=200,mime='application/json',download=None,art=False):
        if not isinstance(content,bytes):
            content=json.dumps(content,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',len(content))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        policy="default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
        if art:
            policy="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
        self.send_header('Content-Security-Policy',policy)
        if download:self.send_header('Content-Disposition','attachment; filename="'+download+'"')
        self.end_headers()
        self.wfile.write(content)

    def route(self):
        target=urlsplit(self.path)
        path=target.path
        host=self.headers.get('Host')
        port=self.server.server_port
        if (host not in ('127.0.0.1:'+str(port),'localhost:'+str(port))
            or self.headers.get('Sec-Fetch-Site','none') not in ('same-origin','none')
            or (self.command=='POST' and self.headers.get('Origin')!='http://'+host)):
            return self.send(dict(error='Use this local app directly.'),403)
        history=self.server.history
        if self.command=='POST':
            if path!='/api/questions':raise KeyError
            n=int(self.headers.get('Content-Length',0))
            if not 1<=n<=1024 or self.headers.get_content_type()!='application/json' or self.headers.get('Transfer-Encoding'):
                return self.send(dict(error='Use a small JSON request.'),400)
            data=json.loads(self.rfile.read(n))
            check(isinstance(data,dict) and set(data)=={'question','requestId'},'Invalid submission.')
            return self.send(history.enqueue(data['question'],data['requestId']),201)
        if path=='/api/questions':return self.send(history.listing())
        if path=='/api/quote':
            q=prompt(parse_qs(target.query).get('question',[''])[0])
            return self.send(quote(q,history.code))
        match=re.fullmatch('/content/([0-9a-f]{64})i0',path)
        if match:
            item=history.detail(match[1])
            if not item.get('cover') or not item.get('verified'):raise KeyError
            # Engine.get just checked that the historical bytes are this exact template.
            return self.send(cover.body(item['question'].encode()),mime=cover.MIME.decode(),art=True)
        match=re.fullmatch('/r/tx/([0-9a-f]{64})',path)
        if match:
            item=history.detail(match[1])
            if not item.get('verified'):raise KeyError
            return self.send(history.detail(match[1],True))
        match=re.fullmatch('/api/questions/([0-9a-f]{64})(/raw)?',path)
        if match:
            txid,download=match.groups()
            rec=history.detail(txid,bool(download))
            if download:return self.send((rec+'\n').encode(),200,'text/plain',txid+'.hex')
            return self.send(rec)
        if path=='/':path='/index.html'
        if path not in ['/index.html','/app.js','/replay.js','/style.css','/horizon.svg','/mark.svg']:raise KeyError
        return self.send((HERE/'web'/path[1:]).read_bytes(),200,mimetypes.guess_type(path)[0])
    def do_GET(self):
        try:self.route()
        except KeyError:self.send(dict(error='The requested item was not found.'),404)
        except (ValueError,UnicodeError):self.send(dict(error='Check the question, length and request ID.'),400)
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as error:
            print('Request failed',type(error).__name__,flush=True)
            self.send(dict(error='Local regtest unavailable. Check the archive before retrying.'),503)
    do_POST=do_GET

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=18452)
    ap.add_argument('--data',type=Path,default=HERE/'local-data')
    ap.add_argument('--open',action='store_true')
    args=ap.parse_args()
    os.umask(0o077)
    code=(HERE/'generator.tapscript').read_bytes()
    check(H(code).hex()==PIN,'unexpected generator')
    tests={}
    print('Checking the original v12 regtest history in Bitcoin Core…',flush=True)
    verify(HERE/'evidence',False,tests)
    args.data.mkdir(mode=0o700,parents=True,exist_ok=True)
    done=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_:done.set())
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server,chain(args.data/'core') as engine,closing(sqlite3.connect(args.data/'history.sqlite',check_same_thread=False)) as db:
        server.history=History(db,engine,code,tests)
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        print('SAT0SHI v12 • regtest only •',url,flush=True)
        if args.open:webbrowser.open(url)
        server.timeout=.25
        while not done.is_set():
            server.handle_request()
            try:server.history.tick()
            except (RuntimeError,ValueError,OSError):print('Local block unavailable. Retrying.',flush=True)

if __name__=='__main__':main()
