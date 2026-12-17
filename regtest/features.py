"""Compile the v9 word-presence and phrase rules into Bitcoin Script.

Only the generated opcodes see the question. Sorting, gap formation and
phrase evaluation all execute in the spending script.
"""


PHRASES = {
    'satoshi': ['nakamoto'], 'surname': ['nakamoto'],
    'blockchain': ['block chain'], 'pow': ['proof work'],
    'doublespend': ['double spend'], 'hashrate': ['hash rate'],
    '1': ['one bitcoin', 'a satoshi', 'one satoshi'],
    'sats': ['a satoshi', 'one satoshi', '1 satoshi'],
    'hardfork': ['hard fork'], 'softfork': ['soft fork'],
}
INHIBIT = {
    'satoshi': ['a satoshi', 'one satoshi', '1 satoshi'],
    'proof': ['proof work'], 'work': ['proof work'],
    'block': ['block chain'], 'chain': ['block chain'],
    'hash': ['hash rate'], 'rate': ['hash rate'],
    'double': ['double spend'], 'spend': ['double spend'],
}


def emit_features(m, cfg, ids, N, op, num, pick, drop):
    """Replace N IDs above the scratch cells with a table of flags.

    The two routing decisions go on the altstack in v9 order. Return the
    table size and each vocabulary feature's zero-based depth in that table.
    """
    assert N > 0 and sorted(ids.values()) == list(range(1, len(ids) + 1))
    assert set(m['vocab']) <= set(ids)

    # Each sweep keeps the maximum of the active suffix. The sorted stack
    # has its smallest ID on top. The altstack prefix is left undisturbed.
    for size in range(N - 1, 0, -1):
        for _ in range(size):
            op(0x6e, 0xa3, 0x6b, 0xa4)  # 2DUP MIN TOALTSTACK MAX
        op(*([0x6c] * size))

    # Delta encode from zero, then eliminate zero gaps (unknowns and
    # duplicates). The nearest positive gap ends up on top of a sentinel.
    num(0)
    for _ in range(N):
        op(0x78, 0x7c, 0x94, 0x6b)  # OVER SWAP SUB TOALTSTACK
    drop(1)
    num(0)
    for _ in range(N):
        op(0x6c, 0x76, 0x91, 0x63, 0x75, 0x68)  # FROMALT DUP NOT IF DROP ENDIF

    # 1SUB IFDUP NOT TOALTSTACK emits one presence flag. A positive
    # remainder survives for the next step. A zero remainder emits true
    # and exposes the next gap. Once exhausted the sentinel stays negative.
    for _ in range(len(ids)):
        op(0x8c, 0x73, 0x91, 0x6b)
    drop(1)
    op(*([0x6c] * len(ids)))
    raw = {w: idx - 1 for w, idx in ids.items()}

    return emit_rules(m,cfg,raw,op,num,pick)

def emit_rules(m,cfg,raw,op,num,pick):
    ids=raw
    def expr(conditions, above=0):
        # OR of AND terms. Eliminate duplicates and supersets since
        # x OR (x AND y) = x, independent of the prompt.
        terms = {frozenset(s.split()) for s in conditions}
        terms = [sorted(t) for t in terms if t <= raw.keys()
                 and not any(u < t for u in terms)]
        if not terms:
            num(0)
        for i, term in enumerate(sorted(terms)):
            for j, w in enumerate(term):
                pick(raw[w] + above + int(i > 0) + int(j > 0))
                if j:
                    op(0x9a)  # BOOLAND
            if i:
                op(0x9b)  # BOOLOR

    expr(['introduce yourself', 'describe yourself', 'about yourself',
          'identify yourself', 'your name', 'your purpose', 'your creator',
          'your model', 'who are you', 'what are you', 'what can you do',
          'what do you do', 'who create you', 'what this bot', 'what this ai',
          'what is this', 'what is it', 'what you trained', 'who you',
          'what sat0shi', 'who sat0shi', 'you called', 'what you do',
          'your self', 'what you help'])
    expr(['bitcoin', 'satoshi', 'nakamoto', 'blockchain', 'utxo', 'mining',
          'wallet', 'halving', 'pow', 'private key', 'proof work'], 1)
    op(0x91, 0x9a, 0x6b)
    domain = (set(cfg['domain']) & set(ids)) | {
        'nakamoto', 'blockchain', 'bitcoin', 'satoshi', 'wallet', 'halving',
        'mining', 'fee', 'pow', 'sat0shi', 'genesis', 'utxo', 'merkle', 'coin',
        'chainwork', 'private key', 'secret key', 'public key', 'recovery phrase',
        'electronic cash', 'peer', 'proof work', 'double spend', 'hash rate',
        'white paper', 'soft fork', 'hard fork', 'block chain', 'digital signature',
        'seed phrase', 'v01', 'v03', 'reorg', 'pizza date', 'pizza bitcoin',
        'mining pool', 'full node',
    }
    expr(domain)
    expr(['thunder', 'food chain', 'heart block', 'road block', 'hash table',
          'bike chain', 'car key', 'python', 'weather', 'cricket', 'hockey',
          'football', 'recipe', 'poem', 'movie', 'joke', 'music'], 1)
    expr(['bitcoin', 'satoshi', 'nakamoto', 'blockchain'], 2)
    op(0x91, 0x9a, 0x91, 0x9a, 0x6b)

    # Reuse the raw flags for 481 features. Only the 18 derived or
    # inhibited features need extra slots. All rules read the raw flags.
    extra = {}
    for w, _ in sorted(zip(m['vocab'], m['rows']), key=lambda pair: len(pair[1])):
        if w in PHRASES or w in INHIBIT:
            expr([w] + PHRASES.get(w, []), len(extra))
            if w in INHIBIT:
                expr(INHIBIT[w], len(extra) + 1)
                op(0x91, 0x9a)
            extra[w] = len(extra)
    depths = [len(extra) - extra[w] - 1 if w in extra else len(extra) + raw[w]
              for w in m['vocab']]
    return len(ids) + len(extra), depths
