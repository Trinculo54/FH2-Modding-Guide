"""Find names by reading the game's code, for gen.py. Writes these lists next to this script:

names-reflect.txt   The game has its own reflection system (namespace RTTI). Every class that takes part
                    registers its methods and properties by name, with a pointer to the code, so those names
                    are the game's own: Class::Method, Class::get_Property and Class::set_Property.
slots-reflect.txt   Reflected methods that are virtual are registered through a small thunk that calls a
                    vtable slot. Those give "slot N of this class is called Name", which gen.py carries to
                    every class in the hierarchy.
slots-code.txt      The same kind of fact from the classes that queue calls for the render and audio threads,
                    whose names spell out the interface and method they call.
names-code.txt      Constructors and destructors, told by the vtables they store into the object and in which
                    order; the import and virtual-call thunks; and sub_<address> for functions that have no
                    unwind data (so no .pdata entry) but that code calls or takes the address of.

Usage: python derive.py <path to forza_durango_release_final.exe>
Needs the capstone disassembler (pip install capstone) and Windows' dbghelp.dll. Takes a few minutes.
"""
import bisect, collections, ctypes, os, re, struct, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.exit(__doc__)
try:
    import capstone
except ImportError:
    sys.exit("capstone not found: pip install capstone")
BASE = 0x140000000
t0 = time.time()
d = open(sys.argv[1], "rb").read()
u16 = lambda o: struct.unpack_from("<H", d, o)[0]
u32 = lambda o: struct.unpack_from("<I", d, o)[0]
i32 = lambda o: struct.unpack_from("<i", d, o)[0]
u64 = lambda o: struct.unpack_from("<Q", d, o)[0]

# ---- PE headers, .pdata and RTTI: the same reading as gen.py ------------------------------------
pe = u32(0x3C)
opt = pe + 24
assert u16(opt) == 0x20B and u64(opt + 24) == BASE, "not the 64-bit exe this was written for"
dirs = [(u32(opt + 112 + 8 * i), u32(opt + 116 + 8 * i)) for i in range(16)]
sections = []  # (name, va, vsize, rawptr, rawsize)
for i in range(u16(pe + 6)):
    o = opt + u16(pe + 20) + 40 * i
    sections.append((d[o:o + 8].rstrip(b"\0").decode(), u32(o + 12), u32(o + 8), u32(o + 20), u32(o + 16)))


def off(rva):  # file offset of an RVA, or None if it has no file bytes
    for s in sections:
        if s[1] <= rva < s[1] + max(s[2], s[4]):
            return s[3] + rva - s[1] if rva - s[1] < s[4] else None
    return None


def cstr(rva):
    o = off(rva)
    return d[o:d.index(b"\0", o)].decode("latin-1")


