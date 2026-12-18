"""Static dictionary for Tapscript. No spelling, ID or page comes from the caller."""
from collections import defaultdict

def arrange(mapping, packed, extended=False):
    """Use table position as the canonical ID for the first 450 targets."""
    rows=[]
    freq=defaultdict(int)
    for word,target in mapping.items():
        a,b,c=packed(word)
        rows.append((a,b,c,target))
        if not a:freq[b+c]+=1
    # For colliding sums assign the respective spellings to separate
    # pages. Prefer double-chunk rows so page three needs only singles
    # and triples. All comparisons recheck the other chunks exactly.
    rows.sort(key=lambda r:(bool(r[0]),-freq[r[1]+r[2]],not r[1],r[1]+r[2]))
    first={};second={};third={};used=set()
    pages=[second]
    for a,b,c,t in rows:
        k=b+c
        if not a and len(first)<450 and k not in first and t not in used:
            first[k]=(c if b else 0,t)
            used.add(t)
        elif not a and len(second)<300 and k not in second:
            second[k]=(c if b else 0,t)
        elif extended and not a:
            # Extra full two-chunk pages for the larger v15 lexicon.
            if len(pages)==1 or k in pages[-1] or len(pages[-1])>=300:
                pages.append({})
            pages[-1][k]=(c if b else 0,t)
        else:
            assert a or not b
            k=-(a+b+c) if a else c
            assert k not in third
            third[k]=(c,b,t)
    ids={first[k][1]:i+1 for i,k in enumerate(sorted(first))}
    for w in sorted(set(mapping.values())-ids.keys()):
        ids[w]=len(ids)+1
    t1,t3=map(sorted,(first,third))
    assert sum(map(len,(t1,*pages,t3)))==len(mapping)
    return ids,[
        [t1,[first[k][0] for k in t1]],
        *[[keys,[page[k][0] for k in keys],[ids[page[k][1]] for k in keys]]
          for page in pages for keys in [sorted(page)]],
        [t3,[ids[third[k][2]] for k in t3],[third[k][0] for k in t3 if k<0],
         [third[k][1] for k in t3 if k<0]]]

def _size(n):
    return 1 if 0<=n<=16 else 1+(abs(n).bit_length()+8)//8

def _table(cols,op,num,pick):
    # Emit columns backwards. Reuse earlier literals only when it saves bytes.
    seen={}
    values=[x for col in reversed(cols) for x in reversed(col)]
    for i,x in enumerate(values):
        if x in seen and (1 if i-seen[x]<=2 else _size(i-seen[x]-1)+1) < _size(x):
            pick(i-seen[x]-1)
        elif i and abs(x-values[i-1])==1 and _size(x)>2:
            op(0x76,0x8b if x>values[i-1] else 0x8c)
        else:num(x)
        seen[x]=i

def emit_lookup(tables,N,op,num,pick,drop):
    # Exactly 42 chunks on altstack, no padding below. At most
    # 2 scratch + 42 chunks + 14 ids + 14 results + 900 entries + 6 working cells.
    for _ in range(3*N):op(0x6c)
    for _ in range(N):op(0)
    def shift(n):
        if n==1:op(0x8b)
        elif n==-1:op(0x8c)
        elif n:num(n);op(0x93)
    for serial,cols in enumerate(tables):
        n=len(cols[0])
        size=sum(map(len,cols))
        assert size<=900
        _table(cols,op,num,pick)
        for i in range(N):
            base=size+N+3*i
            if serial==len(tables)-1:
                pick(base+2);op(0x73,0x92,0x63)
                pick(base+2);op(0x93);pick(base+1);op(0x93,0x8f,0x67)
                pick(base);op(0x68)
            else:
                pick(base);pick(base+2);op(0x93)
            # The running pointer includes the query, pointer, and query
            # copy. One 2DUP then sets up each search comparison.
            num(3)
            left=n-1
            while left:
                step=left+1-(1<<(left.bit_length()-1))
                op(0x6e);shift(step);op(0x79,0xa2)
                if step==1:op(0x93)
                else:op(0x63);shift(step);op(0x68)
                left-=step
            # [query,pointer] -> [pointer,exact primary match].
            op(0x7d,0x8c,0x79,0x87)
            if serial<len(tables)-1:
                pick(base+4);op(0x91,0x9a)
                pick(base+3);op(0x92,0x63);pick(base+2);op(0x67,0,0x68)
                pick(2);shift(n);op(0x79,0x87,0x9a)
            else:
                # Only negative keys have auxiliary columns. Do not
                # access these until the primary key has matched.
                op(0x63);pick(base+3);op(0x92,0x63)
                pick(base+1);pick(1);shift(2*n-1);op(0x79,0x87)
                pick(base+3);pick(2);shift(2*n+len(cols[2]));op(0x79,0x87,0x9a)
                op(0x67);pick(base+2);op(0x91,0x68,0x67,0,0x68)
            op(0x63)
            if serial==0:shift(-2)
            else:shift((2*n if serial<len(tables)-1 else n)-3);op(0x79)
            op(0x67,0x75);pick(size+i);op(0x68,0x6b)
        drop(size+N)
        if serial==len(tables)-1:drop(3*N)
        for _ in range(N):op(0x6c)
    return [len(cols[0]) for cols in tables]
