"""Compile a prompt-independent two-stage word decoder to plain Tapscript."""
import zlib,os,subprocess,tempfile
from pathlib import Path
from compile_script import ROOT,emitter,read,emit_reader,N,LIMIT,arrange,dictionary,packed,emit_lookup,emit_features,emit_scores
from learn import fit,evaluate,SLOTS,render
from wire_auth import push,take,check
from wire import H
import json

def decoder_data(labels):
    # UTF-8 labels are display data only. The VM runs on token IDs.
    packed=json.dumps(labels,ensure_ascii=False,separators=(',',':')).encode()
    # Freeze the compressed bytes across different zlib implementations.
    fixed=ROOT/'display.zlib'
    data=fixed.read_bytes() if fixed.exists() else zlib.compress(packed,9)
    check(zlib.decompress(data)==packed,'display data does not match learned vocabulary')
    return b'\x00\x63'+b''.join(push(data[i:i+520]) for i in range(0,len(data),520))+b'\x68'

def lexicon(program):
    check(program[:2]==b'\x00\x63','missing vocabulary')
    pos=2;data=bytearray()
    while program[pos]!=0x68:
        part,pos=take(program,pos);data.extend(part)
    return json.loads(zlib.decompress(data))

def build(assert_tokens=None,force=None,stats=None,probe=False,slots=None,cache=None,adapter=None):
    m=read()
    check(H((ROOT/'model.json').read_bytes()).hex()=='5ae5906dfb5d4aa028762415e8a113ff4af8ae81574f0d5d67f3970ea3afe7ad','changed encoder')
    decoder=fit()
    names=decoder['topics']
    code,op,_,num,pick,drop=emitter()
    stats={} if stats is None else stats
    def mark(word):
        stats[word]=len(code)-sum(stats.values())
    code.extend(decoder_data([p['labels'] for p in decoder['phases']]))
    mark('display')
    emit_reader(N,LIMIT,op,num,pick,drop);mark('ascii')
    cfg=read('english.json')
    if adapter is None:
        ids,cols=arrange(dictionary(m),packed)
    else:
        m,words=adapter.prepare(m)
        ids,cols=arrange(words,packed,extended=True)
    emit_lookup(cols,N,op,num,pick,drop);mark('dictionary')
    count,depths=emit_features(m,cfg,ids,N,op,num,pick,drop)
    mark('features')
    raw={w:count-len(ids)+ids[w]-1 for w in ids}
    # Optional byte offsets for v13. Recording them leaves v12 byte-identical.
    def record(j, above, offsets):
        slots.append((len(code), j, above, tuple(offsets)))
    if slots is not None:
        record(-1, 0, depths)
    # A v14 compiler inserts the cached features before promotions. Reserve
    # their stack positions and follow every ROLL through the slot layout.
    if cache is not None:
        check(slots is not None and count+len(cache)<980,'invalid cache')
        count+=len(cache)
        depths=[d+len(cache) for d in depths]
        raw={w:d+len(cache) for w,d in raw.items()}
        raw.update({i:i for i in range(len(cache))})
    pos=emit_scores(m,count,depths,op,num,pick,lambda _:None,raw,record if slots is not None else None)
    if cache is not None:
        for i in range(len(cache)):cache[i]=raw.pop(i)
    raw.update(zip(m['vocab'],pos))
    if adapter is None:
        op(0x6c,0x6c,0x75,0x6c,0x64,0x75);num(names.index('unknown'));op(0x68)
    else:
        # The v15 scorer has its own out-of-domain floor.
        op(0x6c,0x6c,0x75,0x6c,0x75)
    op(0x6c,0x63,0x75);num(names.index('intro'));op(0x68)
    mark('classifier')
    def rule(topic,*clauses):
        for i,phrase in enumerate(clauses):
            for j,term in enumerate(phrase.split()):
                if term.startswith('@'):
                    pick(int(i>0)+int(j>0));num(names.index(term[1:]));op(0x9c)
                else:
                    pick(raw[term.lstrip('!')]+1+(i>0)+(j>0))
                    if term.startswith('!'):op(0x91)
                if j:op(0x9a)
            if i:op(0x9b)
        op(0x63,0x75);num(names.index(topic));op(0x68)
    if adapter is not None:
        adapter.resolve(rule)
    else:
        # Resolve competing senses and specialize low-confidence topics.
        rule('transaction','@unknown transaction','@unknown payment bitcoin')
        rule('chain','@unknown blockchain')
        rule('block','@unknown block !today')
        rule('mining','@unknown mining','miner include','miner produce','miner create','miner new')
        rule('wallet','@unknown wallet','wallet create','wallet payment','wallet sign')
        rule('signature','@unknown signature')
        rule('private','private key !lost !backup !seed !share','private signature')
        rule('public','public key !private')
        rule('seed','seed phrase','recover phrase')
        rule('node','@unknown node','node verify','node rule','node signature')
        rule('fee','@unknown fee','transaction fee !miner !pending !confirm !mempool !rbf')
        rule('rewards','miner earn','miner fee !include','miner reward','mining reward !first','miner pay !wallet')
        rule('pow','pow !pos !attack')
        rule('utxo','utxo','unspent output')
        rule('mempool','@unknown mempool')
        rule('halving','halving !first')
        rule('double','doublespend','spend twice')
        rule('author','bitcoin who create !transaction !block !wallet','creator bitcoin !identity !name','paper who write')
        rule('identity','nakamoto who !create !write !paper','satoshi identity')
        rule('paperdate','paper when','paper date')
        rule('genesis','genesis !headline !hash !message !newspaper','first block !reward !hash !headline !message')
        rule('interval','block long !confirm !first','block how often','block average time','block interval')
        rule('difficulty','difficulty !interval !time !pow')
        rule('hashrate','hashrate !attack !51')
        rule('supply','bitcoin supply !today','bitcoin 21 million','bitcoin maximum !block !transaction')
        rule('confirm','confirm !rbf !double !doublespend !waiting !pending !mempool !reorg !fee')
        rule('fee','fee input output','fee calculate !next','fee rate !pending')
        rule('pending','waiting confirm','transaction pending !cancel','payment pending')
        rule('change','change address','change output !utxo')
        rule('wallet','wallet blockchain !change !seed')
        rule('reverse','cancel transfer !pending','cancel transaction !pending !rbf')
        rule('backup','backup recover')
        rule('cpfp','child transaction fee','cpfp')
        rule('double','same coin spend','same output twice')
        rule('coinbase','transaction miner reward !fee','coinbase')
        rule('mature','coinbase spend','coinbase when','coinbase output use')
        rule('capacity','block weight !transaction','block size maximum')
        rule('hashcash','hashcash','adam pow')
        rule('header','block header !nonce !hash !merkle')
        rule('unit','sats !rate !fee !worth !release !version !bank')
        rule('identity','creator identify','nakamoto identity')
        rule('banks','trust bank')
        rule('gavin','developer maintain bitcoin')
        rule('finney','first transfer satoshi !amount !many','first receive satoshi !amount !many')
        rule('paperdate','paper year','paper publish !who !where')
        rule('title','paper cash !when !who')
        rule('headline','first block headline','first block newspaper','genesis message')
        rule('chainwork','chainwork','blockchain version','competing blockchain')
        rule('lang','language client !translation !v03')
        rule('translations','language v03')
        rule('v03','v03 !language','0 version !language !1')
        rule('translations','language 0 !1')
        rule('release','v01 !language','0 1 !language !hash !height')
        rule('mac','mac client')
        rule('mempool','node hold payment !wallet')
        for topic,keyword in [('merkle','merkle'),('spv','spv'),('reorg','reorg'),('dust','dust'),
                              ('coinjoin','coinjoin'),('lightning','lightning !channel'),('inscription','ordinals'),
                              ('logo','logo'),('taproot','taproot !schnorr !script')]:
            rule(topic,keyword)
        rule('unknown','heart','thunder','weather','market today','bitcoin market','mother','father','sister','birth','today usd',
             'today number','today wallet','profitable','recommend','fee next','address own','will hash',
             'creator leave','worth today','homework','recipe','football','medicine','joke','movie','invest')
    mark('disambiguation')
    cues=sorted({cue for p in decoder['phases'] for _,rules in p['table'] for _,_,opts in rules for cue,_ in opts})
    for cue in cues:
        pick(1+raw[cue]);op(0x6b)
    op(0x6b);drop(count+2);op(*[0x6c]*(len(cues)+1))
    mark('retain_context')
    if probe:
        # Instrumented reference build, never used for submissions.
        return bytes(code),cues
    for phase,bank in enumerate(decoder['phases']):
        def choose(base,opts,offset):
            for word,nxt in opts:
                pick(offset+cues.index(word));op(0x63);num(nxt);op(0x67)
            num(base);op(*[0x68]*len(opts))
        for above,(default,rules) in enumerate(reversed(bank['table'])):
            def sparse():
                for topic,base,opts in rules:
                    pick(above+len(cues));num(topic);op(0x9c,0x63)
                    choose(base,opts,above);op(0x67)
                num(default);op(*[0x68]*len(rules))
            def dense():
                by_topic={i:(base,opts) for i,base,opts in rules}
                for j,t in enumerate(reversed(range(len(names)))):
                    choose(*by_topic.get(t,(default,[])),above+j)
                pick(above+len(cues)+len(names));op(0x79,0x6b);drop(len(names));op(0x6c)
            start=len(code);sparse()
            if len(rules)>10 and above+len(cues)+len(names)+phase*SLOTS+6<1000:
                alt=code[start:];del code[start:];dense()
                if len(code)-start>=len(alt):code[start:]=alt
        check(len(bank['table'])+len(cues)+2+2*SLOTS<1000,'stack budget')
        mark('transitions_'+str(phase))
        num(1)
        for j in range(SLOTS):
            op(0x79) # OP_PICK from the table, using the previous word as index
            if force and force[:2]==(phase,j):op(0x75);num(force[2])
            if assert_tokens is not None:
                op(0x76);num(assert_tokens[phase][j]);op(0x9d)
            op(0x76,0x6b)
        op(0x91,0x69);drop(len(bank['table']))
        mark('walk_'+str(phase))
    drop(len(cues)+1)
    op(0x51,0)
    for _ in range(2*SLOTS):op(0x6c,0x93,0x7d,0x93,0x7c)
    op(0x75)
    mark('checksum')
    return bytes(code)

