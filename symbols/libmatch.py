"""Name game functions that are library code, by matching compiled objects byte for byte.

Usage: python libmatch.py <exe> <out.txt> <file.obj|file.lib>...
Each function in the objects (COFF, AMD64) becomes a pattern: its bytes with every relocated field masked out
(the linker fills those in). A pattern counts where it matches the game's code exactly, starting at a .pdata
function or at a 16-byte boundary after padding, and only if it matches at most MAX_HITS places: code shared by
many unrelated functions says nothing about which one it is. Writes "<RVA> <name>" lines; names are undecorated.
"""
import collections, ctypes, os, re, struct, sys

MIN_LEN = 24     # shorter patterns match by chance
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
    i = 0
    while i < nsym:
        raw = o[symptr + ssz * i:symptr + ssz * i + ssz]
        value, secno, typ, sclass, naux = struct.unpack_from(sfmt, raw, 8)
        if secno > 0 and sclass in (2, 3) and (typ & 0x20 or sclass == 2):  # functions, external or static
            by_sec[secno].append((value, sym_name(raw)))
        i += 1 + naux
    for secno, syms in by_sec.items():
        name8, _, _, size, rawptr, relptr, _, nrel, _, chars = sects[secno - 1]
        if not chars & 0x20 or not size:  # code only
            continue
        body = bytearray(o[rawptr:rawptr + size])
        mask = bytearray(b"\xff" * size)
        for r in range(nrel):
            at, _, rtype = struct.unpack_from("<IIH", o, relptr + 10 * r)
            for k in range(at, min(at + REL_SIZE.get(rtype, 4), size)):
                mask[k] = 0
        syms = sorted(set(syms))
        for j, (start, name) in enumerate(syms):
            end = syms[j + 1][0] if j + 1 < len(syms) else size
            pat, msk = bytes(body[start:end]), bytes(mask[start:end])
            n = len(pat)
            while n and pat[n - 1] in (0xCC, 0x90) and msk[n - 1]:  # trailing alignment padding
                n -= 1
            if n >= MIN_LEN:
                yield name, pat[:n], msk[:n]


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


def matches(pat, msk):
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
            if rva in starts or (rva % 16 == 0 and s and text[s - 1] in (0xCC, 0xC3, 0x90)):
                hits.append(rva)
        at = text.find(key, at + 1)
    return hits


found = collections.defaultdict(set)  # rva -> names
tried = seen = 0
patterns = {}
for inp in inputs:
    for src, o in objects(inp):
        for name, pat, msk in coff_functions(o, src):
            patterns.setdefault((pat, msk), set()).add(name)
for (pat, msk), names in patterns.items():
    tried += 1
    hits = matches(pat, msk)
    if 0 < len(hits) <= MAX_HITS:
        for rva in hits:
            found[rva].update(names)
named = {}
for rva, names in found.items():
    u = sorted({undecorate(n) for n in names}, key=len)
    named[rva] = u[0] + (f" (or {len(u) - 1} other)" if len(u) > 1 else "")
with open(out, "w", encoding="utf-8", newline="\n") as f:
    for rva in sorted(named):
        f.write(f"0x{rva:07X} {named[rva]}\n")
print(f"{tried} distinct function patterns, {len(named)} game functions named -> {out}")
