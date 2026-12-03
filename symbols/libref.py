"""Name what the byte-matched C library functions call, for gen.py. Writes names-libref.txt.

libmatch.py only names a function whose bytes match the library's. Much of a library does not match, because
the game was built with other settings or a slightly different version, but the calls give it away:

1. A matched function has its relocations at the same places in the game, so what each one points at in the
   game is the symbol the object names there. That is certain.
2. From there the names are followed down: when a function named this way makes the same number of direct
   calls as the object's version, call N in the game is call N in the object. A name found like that is kept
   only if the game's function is the same size as the object's (within a tenth) with the same number of calls,
   and if no other address got the same name.

Usage: python libref.py <path to forza_durango_release_final.exe> <obj>...
Only for C libraries (SQLite, zlib): every symbol in such an object is the library's own. Give several builds
of the same library to cover more of it. Needs the capstone disassembler (pip install capstone).
"""
import collections, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 3:
    sys.exit(__doc__)
try:
    import capstone
except ImportError:
    sys.exit("capstone not found: pip install capstone")
BASE = 0x140000000
d = open(sys.argv[1], "rb").read()
u16 = lambda o: struct.unpack_from("<H", d, o)[0]
u32 = lambda o: struct.unpack_from("<I", d, o)[0]
i32 = lambda o: struct.unpack_from("<i", d, o)[0]
pe = u32(0x3C)
opt = pe + 24
sections = []  # (va, vsize, rawptr, rawsize)
for i in range(u16(pe + 6)):
    o = opt + u16(pe + 20) + 40 * i
    sections.append((u32(o + 12), u32(o + 8), u32(o + 20), u32(o + 16)))


def off(rva):
    for va, vsize, raw, rawsize in sections:
        if va <= rva < va + max(vsize, rawsize):
            return raw + rva - va if rva - va < rawsize else None
    return None


