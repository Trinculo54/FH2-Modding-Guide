"""Name game functions that are library code, by matching compiled objects byte for byte.

Usage: python libmatch.py <exe> <out.txt> <file.obj|file.lib>...
Each function in the objects (COFF, AMD64) becomes a pattern: its bytes with every relocated field masked out
(the linker fills those in). A pattern counts where it matches the game's code exactly, starting at a .pdata
function or at a 16-byte boundary after padding, and only if it matches at most MAX_HITS places: code shared by
many unrelated functions says nothing about which one it is. Writes "<RVA> <name>" lines; names are undecorated.

Two rules keep short patterns honest:
- Where the function reads data from its own object (a rip-relative reference to a string or table), the bytes at
  that place in the game must match the object's, up to the next symbol. This tells apart functions whose code is
  the same but whose data differs.
- A pattern with no such check must be at least MIN_LEN_UNCHECKED bytes, or else sit between two checked or long
  matches from its own object no more than ISLAND bytes apart: the linker keeps an object's functions together.
"""
import bisect, collections, ctypes, os, re, struct, sys

MIN_LEN = 24     # shorter patterns match by chance
MIN_LEN_UNCHECKED = 40  # a pattern with no data reference to check must be longer: tiny wrappers collide
ISLAND = 0x1000         # ...unless it sits between two strong matches from its own object, this close together
MAX_HITS = 3     # more matches than this: a pattern too generic to name anything
REL_SIZE = {1: 8, 2: 4, 3: 4, 4: 4, 5: 4, 6: 4, 7: 4, 8: 4, 9: 4, 0xA: 2, 0xB: 4, 0xE: 4}  # AMD64 reloc types

exe, out, inputs = sys.argv[1], sys.argv[2], sys.argv[3:]
d = open(exe, "rb").read()
pe = struct.unpack_from("<I", d, 0x3C)[0]
opt = pe + 24
nsec, optsz = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
secs = [(d[o:o + 8].rstrip(b"\0"), *struct.unpack_from("<4I", d, o + 8))
        for o in (opt + optsz + 40 * i for i in range(nsec))]
