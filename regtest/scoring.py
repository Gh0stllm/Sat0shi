"""Exact signed integer matrix scoring for SAT0SHI v11 Tapscript."""
from bisect import bisect_left, insort
from collections import defaultdict
from functools import lru_cache

ADD, SUB, DUP = 0x93, 0x94, 0x76


@lru_cache(None)
def _scale(n):
    """Compile x -> n*x. Script has no MUL. Use short addition chains."""
    assert n >= 1
    if n == 1:
        return ()
    if n % 2 == 0:
        return _scale(n//2) + (DUP, ADD)
    choices = [(DUP,) + _scale(n-1) + (ADD,),
               (DUP,) + _scale(n+1) + (0x7c, SUB)]
    for d in range(3, int(n**0.5)+1, 2):
        if n % d == 0:
            choices.append(_scale(d) + _scale(n//d))
    return min(choices, key=len)


@lru_cache(None)
def _advance(n,positive=True):
    """[total,x] -> [total +/- n*x,x]. All arithmetic stays integral."""
    a=ADD if positive else SUB
    return min((0x7d,)+_scale(n)+(a,0x7c),
               (0x7d,a)+(0x78,a)*(n-1)+(0x7c,),key=len)


def _promotions(depths, rows):
    """Choose a prefix to promote, including the cost of all ROLLs.

    Most PICKs in dot() have four or five live cells above the table.
    A depth of 11 or less always takes a one-byte immediate, and depths
    through 122 need at most two. Search only at compile time.
    """
    frequency = [len(row) for row in rows]
    rank = sorted(range(len(rows)), key=lambda i: -frequency[i])
    best_cost = None
    best = []
    selected = []
    for width in range(min(123, len(rows)) + 1):
        if width:
            insort(selected, depths[rank[width-1]])
        moved = []
        cost = 0
        for i in reversed(rank[:width]):
            d = depths[i]
            d += len(moved) - bisect_left(moved, d)
            if d:
                cost += 2 + (d > 16) + (d > 127)
            insort(moved, depths[i])
        for index, i in enumerate(rank):
            if index < width:
                d = index
            else:
                d = depths[i] + width - bisect_left(selected, depths[i])
            cost += frequency[i] * ((d > 11) + (d > 122))
        if best_cost is None or cost < best_cost:
            best_cost = cost
            best = rank[:width]
    return best


def emit_scores(m, count, depths, op, num, pick, drop, extra=None, slot=None):
    """Consume binary flags and put detail and selected topic on altstack."""
    k = len(m['topics'])
    assert len(m['bias']) == k+1
    assert all(0 <= depths[i] < count for i in range(len(m['rows'])))
    col = [defaultdict(list) for _ in range(k+1)]
    for i, row in enumerate(m['rows']):
        for j, w in row:
            if w:
                col[j][abs(w)].append((i, w > 0))
    # Make frequent OP_PICK indexes use 1-byte constants even with the
    # running top-two scores and accumulator above them. A true ROLL
    # permutes the flags; no extra stack space is required.
    pos = [depths[i] for i in range(len(m['rows']))]
    hot = _promotions(pos, m['rows'])
    for i in reversed(hot):
        d = pos[i]
        if d:
            num(d)
            op(0x7a)
            pos = [0 if p == d else p+(p < d) for p in pos]
            if extra is not None:
                for word,p in extra.items():extra[word]=0 if p==d else p+(p<d)

    def dot(j, above):
        num(m['bias'][j])
        if slot is not None:
            slot(j, above + 1, pos)
        groups=col[j]
        # Let g[a] be the sum of positive flags minus negative flags of
        # magnitude a. For a descending run a > b > c we use
        # a*g[a]+b*g[b]+c*g[c] =
        # (a-b)*g[a]+(b-c)*(g[a]+g[b])+c*(g[a]+g[b]+g[c]).
        # A shortest-path search chooses runs vs separate conditionals.
        levels=sorted(groups,reverse=True)
        # At a Script number width boundary the first element costs one
        # byte less than any subsequent element. Prefer such a flag first.
        def crosses(item):
            return pos[item[0]] + above + 1 in (16,127)
        for values in groups.values():
            values.sort(key=crosses,reverse=True)
        best=[(0,[])]
        for end,a in enumerate(levels):
            cost,path=best[end]
            winner=(cost+len(groups[a])*(3+(a>16)),path+[(a,())])
            extra=0
            for begin in range(end,-1,-1):
                b=levels[begin]
                extra += sum(map(crosses,groups[b][1:]))
                old_cost,old_path=best[begin]
                cost=old_cost+extra+len(_scale(a))
                if cost<winner[0]:
                    winner=(cost,old_path+[(a,levels[begin:end+1])])
                if begin:
                    gap=levels[begin-1]-b
                    extra+=len(_advance(gap)) + crosses(groups[b][0])
            best.append(winner)
        for a,run in best[-1][1]:
            if not run:
                for i,positive in groups[a]:
                    pick(pos[i]+above+1);op(0x63);num(a)
                    op(ADD if positive else SUB,0x68)
                continue
            sign=groups[run[0]][0][1]
            for n,b in enumerate(run):
                if n:
                    op(*_advance(run[n-1]-b,sign))
                for t,(i,positive) in enumerate(groups[b]):
                    continuing=bool(n or t)
                    pick(pos[i]+above+1+continuing)
                    if continuing:op(ADD if positive==sign else SUB)
            op(*_scale(a));op(ADD if sign else SUB)

    # Live state: winner ID, runner, best. Strictly better scores replace
    # the winner. Ties still update the runner, preserving confidence.
    num(0);num(-1000000)
    dot(0,2)
    for j in range(1,k):
        dot(j,3)
        op(0x6e,0x9f,0x63,0x72,0x6d);num(j)
        op(0x7b,0x7b,0x67,0x7b,0xa4,0x7c,0x68)
    op(0x7c,0x78,0x7c,SUB)
    if slot is not None:
        slot(-2, 0, ())
    num(m['margin'])
    op(0x9f, 0x7c)
    num(m['floor'])
    op(0x9f, 0x9b, 0x63, 0x75)
    num(m['fallback'])
    op(0x68)
    dot(k, 1)
    num(0)
    op(0xa0, 0x6b, 0x6b)
    drop(count)
    return pos  # post-ROLL offsets used by the generative decoder
