"""Make a PDB for forza_durango_release_final.exe (24 Nov 2015 build) that debuggers load as its own.

Names come from, best first: names.txt, the exe's exports and imports, RTTI vtables, names-reflect.txt
(what the game's own reflection code registers), names-found.txt (from mod source and notes), names-lib.txt
and names-libref.txt (library code matched by its bytes, and what that code calls), names-code.txt
(constructors, destructors and thunks, from what the
code does), "Class::Method" strings, destructors (from vtable slot 0), names-x360.txt and slots-x360.txt
(the Xbox 360 build's names for code both games have), one-line functions the linker folded
(stub_return_0: named after what they do, whatever an earlier source said), virtual functions whose name is
known for another class of the same hierarchy (slots.txt, slots-reflect.txt, slots-code.txt and the names
above), best guesses marked with a trailing "?" (slots-guess.txt, names-guess.txt and
names-x360-guess.txt), the remaining
RTTI virtual functions as Class::vfN, catch blocks and unwind actions as Function$catch$N and
Function$dtor$N (from the C++ exception data), and finally every other function as sub_<address>, so an
address never shows as a far-off named function plus a big offset. Globals come from names-data.txt.

Types come from RTTI: each class with its bases and vtable, plus what data.py reads from the code (sizes.txt,
members.txt, objects.txt) and what the Xbox 360 build's symbols declare (x360/decls.py: signatures-x360.txt,
classes-x360.txt, data-x360.txt). A function that only reads or writes one field of its object gives that
field as a data member; out/fields.txt lists those.

Usage: python gen.py <path to forza_durango_release_final.exe> ; writes out/forza_durango_release_final.pdb
Needs llvm-pdbutil (from LLVM or llvm-mingw: on PATH, or named by LLVM_PDBUTIL) and Windows' dbghelp.dll.
"""
import bisect, ctypes, os, re, shutil, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.exit(__doc__)
EXE = sys.argv[1]
PDBUTIL = os.environ.get("LLVM_PDBUTIL") or shutil.which("llvm-pdbutil")
if not PDBUTIL:
    sys.exit("llvm-pdbutil not found: put LLVM's bin folder on PATH or set LLVM_PDBUTIL")
OUT = os.path.join(HERE, "out")
BASE = 0x140000000

d = open(EXE, "rb").read()
u16 = lambda o: struct.unpack_from("<H", d, o)[0]
u32 = lambda o: struct.unpack_from("<I", d, o)[0]
i32 = lambda o: struct.unpack_from("<i", d, o)[0]
u64 = lambda o: struct.unpack_from("<Q", d, o)[0]

# ---- PE headers -------------------------------------------------------------------------------
pe = u32(0x3C)
nsec, optsz = u16(pe + 6), u16(pe + 20)
stamp, opt = u32(pe + 8), pe + 24
assert u16(opt) == 0x20B and u64(opt + 24) == BASE, "not the 64-bit exe this was written for"
dirs = [(u32(opt + 112 + 8 * i), u32(opt + 116 + 8 * i)) for i in range(16)]
sechdr_off = opt + optsz
sections = []  # (name, va, vsize, rawptr, rawsize, characteristics)
for i in range(nsec):
    o = sechdr_off + 40 * i
    sections.append((d[o:o + 8].rstrip(b"\0").decode(), u32(o + 12), u32(o + 8), u32(o + 20), u32(o + 16), u32(o + 36)))
sec_raw = d[sechdr_off:sechdr_off + 40 * nsec]


def sec_of(rva):
    for i, s in enumerate(sections):
        if s[1] <= rva < s[1] + max(s[2], s[4]):
            return i
    return None


def off(rva):  # file offset of an RVA, or None if it has no file bytes
    i = sec_of(rva)
    if i is None:
        return None
    s = sections[i]
    return s[3] + rva - s[1] if rva - s[1] < s[4] else None


def cstr(rva):
    o = off(rva)
    return d[o:d.index(b"\0", o)].decode("latin-1")


text = sections[0]
assert text[0] == ".text"
is_code = lambda rva: text[1] <= rva < text[1] + text[2]

names = {}  # rva -> name; first writer wins, so add in priority order


def add(rva, name):
    if rva not in names and sec_of(rva) is not None:
        names[rva] = name


GUESS = "?"  # ends a name that is a best guess from reading the code (names-guess.txt, slots-guess.txt)


def read_names(fn, mark="", skip=()):  # "<RVA> <name>" lines, the name is the rest of the line (templates have spaces); ; starts a comment
    path = os.path.join(HERE, fn)
    for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
        line = line.split(";")[0].split(None, 1)
        if len(line) == 2 and int(line[0], 16) not in skip:
            add(int(line[0], 16), line[1].strip() + mark)


# ---- 1. names.txt: hand-kept, beats everything -------------------------------------------------
counts = {}


origin = {}  # rva -> the stage that named it


def done(label):  # how many names a stage added, for the summary line
    counts[label] = len(names) - sum(counts.values())
    for rva in names:
        origin.setdefault(rva, label)


read_names("names.txt")
done("names.txt")

# ---- 2. exports and imports --------------------------------------------------------------------
erva, _ = dirs[0]
if erva:
    e = off(erva)
    nnames, funcs, nameptrs, ords = u32(e + 24), u32(e + 28), u32(e + 32), u32(e + 36)
    for k in range(nnames):
        add(u32(off(funcs) + 4 * u16(off(ords) + 2 * k)), cstr(u32(off(nameptrs) + 4 * k)))
irva, _ = dirs[1]
o = off(irva)
while u32(o + 12):
    dll, thunks, iat = cstr(u32(o + 12)), u32(o) or u32(o + 16), u32(o + 16)
    k = 0
    while u64(off(thunks) + 8 * k):
        t = u64(off(thunks) + 8 * k)
        nm = f"{dll}!#{t & 0xFFFF}" if t >> 63 else cstr((t & 0x7FFFFFFF) + 2)
        add(iat + 8 * k, "__imp_" + nm)
        k += 1
    o += 20
done("exports/imports")

# ---- 3. RTTI: vtables and virtual functions ----------------------------------------------------
dbghelp = ctypes.WinDLL("dbghelp")


def undecorate(mangled):
    buf = ctypes.create_string_buffer(4096)
    n = dbghelp.UnDecorateSymbolName(mangled.encode(), buf, 4096, 0)
    return buf.value.decode("latin-1") if n else mangled


rdata = [s for s in sections if s[0] == ".rdata"][0]
r0, r1 = rdata[3], rdata[3] + rdata[4]
cols = {}  # COL rva -> (class TypeDescriptor name, offset, ClassHierarchyDescriptor rva)
for p in range(r0 - r0 % 4, r1 - 24, 4):  # COL: signature 1, ..., pSelf == its own RVA
    if u32(p) == 1:
        rva = p - rdata[3] + rdata[1]
        if u32(p + 20) == rva and off(u32(p + 12)) is not None:
            cols[rva] = (cstr(u32(p + 12) + 16), u32(p + 4), u32(p + 16))
col_vas = {BASE + c: c for c in cols}


def vft_mangled(col):
    td, offset, chd = cols[col]
    cls = td[4:]  # ".?AVFoo@Bar@@" -> "Foo@Bar@@"
    if offset:  # a secondary vtable: name the base class that sits at that offset
        n, arr = u32(off(chd) + 8), u32(off(chd) + 12)
        for k in range(1, n):
            bcd = off(u32(off(arr) + 4 * k))
            if i32(bcd + 8) == offset and i32(bcd + 12) == -1:
                return f"??_7{cls}6B{cstr(u32(bcd) + 16)[4:]}@"
        return f"??_7{cls}6B@"
    return f"??_7{cls}6B@"


vtables = []  # (class name, slot targets)
vt_info = []  # (class TypeDescriptor name, offset in the object, ClassHierarchyDescriptor rva, class name, slot targets)
vt_cls = {}  # vtable rva -> class name
vt_rva = {}  # (class TypeDescriptor name, offset in the object, slot targets) -> vtable rva
for vs in (s for s in sections if s[0] in (".rdata", ".data")):  # this build keeps vtables in .data
    v0, v1 = vs[3], vs[3] + vs[4]
    for p in range(v0 - v0 % 8, v1 - 8, 8):
        c = col_vas.get(u64(p))
        if c is None:
            continue
        slots, q = [], p + 8
        while q < v1 and u64(q) not in col_vas and is_code(u64(q) - BASE):
            slots.append(u64(q) - BASE)
            q += 8
        if slots:
            add(p + 8 - vs[3] + vs[1], vft_mangled(c))
            cls = undecorate(f"??_7{cols[c][0][4:]}6B@").removeprefix("const ").removesuffix("::`vftable'")
            vtables.append((cls, slots))
            vt_info.append((*cols[c], cls, slots))
            vt_rva[(cols[c][0], cols[c][1], tuple(slots))] = p + 8 - vs[3] + vs[1]
            vt_cls[p + 8 - vs[3] + vs[1]] = cls

