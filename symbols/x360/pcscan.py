"""Scan the PC exe's code: each function's calls, in address order, the data it takes the address of, and
every address outside the code that it reads or writes.

Needs the capstone disassembler (pip install capstone).
"""
import os
import pickle
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import capstone  # noqa: E402

import pc  # noqa: E402


def scan(exe_path, cache_dir):
    """-> dict: funcs {rva: (size, tokens, data refs)}, imports {iat rva: name},
    data {rva: [(address, mnemonic)]} for each RIP-relative operand that points outside the code"""
    cache = os.path.join(cache_dir, 'pc.scan.pickle')
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(__file__):
        return pickle.load(open(cache, 'rb'))
    e = pc.Exe(exe_path)
    d = e.d
    u32 = lambda o: struct.unpack_from('<I', d, o)[0]
    i32 = lambda o: struct.unpack_from('<i', d, o)[0]
    u64 = lambda o: struct.unpack_from('<Q', d, o)[0]
    pe = u32(0x3C)
    opt = pe + 24
    dirs = [(u32(opt + 112 + 8 * i), u32(opt + 116 + 8 * i)) for i in range(16)]
    off = e.off

    def cstr(rva):
        o = off(rva)
        return d[o:d.index(b'\0', o)].decode('latin-1')

    imports = {}
    o = off(dirs[1][0])
    while u32(o + 12):
        dll, thunks, iat = cstr(u32(o + 12)), u32(o) or u32(o + 16), u32(o + 16)
        k = 0
        while u64(off(thunks) + 8 * k):
            t = u64(off(thunks) + 8 * k)
            imports[iat + 8 * k] = '%s!#%d' % (dll, t & 0xFFFF) if t >> 63 else cstr((t & 0x7FFFFFFF) + 2)
            k += 1
        o += 20

    pdata = [struct.unpack_from('<3I', d, off(dirs[3][0]) + 12 * k) for k in range(dirs[3][1] // 12)]

    def owner(begin, unwind):
        for _ in range(32):
            if unwind & 1:
                begin, _, unwind = struct.unpack_from('<3I', d, off(unwind & ~1))
                continue
            o = off(unwind)
            if o is None or not d[o] >> 3 & 4:
                return begin
            n = d[o + 2]
            begin, _, unwind = struct.unpack_from('<3I', d, o + 4 + 2 * (n + (n & 1)))
        return begin

    pieces = {}
    for b, en, u in pdata:
        pieces.setdefault(owner(b, u), []).append((b, en))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    rip = re.compile(r'\[rip ([+-]) (0x[0-9a-f]+|\d+)\]')
    funcs = {}
    data = {}
    for top, ps in pieces.items():
        ps.sort()
        tokens = []
        refs = []
        used = []
        size = 0
        inside = lambda t: any(b <= t < en for b, en in ps)
        for b, en in ps:
            size += en - b
            o = off(b)
            code = d[o:o + en - b]
            for addr, sz, mn, ops in md.disasm_lite(code, b):
                p = addr - b
                c = code[p]
                if 'rip' in ops:
                    m = rip.search(ops)
                    if m:
                        v = int(m.group(2), 0)
                        t = addr + sz + (v if m.group(1) == '+' else -v)
                        if not e.is_code(t):
                            used.append((t, mn))
                if c == 0xE8 and sz == 5:
                    tokens.append(('D', addr + 5 + struct.unpack_from('<i', code, p + 1)[0]))
                    continue
                if c == 0xE9 and sz == 5:
                    t = addr + 5 + struct.unpack_from('<i', code, p + 1)[0]
                    if not inside(t):
                        tokens.append(('D', t))
                    continue
                q = p
                if 0x40 <= c <= 0x4F:
                    q += 1
                    c = code[q]
                if c == 0xFF and q + 1 < len(code):
                    m = code[q + 1]
                    reg = m >> 3 & 7
                    if reg in (2, 4) and m & 0xC7 == 0x05:
                        t = addr + sz + struct.unpack_from('<i', code, q + 2)[0]
                        if t in imports:
                            tokens.append(('M', t))
                        elif reg == 2:
                            tokens.append(('I', 0))
                    elif reg == 2:
                        tokens.append(('I', 0))
                elif c == 0x8D and q > p and q + 1 < len(code) and code[q + 1] & 0xC7 == 0x05:
                    refs.append(addr + sz + struct.unpack_from('<i', code, q + 2)[0])
        funcs[top] = (size, tokens, refs)
        if used:
            data[top] = used
    out = {'funcs': funcs, 'imports': imports, 'data': data}
    pickle.dump(out, open(cache, 'wb'))
    return out


if __name__ == '__main__':
    r = scan(sys.argv[1], sys.argv[2])
    f = r['funcs']
    print('functions', len(f), 'with calls', sum(1 for v in f.values() if v[1]),
          'calls', sum(len(v[1]) for v in f.values()), 'data refs', sum(len(v[2]) for v in f.values()))
