"""Fixed Tapscript reader. Literal ASCII bytes are the only variable input."""

def _groups(limit):
    """For 96 bytes, the greedy blocks are 33, 32, 16, 8, 4, 2, 1."""
    for bit in reversed(range(limit.bit_length())):
        # The remaining power-of-two tail can represent any length up to
        # 2^bit - 1. Take the excess now if that many bytes are available.
        count = limit - ((1 << bit) - 1)
        yield count
        limit -= count


def emit_reader(N, LIMIT, op, num, pick, drop):
    """Turn the raw character stack into padded triples for emit_lookup.

    The top of the main stack always contains the word count and the
    three most recent chunks a, b, c, with c still under construction.
    A chunk contains five characters iff c >= 64**4 because all digits
    are in [1, 36]. No explicit length counter or client hints are used.
    """
    op(0x74); num(3); num(LIMIT+3); op(0xa5,0x69)

    # ASCII lookup is aligned to OP_PICK depths 32 through 126. The first
    # four depths are occupied by the live parser registers. Lower-case
    # letters, upper-case letters and digits have nonzero codes.
    # Invalid signed bytes are clamped to depth 16. Every entry at
    # depths 16..31 and 127 has five bytes, so OP_NOT rejects it as a
    # Script number. OP_SIZE rejects non-byte stack items before indexing.
    num(1 << 31)
    for x in range(126,31,-1):
        if 65 <= x <= 90:
            num(x-64)
        elif 97 <= x <= 122:
            num(x-96)
        elif 48 <= x <= 57:
            num(x-21)
        else:
            num(0)
    # 25 sentinel copies occupy depths 7..31. The spare three cells
    # cache the chunk limit, character offset and final depth.
    num(1 << 31); op(0x76,0x6e,*([0x6f]*7))
    num(64**4-1); num(128); num(130)
    op(0,0,0,0)

    def finish():
        # Nonzero c means an active word. Consecutive separators collapse.
        op(0x76,0x91,0x64,0x6b,0x6b,0x6b,0x8b,0,0,0,0x68)

    def read_byte():
        # A fixed-depth ROLL pops a single input byte from below the table.
        pick(5); op(0x7a,0x82,0x51,0x9d,0x60,0xa4,0x79)
        # IFDUP NOT NOTIF retains the digit only on the nonzero path.
        op(0x73,0x91,0x64,0x7c,0x76); pick(8); op(0xa0,0x63)
        # [a,b,d,c] -> [b,c,d,0]. Nonzero a rejects a sixteenth character.
        op(0x53,0x7a,0x91,0x69,0x7c,0,0x67)
        op(*([0x76,0x93]*6))  # otherwise multiply c by 64
        op(0x68,0x93,0x67)
        finish()
        op(0x68)

    # Main stack depth is 130 + remaining bytes, even at word boundaries
    # (completed words move to the altstack). Share one guard per group.
    for count in _groups(LIMIT):
        op(0x74)
        if count == 1: pick(5)
        else: num(129 + count)
        op(0xa0,0x63)
        for _ in range(count):
            read_byte()
        op(0x68)
    finish()
    drop(3)
    # Pad only missing words. Exactly 3*N cells stay on the altstack,
    # including at the maximum input length, leaving more table space.
    op(0x76); num(1); num(N+1); op(0xa5,0x69)
    num(N); op(0x7c,0x94)
    for bit in reversed(range((N-1).bit_length())):
        k=1<<bit
        op(0x76); num(k-1); op(0xa0,0x63)
        num(k); op(0x94,0,0,0)
        op(*([0x6f]*(k-1)),*([0x6b]*(3*k)),0x68)
    drop(125)