is_code = lambda rva: sections[0][0] <= rva < sections[0][0] + sections[0][1]
prva, psize = u32(opt + 112 + 8 * 3), u32(opt + 116 + 8 * 3)
ends = {b: e for b, e, _ in (struct.unpack_from("<3I", d, off(prva) + 12 * k) for k in range(psize // 12))}


def read_obj(path):
    """The object's functions: name, bytes, and what each relocation in them refers to."""
    o = open(path, "rb").read()
    if o[:4] == b"\0\0\xff\xff" and struct.unpack_from("<H", o, 4)[0] >= 2:  # /bigobj
        ns, symptr, nsym = struct.unpack_from("<III", o, 44)
        shdr, ssz, sfmt = 56, 20, "<IiHBB"
    else:
        _, ns, _, symptr, nsym, optlen, _ = struct.unpack_from("<HHIIIHH", o, 0)
        shdr, ssz, sfmt = 20 + optlen, 18, "<IhHBB"
    strtab = symptr + ssz * nsym
    name_of = lambda raw: (o[strtab + struct.unpack_from("<I", raw, 4)[0]:].split(b"\0", 1)[0]
                           if raw[:4] == b"\0\0\0\0" else raw[:8].rstrip(b"\0")).decode("latin-1")
    sects = [struct.unpack_from("<8sIIIIIIHHI", o, shdr + 40 * i) for i in range(ns)]
    syms, i = {}, 0  # index -> (name, section, value, type, class)
    while i < nsym:
        raw = o[symptr + ssz * i:symptr + ssz * i + ssz]
        value, secno, typ, sclass, naux = struct.unpack_from(sfmt, raw, 8)
        syms[i] = (name_of(raw), secno, value, typ, sclass)
        i += 1 + naux
    by_sec = collections.defaultdict(set)
    for name, secno, value, typ, sclass in syms.values():
        if secno > 0 and sclass in (2, 3) and typ & 0x20:
            by_sec[secno].add((value, name))
    code_syms = {(secno, value): name for name, secno, value, typ, _ in syms.values() if secno > 0 and typ & 0x20}
    funcs = []
    for secno in sorted(by_sec):
        _, _, _, size, rawptr, relptr, _, nrel, _, chars = sects[secno - 1]
        if not chars & 0x20:
            continue
        rel = []  # (offset, symbol, is code, relocation type, the byte before it)
        for r in range(nrel):
            at, si, rtype = struct.unpack_from("<IIH", o, relptr + 10 * r)
            sn, ssec, sval, styp, _ = syms[si]
            add = struct.unpack_from("<i", o, rawptr + at)[0] if 4 <= rtype <= 9 else 0
            if ssec > 0 and not styp & 0x20 and (ssec, sval + add) in code_syms:  # a section symbol + offset
                sn, styp = code_syms[(ssec, sval + add)], 0x20
            rel.append((at, sn, bool(styp & 0x20) or (ssec == 0 and rtype == 4), rtype, o[rawptr + at - 1] if at else 0, add))
        lst = sorted(by_sec[secno])
        for j, (start, name) in enumerate(lst):
            end = lst[j + 1][0] if j + 1 < len(lst) else size
            body = o[rawptr + start:rawptr + end].rstrip(b"\xCC\x90")
            funcs.append({"name": name, "body": body,
                          "refs": [(at - start, *rest) for at, *rest in rel if start <= at < start + len(body)]})
    return funcs


objs = collections.defaultdict(list)  # name -> the object's versions of it
for p in sys.argv[2:]:
    for f in read_obj(p):
        objs[f["name"]].append(f)
obj_calls = lambda f: [sn for at, sn, code, rtype, op, _ in sorted(f["refs"]) if code and rtype == 4 and op in (0xE8, 0xE9)]
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
_calls = {}


def game_calls(f):  # direct calls and jumps out of the function, in order
    if f not in _calls:
        out, o = [], off(f)
        for addr, size, mn, ops in md.disasm_lite(d[o:o + ends[f] - f], BASE + f):
            if mn in ("call", "jmp") and ops[:2] == "0x":
                t = int(ops, 16) - BASE
                if mn == "call" or not f <= t < ends[f]:
                    out.append((mn, t))
        _calls[f] = out
    return _calls[f]


def same_bytes(f, rva):  # equal apart from the fields the linker fills in
    o, body = off(rva), f["body"]
    skip = {at + k for at, _, _, rtype, _, _ in f["refs"] for k in range(8 if rtype == 1 else 4)}
    return o is not None and all(k in skip or body[k] == d[o + k] for k in range(len(body)))


known = {}  # rva -> (name, why)
certain = set()
clash = set()


def put(rva, name, why, sure=False):
    if rva in known:
        if known[rva][0] != name:
            clash.add(rva)
        return
    known[rva] = (name, why)
    if sure:
        certain.add(rva)


anchors = []
for line in open(os.path.join(HERE, "names-lib.txt"), encoding="utf-8"):
    q = line.split(";")[0].split(None, 1)
    if len(q) == 2 and " (or " not in q[1]:
        rva, name = int(q[0], 16), q[1].strip()
        for f in objs.get(name, []):
            if same_bytes(f, rva):
                anchors.append((rva, f))
                put(rva, name, "bytes", True)
                break
for rva, f in anchors:
    o = off(rva)
    for at, sn, code, rtype, op, add in f["refs"]:
        if 4 <= rtype <= 9:
            t = rva + at + 4 + (rtype - 4) + i32(o + at)
            if code and is_code(t):
                put(t, sn, f"{f['name']} refers to it", True)
            elif not code and add == 0 and not is_code(t) and off(t) is not None and not sn.startswith(("$", ".", "__imp_", "??_C@")):
                put(t, sn, f"data {f['name']} refers to", True)
n_certain = len(known) - len(anchors)
changed = True
while changed:
    changed = False
    for rva, (name, why) in list(known.items()):
        if rva not in ends or not is_code(rva):
            continue
        g = game_calls(rva)
        for f in objs.get(name, []):
            oc = obj_calls(f)
            if not oc or len(oc) != len(g) or any(t in known and known[t][0] != sn for (_, t), sn in zip(g, oc)):
                continue
            if rva not in certain and not any(known.get(t, ("",))[0] == sn for (_, t), sn in zip(g, oc)):
                continue  # nothing already known agrees: not enough to go on
            for (_, t), sn in zip(g, oc):
                if t in known or t not in ends:
                    continue
                size, n = ends[t] - t, sum(1 for mn, _ in game_calls(t) if mn == "call")
                if any(abs(len(c["body"]) - size) <= max(8, size // 10) and
                       sum(1 for r in c["refs"] if r[2] and r[3] == 4 and r[4] == 0xE8) == n for c in objs.get(sn, [])):
                    put(t, sn, f"call {oc.index(sn) + 1} of {name}, same size and calls")
                    changed = True
            break
count = collections.Counter(name for name, _ in known.values())
rows = [(rva, name, why) for rva, (name, why) in sorted(known.items())
        if why != "bytes" and count[name] == 1 and rva not in clash]
with open(os.path.join(HERE, "names-libref.txt"), "w", encoding="utf-8", newline="\n") as fo:
    fo.write("; Library functions and data named by libref.py from what byte-matched functions refer to and call:\n"
             "; <RVA> <name> ; <why>. Generated; edit names.txt instead.\n")
    for rva, name, why in rows:
        fo.write(f"0x{rva:07X} {name} ; {why}\n")
print(f"{len(anchors)} matched functions to start from; {n_certain} names from their relocations, "
      f"{len(known) - len(anchors) - n_certain} more by following calls; {len(rows)} written "
      f"({len(known) - len(anchors) - len(rows)} dropped: same name twice, or two names for one address)")
