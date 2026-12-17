"""Isolated persistence and submission checks for HTML cards. No public network."""
from contextlib import closing
import sqlite3,json,tempfile,uuid
from pathlib import Path
from server import History,prompt
from inscribe import chain,quote
from wire import HERE
from wire_auth import check
import cover

def run():
    code=(HERE/'generator.tapscript').read_bytes()
    tests=['What is a halving?','What is a UTXO?','What is <script> & Bitcoin?']
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)
        dbpath=path/'questions.sqlite'
        ids=[str(uuid.uuid4()) for _ in tests]
        for text in ['too '*15,'A'*16, ' ', '☃', 'a\nb', '8'*14, 'a '*49]:
            try:prompt(text)
            except ValueError:continue
            raise ValueError('accepted invalid question')
        check(b'&lt;script&gt; &amp;' in cover.body(tests[-1].encode()),'escaping')
        with chain(path/'core') as engine, closing(sqlite3.connect(dbpath)) as db:
            db1=History(db,engine,code,{})
            pending=[db1.enqueue(t,k) for t,k in zip(tests,ids)]
            for text,key,expected in zip(tests,ids,pending):
                check(db1.enqueue(text,key)==expected and expected['status']=='pending' and expected['answer']==None and expected['cover'],'duplicate request')
            try:db1.enqueue(tests[0],ids[1])
            except ValueError:pass
            else:raise AssertionError('duplicate conflict')
            check(len(db1.listing()['items'])==3,'unexpected count')
        with chain(path/'core') as engine, closing(sqlite3.connect(dbpath)) as db:
            db2=History(db,engine,code,{})
            check(all(db2.detail(p['id'])['status']=='pending' for p in pending),'pending reload')
            db2.next_block=0;db2.tick()
            confirmed=[db2.detail(p['id']) for p in pending]
            check(all(r['status']=='confirmed' and r['cover'] and r['verified'] for r in confirmed),'mined')
            check(len({r['block'] for r in confirmed})==1,'batch')
        with chain(path/'core') as engine, closing(sqlite3.connect(dbpath)) as db:
            db3=History(db,engine,code,{})
            for row,t,k in zip(confirmed,tests,ids):
                check(db3.detail(row['id'])==row and db3.enqueue(t,k)['id']==row['id'],'persistent history')
            with closing(sqlite3.connect(':memory:')) as fresh:
                db4=History(fresh,engine,code,{})
                check(len(db4.rows())==3,'rebuild')
                for row in confirmed:
                    check(db4.detail(row['id'])['answer']==row['answer'],'witness recovery')
        print(json.dumps(dict(html_questions=3,pending_recovered=3,confirmed_recovered=3,
                deduplicated_requests=6,replayed_without_database=3,input_escaping=True,
                invalid_prompts_rejected=7,chain='regtest'),indent=2))
if __name__=='__main__':run()