done("RTTI vtables")
# RTTI's own records, under the names the compiler gives them: each class's type descriptor, hierarchy
# descriptor and base class array, and each vtable's complete object locator (what vtable[-1] points at)
for c, (td, offset, chd) in cols.items():
    add(c, "??_R4" + vft_mangled(c)[4:])
    add(u32(off(c) + 12), f"??_R0{td[1:]}@8")
    add(chd, f"??_R3{td[4:]}8")
    arr = u32(off(chd) + 12)
    add(arr, f"??_R2{td[4:]}8")
    for k in range(u32(off(chd) + 8)):  # the base classes' type descriptors: some have no vtable of their own
        base_td = u32(off(u32(off(arr) + 4 * k)))
        add(base_td, f"??_R0{cstr(base_td + 16)[1:]}@8")
done("RTTI records")
read_names("names-reflect.txt")  # derive.py: methods and properties the game's reflection code registers
done("reflection")
read_names("names-found.txt")  # harvest.py: names from mod source code and notes
done("mod sources")
read_names("names-lib.txt")  # libmatch.py: CRT and STL code matched byte for byte
read_names("names-libref.txt")  # libref.py: what those matched functions refer to and call
done("library code")
read_names("names-code.txt")  # derive.py: constructors, destructors and thunks, from what the code does
done("constructors, destructors and thunks")

