"""Scan an Xbox 360 build's code: each function's calls, in address order, the strings it loads, and the
named data it reads, writes or takes the address of."""
import array
import bisect
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import x360

BASE = x360.BASE


def strings_of(build):
    """-> {address: ('a' or 'w', text)} for the string literals the map names."""
    out = {}
    img = build.image
    for a, n, f, o in build.syms:
        if not n.startswith('??_C@_'):
            continue
        off = a - BASE
        if n[6] == '0':
            e = img.find(b'\0', off, off + 4096)
            if e > off:
                out[a] = ('a', img[off:e].decode('latin-1'))
        elif n[6] == '1':
            e = off
            while e < off + 8192 and img[e:e + 2] != b'\0\0':
                e += 2
            if e > off:
                out[a] = ('w', img[off:e].decode('utf-16-be', 'replace'))
    return out


def scan(map_path, image_path):
    """-> dict: funcs {addr: (size, tokens, string addrs)}, names {addr: [mangled]}, strings,
    data {addr: [address of a data symbol, ...]}"""
    cache = os.path.join(os.path.dirname(image_path), os.path.basename(map_path) + '.scan.pickle')
    if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(__file__):
        return pickle.load(open(cache, 'rb'))
    b = x360.Build(map_path, image_path)
    strs = strings_of(b)
    names = {}
    imps = set()
    for a, n, f, o in b.syms:
        if n.startswith('__imp_'):
            imps.add(n[6:])
    for a, n, f, o in b.syms:
        if f and not n.startswith('@ILT'):
            names.setdefault(a, []).append((n, o))
    starts = sorted(names)
    dsyms = set(a for a, n, f, o in b.syms if not f and not n.startswith(('??_C@', '__imp_', '@ILT'))) - set(names)
    data = {}
    import_fn = set(a for a, ns in names.items() if any(n in imps for n, o in ns))
    words = array.array('I')
    words.frombytes(b.image[:len(b.image) // 4 * 4])
    words.byteswap()
    limit = BASE + len(b.image)
    funcs = {}
    for i, a in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else a + 4
        j = bisect.bisect_right(b.addrs, a)  # any symbol ends a function (data after code)
        if j < len(b.addrs) and b.addrs[j] < end:
            end = b.addrs[j]
        end = min(end, a + 0x40000, limit)
        tokens = []
        srefs = []
        drefs = []
        hi = {}
        top = {}  # like hi, for data: dropped when the register is written or a call may change it
        w0 = (a - BASE) // 4
        n = (end - a) // 4
        for k in range(n):
            ins = words[w0 + k]
            op = ins >> 26
            if op == 15:
                if ins >> 16 & 31 == 0:
                    top[ins >> 21 & 31] = (ins & 0xFFFF) << 16
                else:
                    top.pop(ins >> 21 & 31, None)
            elif op == 14 or 32 <= op <= 55:
                rd, ra = ins >> 21 & 31, ins >> 16 & 31
                if ra in top:
                    imm = ins & 0xFFFF
                    if imm & 0x8000:
                        imm -= 0x10000
                    t = (top[ra] + imm) & 0xFFFFFFFF
                    if t in dsyms:
                        drefs.append(t)
                if (op == 14 and rd != ra) or 32 <= op <= 35 or 40 <= op <= 43:  # addi and integer loads write rd
                    top.pop(rd, None)
            elif op == 24:
                if ins >> 21 & 31 in top:
                    t = top[ins >> 21 & 31] | ins & 0xFFFF
                    if t in dsyms:
                        drefs.append(t)
            elif (op == 18 and ins & 1) or ins == 0x4E800421:
                for r in (0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
                    top.pop(r, None)
            if op == 18:
                if ins & 2:
                    continue
                d = ins & 0x03FFFFFC
                if d & 0x02000000:
                    d -= 0x04000000
                t = a + 4 * k + d
                if ins & 1:
                    if t in names:
                        tokens.append(('M' if t in import_fn else 'D', t))
                elif not a <= t < end and t in names:
                    tokens.append(('M' if t in import_fn else 'D', t))  # tail call
            elif ins == 0x4E800421:
                tokens.append(('I', 0))
            elif op == 15:
                rd, ra = ins >> 21 & 31, ins >> 16 & 31
                if ra == 0:
                    hi[rd] = (ins & 0xFFFF) << 16
                else:
                    hi.pop(rd, None)
            elif op == 14:
                rd, ra = ins >> 21 & 31, ins >> 16 & 31
                if ra in hi:
                    imm = ins & 0xFFFF
                    if imm & 0x8000:
                        imm -= 0x10000
                    t = (hi[ra] + imm) & 0xFFFFFFFF
                    if t in strs:
                        srefs.append(t)
            elif op == 24:
                rs, ra = ins >> 21 & 31, ins >> 16 & 31
                if rs in hi:
                    t = hi[rs] | ins & 0xFFFF
                    if t in strs:
                        srefs.append(t)
        funcs[a] = (end - a, tokens, srefs)
        if drefs:
            data[a] = drefs
    out = {'funcs': funcs, 'names': names, 'strings': strs, 'data': data}
    pickle.dump(out, open(cache, 'wb'))
    return out


if __name__ == '__main__':
    r = scan(sys.argv[1], sys.argv[2])
    f = r['funcs']
    print('functions', len(f), 'with calls', sum(1 for v in f.values() if v[1]),
          'calls', sum(len(v[1]) for v in f.values()), 'string loads', sum(len(v[2]) for v in f.values()),
          'strings', len(r['strings']))