text = sections[0]
assert text[0] == ".text"
is_code = lambda rva: text[1] <= rva < text[1] + text[2]
pdata = sorted(struct.unpack_from("<3I", d, off(dirs[3][0]) + 12 * k) for k in range(dirs[3][1] // 12))


def owner(begin, unwind):  # follow chained unwind info from a split-off chunk to its function
    for _ in range(32):
        if unwind & 1:
            begin, _, unwind = struct.unpack_from("<3I", d, off(unwind & ~1))
            continue
        o = off(unwind)
        if o is None or not d[o] >> 3 & 4:
            return begin
        n = d[o + 2]
        begin, _, unwind = struct.unpack_from("<3I", d, o + 4 + 2 * (n + (n & 1)))
    return begin


owner_of = {b: owner(b, u) for b, _, u in pdata}
starts = [b for b, _, _ in pdata]
ends = {b: e for b, e, _ in pdata}


def in_pdata(rva):
    k = bisect.bisect_right(starts, rva) - 1
    return k >= 0 and rva < pdata[k][1]


dbghelp = ctypes.WinDLL("dbghelp")
_und = {}


def cls_name(td):  # ".?AVFoo@Bar@@" -> "Bar::Foo"
    if td not in _und:
        buf = ctypes.create_string_buffer(8192)
        n = dbghelp.UnDecorateSymbolName(f"??_7{td[4:]}6B@".encode(), buf, 8192, 0)
        _und[td] = (buf.value.decode("latin-1") if n else td).removeprefix("const ").removesuffix("::`vftable'")
    return _und[td]


rdata = [s for s in sections if s[0] == ".rdata"][0]
r0, r1 = rdata[3], rdata[3] + rdata[4]
cols = {}  # COL rva -> (class TypeDescriptor name, offset, ClassHierarchyDescriptor rva)
for p in range(r0 - r0 % 4, r1 - 24, 4):
    if u32(p) == 1:
        rva = p - rdata[3] + rdata[1]
        if u32(p + 20) == rva and off(u32(p + 12)) is not None:
            cols[rva] = (cstr(u32(p + 12) + 16), u32(p + 4), u32(p + 16))
col_vas = {BASE + c: c for c in cols}
_chd = {}


def bases_of(chd):  # the class itself first, then every base: (TypeDescriptor name, mdisp, pdisp)
    if chd not in _chd:
        o = off(chd)
        n, arr = u32(o + 8), u32(o + 12)
        lst = []
        for k in range(n):
            b = off(u32(off(arr) + 4 * k))
            lst.append((cstr(u32(b) + 16), i32(b + 8), i32(b + 12)))
        _chd[chd] = lst
    return _chd[chd]


vts = {}  # vtable rva -> (class TypeDescriptor name, offset in the object, slots)
bases = {}  # class -> its base classes
base_at = {}  # class -> [(the class or a non-virtual base, its offset in the object)]
for vs in (s for s in sections if s[0] in (".rdata", ".data")):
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
            td, offset, chd = cols[c]
            vts[p + 8 - vs[3] + vs[1]] = (td, offset, slots)
            bases[td] = {b[0] for b in bases_of(chd)[1:]}
            base_at[td] = [(b[0], b[1]) for b in bases_of(chd) if b[2] == -1]
virtual = {f for _, _, slots in vts.values() for f in slots}
print(f"{len(vts)} vtables, {len(bases)} classes, {len(pdata)} .pdata ranges")

# ---- one pass over all code: direct calls, jumps out of a function, and lea reg,[rip+x] -----------
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
RIP = re.compile(r"\[rip ([+-]) (0x[0-9a-f]+)\]")
calls, leas, jmps = [], [], []  # (at, target, function[, register]), in address order
for b, e, _ in pdata:
    f, o = owner_of[b], off(b)
    for addr, size, mn, ops in md.disasm_lite(d[o:o + e - b], BASE + b):
        if mn == "call" or mn == "jmp":
            if ops[:2] == "0x":
                t = int(ops, 16) - BASE
                if mn == "call":
                    calls.append((addr - BASE, t, f))
                elif not b <= t < e:
                    jmps.append((addr - BASE, t, f))
        elif mn == "lea" and "rip" in ops:
            m = RIP.search(ops)
            if m:
                t = addr + size + (int(m.group(2), 16) if m.group(1) == "+" else -int(m.group(2), 16)) - BASE
                leas.append((addr - BASE, t, f, ops[:ops.index(",")]))
print(f"{len(calls)} calls, {len(leas)} address loads, {time.time() - t0:.0f}s")
call_at = [c[0] for c in calls]
lea_at = [l[0] for l in leas]
callers = collections.defaultdict(list)  # target -> [(at, function)]
for at, t, f in calls:
    callers[t].append((at, f))
loads = collections.defaultdict(list)  # function -> the vtables whose address it loads
for at, t, f, _ in leas:
    if t in vts:
        loads[f].append(t)

# ---- reflection ---------------------------------------------------------------------------------
# A registration function calls a helper once per member: the name in rdx, and the code as a pointer to
# member function it builds on the stack (methods) or in r9 and on the stack (a property's getter and setter).
# The helper builds an RTTI::Private::MethodImpl<Ret,class C,...> or SimplePropertyImpl<Accessor<class C,T>>,
# so its vtable says which class the member belongs to.
_ASCII = re.compile(rb"[\x20-\x7e]{2,200}\0")


def ascii_at(rva):
    o = off(rva)
    m = _ASCII.match(d, o) if o is not None else None
    return m.group()[:-1].decode() if m else None


def targs(cls):  # top-level template arguments of "Name<a,b<c,d>,e>"
    out, depth, cur = [], 0, ""
    for ch in cls[cls.index("<") + 1:cls.rindex(">")]:
        depth += {"<": 1, ">": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()]


strip_kw = lambda t: re.sub(r"^(class|struct|enum|union) ", "", t)


def window(at, f, span=0x58):
    """The strings and code addresses loaded just before the call at `at`, since the call before it."""
    k = bisect.bisect_left(call_at, at) - 1
    lo = max(f, at - span)
    if k >= 0 and calls[k][2] == f:
        lo = max(lo, calls[k][0] + 5)
    strs, code = [], []
    for la, t, _, reg in leas[bisect.bisect_left(lea_at, lo):bisect.bisect_left(lea_at, at)]:
        if is_code(t):
            code.append((reg, t))
        else:
            s = ascii_at(t)
            if s:
                strs.append((reg, s))
    return strs, code


def sites(prefix, maxdepth=3):
    """(function, vtable class, strings, code) for each call that registers a member of the kind `prefix`."""
    level = {f: cls_name(vts[v][0]) for f, vs in loads.items() for v in vs if cls_name(vts[v][0]).startswith(prefix)}
    seen = set(level)
    for _ in range(maxdepth + 1):
        nxt = {}
        for h, c in level.items():
            for at, f in callers.get(h, []):
                if f in seen:
                    continue
                strs, code = window(at, f)
                if any(r == "rdx" for r, _ in strs):
                    yield f, c, strs, code, h
                else:
                    nxt[f] = c  # a wrapper around the helper: look at its callers instead
        seen |= set(nxt)
        level = nxt


def vcall_slot(f):  # mov rax,[rcx]; jmp [rax+N]: the thunk a pointer to a virtual member function points at
    b = d[off(f):off(f) + 10]
    if b[:4] != b"\x48\x8b\x01\xff":
        return None
    if b[4] == 0x20:
        return 0
    if b[4] == 0x60:
        return b[5] // 8
    if b[4] == 0xA0:
        return struct.unpack_from("<I", b, 5)[0] // 8
    return None


members = collections.defaultdict(set)  # function -> {(class, name, note)}
slot_names = set()  # (class, slot, name)
reg_class = collections.defaultdict(collections.Counter)
for f, c, strs, code, _ in sites("RTTI::Private::MethodImpl<"):
    a = targs(c)
    cls, name = strip_kw(a[1]), [s for r, s in strs if r == "rdx"][-1]
    if not code or not a[1].startswith(("class ", "struct ")):  # a free function: no class to name it by
        continue
    fn = code[-1][1]
    reg_class[f][cls] += 1
    slot = vcall_slot(fn)
    if slot is not None:
        slot_names.add((cls, slot, name))
    else:
        members[fn].add((cls, name, "method"))
# Which of a property's two functions reads and which writes depends on the kind of helper (some take lambdas,
# some pointers to member functions), told apart here by the registers the two addresses are loaded into.
# Each kind's argument order is learnt from the accessors simple enough
# to tell at a glance: "mov eax,[rdx+N]; ret" reads, "mov [rdx+N],r8d; ret" writes.
READS = re.compile(r"^(mov|movzx|movsx|movsxd|vmovss|vmovsd|vmovups|vmovaps|vmovdqu|lea) \w+, (\w+ ptr )?\[r[cd]x( [+-] \w+)?\]$")
WRITES = re.compile(r"^(mov|vmovss|vmovsd|vmovups|vmovaps|vmovdqu) (\w+ ptr )?\[r[cd]x( [+-] \w+)?\], \w+$")


def shape(f):
    ins = [f"{mn} {ops}".strip() for _, _, mn, ops in md.disasm_lite(d[off(f):off(f) + 24], BASE + f)][:2]
    if len(ins) == 2 and ins[1] == "ret":
        return "get" if READS.match(ins[0]) else "set" if WRITES.match(ins[0]) else None
    return None


props = []  # (class, name, type, {register: function})
votes = collections.defaultdict(collections.Counter)  # (registers used, register) -> get/set
for f, c, strs, code, h in sites("RTTI::Private::SimplePropertyImpl<"):
    a = targs(c)[0]
    a = targs(a) if "<" in a else [a]
    cls, ptype = strip_kw(a[0]), strip_kw(a[1]) if len(a) > 1 else "?"
    name = [s for r, s in strs if r == "rdx"][-1]
    reg_class[f][cls] += 1
    roles = {}
    for r, t in code:  # the last address loaded into each register, in order
        roles[r] = t
    props.append((cls, name, ptype, roles))
    for r, t in roles.items():
        k = shape(t)
        if k:
            votes[(tuple(sorted(roles)), r)][k] += 1
n_role = collections.Counter()
for cls, name, ptype, roles in props:
    for r, t in roles.items():
        v = votes[(tuple(sorted(roles)), r)]
        if sum(v.values()) >= 20 and max(v.values()) >= 0.98 * sum(v.values()) and len(roles) <= 2:
            members[t].add((cls, max(v, key=v.get) + "_" + name, ptype))
            n_role[max(v, key=v.get)] += 1
        else:
            n_role["unclear"] += 1
print("property accessors:", dict(n_role), "; argument orders seen:",
      {f"{'+'.join(k)}: {r}": dict(v) for (k, r), v in sorted(votes.items())})
# RTTI::Private::CConstructor0<C>'s second virtual function is "new C": operator new(sizeof C), then C::C
OPERATOR_NEW = 0x3229C0  # names.txt: operator_new
sizes, refl_ctor = {}, {}
for v, (td, _, slots) in vts.items():
    c = cls_name(td)
    if c.startswith("RTTI::Private::CConstructor0<") and len(slots) == 2 and slots[1] in ends:
        f = slots[1]
        cs = calls[bisect.bisect_left(call_at, f):bisect.bisect_left(call_at, ends[f])]
        for i, (at, t, _) in enumerate(cs):
            if t == OPERATOR_NEW:
                o = off(at)
                if d[o - 5] == 0xB9:  # mov ecx, size
                    sizes[strip_kw(targs(c)[0])] = u32(o - 4)
                if i + 1 < len(cs) and cs[i + 1][0] - at <= 0x10 and d[o + 5:o + 8] == b"\x48\x85\xc0":
                    refl_ctor[cs[i + 1][1]] = strip_kw(targs(c)[0])  # test rax,rax; je; mov rcx,rax; call
                break
print(f"reflection: {len(members)} functions, {len(slot_names)} virtual slots, {len(sizes)} class sizes, "
      f"{len(refl_ctor)} constructors, {len(reg_class)} registration functions")

# ---- constructors and destructors ---------------------------------------------------------------
# For each function that loads a vtable's address: does it store it through its own `this` (rcx on entry),
# at which offset, and does it return this? Follows copies of this through registers and the stack.
GPR = {}
for fam in (("rax", "eax", "ax", "al"), ("rcx", "ecx", "cx", "cl"), ("rdx", "edx", "dx", "dl"), ("rbx", "ebx", "bx", "bl"),
            ("rsp", "esp", "sp", "spl"), ("rbp", "ebp", "bp", "bpl"), ("rsi", "esi", "si", "sil"), ("rdi", "edi", "di", "dil")):
    for n in fam:
        GPR[n] = fam[0]
for i in range(8, 16):
    for suf in ("", "d", "w", "b"):
        GPR[f"r{i}{suf}"] = f"r{i}"
VOLATILE = ("rax", "rcx", "rdx", "r8", "r9", "r10", "r11")
MEM = re.compile(r"^(?:qword ptr )?\[(\w+)(?: ([+-]) (0x[0-9a-f]+|\d+))?\]$")
NOWRITE = {"cmp", "push", "nop", "int3", "bt", "ucomiss", "comiss", "vucomiss", "vcomiss"}


def mem(op):  # "[reg + N]" -> (reg, N), else None
    m = MEM.match(op)
    if not m:
        return None
    n = int(m.group(3) or "0", 0)
    return m.group(1), -n if m.group(2) == "-" else n


facts = {}  # function -> (stores [(offset in *this, vtable)], returns this, tests the delete flag)
for f in sorted(loads):
    if f not in ends:
        continue
    this, flag = {"rcx": 0}, {"rdx"}  # this: register -> how far past this it points; flag: a deleting
    flag_test = ret_this = False      # destructor tests bit 0 of its second argument
    delta, saved, vt, stores = 0, {}, {}, []  # delta: how far rsp has moved down; saved: stack slots holding this
    o = off(f)
    for addr, size, mn, ops in md.disasm_lite(d[o:o + ends[f] - f], BASE + f):
        if mn == "ret":
            ret_this |= this.get("rax") == 0
            continue
        if mn == "call":
            for r in VOLATILE:
                this.pop(r, None)
                vt.pop(r, None)
            continue
        if mn in ("test", "and"):
            a0, _, a1 = ops.partition(", ")
            if a1 in ("1", "0x1") and GPR.get(a0) in flag:
                flag_test = True
            if mn == "test":
                continue
        if mn == "push":
            delta += 8
            continue
        dst, _, src = ops.partition(", ")
        if mn in ("add", "sub") and src[:1].isdigit():
            n = int(src, 0) if mn == "add" else -int(src, 0)
            if dst == "rsp":
                delta -= n
            elif dst in this:
                this[dst] += n
            else:
                vt.pop(GPR.get(dst), None)
            continue
        if mn[0] == "j" or mn in NOWRITE:
            continue
        if mn == "lea":
            r = GPR.get(dst)
            m = RIP.search(ops)
            sm = mem(src)
            this.pop(r, None)
            vt.pop(r, None)
            if m:
                t = addr + size + (int(m.group(2), 16) if m.group(1) == "+" else -int(m.group(2), 16)) - BASE
                if t in vts:
                    vt[r] = t
            elif sm and sm[0] in this and dst == r:
                this[r] = this[sm[0]] + sm[1]
            continue
        if mn == "mov":
            dm, r = mem(dst) if dst.startswith("qword") else None, GPR.get(src)
            if dm:
                base, disp = dm
                if r in vt and base in this:
                    stores.append((this[base] + disp, vt[r]))
                if base == "rsp":
                    if r in this and src == r:
                        saved[disp - delta] = this[r]
                    else:
                        saved.pop(disp - delta, None)
                continue
            rd = GPR.get(dst)
            if rd:
                now = this.get(r) if src == r else None  # a full 64-bit copy of this
                sm = mem(src) if src.startswith("qword") else None
                if sm and sm[0] == "rsp" and sm[1] - delta in saved:
                    now = saved[sm[1] - delta]
                was_flag = r in flag
                was_vt = vt.get(r) if src == r else None
                this.pop(rd, None)
                vt.pop(rd, None)
                flag.discard(rd)
                if now is not None and dst == rd:
                    this[rd] = now
                if was_flag:
                    flag.add(rd)
                if was_vt:
                    vt[rd] = was_vt
                continue
        r = GPR.get(dst.split(" ")[0]) if dst else None  # anything else that names a register first writes it
        if r:
            this.pop(r, None)
            vt.pop(r, None)
    if stores:
        facts[f] = (stores, ret_this, flag_test)

kind = {}  # function -> ("ctor" | "dtor" | "dtor?" | "sdd", class)
for f, (stores, ret_this, flag_test) in facts.items():
    # a vtable stored at offset 0 through this says what *this is; bases and members built in line store
    # theirs further in. Constructors go base first and return this; destructors start with their own class.
    prim = [vts[v][0] for disp, v in stores if disp == 0 and vts[v][1] == 0]
    if not prim:
        continue
    first, last = prim[0], prim[-1]
    up = all(t == last or t in bases[last] for t in prim)
    down = all(t == first or t in bases[first] for t in prim)
    if f in virtual:
        if flag_test and down:
            kind[f] = ("sdd", first)
    elif flag_test:
        pass
    elif first != last:
        if up and ret_this:
            kind[f] = ("ctor", last)
        elif down and not ret_this:
            kind[f] = ("dtor", first)
    else:
        kind[f] = ("ctor", last) if ret_this else ("dtor?", first)
# ---- destructors --------------------------------------------------------------------------------
# MSVC's scalar deleting destructor, the virtual function "delete this" goes through, has the shape
#   [call Class::~Class] / test <flag>,1 / je L / [mov edx,size] mov rcx,this / call free / L: mov rax,this
TEST1_JE = re.compile(rb"(?:\xF6[\xC0-\xC3]|\x40\xF6[\xC4-\xC7]|\x41\xF6[\xC0-\xC7])\x01\x74(.)", re.S)


def deleting(f):
    """For a scalar deleting destructor at f: (the destructor it calls first or 0, what it frees with); else None."""
    o = off(f)
    m = TEST1_JE.search(d, o, o + 0x80)
    if not m:
        return None
    t = m.end() + struct.unpack("b", m.group(1))[0]  # the je's target
    if not (0 < t - m.end() <= 0x20 and d[t] in (0x48, 0x49) and d[t + 1] == 0x8B and d[t + 2] & 0xF8 == 0xC0
            and b"\xE8" in d[m.end():t]):
        return None
    free = f + t - o + i32(t - 4) if d[t - 5] == 0xE8 else None
    c = m.start() - 5
    tgt = f + c - o + 5 + i32(c + 1) if c >= o and d[c] == 0xE8 else 0
    return (tgt if tgt and is_code(tgt) else 0), free


occ = collections.defaultdict(list)  # function -> [(slot count, class name, slot, class, offset in the object)]
for td, offset, slots in vts.values():
    for k, f in enumerate(slots):
        occ[f].append((len(slots), cls_name(td), k, td, offset))
shape = {f: deleting(f) for f in occ}
frees = collections.Counter(r[1] for f, r in shape.items() if r and any(u[2] == 0 for u in occ[f]))
frees = {t for t, n in frees.items() if t is not None and n >= 20}  # what slot 0's deleting destructors free with
sdd = {}  # deleting destructor -> the destructor it calls (0: none, it is built in)
for f, uses in occ.items():
    if len({u[2] for u in uses}) != 1:
        continue  # in different slots of different classes: a folded stub
    r = shape[f]
    if r and (uses[0][2] == 0 or r[1] in frees):  # in other slots, only when it frees the way slot 0's do
        sdd[f] = r[0]
    elif kind.get(f, ("",))[0] == "sdd":
        sdd[f] = 0


def first_store(f):  # the class whose vtable f stores first at offset 0 of this, if the rest are its bases
    prim = [vts[v][0] for disp, v in facts[f][0] if disp == 0 and vts[v][1] == 0] if f in facts else []
    return prim[0] if prim and all(t == prim[0] or t in bases[prim[0]] for t in prim) else None


# a one-class function that does not return this is a destructor only if destructors, and no constructors, call it
ctors = {f for f, k in kind.items() if k[0] == "ctor"}
dtors = {f for f, k in kind.items() if k[0] == "dtor"} | set(sdd) | {t for t in sdd.values() if t}
changed = True
while changed:  # a destructor found this way vouches for the ones it calls in turn
    changed = False
    for f, (k, td) in kind.items():
        if k == "dtor?":
            cs = {c for _, c in callers.get(f, [])}
            if cs & dtors and not cs & ctors:
                kind[f] = ("dtor", td)
                dtors.add(f)
                changed = True
# Whose destructor is it? Best: the class whose deleting destructor calls it. A destructor may leave out the
# store of its own vtable, so the first vtable it stores can be a base's; and a class has only one destructor,
# so when several functions look like a class's destructor, only one backed by its deleting destructor is kept.
by_sdd = collections.defaultdict(set)  # destructor -> classes whose deleting destructor calls it
wrapped = collections.defaultdict(lambda: True)  # ... and those deleting destructors do nothing else
for f, t in sdd.items():
    if t:
        by_sdd[t] |= {u[3] for u in occ[f]}
        wrapped[t] &= f not in facts
claims = collections.Counter()
for t in set(by_sdd) | {f for f, k in kind.items() if k[0] == "dtor"}:
    claims[first_store(t) or (kind[t][1] if t in kind else None)] += 1
found = collections.defaultdict(list)  # class -> [(rank, function, why)]
for t, xs in by_sdd.items():
    st = first_store(t)
    if st in xs:
        found[st].append((0, t, "called by its deleting destructor, stores its vtable"))
    elif len(xs) == 1 and wrapped[t] and (st is None or (st in bases[min(xs)] and claims[st] > 1)):
        found[min(xs)].append((1, t, "all its deleting destructor calls"))
    elif st is not None and all(st in bases[x] for x in xs):
        found[st].append((2, t, "stores its vtable, called by deleting destructors of derived classes"))
for f, (k, td) in kind.items():
    if k == "dtor" and f not in by_sdd and f not in virtual:
        found[td].append((3, f, "stores its vtable, called by destructors"))
dtor_of = {}  # function -> (class, why)
for td, lst in found.items():
    lst.sort()
    if len(lst) == 1 or lst[0][0] < lst[1][0]:
        dtor_of[lst[0][1]] = (td, lst[0][2])
kind = {f: k for f, k in kind.items() if k[0] == "ctor"}
agree = sum(1 for f, c in refl_ctor.items() if f in kind and cls_name(kind[f][1]) == c)
print(f"constructors {len(kind)}, destructors {len(dtor_of)}, deleting destructors {len(sdd)}; of the "
      f"{len(refl_ctor)} constructors the reflection code calls, {agree} were found this way with the same class; "
      f"{time.time() - t0:.0f}s")


def last_part(cls):  # "A::B<C::D>" -> "B<C::D>"
    depth = 0
    for i in range(len(cls) - 1, 0, -1):
        depth += {">": 1, "<": -1}.get(cls[i], 0)
        if depth == 0 and cls[i - 1:i + 1] == "::":
            return cls[i + 1:]
    return cls


# ---- deferred calls -------------------------------------------------------------------------------
# Calls into the render and audio threads are queued. XDeferred::Method packs its arguments into an object of
# class XDeferred::CParams<n><Interface><Method> and queues it with a small function that later, on the other
# thread, calls the real object's virtual Method: "mov rax,[rcx]; ...; jmp [rax+N]". N gives Interface's vtable
# slot for Method. XDeferred implements the same interface, so its own Method must sit in that slot too:
# where it does not, nothing is taken.
PARAMS = re.compile(r"^(.*)::CParams\d+(\w+)$")
by_last = collections.defaultdict(set)  # "IFoo" -> every class or base class called that, with its namespace
for td in set(bases) | {b for bs in bases.values() for b in bs}:
    by_last[cls_name(td).rsplit("::", 1)[-1]].add(cls_name(td))


def virtual_call(f):  # the slot that a function starting "mov rax,[rcx]" calls or jumps through, else None
    o = off(f)
    if d[o:o + 3] != b"\x48\x8b\x01":
        return None
    for k, (_, _, mn, ops) in enumerate(md.disasm_lite(d[o + 3:o + 0x60], BASE + f + 3)):
        if mn in ("jmp", "call"):
            m = re.match(r"^qword ptr \[rax(?: \+ (0x[0-9a-f]+|\d+))?\]$", ops)
            return int(m.group(1) or "0", 0) // 8 if m else None
        if k > 12 or mn == "ret" or GPR.get(ops.split(",")[0]) == "rax":
            return None
    return None


code_in = collections.defaultdict(set)  # function -> the code addresses it loads
for at, t, f, _ in leas:
    if is_code(t):
        code_in[f].add(t)
deferred = collections.defaultdict(set)  # (interface, slot) -> {method}
runner = collections.defaultdict(set)  # the queued function -> {name}
proxy = {}
left_out = collections.Counter()
for f, vs in loads.items():
    for v in vs:
        m = PARAMS.match(cls_name(vts[v][0]))
        if not m or f == vts[v][2][0]:  # not a parameter class, or its deleting destructor
            continue
        owner_cls, rest = m.groups()
        fits = [c for last, cs in by_last.items() if rest.startswith(last) and rest[len(last):len(last) + 1].isupper()
                and len(cs) == 1 for c in cs]
        if not fits:
            left_out["no interface of that name"] += 1
            continue
        iface = max(fits, key=lambda c: len(c.rsplit("::", 1)[-1]))  # the longest interface name that fits
        method = rest[len(iface.rsplit("::", 1)[-1]):]
        # the function that queues the call: f itself, or f's callers when f is the parameter class's constructor
        for q in ({c for _, c in callers.get(f, [])} if kind.get(f) == ("ctor", vts[v][0]) else {f}):
            runs = {t: virtual_call(t) for t in code_in[q]}
            ran = {n for n in runs.values() if n is not None}
            # its own slot counts where it sits in the vtable the class has for that interface
            own = {u[2] for u in occ.get(q, []) if any(cls_name(bt) == iface and at == u[4] for bt, at in base_at[u[3]])}
            if len(ran | own) != 1 or (q in occ and not own):
                left_out["no slot found" if not ran | own else "slots disagree"] += 1
                continue
            n = (ran | own).pop()
            deferred[(iface, n)].add(method)
            for t, k in runs.items():
                if k == n:
                    runner[t].add(f"{owner_cls}::{method}`deferred call'")
            if q not in occ:
                proxy[q] = f"{owner_cls}::{method}"
left_out["two methods for one slot"] = sum(1 for v in deferred.values() if len(v) > 1)
deferred = {k: next(iter(v)) for k, v in deferred.items() if len(v) == 1}
print(f"deferred calls: {len(deferred)} interface slots named, {len(runner)} queued functions; left out: {dict(left_out)}")

# ---- the UI library's types ----------------------------------------------------------------------
# AVUI keeps an AVUI::Type object for each class, built at start-up by a small function:
#   AVUI::Type::Type(&object, "Class", the base class's type, ...), then atexit(a stub that destroys it).
ATEXIT = 0xF17D28  # names.txt: atexit
QUALIFIED = re.compile(r"^[A-Za-z_]\w*(::[A-Za-z_]\w*)*$")
to_atexit = sorted(at for at, t, _ in calls + jmps if t == ATEXIT)
type_sites = collections.defaultdict(list)  # function -> [(call, class name, type object)]
for ctor in [f for f, (_, td) in kind.items() if cls_name(td) == "AVUI::Type"]:
    for at, f in callers.get(ctor, []):
        k = bisect.bisect_left(call_at, at) - 1
        lo = max(f, at - 0x40, calls[k][0] + 5 if k >= 0 and calls[k][2] == f else 0)
        name = obj = None
        for _, t, _, reg in leas[bisect.bisect_left(lea_at, lo):bisect.bisect_left(lea_at, at)]:
            if reg == "rdx":
                name = ascii_at(t)
            elif reg == "rcx" and not is_code(t):
                obj = t
        if name and obj and QUALIFIED.match(name):
            type_sites[f].append((at, name, obj))
avui = {}  # rva -> (name, note)
claimed = collections.Counter(obj for lst in type_sites.values() for _, _, obj in lst)
for f, lst in type_sites.items():
    for at, name, obj in lst:
        if claimed[obj] > 1:
            continue
        avui[obj] = (f"{name}::`AVUI type'", "the AVUI::Type object of the class")
        j = bisect.bisect_left(to_atexit, at)
        if j < len(to_atexit) and to_atexit[j] - at <= 0x30:  # the stub handed to atexit right after
            stubs = [t for la, t, _, reg in leas[bisect.bisect_left(lea_at, at):bisect.bisect_left(lea_at, to_atexit[j])]
                     if reg == "rcx" and is_code(t)]
            if len(stubs) == 1:
                avui[stubs[0]] = (f"{name}::`AVUI type atexit destructor'", "handed to atexit after the type is built")
        if len(lst) == 1 and f in ends and ends[f] - f <= 0x80:
            avui[f] = (f"{name}::`AVUI type initializer'", "builds the class's AVUI::Type at start-up")
print(f"AVUI types: {sum(1 for v in avui.values() if v[0].endswith('type' + chr(39)))} type objects, {len(avui)} names")

# ---- FMOD Studio's command table ------------------------------------------------------------------
# One row per API call that can be recorded and replayed: its name, then two functions. The first reads the
# command back (it is from fmod_asynccommandparser.cpp); what the second does was not looked into.
COMMANDS = 0x2F792F0
p_ = off(COMMANDS)
while True:
    name, f1, f2 = (struct.unpack_from("<3Q", d, p_))
    text_ = ascii_at(name - BASE) if BASE < name < BASE + 0x3A18000 else None
    if not text_ or not is_code(f1 - BASE) or not is_code(f2 - BASE) or "::" not in text_:
        break
    avui.setdefault(f1 - BASE, (f"FMOD::Studio::{text_}`command parser'", "FMOD Studio command table, first function"))
    avui.setdefault(f2 - BASE, (f"FMOD::Studio::{text_}`command function 2'", "FMOD Studio command table, second function"))
    p_ += 24
print(f"FMOD Studio commands: {(p_ - off(COMMANDS)) // 24}")

# ---- thunks and functions without unwind data ----------------------------------------------------
imports = {}  # IAT slot rva -> function name
o = off(dirs[1][0])
while u32(o + 12):
    thunks, iat = u32(o) or u32(o + 16), u32(o + 16)
    k = 0
    while u64(off(thunks) + 8 * k):
        t = u64(off(thunks) + 8 * k)
        imports[iat + 8 * k] = f"{cstr(u32(o + 12))}!#{t & 0xFFFF}" if t >> 63 else cstr((t & 0x7FFFFFFF) + 2)
        k += 1
    o += 20
targets = {t for _, t, _ in calls} | {t for _, t, _ in jmps} | {t for _, t, _, _ in leas if is_code(t)}
code_names = {}  # rva -> (name, note)
leaf = []  # called or pointed at, outside every .pdata range
for t in sorted(targets):
    if not is_code(t):
        continue
    o = off(t)
    if d[o:o + 2] == b"\xff\x25" and t + 6 + i32(o + 2) in imports:  # jmp [__imp_X]
        code_names[t] = (imports[t + 6 + i32(o + 2)], "import thunk")
    elif d[o:o + 3] == b"\x48\xff\x25" and t + 7 + i32(o + 3) in imports:  # the same with a REX.W prefix
        code_names[t] = (imports[t + 7 + i32(o + 3)], "import thunk")
    elif vcall_slot(t) is not None:
        code_names[t] = (f"`vcall'{{{vcall_slot(t) * 8}}}", f"calls virtual function {vcall_slot(t)}")
    elif not in_pdata(t) and t not in virtual:
        leaf.append(t)
for m in re.finditer(rb"\xff\x25", d[text[3]:text[3] + text[4]]):  # import thunks nothing calls directly
    t = text[1] + m.start()
    if not in_pdata(t) and t + 6 + i32(text[3] + m.start() + 2) in imports:
        start = t - 1 if d[text[3] + m.start() - 1] == 0x48 else t  # a REX.W prefix is the thunk's first byte
        if start % 16 == 0 or d[off(start) - 1] == 0xCC:  # a function's start, not the tail call that ends one
            code_names.setdefault(start, (imports[t + 6 + i32(text[3] + m.start() + 2)], "import thunk"))
for t, v in avui.items():
    code_names[t] = v
for t, ns in runner.items():
    if len(ns) == 1 and t not in code_names:
        code_names[t] = (next(iter(ns)), "calls the virtual function on the other thread")
        if t in leaf:
            leaf.remove(t)
for f, n in proxy.items():
    code_names[f] = (n, "queues the call")
for f, (k, td) in kind.items():
    c = cls_name(td)
    code_names[f] = (f"{c}::{last_part(c)}", "constructor: stores its vtable last and returns this")
for f, (td, why) in dtor_of.items():
    c = cls_name(td)
    code_names[f] = (f"{c}::~{last_part(c)}", "destructor: " + why)
for f in sdd:
    uses = occ[f]
    code_names[f] = (f"{min(uses)[1]}::`scalar deleting destructor'" + (f"_x{len(uses)}" if len(uses) > 1 else ""),
                     f"virtual function {uses[0][2]}")
for f, c in refl_ctor.items():  # the reflection code's "new C" calls it: certain
    code_names[f] = (f"{c}::{last_part(c)}", "constructor: the reflection code's new calls it")

# ---- write ---------------------------------------------------------------------------------------
refl = {}
for f, ms in members.items():
    cls, name, note = min(ms)
    if len(ms) > 1:  # identical code the linker folded: one of its names, and how many share it
        refl[f] = (f"{cls}::{name}_x{len(ms)}", note)
    else:
        refl[f] = (f"{cls}::{name}", note)
for f, cc in reg_class.items():
    if len(cc) == 1 and f not in refl:
        refl[f] = (f"{next(iter(cc))}::`reflection registration'", f"registers {sum(cc.values())} members")


def write(fn, head, rows):
    with open(os.path.join(HERE, fn), "w", encoding="utf-8", newline="\n") as fo:
        fo.write(head)
        for line in rows:
            fo.write(line + "\n")


write("names-reflect.txt",
      "; Names the game's own reflection code registers, found by derive.py: <RVA> <name> ; <what it is>.\n"
      "; get_ and set_ are a property's accessors (the note is its type), _xN is code N members share.\n"
      "; Generated; edit names.txt instead.\n",
      [f"0x{f:07X} {n} ; {note}" for f, (n, note) in sorted(refl.items())])
write("slots-reflect.txt",
      "; Virtual functions the game's reflection code registers, found by derive.py: <slot> <Class>::<Name>.\n"
      "; Generated; edit slots.txt instead.\n",
      [f"{slot} {cls}::{name}" for cls, slot, name in sorted(slot_names)])
write("slots-code.txt",
      "; Virtual functions named by derive.py from the deferred-call classes (XDeferred::CParams<n><Interface>\n"
      "; <Method>): <slot> <Interface>::<Method>. Generated; edit slots.txt instead.\n",
      [f"{n} {iface}::{method}" for (iface, n), method in sorted(deferred.items())])
write("names-code.txt",
      "; Names found by derive.py from what the code does: <RVA> <name> ; <why>. Generated; edit names.txt instead.\n",
      [f"0x{f:07X} {n} ; {note}" for f, (n, note) in sorted(code_names.items())])
write("functions-found.txt",
      "; Functions without unwind data (so missing from .pdata) that code calls, jumps to or takes the address\n"
      "; of, found by derive.py: <RVA>. gen.py names them sub_<address>. Generated.\n",
      [f"0x{t:07X}" for t in leaf])
print(f"names-reflect.txt {len(refl)}, slots-reflect.txt {len(slot_names)}, names-code.txt {len(code_names)}, "
      f"functions-found.txt {len(leaf)}; {time.time() - t0:.0f}s")
