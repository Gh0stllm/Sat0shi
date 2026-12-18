"""Observe each score before OP_2DUP, compare against uncompressed matrix multiplication."""
import struct,subprocess,json,os
from model16 import V16,OUT,HERE,H,check,np,K

def audit():
    m=V16()
    records=json.loads((OUT/'core.json').read_bytes())
    check(records['model']==m.pin.hex(),'wrong model')
    source=(HERE.parent/'regtest/core_subset.cpp').read_text()
    needle='valtype vch2 = stacktop(-1);'
    offset=source.index(needle,source.index('case OP_2DUP:'))+len(needle)
    hook="""
        if (pend-pc>=2 && pc[0]==OP_LESSTHAN && pc[1]==OP_IF) {
            const int32_t value=CScriptNum(vch2,true).getint();
            std::cout.write(reinterpret_cast<const char*>(&value),sizeof(value));
        }
"""
    # Build a local observer. The production compiler and signed scripts never change.
    (OUT/'observed.cpp').write_text(source[:offset]+hook+source[offset:])
    driver=(HERE.parent/'v14/stream.cpp').read_text().replace('../regtest/core_subset.cpp','observed.cpp')
    (OUT/'observe.cpp').write_text(driver)
    subprocess.run(['clang++','-std=c++20','-O2','-I',str(HERE.parent/'regtest'),
                    str(OUT/'observe.cpp'),'-o',str(OUT/'observe')],check=True)
    scripts=bytearray();expected=[]
    for r in records['rows']:
        q=r['q'];i=m.route(q)
        code=m.program(q)
        check(H(code).hex()==r['program_sha256'],'program hash')
        scripts.extend(struct.pack('<IB',len(code),len(q))+q.encode()+code)
        flags=m.flags(q)
        values=np.array([int(w in flags) for w in m.c.adapter.m['vocab']],dtype=int)
        latent=2*values[m.c.flags].max(axis=1)-1
        dense=2*np.unpackbits(m.c.weights[i],axis=1,bitorder='little').astype(int)-1
        z=2*m.bias+dense@latent
        for k in np.flatnonzero(values):
            for j,v in m.c.adapter.m['rows'][k]:z[j]+=2*v
        for j,clauses in m.side.items():
            z[j]+=2*sum(v for terms,v in clauses if set(terms)<=flags)
        expected.append(z)
    obs=subprocess.run([str(OUT/'observe')],input=bytes(scripts),capture_output=True,check=True,
                       env=dict(os.environ,SAT0SHI_ID_TRACE='1'),timeout=90)
    matrix=np.frombuffer(obs.stdout,dtype='<i4').reshape(-1,K)
    check(np.array_equal(matrix,expected),'dense score mismatch')
    report=dict(model=m.pin.hex(),scripts=int(matrix.shape[0]),columns=K,matched=int(matrix.size),
        score_sha256=H(obs.stdout).hex(),packed_weights_sha256=H((HERE.parent/'v15/local-data/weights.bin').read_bytes()).hex())
    (OUT/'results/scores.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
if __name__=='__main__':audit()