# ---- 3b. "Class::Method" strings the game logs: a function that alone uses one gets its name -----
pdata = [struct.unpack_from("<3I", d, off(dirs[3][0]) + 12 * k) for k in range(dirs[3][1] // 12)]
starts = [b for b, _, _ in pdata]


def owner(begin, unwind):  # follow chained unwind info from a split-off chunk to its function
    for _ in range(32):  # chains are short; the cap guards against a bad loop
        if unwind & 1:  # odd: points straight at the parent's RUNTIME_FUNCTION
            begin, _, unwind = struct.unpack_from("<3I", d, off(unwind & ~1))
            continue
        o = off(unwind)
        if o is None or not d[o] >> 3 & 4:  # no UNW_FLAG_CHAININFO: this is the function
            return begin
        n = d[o + 2]  # the parent's RUNTIME_FUNCTION follows the unwind codes, padded to even
        begin, _, unwind = struct.unpack_from("<3I", d, o + 4 + 2 * (n + (n & 1)))
    return begin


owner_of = {b: owner(b, u) for b, _, u in pdata}

# C++ exception data. A function with objects to destroy or a try block has a FuncInfo record (found through its
# unwind info) listing its "funclets": the catch blocks, and one small piece of code per object that destroys
# it when an exception passes through. The linker puts them far from the function, so each needs a name.
funcinfo = {}  # FuncInfo rva -> [the .pdata entries that use it, {funclet rva: "catch" or "dtor"}]
for b, _, u in pdata:
    o = off(u) if not u & 1 else None
    if o is None or d[o] >> 3 & 4 or not d[o] >> 3 & 3:  # chained to its parent, or no handler
        continue
    o += 4 + 2 * (d[o + 2] + (d[o + 2] & 1))  # past the unwind codes: the handler, then its data
    fi = off(u32(o + 4))
    if fi is None or not 0x19930520 <= u32(fi) <= 0x19930522:  # not __CxxFrameHandler3's FuncInfo
        continue
    if u32(o + 4) not in funcinfo:
        found = {}
        for k in range(u32(fi + 4)):  # the unwind map: (state to go to, action)
            action = u32(off(u32(fi + 8)) + 8 * k + 4)
            if action:
                found[action] = "dtor"
        for k in range(u32(fi + 12)):  # try blocks, each with its catch handlers
            t = off(u32(fi + 16)) + 20 * k
            for j in range(u32(t + 12)):
                found[u32(off(u32(t + 16)) + 20 * j + 12)] = "catch"
        funcinfo[u32(o + 4)] = [[], {a: k for a, k in found.items() if is_code(a)}]
    funcinfo[u32(o + 4)][0].append(b)
funclets = {}  # funclet rva -> {function it belongs to: kind}
for users_, found in funcinfo.values():
    for b in users_:
        if b not in found:  # a catch block has its own .pdata entry with the same FuncInfo: not a parent
            for a, k in found.items():
                funclets.setdefault(a, {})[owner_of[b]] = k
home = {a: next(iter(ps)) for a, ps in funclets.items() if len(ps) == 1}  # funclet -> its one function
classes = {cls for cls, _ in vtables}  # a string that names a class is a type name, not a function
fn_str = {}  # string rva -> the name in it
for vs in (s for s in sections if s[0] in (".rdata", ".data")):
    for m in re.finditer(rb"(?<=\0)((?:[A-Za-z_][\w<>,]*::)+[~A-Za-z_]\w*)(?:\0|[:( ][^\0]*\0)",
                         d[vs[3]:vs[3] + vs[4]]):
        s = m.group(1).decode()
        # AVUI:: strings are the UI's type registrations; ::m_ ones name members
        if s not in classes and not s.startswith("AVUI::") and "::m_" not in s:
            fn_str[vs[1] + m.start()] = s
users = {}  # string rva -> functions that load its address (lea reg, [rip+x])
for m in re.finditer(rb"[\x48\x4C]\x8D[\x05\x0D\x15\x1D\x25\x2D\x35\x3D]", d[text[3]:text[3] + text[4]]):
    at = text[1] + m.start()
    s = at + 7 + i32(text[3] + m.start() + 3)
    if s in fn_str:
        k = bisect.bisect_right(starts, at) - 1
        if k >= 0 and pdata[k][0] <= at < pdata[k][1]:
            f = owner_of[pdata[k][0]]
            users.setdefault(s, set()).add(home.get(f, f))  # a string a catch block logs counts for its function
by_func = {}
for s, fs in users.items():
    if len(fs) == 1:  # used from several functions: probably inlined, so no one owner
        by_func.setdefault(fs.pop(), set()).add(fn_str[s])
for f, ss in by_func.items():
    if len(ss) == 1:
        add(f, ss.pop())
done("strings")

# ---- 3c. destructors: MSVC's scalar deleting destructor in vtable slot 0, and the destructor it calls ----
# Its shape: [call Class::~Class] / test <flag>,1 / je L / [mov edx,size] mov rcx,this / call delete / L: mov rax,this
TEST1_JE = re.compile(rb"(?:\xF6[\xC0-\xC3]|\x40\xF6[\xC4-\xC7]|\x41\xF6[\xC0-\xC7])\x01\x74(.)", re.S)


def deleting_dtor(f):
    """The destructor a scalar deleting destructor at f calls first (0 if inlined), or None if f isn't one."""
    o = off(f)
    m = TEST1_JE.search(d, o, o + 0x80) if o is not None else None
    if not m:
        return None
    t = m.end() + struct.unpack("b", m.group(1))[0]  # the je's target
    if not (0 < t - m.end() <= 0x20 and d[t] in (0x48, 0x49) and d[t + 1] == 0x8B and d[t + 2] & 0xF8 == 0xC0
            and b"\xE8" in d[m.end():t]):  # skips a call (the free), lands on mov rax, <this>
        return None
    c = m.start() - 5
    tgt = f + c - o + 5 + i32(c + 1) if c >= o and d[c] == 0xE8 else 0
    return tgt if tgt and is_code(tgt) else 0


def last_part(cls):  # "A::B<C::D>" -> "B<C::D>": the class's own name, for its destructor
    depth = 0
    for i in range(len(cls) - 1, 0, -1):
        depth += {">": 1, "<": -1}.get(cls[i], 0)
        if depth == 0 and cls[i - 1:i + 1] == "::":
            return cls[i + 1:]
    return cls


assert last_part("A::B<C::D>") == "B<C::D>" and last_part("Foo") == "Foo"
slot0 = {}  # function in slot 0 -> [(slot count, class)]
for cls, slots in vtables:
    slot0.setdefault(slots[0], []).append((len(slots), cls))
LEA_RIP = re.compile(rb"[\x48\x4C]\x8D[\x05\x0D\x15\x1D\x25\x2D\x35\x3D]")


def stored_vtable(f):
    """The class whose vtable f loads first (a destructor resets this to its own class's vtable), or None."""
    o = off(f)
    for m in LEA_RIP.finditer(d, o, o + 0x40):
        cls = vt_cls.get(f + m.end() + 4 - o + i32(m.end()))
        if cls:
            return cls
    return None


dtors = set()  # what deleting destructors call: a class's own destructor, or a base's when its own is trivial
for f, uses in slot0.items():
    tgt = deleting_dtor(f)
    if tgt is None:
        continue
    _, cls = min(uses)  # folded: name it after the most-base class, as for vfN
    add(f, f"{cls}::`scalar deleting destructor'" + (f"_x{len(uses)}" if len(uses) > 1 else ""))
    if tgt:
        dtors.add(tgt)
for tgt in dtors:
    cls = stored_vtable(tgt)
    if cls:  # none: no vtable store to tell whose destructor it is
        add(tgt, f"{cls}::~{last_part(cls)}")
done("destructors")
# x360/merge.py: the Xbox 360 build's name for a function matched to this one. A function several vtables share
# is not named here: its name goes to the hierarchy step below as a vote for its slot, and that step names it
# after its most basic class, with _xN.
n_vt = {}
for _, _, _, _, slots in vt_info:
    for f in set(slots):
        n_vt[f] = n_vt.get(f, 0) + 1
x360_shared = {}  # function several vtables share -> its Xbox 360 name
path = os.path.join(HERE, "names-x360.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    line = line.split(";")[0].split(None, 1)
    if len(line) == 2 and n_vt.get(int(line[0], 16), 0) > 1:
        x360_shared[int(line[0], 16)] = line[1].strip()
read_names("names-x360.txt", skip=x360_shared)
done("Xbox 360 build")

# ---- 3d. virtual functions: a name known for one class's slot holds for every class of its hierarchy ----
# A derived class's vtable starts with its base's slots in the same order, so slot N means the same virtual
# function in both. Where a name is known for one of them (slots.txt, slots-reflect.txt, or a name above for a
# function that sits in that slot), every other class's function in that slot is its override of it.
def class_bases(chd):  # the class itself, then each non-virtual base: (TypeDescriptor name, offset in the object)
    n, arr = u32(off(chd) + 8), u32(off(chd) + 12)
    out = []
    for k in range(n):
        bcd = off(u32(off(arr) + 4 * k))
        if i32(bcd + 12) == -1:
            out.append((cstr(u32(bcd) + 16), i32(bcd + 8)))
    return out


def split_name(name):  # "A::B<C::D>::f" -> ("A::B<C::D>", "f")
    depth = 0
    for i in range(len(name) - 1, 0, -1):
        depth += {">": 1, "<": -1}.get(name[i], 0)
        if depth == 0 and name[i - 1:i + 1] == "::":
            return name[:i - 1], name[i + 1:]
    return "", name


assert split_name("A::B<C::D>::f") == ("A::B<C::D>", "f")
td_names = {}


def td_name(td):  # ".?AVFoo@Bar@@" -> "Bar::Foo"
    if td not in td_names:
        td_names[td] = undecorate(f"??_7{td[4:]}6B@").removeprefix("const ").removesuffix("::`vftable'")
    return td_names[td]


# One-line functions are folded by the linker: every "return 0" in the game is one function, sitting in
# thousands of unrelated vtables. A name from one of its uses (an export, a reflection getter) would be wrong
# for all the others, so one that sits in different slots of different vtables is named after what it does.
STUBS = [(rb"\xC3|\xC2\x00\x00", "do_nothing"), (rb"\x33\xC0\xC3", "return_0"), (rb"\x32\xC0\xC3", "return_false"),
         (rb"\xB0\x01\xC3", "return_true"), (rb"\x83\xC8\xFF\xC3", "return_minus_1"),
         (rb"\xB8(....)\xC3", "return_{}"), (rb"\x48\x8B\xC1\xC3", "return_arg1"),
         (rb"\x48\x3B\xCA\x0F\x94\xC0\xC3", "return_arg1_is_arg2"), (rb"\xC5\xF8\x57\xC0\xC3", "return_0_float"),
         (rb"\x48\x8D\x41([\x00-\x7F])\xC3", "return_arg1_plus_{:X}"), (rb"\x48\x8D\x81(....)\xC3", "return_arg1_plus_{:X}"),
         (rb"\x48\x8B\x41([\x00-\x7F])\xC3", "get_qword_at_{:X}"), (rb"\x48\x8B\x81(....)\xC3", "get_qword_at_{:X}"),
         (rb"\x8B\x41([\x00-\x7F])\xC3", "get_dword_at_{:X}"), (rb"\x8B\x81(....)\xC3", "get_dword_at_{:X}"),
         (rb"\x0F\xB6\x41([\x00-\x7F])\xC3", "get_byte_at_{:X}"), (rb"\x0F\xB6\x81(....)\xC3", "get_byte_at_{:X}"),
         (rb"\x48\x8B\x01\x48\xFF\x60([\x00-\x7F])", "call_virtual_at_{:X}"),  # mov rax,[rcx]; jmp [rax+N]
         (rb"\x48\x8B\x01\x48\xFF\xA0(....)", "call_virtual_at_{:X}")]
STUBS = [(re.compile(pat, re.S), name) for pat, name in STUBS]


def stub_shape(f, hops=2):  # what a one-line function does, or None
    o = off(f)
    if o is None:
        return None
    if d[o] == 0xE9 and hops:  # jmp to another function: the same as that one
        return stub_shape(f + 5 + i32(o + 1), hops - 1)
    if d[o:o + 4] == b"\xC5\xFA\x10\x05" and d[o + 8] == 0xC3:  # vmovss xmm0,[rip+x]; ret
        k = off(f + 8 + i32(o + 4))
        return f"return_float_{struct.unpack_from('<f', d, k)[0]:g}" if k is not None else None
    for pat, name in STUBS:
        m = pat.match(d, o, o + 12)
        if m:
            value = [int.from_bytes(g, "little") for g in m.groups()]
            return f"return_0x{value[0]:X}" if name == "return_{}" and value[0] > 0xFFFF else name.format(*value)
    return None


in_slots = {}  # function -> the slot numbers it sits in
for td, offset, chd, cls, slots in vt_info:
    for k, f in enumerate(slots):
        in_slots.setdefault(f, []).append(k)
stub_names = set()
for f, ks in sorted(in_slots.items(), key=lambda kv: -len(kv[1])):  # the most used one of a kind gets the plain name
    shape = stub_shape(f) if len(set(ks)) > 1 and origin.get(f) != "names.txt" else None
    if shape:
        name = "stub_" + shape
        if name in stub_names:  # the same thing at a second address: tell them apart
            name += f"_{BASE + f:X}"
        stub_names.add(name)
        if f in names:  # take it from the stage that named it after one of its uses
            counts[origin.pop(f)] -= 1
            del names[f]
        add(f, name)
done("shared stubs")

vt_at = {}  # (class, offset in the object) -> (slots, its bases); the longest if a class has several
for td, offset, chd, cls, slots in vt_info:
    if len(slots) > len(vt_at.get((td, offset), ((),))[0]):
        vt_at[(td, offset)] = (slots, class_bases(chd))
group = {}  # union-find over (class, offset, slot)


def find(a):
    while group.setdefault(a, a) != a:
        group[a] = group[group[a]]
        a = group[a]
    return a


for (td, offset), (slots, bases) in vt_at.items():
    for btd, at in bases[1:]:
        b = vt_at.get((btd, offset - at))  # the base's own vtable for the same part of the object
        if b:
            for n in range(min(len(b[0]), len(slots))):
                group[find((td, offset, n))] = find((btd, offset - at, n))
slot_names = {}  # group -> {rank: {method names}}; rank 0 is best


def vote(key, rank, method):
    slot_names.setdefault(find(key), {}).setdefault(rank, set()).add(method)


exact, prefixes = {}, []  # class name -> [(rank, slot, method)]; and the same for "Name<*>" patterns
# "<slot> <Class>::<Method>" lines. The Xbox 360 build's layouts rank below every name this exe gives itself.
for rank, fn in ((0, "slots.txt"), (2, "slots-reflect.txt"), (2, "slots-code.txt"), (3.5, "slots-x360.txt"),
                 (4, "slots-guess.txt")):
    path = os.path.join(HERE, fn)
    for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
        line = line.split(";")[0].split(None, 1)
        if len(line) == 2:
            cls, method = split_name(line[1].strip())
            if cls.endswith("<*>"):
                prefixes.append((cls[:-2], rank, int(line[0]), method))
            else:
                exact.setdefault(cls, []).append((rank, int(line[0]), method))
for (td, offset), (slots, bases) in vt_at.items():
    for btd, at in bases:
        if at == offset:  # this vtable is (also) that base's
            cls = td_name(btd)
            for rank, n, method in exact.get(cls, []) + [q[1:] for q in prefixes if cls.startswith(q[0])]:
                if n < len(slots):
                    vote((td, offset, n), rank, method)
occ = {}  # function rva -> [(slot count, class, slot, class TypeDescriptor name, offset)]
for td, offset, chd, cls, slots in vt_info:
    for k, f in enumerate(slots):
        occ.setdefault(f, []).append((len(slots), cls, k, td, offset))
size_of = {b: e - b for b, e, _ in pdata}
RANK = {"names.txt": 1, "reflection": 2, "Xbox 360 build": 3.5}
NOT_A_METHOD = re.compile(r"^(vf|vfunc|vfn|slot|fn|func|sub|unk|method)_?\d*$|_x\d+$|[`~<$?@ ]", re.I)
SDD = "`scalar deleting destructor'"
for f, uses in occ.items():
    name = names.get(f) or x360_shared.get(f)
    if not name or len({u[2] for u in uses}) != 1:
        continue
    cls, method = split_name(name.split("_x")[0] if SDD in name else name)
    if method == SDD:  # the destructor's slot is the destructor's slot in every class
        for _, _, k, td, offset in uses:
            vote((td, offset, k), 2, SDD)
    elif cls and not NOT_A_METHOD.search(method) and size_of.get(f, 0) >= 12:  # tiny bodies get folded together
        for _, _, k, td, offset in uses:  # the name must be for this class or one of its bases
            related = [td_name(b) for b, _ in vt_at[(td, offset)][1]]
            if any(r == cls or r.endswith("::" + cls) for r in related):
                vote((td, offset, k), RANK.get(origin.get(f, "Xbox 360 build"), 3), method)


def slot_name(td, offset, k):
    ranks = slot_names.get(find((td, offset, k))) or {}
    sure = [r for r in ranks if r < 4]
    best = ranks[min(sure)] if sure else ()
    if len(best) == 1:
        return next(iter(best))
    guess = ranks.get(4, ())  # no name, or two of the same rank: a guess from slots-guess.txt, marked as one
    return next(iter(guess)) + GUESS if len(guess) == 1 else None


def adjustor(f):  # "sub rcx,N; jmp F": what a base's vtable further into the object holds for a function F
    o = off(f)       # of the whole class. Returns (F, N).
    if d[o:o + 3] == b"\x48\x83\xE9" and d[o + 4] == 0xE9:
        return f + 9 + i32(o + 5), d[o + 3]
    if d[o:o + 3] == b"\x48\x81\xE9" and d[o + 7] == 0xE9:
        return f + 12 + i32(o + 8), u32(o + 3)
    return None


thunks = []
for f, uses in sorted(occ.items()):
    if f in names:
        continue
    found = [slot_name(td, offset, k) for _, _, k, td, offset in uses]
    if None in found:
        continue
    cls = min(uses)[1]
    methods = list(dict.fromkeys(m for _, m in sorted(zip((u[2] for u in uses), found))))  # in slot order
    if len(methods) == 1 and adjustor(f):
        thunks.append((f, cls, methods[0]))
    elif len(methods) == 1 and len({u[2] for u in uses}) == 1:
        add(f, f"{cls}::{methods[0]}" + (f"_x{len(uses)}" if len(uses) > 1 else ""))
    elif len(methods) == 2 and SDD not in methods:  # one body the linker folded for two slots
        add(f, f"{cls}::{methods[0]} (or {methods[1]})")
for f, cls, method in thunks:  # the function a thunk jumps to is the class's override, in no vtable itself
    target, n = adjustor(f)
    if target not in occ and is_code(target) and method != SDD:
        add(target, f"{cls}::{method}")
    add(f, f"{names.get(target, f'{cls}::{method}')}`adjustor{{{n}}}'")
done("virtual functions named through their hierarchy")
read_names("names-guess.txt", GUESS)
read_names("names-x360-guess.txt", GUESS)  # x360/merge.py: matched on one piece of evidence only
# a function that does nothing but return a class's AVUI::Type object (lea rax,[type]; ret)
path = os.path.join(HERE, "functions-found.txt")
found = [int(line.split(";")[0], 16) for line in open(path, encoding="utf-8") if line.split(";")[0].strip()] if os.path.exists(path) else []
for f in found:
    o = off(f)
    if o is not None and is_code(f) and d[o:o + 3] == b"\x48\x8D\x05" and d[o + 7] == 0xC3:
        owner = names.get(f + 7 + i32(o + 3), "")
        if owner.endswith("::`AVUI type'"):
            add(f, owner[:-len("`AVUI type'")] + "GetStaticType" + GUESS)
done("guessed names")
read_names("names-data.txt")  # data.py: globals, and the functions that destroy them at exit
done("globals and their destructors")

for f, uses in occ.items():
    if len({u[2] for u in uses}) > 1:  # shared by different slots: a folded stub, no one owner
        add(f, f"vfshared_{BASE + f:X}")
    else:  # same slot everywhere: inherited, so name it after the most-base class (shortest vtable)
        _, cls, k = min(uses)[:3]
        add(f, f"{cls}::vf{k}" + (f"_x{len(uses)}" if len(uses) > 1 else ""))
done("RTTI virtual functions")

# ---- 4. funclets, then every remaining function: in .pdata, or found by derive.py without unwind data ----
# Function$catch$N and Function$dtor$N, numbered by address. One the linker folded for several functions has
# no single owner: catch$<address>_xN or dtor$<address>_xN, N being how many functions use it.
numbers = {}
for a in sorted(funclets):
    if len(funclets[a]) > 1:
        kinds = set(funclets[a].values())
        add(a, f"{'catch' if 'catch' in kinds else 'dtor'}${BASE + a:X}_x{len(funclets[a])}")
    else:
        (top, kind), = funclets[a].items()
        n = numbers[(top, kind)] = numbers.get((top, kind), -1) + 1
        add(a, f"{names.get(top, f'sub_{BASE + top:X}')}${kind}${n}")
done("exception funclets")
path = os.path.join(HERE, "functions-found.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    line = line.split(";")[0].strip()
    if line and is_code(int(line, 16)):
        add(int(line, 16), f"sub_{BASE + int(line, 16):X}")
done("functions without unwind data")
for begin, _, _ in pdata:
    if owner_of[begin] == begin:
        add(begin, f"sub_{BASE + begin:X}")
n_chunks = {}  # a split-off chunk is named after its function: Parent$chunk1, $chunk2... by address
for begin in sorted(b for b in owner_of if owner_of[b] != b):
    top = owner_of[begin]
    n_chunks[top] = n_chunks.get(top, 0) + 1
    add(begin, f"{names.get(top, f'sub_{BASE + top:X}')}$chunk{n_chunks[top]}")
done(".pdata")

print("names: " + ", ".join(f"{n} {k}" for k, n in counts.items()) + f"; {len(names)} in all, {len(vtables)} vtables")
guessed = re.compile(r"^(?!\?|__imp_)[^@]*" + re.escape(GUESS) + r"($|_x\d|`adjustor|\$| \(or )")  # not mangled names
print(f"{sum(1 for n in names.values() if guessed.search(n))} of them are guesses, marked {GUESS}")

# ---- 5. types: what RTTI says about each class, and each vtable as a struct of named function pointers ----
# A class gets its base classes at their offsets and, where it is the one that brings in the vtable pointer,
# a __vftable member. That member points to <Class>_vtbl, a struct with one function pointer per slot under
# the slot's name (IDA's naming, which its decompiler follows; other tools show it as a plain struct).
# RTTI says nothing of data members, so a class is only as large here as its known parts unless sizes.txt
# gives the size the game allocates for it.
chd_of = {}  # class TypeDescriptor name -> ClassHierarchyDescriptor rva
for c, (td, offset, chd) in cols.items():
    chd_of.setdefault(td, chd)
for chd in list(chd_of.values()):
    arr = u32(off(chd) + 12)
    for k in range(1, u32(off(chd) + 8)):
        bcd = off(u32(off(arr) + 4 * k))
        if u32(bcd + 20) & 0x40:  # the record carries its class's own hierarchy
            chd_of.setdefault(cstr(u32(bcd) + 16), u32(bcd + 24))


def direct_bases(chd):  # [(TypeDescriptor name, offset)] of the non-virtual direct bases
    n, arr = u32(off(chd) + 8), u32(off(chd) + 12)
    out, k = [], 1
    while k < n:
        bcd = off(u32(off(arr) + 4 * k))
        if i32(bcd + 12) == -1:
            out.append((cstr(u32(bcd) + 16), i32(bcd + 8)))
        k += 1 + u32(bcd + 4)
    return out


class_size = {}  # class name -> the size the game allocates for one (data.py)
path = os.path.join(HERE, "sizes.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    line = line.split(";")[0].split(None, 1)
    if len(line) == 2:
        class_size[line[1].strip()] = int(line[0], 16)
members_of = {}  # class name -> [(offset, class name of the member)] (data.py)
path = os.path.join(HERE, "members.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    parts = line.rstrip("\n").split(" ; ")
    first = parts[0].split(None, 1)
    if len(parts) >= 2 and len(first) == 2 and not line.startswith(";"):
        members_of.setdefault(first[1], []).append((int(first[0], 16), parts[1]))

q = lambda nm: "'" + nm.replace("'", "''") + "'"
tpi = []  # the type records after the two fixed ones, as YAML
T_VOIDFN, T_FNPTR = 0x1001, 0x1002
tpi.append(f"    - Kind: LF_POINTER\n      Pointer:\n        ReferentType: {T_VOIDFN}\n        Attrs: 65548\n")
type_of, vtbl_of, extent, udts = {}, {}, {}, []  # per class TypeDescriptor name
PLACEHOLDER = re.compile(r"^(vf\d+|sub_[0-9A-F]+|vfshared_[0-9A-F]+|stub_.*|_purecall)$")


def slot_members(td, slots):  # one name per slot, each a valid and distinct identifier
    out, used = [], set()
    for k, f in enumerate(slots):
        m = slot_name(td, 0, k)
        if not m:
            m = split_name(names.get(f, "").split("`adjustor")[0].split(" (or ")[0])[1]
        m = re.sub(r"_x\d+$", "", m)
        guess = m.endswith(GUESS) and bool(GUESS)
        m = m[:-1] if guess else m
        if m == SDD:
            m = "scalar_deleting_destructor"
        elif PLACEHOLDER.match(m) or not re.match(r"^[A-Za-z_~]", m):
            m = f"vf{k}"
        m = re.sub(r"[^0-9A-Za-z_]", "_", m) + ("_maybe" if guess else "")
        if m in used:
            m = f"{m}_{k}"
        used.add(m)
        out.append(m)
    return out


def member(typ, at, nm):
    return (f"        - Kind: LF_MEMBER\n          DataMember:\n            Attrs: 3\n            Type: {typ}\n"
            f"            FieldOffset: {at}\n            Name: {q(nm)}\n")


def udt(kind, nm, unique, count, fields, size):
    opts = "[ None, HasUniqueName ]" if unique else "[ None ]"
    tpi.append(f"    - Kind: {kind}\n      Class:\n        MemberCount: {count}\n        Options: {opts}\n"
               f"        FieldList: {fields}\n        Name: {q(nm)}\n        UniqueName: {q(unique)}\n"
               f"        DerivationList: 0\n        VTableShape: 0\n        Size: {size}\n")
    udts.append((0x1000 + 2 + len(tpi) - 1, nm))
    return 0x1000 + 2 + len(tpi) - 1


def gap(n):  # n bytes of an object that nothing describes
    return rec(("gap", n), f"    - Kind: LF_ARRAY\n      Array:\n        ElementType: 32\n        IndexType: 35\n"
               f"        Size: {n}\n        Name: ''\n")


def fieldlist(entries):
    tpi.append("    - Kind: LF_FIELDLIST\n      FieldList:\n" + "".join(entries))
    return 0x1000 + 2 + len(tpi) - 1


# Declarations from the Xbox 360 build's symbols (x360/decls.py) are C++ text: "class CWorldCollObj *",
# "unsigned int const". These turn that text into type records. A class is referred to through a forward
# reference, as compilers do, so it does not matter which of two classes is written out first.
nkey = lambda t: re.sub(r"\s+", " ", re.sub(r"\b(class|struct|enum|union) | __ptr64", "", t)).strip()
td_key = {nkey(td_name(td)): td for td in chd_of}
made = {}  # what a record is -> its type index
PRIM = {"void": 0x03, "char": 0x70, "signed char": 0x10, "unsigned char": 0x20, "short": 0x11, "unsigned short": 0x21,
        "int": 0x74, "unsigned int": 0x75, "long": 0x12, "unsigned long": 0x22, "__int64": 0x13,
        "unsigned __int64": 0x23, "float": 0x40, "double": 0x41, "long double": 0x41, "bool": 0x30, "wchar_t": 0x71}
PRIMS = sorted(PRIM, key=len, reverse=True)


def rec(key, text):
    if key not in made:
        tpi.append(text)
        made[key] = 0x1000 + 2 + len(tpi) - 1
    return made[key]


def fwd(word, nm):  # a forward reference to a class, struct or enum by name
    k = nkey(nm)
    if word == "enum":
        return rec(("enum", k), "    - Kind: LF_ENUM\n      Enum:\n        NumEnumerators: 0\n"
                   f"        Options: [ None, ForwardReference ]\n        FieldList: 0\n        Name: {q(nm)}\n"
                   "        UniqueName: ''\n        UnderlyingType: 116\n")
    td = td_key.get(k)
    kind = "LF_CLASS" if (td or ".?AV" if word == "class" else ".?AU").startswith(".?AV") else "LF_STRUCTURE"
    return rec(("udt", k), f"    - Kind: {kind}\n      Class:\n        MemberCount: 0\n"
               f"        Options: [ None, ForwardReference{', HasUniqueName' if td else ''} ]\n        FieldList: 0\n"
               f"        Name: {q(td_name(td) if td else nm)}\n        UniqueName: {q(td or '')}\n"
               "        DerivationList: 0\n        VTableShape: 0\n        Size: 0\n")


def modifier(t, cv):
    return rec(("mod", t, tuple(sorted(cv))), f"    - Kind: LF_MODIFIER\n      Modifier:\n        ModifiedType: {t}\n"
               f"        Modifiers: [ None, {', '.join(sorted(c.capitalize() for c in cv))} ]\n")


def pointer(t, attrs=65548):  # 65548 a pointer, 65580 a reference, 65676 an rvalue reference, 66572 a const pointer
    return rec(("ptr", t, attrs), f"    - Kind: LF_POINTER\n      Pointer:\n        ReferentType: {t}\n        Attrs: {attrs}\n")


def parse_type(t):  # C++ type text -> type index, or None where the text is more than this reads
    t = t.strip()
    if "(" in t:  # a pointer to a function: all of those are one type here
        return T_FNPTR if re.search(r"\(__cdecl\s*\*\s*(const)?\)", t) else None
    if "[" in t or not t:
        return None
    cv = set()
    while t.startswith(("const ", "volatile ")):
        word, t = t.split(" ", 1)
        cv.add(word)
    for word in ("class", "struct", "enum", "union"):
        if t.startswith(word + " "):
            depth, i = 0, len(word) + 1
            while i < len(t):
                depth += (t[i] == "<") - (t[i] == ">")
                if depth == 0 and t[i] in " *&":
                    break
                i += 1
            cur, rest = fwd(word, t[len(word) + 1:i]), t[i:]
            break
    else:
        word = next((w for w in PRIMS if t == w or t.startswith((w + " ", w + "*", w + "&"))), None)
        if word is None:
            return None
        cur, rest = PRIM[word], t[len(word):]
    toks = re.findall(r"const|volatile|__ptr64|__restrict|__unaligned|\*|&&|&", rest)
    if "".join(toks) != rest.replace(" ", ""):
        return None
    pointed = False
    for tok in toks:
        if tok in ("const", "volatile"):
            if not pointed:  # on the thing pointed to; a pointer's own const is dropped
                cv.add(tok)
        elif tok in ("*", "&", "&&"):
            if cv:
                cur, cv = modifier(cur, cv), set()
            cur, pointed = pointer(cur, {"*": 65548, "&": 65580, "&&": 65676}[tok]), True
    return modifier(cur, cv) if cv else cur


def proc(kind, cls, ret, args):  # a function's type from its declaration, or None
    r = parse_type(ret) if ret else 0x03
    a = [parse_type(x) for x in args]
    if r is None or None in a:
        return None
    al = 0x1000 if not a else rec(("args", tuple(a)), "    - Kind: LF_ARGLIST\n      ArgList:\n"
                                  f"        ArgIndices: [ {', '.join(map(str, a))} ]\n")
    words = kind.split()
    if not cls or not {"static", "member", "virtual"} & set(words):
        return rec(("proc", r, al), f"    - Kind: LF_PROCEDURE\n      Procedure:\n        ReturnType: {r}\n"
                   f"        CallConv: NearC\n        Options: [ None ]\n        ParameterCount: {len(a)}\n"
                   f"        ArgumentList: {al}\n")
    c = fwd("class", cls)
    this = 0 if "static" in words else pointer(modifier(c, {"const"}) if "const" in words else c, 66572)
    return rec(("mfn", r, c, this, al), f"    - Kind: LF_MFUNCTION\n      MemberFunction:\n        ReturnType: {r}\n"
               f"        ClassType: {c}\n        ThisType: {this}\n        CallConv: NearC\n        Options: [ None ]\n"
               f"        ParameterCount: {len(a)}\n        ArgumentList: {al}\n        ThisPointerAdjustment: 0\n")


decls = {}  # class -> [(member, kind, return or variable type, argument types or None)]
path = os.path.join(HERE, "classes-x360.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    parts = line.rstrip("\n").split(" ; ")
    if len(parts) == 5 and not line.startswith(";"):
        is_data = parts[2].startswith("static ") or parts[2] == "global"
        decls.setdefault(nkey(parts[0]), []).append(
            (parts[1], parts[2], parts[3], None if is_data else [a for a in parts[4].split(" | ") if a]))
ACCESS = {"public": 3, "protected": 2, "private": 1}
n_decl = [0, 0]  # member functions and static members written into classes


def declared(cls):  # the field list entries for what the Xbox 360 build declares in a class
    out, by_name = [], {}
    for nm, kind, typ, args in decls.get(nkey(cls), []):
        words = kind.split()
        attrs = next((ACCESS[w] for w in words if w in ACCESS), 3)
        if args is None:
            t = parse_type(typ)
            if t is not None:
                out.append(f"        - Kind: LF_STMEMBER\n          StaticDataMember:\n            Attrs: {attrs}\n"
                           f"            Type: {t}\n            Name: {q(nm)}\n")
                n_decl[1] += 1
            continue
        t = proc(kind, cls, typ, args)
        if t is not None:
            by_name.setdefault(nm, []).append((t, attrs | (8 if "static" in words else 4 if "virtual" in words else 0)))
    for nm, forms in by_name.items():
        n_decl[0] += len(forms)
        if len(forms) == 1:
            out.append(f"        - Kind: LF_ONEMETHOD\n          OneMethod:\n            Type: {forms[0][0]}\n"
                       f"            Attrs: {forms[0][1]}\n            VFTableOffset: -1\n            Name: {q(nm)}\n")
        else:
            tpi.append("    - Kind: LF_METHODLIST\n      MethodOverloadList:\n        Methods:\n" + "".join(
                f"          - Type: {t}\n            Attrs: {a}\n            VFTableOffset: -1\n            Name: ''\n"
                for t, a in forms))
            out.append(f"        - Kind: LF_METHOD\n          OverloadedMethod:\n            NumOverloads: {len(forms)}\n"
                       f"            MethodList: {0x1000 + 2 + len(tpi) - 1}\n            Name: {q(nm)}\n")
    while sum(len(x) for x in out) > 250000:  # stay well inside one 64 KB record (the YAML is about 5 times it)
        out.pop()
    return out


# A function that only returns one field of its object, or only stores its argument there, tells where that
# field is. Its name tells what the field is (GetStatus and SetStatus: Status), and what the Xbox 360 build
# declares for the function tells the field's type where that fits the bytes the PC code moves.
ACCESSORS = [(re.compile(pat, re.S), kind, n, fp) for pat, kind, n, fp in (
    (rb"\x48\x8B(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 8, 0),      # mov rax, [rcx+N]
    (rb"\x8B(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 4, 0),          # mov eax, [rcx+N]
    (rb"\x0F\xB7(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 2, 0),      # movzx eax, word ptr [rcx+N]
    (rb"\x0F\xB6(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 1, 0),      # movzx eax, byte ptr [rcx+N]
    (rb"\x8A(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 1, 0),          # mov al, [rcx+N]
    (rb"\xC5\xFA\x10(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 4, 1),  # vmovss xmm0, [rcx+N]
    (rb"\xC5\xFB\x10(?:\x41([\x01-\x7F])|\x81(....))\xC3", "get", 8, 1),  # vmovsd xmm0, [rcx+N]
    (rb"\x48\x89(?:\x51([\x01-\x7F])|\x91(....))\xC3", "set", 8, 0),      # mov [rcx+N], rdx
    (rb"\x89(?:\x51([\x01-\x7F])|\x91(....))\xC3", "set", 4, 0),          # mov [rcx+N], edx
    (rb"\x66\x89(?:\x51([\x01-\x7F])|\x91(....))\xC3", "set", 2, 0),      # mov [rcx+N], dx
    (rb"\x88(?:\x51([\x01-\x7F])|\x91(....))\xC3", "set", 1, 0),          # mov [rcx+N], dl
    (rb"\xC5\xFA\x11(?:\x49([\x01-\x7F])|\x89(....))\xC3", "set", 4, 1),  # vmovss [rcx+N], xmm1
    (rb"\xC5\xFB\x11(?:\x49([\x01-\x7F])|\x89(....))\xC3", "set", 8, 1))]  # vmovsd [rcx+N], xmm1
GETS = re.compile(r"^(?:Get|get_)([A-Za-z0-9].*)$|^((?:Is|Has|Are|Can|Should|Was|Needs|Uses|Did)[A-Z_0-9].*)$")
SETS = re.compile(r"^(?:Set|set_)([A-Za-z0-9].*)$")
SIZE = {"char": 1, "signed char": 1, "unsigned char": 1, "bool": 1, "short": 2, "unsigned short": 2, "wchar_t": 2,
        "int": 4, "unsigned int": 4, "long": 4, "unsigned long": 4, "float": 4, "__int64": 8,
        "unsigned __int64": 8, "double": 8}
n_acc = [0, 0, 0]  # data members read from accessors, how many took a declared type, how many were left out
acc_log = []  # (class, offset, bytes, name, the type's text or "", the accessor), for out/fields.txt


def accessor(f):  # -> ("get" or "set", offset in the object, bytes, 1 if floating point), or None
    o = off(f)
    for pat, kind, n, fp in ACCESSORS if o is not None else ():
        m = pat.match(d, o)
        if m:
            at = int.from_bytes(m.group(1) or m.group(2), "little")
            return (kind, at, n, fp) if at < 0x100000 else None
    return None


def accessor_type(td, method, kind, n, fp):  # the type the Xbox 360 build declares, if it fits: (index, text)
    for ck in [nkey(td_name(b)) for b, at in class_bases(chd_of[td]) if at == 0]:
        texts = set()
        for nm, _, typ, args in decls.get(ck, ()):
            if nm == method and args is not None and len(args) == (kind == "set"):
                texts.add(re.sub(r"^const | const$", "", (args[0] if kind == "set" else typ).strip()))
        if texts:
            t = texts.pop() if len(texts) == 1 else ""
            if "&" in t or "[" in t or "(" in t:
                break
            size = 8 if "*" in t else 4 if t.startswith("enum ") else SIZE.get(t)
            index = parse_type(t) if size == n and (t in ("float", "double")) == bool(fp) else None
            return (index, t) if index is not None else (None, "")
    return None, ""


def accessor_fields(td, cls, slots):  # -> [(offset, bytes, type index, name, whether the type was declared)]
    cands = [(f, slot_name(td, 0, k)) for k, f in enumerate(slots)] + named_accessors.get(cls, [])
    at_of = {}
    for f, m in cands:
        a = accessor(f) if m and not (GUESS and m.endswith(GUESS)) else None
        hit = (GETS if a[0] == "get" else SETS).match(m) if a else None
        if not hit:
            continue
        kind, at, n, fp = a
        prop = re.sub(r"[^0-9A-Za-z_]", "_", hit.group(1) or hit.group(2))
        t, text = accessor_type(td, m, kind, n, fp)
        plain = {(1, 0): 0x30 if hit.group(1) is None else 0x20, (2, 0): 0x21, (4, 0): 0x74, (4, 1): 0x40,
                 (8, 0): 0x23, (8, 1): 0x41}[(n, fp)]
        at_of.setdefault(at, []).append((t is None, kind != "get", n, t or plain, prop, text, f))
    out = []
    for at, forms in sorted(at_of.items()):
        if len({form[2] for form in forms}) != 1:
            n_acc[2] += 1  # two accessors of one offset move different numbers of bytes
            continue
        plain, _, n, t, prop, text, f = min(forms)  # one with a declared type first, then the getter
        out.append((at, n, t, prop, not plain, text, f))
    return out


def define(td):  # emit a class after its bases and members; returns its type index
    if td in type_of:
        return type_of[td]
    type_of[td] = 0  # a class can't hold itself: this only stops a loop in bad data
    cls = td_name(td)
    bases = [(b, at) for b, at in direct_bases(chd_of[td]) if b in chd_of]
    for b, _ in bases:
        define(b)
    slots = vt_at.get((td, 0), ((),))[0]
    entries, data, size = [], [], 0  # data: (offset, length, field) of each data member
    for b, at in sorted(bases, key=lambda x: x[1]):
        if type_of[b]:
            entries.append(f"        - Kind: LF_BCLASS\n          BaseClass:\n            Attrs: 3\n"
                           f"            Type: {type_of[b]}\n            Offset: {at}\n")
            size = max(size, at + extent[b])
    if slots:
        ms = slot_members(td, slots)
        while sum(12 + len(m) for m in ms) > 60000:  # a field list record holds 64 KB
            ms.pop()
        fl = fieldlist([member(T_FNPTR, 8 * k, m) for k, m in enumerate(ms)])
        vt = udt("LF_STRUCTURE", cls + "_vtbl", "", len(ms), fl, 8 * len(slots))
        tpi.append(f"    - Kind: LF_POINTER\n      Pointer:\n        ReferentType: {vt}\n        Attrs: 65548\n")
        vtbl_of[td] = vt
    if slots or td in shares_vptr:
        if not any(at == 0 and ((b, 0) in vt_at or b in shares_vptr) for b, at in bases):
            # no base brings the pointer, so it is this class's. A class with no vtable of its own in the exe
            # (an interface nothing creates) gets a plain pointer.
            data.append((0, 8, member(vtbl_of[td] + 1 if slots else 0x603, 0, "__vftable")))
        size = max(size, 8)
    # an object inside this one, unless it is a base, lies inside one (then it is the base's member, set up
    # by the base's inlined constructor), overlaps the member before it, or would not fit
    known = class_size.get(cls, 0) if cls not in bad_size else 0
    end = 0
    for at, mcls in sorted(members_of.get(cls, [])):
        mtd = td_of_name.get(mcls)
        if not mtd or mtd == td or any(b_at <= at < max(b_at + extent[b], b_at + 1) for b, b_at in bases):
            continue
        if any(b == mtd for b, _ in class_bases(chd_of[td])) or not define(mtd):
            continue
        if at < end or (known and at + extent[mtd] > known):  # the two ways of measuring disagree
            n_clash[0] += 1
            continue
        end = at + max(extent[mtd], 1)
        data.append((at, end - at, member(type_of[mtd], at, f"field_{at:X}")))
        size = max(size, end)
    for (t, offset) in vt_at_by_td.get(td, ()):  # a vtable pointer further into the object
        size = max(size, offset + 8)
    used, got = set(), [0, 0]
    for at, n, t, prop, was_declared, text, f in accessor_fields(td, cls, slots):
        if any(b_at <= at < max(b_at + extent[b], b_at + 1) for b, b_at in bases):
            continue  # the base's own
        if any(lo < at + n and at < lo + ln for lo, ln, _ in data) or (known and at + n > known) \
                or any(offset < at + n and at < offset + 8 for _, offset in vt_at_by_td.get(td, ())):
            n_acc[2] += 1
            continue
        while prop in used:
            prop += "_"
        used.add(prop)
        data.append((at, n, member(t, at, prop)))
        size = max(size, at + n)
        got[0] += 1
        got[1] += was_declared
        acc_log.append((cls, at, n, prop, text, f))
    if known and known >= size:
        size = known
        n_sized[0] += 1
    elif known:
        n_small[0] += 1
    # a class with a vtable pointer is a whole number of pointers long: the compiler pads it to that, and a
    # derived class starts after the padding
    has_vptr[td] = bool(slots or td in shares_vptr or vt_at_by_td.get(td) or any(has_vptr.get(b) for b, _ in bases))
    if has_vptr[td]:
        size = (size + 7) & ~7
    extent[td] = size
    # The rest of the object is written as byte arrays named gap_<offset>. Ghidra lays a class out from its
    # members and fills what lies between them itself, one small field at a time, which takes it minutes for
    # a large class and an hour for the largest. With nothing left to fill, it does not.
    taken = sorted([(at, at + extent[b]) for b, at in bases if type_of[b]] + [(at, at + n) for at, n, _ in data])
    at = 0
    for lo, hi in taken + [(size, size)]:
        if lo > at:
            data.append((at, lo - at, member(gap(lo - at), at, f"gap_{at:X}")))
            n_gap[0] += 1
        at = max(at, hi)
    data.sort(key=lambda d: d[:2])
    # Ghidra leaves base classes out of the layout unless told otherwise, so it still fills the bases' part
    # of a class that has members of its own. Where that part is very large, the class keeps its bases and
    # its size and loses its own members.
    at = filled = 0
    for lo, n, _ in data:
        filled += max(lo - at, 0)
        at = max(at, lo + n)
    if filled > 0x8000:
        n_far[0] += 1
        n_far[1] += sum("Name: 'field_" in text for _, _, text in data)
        data, got = [], [0, 0]
        acc_log[:] = [row for row in acc_log if row[0] != cls]
    n_acc[0] += got[0]
    n_acc[1] += got[1]
    entries += [text for _, _, text in data]
    entries += declared(cls)
    fl = fieldlist(entries) if entries else 0
    type_of[td] = udt("LF_CLASS" if td.startswith(".?AV") else "LF_STRUCTURE", cls, td, len(entries), fl, size)
    return type_of[td]


vt_at_by_td = {}
for key in vt_at:
    vt_at_by_td.setdefault(key[0], []).append(key)
td_of_name = {td_name(td): td for td in chd_of}
# a base that sits exactly where a derived class keeps a vtable pointer shares that pointer, so it has
# virtual functions too, even if the exe holds no vtable for it
shares_vptr = set()
for (td, offset), (slots, bases) in vt_at.items():
    shares_vptr.update(b for b, at in bases[1:] if at == offset)
# a class is no larger than a class derived from it: a size that says otherwise was read from the wrong place
bad_size = set()
for td, chd in chd_of.items():
    cls = td_name(td)
    if cls in class_size:
        for b, at in class_bases(chd)[1:]:
            if class_size.get(td_name(b), 0) > class_size[cls] - at:
                bad_size.add(td_name(b))
n_sized, n_small, n_clash, n_gap, n_far = [0], [0], [0], [0], [0, 0]
has_vptr = {}  # class -> whether it or a base holds a vtable pointer
# accessors that are in no vtable: the class is the one the function is named in. A name with _xN is one of N
# uses of the same code, which is right for the class it names where the game's reflection code gave it.
named_accessors = {}
for f, nm in names.items():
    if f in occ or not is_code(f) or " (or " in nm or "`" in nm or (GUESS and nm.endswith(GUESS)):
        continue
    if re.search(r"_x\d+$", nm) and origin.get(f) != "reflection":
        continue
    owner, method = split_name(re.sub(r"_x\d+$", "", nm))
    if owner in td_of_name and accessor(f):
        named_accessors.setdefault(owner, []).append((f, method))
sys.setrecursionlimit(10000)
for td in sorted(chd_of):
    define(td)

typed = []  # (rva, type index): each vtable as its struct, and each global whose class is known
for td, offset, chd, cls, slots in vt_info:
    owner = td
    if offset:  # a base's part of the object: the first base at that offset with a vtable of its own
        owner = next((b for b, at in class_bases(chd)[1:] if at == offset and b in vtbl_of), None)
    if owner in vtbl_of:
        typed.append((vt_rva[(td, offset, tuple(slots))], vtbl_of[owner]))
sig_type, n_sig = {}, [0, 0]  # function rva -> its type; how many were read, and how many could not be
path = os.path.join(HERE, "signatures-x360.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    parts = line.rstrip("\n").split(" ; ")
    first = parts[0].split(None, 1)
    if len(parts) == 4 and len(first) == 2 and not line.startswith(";"):
        rva = int(first[0], 16)
        owner = split_name(re.sub(r"_x\d+$", "", names.get(rva, "")).rstrip(GUESS or None))[0]
        t = proc(first[1], owner, parts[1], [a for a in parts[2].split(" | ") if a])
        n_sig[t is None] += 1
        if t is not None:
            sig_type[rva] = t
# An override takes the arguments of the virtual function it overrides. So a virtual function whose name is
# known takes the signature the Xbox 360 build declares under that name in the class or one of the bases it
# shares the vtable with, when that class declares one virtual function of that name.
virt = {}  # (class, method) -> (kind, return type, argument types)
for ck, lst in decls.items():
    forms = {}
    for nm, kind, typ, args in lst:
        if args is not None and "virtual" in kind.split():
            forms.setdefault(nm, []).append((kind, typ, args))
    virt.update({(ck, nm): v[0] for nm, v in forms.items() if len(v) == 1})
n_over = 0
for td, offset, chd, cls, slots in vt_info:
    if offset:
        continue
    line = [nkey(td_name(b)) for b, at in class_bases(chd) if at == 0]
    for f in slots:
        nm = names.get(f, "")
        if f in sig_type or nm.endswith(GUESS) or "`" in nm or "~" in nm or " (or " in nm:
            continue
        owner, method = split_name(re.sub(r"_x\d+$", "", nm))
        form = next((virt[(b, method)] for b in line if (b, method) in virt), None) if nkey(owner) in line else None
        t = proc(form[0], owner, form[1], form[2]) if form else None
        if t is not None:
            sig_type[f] = t
            n_over += 1
path = os.path.join(HERE, "objects.txt")
n_obj = 0
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    line = line.split(";")[0].split(None, 1)
    if len(line) == 2 and type_of.get(td_of_name.get(line[1].strip())):
        typed.append((int(line[0], 16), type_of[td_of_name[line[1].strip()]]))
        n_obj += 1
n_members = sum(e.count("Name: 'field_") for e in tpi)
typed_at = {rva for rva, _ in typed}
n_data = 0
path = os.path.join(HERE, "data-x360.txt")
for line in open(path, encoding="utf-8") if os.path.exists(path) else []:
    first = line.split(" ; ")[0].split(None, 1)
    if len(first) == 2 and not line.startswith(";") and int(first[0], 16) not in typed_at:
        t = parse_type(first[1])
        if t is not None:
            typed.append((int(first[0], 16), t))
            n_data += 1
print(f"Xbox 360 declarations: {n_sig[0]} function signatures ({n_sig[1]} not read) and {n_over} more for overrides, "
      f"{sum(1 for b, e, _ in pdata if b in sig_type)} of them on sized functions, {n_decl[0]} member functions "
      f"and {n_decl[1]} static members declared in classes, {n_data} globals typed")
print(f"types: {len(type_of)} classes, {len(vtbl_of)} vtable structs, {n_sized[0]} with a known size "
      f"({len(bad_size)} sizes larger than a derived class's and {n_small[0]} smaller than the class's known parts "
      f"are left out), {n_members} objects inside classes ({n_clash[0]} left out: they overlap or do not fit), "
      f"{n_obj} globals typed, {n_gap[0]} unknown stretches written as gap_ byte arrays ({n_far[0]} classes "
      f"with over 32 KB of base classes keep no members of their own, {n_far[1]} objects), {n_acc[0]} data "
      f"members read from accessors ({n_acc[1]} with the type the Xbox 360 build declares, {n_acc[2]} left out: "
      f"they overlap or do not fit), {len(tpi) + 2} type records")

# ---- write the PDB: yaml2pdb for the symbols, then add the section headers it leaves out -------
dbg = off(dirs[6][0])
rsds = u32(dbg + 24)  # the first debug entry's PointerToRawData
assert d[rsds:rsds + 4] == b"RSDS", "no CodeView record"
g = d[rsds + 4:rsds + 20]
age = u32(rsds + 20)
guid = "{%08X-%04X-%04X-%s-%s}" % (struct.unpack_from("<IHH", g) + (g[8:10].hex().upper(), g[10:].hex().upper()))
pdbname = os.path.basename(d[rsds + 24:d.index(b"\0", rsds + 24)].decode().replace("\\", "/"))

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "fields.txt"), "w", encoding="utf-8") as f:  # the data members read from accessors
    f.write("; <class> ; <offset> ; <bytes> ; <name> ; <type the Xbox 360 build declares, if it was used> ; <accessor>\n")
    f.write("".join(f"{row[0]} ; 0x{row[1]:X} ; {row[2]} ; {row[3]} ; {row[4]} ; 0x{row[5]:07X} {names.get(row[5], '')}\n"
                    for row in sorted(acc_log)))
with open(os.path.join(OUT, "names.txt"), "w", encoding="utf-8") as f:  # every name, for data.py to read
    f.write("".join(f"0x{rva:07X} {names[rva]}\n" for rva in sorted(names)))
yml = os.path.join(OUT, "symbols.yaml")
with open(yml, "w", encoding="utf-8") as y:
    y.write(f"---\nPdbStream:\n  Age: {age}\n  Guid: '{guid}'\n  Signature: {stamp}\n"
            "  Features: [ VC140 ]\n  Version: VC70\n"
            # one shared void() type, 0x1001: lldb ignores procedures that have no type
            "TpiStream:\n  Version: VC80\n  Records:\n"
            "    - Kind: LF_ARGLIST\n      ArgList:\n        ArgIndices: [ ]\n"
            "    - Kind: LF_PROCEDURE\n      Procedure:\n        ReturnType: 3\n        CallConv: NearC\n"
            "        Options: [ None ]\n        ParameterCount: 0\n        ArgumentList: 4096\n"
            + "".join(tpi) +
            f"DbiStream:\n  Age: {age}\n  BuildNumber: 36364\n  PdbDllVersion: 25711\n"
            "  Flags: 0\n  MachineType: Amd64\n"
            "  Modules:\n    - Module: 'game'\n      ObjFile: 'game'\n      Modi:\n        Signature: 4\n"
            "        Records:\n")
    # every .pdata range as a procedure, so debuggers know where each function ends;
    # PtrEnd is the stream offset of its S_END (records start after the 4-byte signature, 4-aligned)
    # an object name and compiler record first, as a linker writes them: without these lldb treats the
    # module as empty and never reads its procedures
    y.write("          - Kind: S_OBJNAME\n            ObjNameSym:\n              Signature: 0\n"
            "              ObjectName: 'game'\n"
            "          - Kind: S_COMPILE3\n            Compile3Sym:\n              Flags: [ ]\n"
            "              Machine: X64\n              FrontendMajor: 17\n              FrontendMinor: 0\n"
            "              FrontendBuild: 0\n              FrontendQFE: 0\n              BackendMajor: 17\n"
            "              BackendMinor: 0\n              BackendBuild: 0\n              BackendQFE: 0\n"
            "              Version: 'FH2 PDB'\n")
    at = 4 + 16 + 36  # signature, S_OBJNAME 'game', S_COMPILE3 'FH2 PDB' (each 4-aligned)
    for begin, end, _ in sorted(pdata):
        i = sec_of(begin)
        nm = names[begin]
        size = -(-(4 + 35 + len(nm.encode()) + 1) // 4) * 4
        y.write(f"          - Kind: S_GPROC32\n            ProcSym:\n              PtrParent: 0\n"
                f"              PtrEnd: {at + size}\n              PtrNext: 0\n              CodeSize: {end - begin}\n"
                f"              DbgStart: 0\n              DbgEnd: 0\n              FunctionType: {sig_type.get(begin, 4097)}\n"
                f"              Offset: {begin - sections[i][1]}\n              Segment: {i + 1}\n"
                f"              Flags: [ ]\n              DisplayName: '{nm.replace(chr(39), chr(39) * 2)}'\n"
                "          - Kind: S_END\n            ScopeEndSym: {}\n")
        at += size + 4
    for typ, nm in udts:  # the types by name, then the data whose type is known
        y.write(f"          - Kind: S_UDT\n            UDTSym:\n              Type: {typ}\n"
                f"              UDTName: {q(nm)}\n")
    for rva, typ in sorted(typed):
        i = sec_of(rva)
        y.write(f"          - Kind: S_GDATA32\n            DataSym:\n              Type: {typ}\n"
                f"              Offset: {rva - sections[i][1]}\n              Segment: {i + 1}\n"
                f"              DisplayName: {q(names.get(rva, f'data_{BASE + rva:X}'))}\n")
    y.write("PublicsStream:\n  Records:\n")
    for rva in sorted(names):
        i = sec_of(rva)
        flags = "[ Function ]" if is_code(rva) else "[ ]"
        nm = names[rva].replace("'", "''")
        y.write(f"    - Kind: S_PUB32\n      PublicSym32:\n        Flags: {flags}\n"
                f"        Offset: {rva - sections[i][1]}\n        Segment: {i + 1}\n        Name: '{nm}'\n")
raw = os.path.join(OUT, "raw.pdb")
subprocess.run([PDBUTIL, "yaml2pdb", "-pdb=" + raw, yml], check=True)


# MSF container: read every stream, change the DBI stream, add one, write it all back out.
m = open(raw, "rb").read()
bs, _, nblocks, dirbytes, _, mapaddr = struct.unpack_from("<6I", m, 32)
blk = lambda i: m[i * bs:(i + 1) * bs]
dirblocks = struct.unpack_from(f"<{-(-dirbytes // bs)}I", m, mapaddr * bs)
directory = b"".join(blk(i) for i in dirblocks)[:dirbytes]
ns = struct.unpack_from("<I", directory)[0]
sizes = struct.unpack_from(f"<{ns}I", directory, 4)
streams, p = [], 4 + 4 * ns
for sz in sizes:
    n = 0 if sz == 0xFFFFFFFF else -(-sz // bs)
    ids = struct.unpack_from(f"<{n}I", directory, p)
    p += 4 * n
    streams.append(None if sz == 0xFFFFFFFF else b"".join(blk(i) for i in ids)[:sz])

dbi = streams[3]
hdr = bytearray(dbi[:64])
# substream sizes: module info, section contributions, section map, file info, type server map,
# (MFC index), optional debug header, EC; the data runs in that order with EC before the debug header
modi, secc, smap, filei, tsm, _, optsize, ecsize = struct.unpack_from("<8i", hdr, 24)
p = 64
parts = []
for sz in (modi, secc, smap, filei, tsm, ecsize):
    parts.append(dbi[p:p + sz]); p += sz
opt = bytearray(dbi[p:p + optsize] or b"\xff\xff" * 11)
opt += b"\xff\xff" * (11 - len(opt) // 2)
struct.pack_into("<H", opt, 5 * 2, len(streams))  # 5 = section headers, in a new stream
secmap = struct.pack("<HH", nsec + 1, nsec + 1)
for i, s in enumerate(sections):
    ch = s[5]
    fl = 0x108 | (1 if ch & 0x40000000 else 0) | (2 if ch & 0x80000000 else 0) | (4 if ch & 0x20000000 else 0)
    secmap += struct.pack("<6H2I", fl, 0, 0, i + 1, 0xFFFF, 0xFFFF, 0, s[2])
secmap += struct.pack("<6H2I", 0x208, 0, 0, nsec + 1, 0xFFFF, 0xFFFF, 0, 0xFFFFFFFF)
parts[2] = secmap
struct.pack_into("<i", hdr, 32, len(secmap))
# section contributions: each code section belongs to module 0, which holds the procedures; without
# them debuggers can't tell which module covers an address and fall back to the public names
secc = struct.pack("<I", 0xEFFE0000 + 19970605)  # version 6.0
for i, s in enumerate(sections):
    if s[5] & 0x20000000:
        secc += struct.pack("<HHiiIHHII", i + 1, 0, 0, s[2], s[5], 0, 0, 0, 0)
parts[1] = secc
struct.pack_into("<i", hdr, 28, len(secc))
struct.pack_into("<i", hdr, 48, len(opt))
streams[3] = bytes(hdr) + b"".join(parts) + bytes(opt)
streams.append(sec_raw)

out = bytearray()
nxt = [3]  # block 0 superblock, 1 and 2 the free block maps (again at 1 and 2 of every 4096)


def alloc():
    b = nxt[0]
    while b % bs in (1, 2):
        b += 1
    nxt[0] = b + 1
    return b


mapblk = alloc()  # the directory's block list goes up front, as LLVM and MSVC place it
blocks = {}
lists = []
for s in streams:
    ids = []
    for k in range(0, len(s or b""), bs):
        b = alloc(); blocks[b] = s[k:k + bs]; ids.append(b)
    lists.append(ids)
dirdata = struct.pack("<I", len(streams)) + b"".join(
    struct.pack("<I", 0xFFFFFFFF if s is None else len(s)) for s in streams) + b"".join(
    struct.pack(f"<{len(l)}I", *l) for l in lists)
dirids = []
for k in range(0, len(dirdata), bs):
    b = alloc(); blocks[b] = dirdata[k:k + bs]; dirids.append(b)
blocks[mapblk] = struct.pack(f"<{len(dirids)}I", *dirids)
total = nxt[0]
if total % bs in (1, 2):  # the file must hold this interval's free block maps too
    total = total - total % bs + 3
# free block maps: a bit per block, 1 = free, laid end to end over block 2 of each interval;
# every unused bit and the other map stay 0xFF, or msdia refuses the file
fpm = bytearray(b"\xff" * (-(-total // bs) * bs))
for b in range(total):
    fpm[b // 8] &= ~(1 << (b % 8)) & 0xFF
for k in range(-(-total // bs)):
    blocks[k * bs + 1] = b"\xff" * bs
    blocks[k * bs + 2] = bytes(fpm[k * bs:(k + 1) * bs])
blocks[0] = m[:32] + struct.pack("<6I", bs, 2, total, len(dirdata), 0, mapblk)
pdb = bytearray(total * bs)
for b, data in blocks.items():
    pdb[b * bs:b * bs + len(data)] = data
dst = os.path.join(OUT, pdbname)
open(dst, "wb").write(pdb)
os.remove(raw)
os.remove(yml) if not os.environ.get("KEEPYAML") else None
print(f"wrote {dst} ({len(pdb) / 1e6:.1f} MB), GUID {guid} age {age}")