def decode_trace(line,labels):
    *flat,checksum=map(int,line.split())
    check(len(flat)==2*SLOTS and 1+sum((j+1)*w for j,w in enumerate(flat))==checksum,'invalid trace')
    seq=[flat[:SLOTS],flat[SLOTS:]]
    for values,lex in zip(seq,labels):
        check(values[-1]==0 and 0 not in values[:1],'missing sentence boundary')
        check(not any(values[values.index(0):]) and all(0<=n<len(lex) and n!=1 for n in values),'invalid label')
    return seq

def trace(script,qs=None):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'execution.script';path.write_bytes(script)
        inp='\n' if qs is None else ''.join('- - '+' '.join(f'{x:02x}' for x in q.encode('ascii'))+'\n' for q in qs)
        p=subprocess.run([str(ROOT/'trace'),str(path),'1'],input=inp,capture_output=True,text=True,
            env=dict(os.environ,SAT0SHI_ID_TRACE='1',SAT0SHI_SEQUENCE='1'),timeout=60,check=True)
        lines=p.stderr.splitlines()
        check(len(lines)==(1 if qs is None else len(qs)) and len(p.stdout.splitlines())==len(lines)
              and all(x.startswith('1 0 ') for x in p.stdout.splitlines()),'trace failure '+p.stdout[:100])
        return lines

if __name__=='__main__':
    model=fit()
    print(evaluate(model))
    stats={};program=build(stats=stats)
    print(stats,len(program),H(program).hex())
    (ROOT/'generator.tapscript').write_bytes(program)
    (ROOT/'decoder.json').write_text(json.dumps(model,separators=(',',':'))+'\n')