_, tvsize, tva, trawsize, traw = next(s for s in secs if s[0] == b".text")
text = d[traw:traw + min(tvsize, trawsize)]
pdrva, pdsize = struct.unpack_from("<II", d, opt + 112 + 24)
pdoff = next(s[4] + pdrva - s[2] for s in secs if s[2] <= pdrva < s[2] + s[1])
starts = {struct.unpack_from("<I", d, pdoff + 12 * k)[0] for k in range(pdsize // 12)}

dbghelp = ctypes.WinDLL("dbghelp")


def undecorate(name):
    if not name.startswith("?"):  # a C name: nothing to undecorate on x64
        return name
    buf = ctypes.create_string_buffer(2048)
    # 0x1000 UNDNAME_NAME_ONLY drops return type and parameters; keeps class and template arguments
    return buf.value.decode("latin-1") if dbghelp.UnDecorateSymbolName(name.encode(), buf, 2048, 0x1000) else name


def coff_functions(o, src):
    """(name, pattern bytes, mask) for every function in one COFF object."""
    if o[:4] == b"\0\0\xff\xff" and struct.unpack_from("<H", o, 4)[0] >= 2:  # /bigobj: 56-byte header, 20-byte symbols
        mach, ns, symptr, nsym = struct.unpack_from("<H", o, 6)[0], *struct.unpack_from("<III", o, 44)
        shdr, ssz, sfmt = 56, 20, "<IiHBB"
    else:
        mach, ns, _, symptr, nsym, optlen, _ = struct.unpack_from("<HHIIIHH", o, 0)
        shdr, ssz, sfmt = 20 + optlen, 18, "<IhHBB"
    if mach != 0x8664 or nsym == 0:
        return
    strtab = symptr + ssz * nsym
    sym_name = lambda raw: (o[strtab + struct.unpack_from("<I", raw, 4)[0]:].split(b"\0", 1)[0]
                            if raw[:4] == b"\0\0\0\0" else raw[:8].rstrip(b"\0")).decode("latin-1")
    sects = [struct.unpack_from("<8sIIIIIIHHI", o, shdr + 40 * i) for i in range(ns)]
    by_sec = collections.defaultdict(list)
    sym_at = {}  # symbol index -> (section number, value), for relocation targets
    i = 0
    while i < nsym:
        raw = o[symptr + ssz * i:symptr + ssz * i + ssz]
        value, secno, typ, sclass, naux = struct.unpack_from(sfmt, raw, 8)
        sym_at[i] = (secno, value)
        if secno > 0 and sclass in (2, 3) and (typ & 0x20 or sclass == 2):  # functions, external or static
            by_sec[secno].append((value, sym_name(raw)))
        i += 1 + naux
    sec_vals = collections.defaultdict(list)
    for s_, v in sym_at.values():
        sec_vals[s_].append(v)
    for v in sec_vals.values():
        v.sort()
    for secno, syms in by_sec.items():
        name8, _, _, size, rawptr, relptr, _, nrel, _, chars = sects[secno - 1]
        if not chars & 0x20 or not size:  # code only
            continue
        body = bytearray(o[rawptr:rawptr + size])
        mask = bytearray(b"\xff" * size)
        checks = []  # (offset, n, bytes): a rip-relative reference whose target data we know
        for r in range(nrel):
            at, si, rtype = struct.unpack_from("<IIH", o, relptr + 10 * r)
            if 4 <= rtype <= 9 and sym_at.get(si, (0,))[0] > 0:  # REL32 .. REL32_5 to a symbol defined here
                tsec, tval = sym_at[si]
                _, _, _, tsize, traw, _, _, _, _, tch = sects[tsec - 1]
                if tch & 0x40 and not tch & 0xA0:  # initialised data, not code or uninitialised
                    a = tval + struct.unpack_from("<i", body, at)[0]
                    # stop at the next symbol: what follows it in the object is laid out differently in the game
                    vals = sec_vals[tsec]
                    j = bisect.bisect_right(vals, a)
                    nxt = vals[j] if j < len(vals) else tsize
                    want = o[traw + a:traw + min(a + 16, nxt, tsize)] if 0 <= a < tsize else b""
                    if len(want) >= 4:
                        checks.append((at, rtype - 4, want))
            for k in range(at, min(at + REL_SIZE.get(rtype, 4), size)):
                mask[k] = 0
        syms = sorted(set(syms))
        for j, (start, name) in enumerate(syms):
            end = syms[j + 1][0] if j + 1 < len(syms) else size
            pat, msk = bytes(body[start:end]), bytes(mask[start:end])
            n = len(pat)
            while n and pat[n - 1] in (0xCC, 0x90) and msk[n - 1]:  # trailing alignment padding
                n -= 1
            ck = tuple((at - start, k, w) for at, k, w in checks if start <= at < start + n)
            if n >= MIN_LEN:
                yield name, pat[:n], msk[:n], ck


def objects(path):
    data = open(path, "rb").read()
    if data[:8] != b"!<arch>\n":
        yield path, data
        return
    p = 8
    while p + 60 <= len(data):
        size = int(data[p + 48:p + 58].decode().strip())
        name = data[p:p + 16].decode("latin-1").strip()
        body = data[p + 60:p + 60 + size]
        if name not in ("/", "//") and body[:4] != b"\0\0\xff\xff":  # skip linker members and import stubs
            yield f"{path}({name})", body
        p += 60 + size + (size & 1)


def image(rva, n):
    for _, vs, va, rs, ra in secs:
        if va <= rva < va + min(vs, rs):
            return d[ra + rva - va:ra + min(rva - va + n, rs)]
    return b""


def data_ok(s, checks):
    """Every known data reference in the pattern, placed at text offset s, points at the same bytes in the game."""
    for at, k, want in checks:
        rva = tva + s + at
        target = rva + 4 + k + struct.unpack_from("<i", text, s + at)[0]
        if image(target, len(want)) != want:
            return False
    return True


def matches(pat, msk, checks=()):
    # search on the longest run of fixed bytes, then check the whole pattern
    best, run_s, cur = (0, 0), 0, 0
    for k in range(len(msk) + 1):
        if k < len(msk) and msk[k]:
            continue
        if k - run_s > best[1] - best[0]:
            best = (run_s, k)
        run_s = k + 1
    a, b = best
    if b - a < 8:
        return []
    key, hits, at = pat[a:b], [], text.find(pat[a:b])
    while at != -1 and len(hits) <= MAX_HITS:
        s = at - a
        if s >= 0 and all(not m or text[s + k] == pat[k] for k, m in enumerate(msk)):
            rva = tva + s
            if (rva in starts or (rva % 16 == 0 and s and text[s - 1] in (0xCC, 0xC3, 0x90))) and data_ok(s, checks):
                hits.append(rva)
        at = text.find(key, at + 1)
    return hits


found = collections.defaultdict(set)  # rva -> names
tried = seen = 0
patterns = {}  # (pattern, mask, checks) -> (names, objects it came from)
for inp in inputs:
    for src, o in objects(inp):
        for name, pat, msk, checks in coff_functions(o, src):
            e = patterns.setdefault((pat, msk, checks), (set(), set()))
            e[0].add(name)
            e[1].add(src)
strong, weak = {}, []  # strong: rva -> objects; weak: short patterns with nothing to check
for (pat, msk, checks), (names, srcs) in patterns.items():
    tried += 1
    hits = matches(pat, msk, checks)
    if not 0 < len(hits) <= MAX_HITS:
        continue
    if checks or len(pat) >= MIN_LEN_UNCHECKED:
        for rva in hits:
            found[rva].update(names)
            strong.setdefault(rva, set()).update(srcs)
    else:
        weak.append((hits, names, srcs))
# A short match counts only inside an island of its own object: the nearest strong matches on both sides came from
# that object and lie close together, as the linker keeps one object's functions together.
order = sorted(strong)
for hits, names, srcs in weak:
    for rva in hits:
        j = bisect.bisect_left(order, rva)
        if 0 < j < len(order) and order[j] - order[j - 1] <= ISLAND and srcs & strong[order[j - 1]] & strong[order[j]]:
            found[rva].update(names)
named = {}
for rva, names in found.items():
    u = sorted({undecorate(n) for n in names}, key=len)
    named[rva] = u[0] + (f" (or {len(u) - 1} other)" if len(u) > 1 else "")
with open(out, "w", encoding="utf-8", newline="\n") as f:
    for rva in sorted(named):
        f.write(f"0x{rva:07X} {named[rva]}\n")
print(f"{tried} distinct function patterns, {len(named)} game functions named -> {out}")
