"""Find names and types for the game's data, for gen.py. Reads out/names.txt, which gen.py writes, so run
gen.py first, then this, then gen.py again. Writes these lists next to this script:

names-data.txt   Global variables, and the functions that destroy them at exit. A static initializer is the
                 start-up function that builds one global. Where its name is known (from the Xbox 360 build:
                 "dynamic initializer for 'X'"), the address it writes to is X, and the function it hands to
                 atexit is "dynamic atexit destructor for 'X'". Where it is not, the global is named after
                 the string its initializer builds it from (a registry path, a string id, an event name) and
                 its class: Registry::TValue<float>::`object 'AI/Traffic/Density''.
objects.txt      Globals whose class is known: a static initializer calls that class's constructor on the
                 address, or stores its vtable there.
sizes.txt        How large a class is: the size the game asks its allocator for just before it calls the
                 class's constructor on the memory.
members.txt      Objects inside a class: its constructor calls another class's constructor on this+N, or
                 stores another class's vtable there.

Usage: python data.py <path to forza_durango_release_final.exe>
Needs the capstone disassembler (pip install capstone).
"""
import collections, ctypes, os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.exit(__doc__)
sys.path.insert(0, os.path.join(HERE, "x360"))
try:
    import capstone
    from capstone import x86_const as X
except ImportError:
    sys.exit("capstone not found: pip install capstone")
import pc  # noqa: E402

BASE = pc.IMAGE_BASE
e = pc.Exe(sys.argv[1])
d = e.d
u32 = lambda o: struct.unpack_from("<I", d, o)[0]
u64 = lambda o: struct.unpack_from("<Q", d, o)[0]
names = {}
path = os.path.join(HERE, "out", "names.txt")
if not os.path.exists(path):
    sys.exit("out/names.txt not found: run gen.py first")
for line in open(path, encoding="utf-8"):
    rva, name = line.rstrip("\n").split(" ", 1)
    names[int(rva, 16)] = name
by_name = {}
for rva, name in names.items():
    by_name.setdefault(name, rva)
ATEXIT = by_name.get("atexit")

sec = {s[0]: s for s in e.secs}
data_s = sec[".data"]
in_data = lambda rva: data_s[1] <= rva < data_s[1] + data_s[2]
vt_td = {}  # vtable rva -> (class TypeDescriptor name, offset in the object)
for td, offset, vt, slots in e.vtables():
    vt_td[vt] = (td, offset)
pe = u32(0x3C)
opt = pe + 24
pdata_rva, pdata_size = u32(opt + 112 + 8 * 3), u32(opt + 116 + 8 * 3)
fn_end = {}
for k in range(pdata_size // 12):
    b, en, _ = struct.unpack_from("<3I", d, e.off(pdata_rva) + 12 * k)
    fn_end[b] = en

dbghelp = ctypes.WinDLL("dbghelp")


def td_name(td):  # ".?AVFoo@Bar@@" -> "Bar::Foo"
    buf = ctypes.create_string_buffer(8192)
    dbghelp.UnDecorateSymbolName(f"??_7{td[4:]}6B@".encode(), buf, 8192, 0)
    return buf.value.decode().removeprefix("const ").removesuffix("::`vftable'")


def literal(rva):  # the text of a string constant, if that is what is there
    o = e.off(rva)
    if o is None or e.is_code(rva):
        return None
    end = d.find(b"\0", o, o + 96)
    b = d[o:end]
    if end == -1 or len(b) < 3 or any(c < 0x20 or c > 0x7E or c in b"`'" for c in b):
        return None
    return b.decode()


GUESS = "?"
INIT = re.compile(r"^(?:(.*)::)?`dynamic initializer for '(.*)''(\?)?$")
CTOR = re.compile(r"^(?:.*::)?([^:]+)::\1$")  # "A::B::B"; a template's own name carries its arguments


def is_ctor(name):
    if not name or name.endswith(GUESS):
        return None
    cls, _, last = name.rpartition("::")
    if not cls:
        return None
    depth, own = 0, cls
    for i in range(len(cls) - 1, 0, -1):  # the class's own name: after the last :: outside <>
        depth += {">": 1, "<": -1}.get(cls[i], 0)
        if depth == 0 and cls[i - 1:i + 1] == "::":
            own = cls[i + 1:]
            break
    return cls if last == own or last == own.split("<")[0] else None


md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
md.detail = True
VOLATILE = (X.X86_REG_RAX, X.X86_REG_RCX, X.X86_REG_RDX, X.X86_REG_R8, X.X86_REG_R9, X.X86_REG_R10, X.X86_REG_R11)
FULL = {X.X86_REG_EAX: X.X86_REG_RAX, X.X86_REG_ECX: X.X86_REG_RCX, X.X86_REG_EDX: X.X86_REG_RDX}


def read_init(f):
    """What a static initializer does: the data it writes, the calls it makes with a data address in rcx,
    the vtables it stores, and what it hands to atexit."""
    end = fn_end.get(f, f + 0x400)
    o = e.off(f)
    reg = {}  # register -> rva it holds the address of
    stores, calls, vts, dtor, text = set(), [], {}, None, None
    for ins in md.disasm(d[o:o + end - f], f):
        ops = ins.operands
        if ins.id == X.X86_INS_LEA and ops[1].mem.base == X.X86_REG_RIP:
            reg[ops[0].reg] = ins.address + ins.size + ops[1].mem.disp
            continue
        if ins.id in (X.X86_INS_CALL, X.X86_INS_JMP) and ops[0].type == X.X86_OP_IMM:
            t = ops[0].imm
            if ins.id == X.X86_INS_JMP and f <= t < end:
                continue
            a = reg.get(X.X86_REG_RCX)
            if text is None and t != ATEXIT:  # the first string a call is given says what is being built
                for r in (X.X86_REG_RCX, X.X86_REG_RDX, X.X86_REG_R8):
                    lit = literal(reg[r]) if r in reg else None
                    if lit:
                        text = (t, lit)
                        break
            if t == ATEXIT:
                if a is not None and e.is_code(a):
                    dtor = a if dtor is None else 0  # one global has one destructor
            elif a is not None and in_data(a):
                calls.append((t, a))
            for r in VOLATILE:
                reg.pop(r, None)
            if ins.id == X.X86_INS_JMP:
                break
            continue
        if ins.id in (X.X86_INS_RET, X.X86_INS_INT3):
            break
        if ins.id == X.X86_INS_CALL:
            for r in VOLATILE:
                reg.pop(r, None)
            continue
        if len(ops) >= 2 and ops[0].type == X.X86_OP_MEM and ops[0].mem.base == X.X86_REG_RIP \
                and ins.id not in (X.X86_INS_CMP, X.X86_INS_TEST, X.X86_INS_COMISS, X.X86_INS_UCOMISS):
            a = ins.address + ins.size + ops[0].mem.disp
            if in_data(a):
                stores.add(a)
                if ops[1].type == X.X86_OP_REG and reg.get(ops[1].reg) in vt_td:
                    vts[a] = reg[ops[1].reg]  # the last vtable stored is the object's own class
        if ops and ops[0].type == X.X86_OP_REG:  # any other write to a register forgets what it held
            reg.pop(FULL.get(ops[0].reg, ops[0].reg), None)
    return stores, calls, vts, dtor, text


def cluster(f):
    """-> (the global a static initializer builds or None, its class or None, why, dtor, (callee, string))"""
    stores, calls, vts, dtor, text = read_init(f)
    cands = set(stores) | {a for _, a in calls}
    cands = {a for a in cands if a not in vt_td}
    if not cands:
        return None, None, "writes no data", dtor, text
    # the object is what a constructor is called on, else where a class's own vtable is stored, else the
    # lowest address written, if everything written is close enough together to be one object
    made = [(a, is_ctor(names.get(t))) for t, a in calls if is_ctor(names.get(t))]
    own = sorted(a for a in vts if vt_td[vts[a]][1] == 0)
    if made:
        g, td, why = made[0][0], made[0][1], "the address it hands to the constructor"
        if g in vts and vt_td[vts[g]][1] == 0:  # a constructor further down the hierarchy was inlined
            td = td_name(vt_td[vts[g]][0])
    elif own:
        g, td, why = own[0], td_name(vt_td[vts[own[0]]][0]), "the address it stores the vtable at"
    else:
        g, td, why = min(cands), None, "the address it writes to"
        if max(cands) - g > 0x1000:
            return None, None, "writes to data far apart", dtor, text
    return g, td, why, dtor, text


# every static initializer: the C runtime's table of them (__xc_a to __xc_z) is the run of code pointers
# in .rdata that holds a known one
known = [rva for rva, n in names.items() if INIT.match(n)]
table = []
if known:
    rd = sec[".rdata"]
    want = struct.pack("<Q", BASE + known[0])
    p = d.find(want, rd[3], rd[3] + rd[4])
    while p != -1 and p % 8:
        p = d.find(want, p + 1, rd[3] + rd[4])
    if p != -1:
        a = p
        while u64(a - 8) == 0 or e.is_code(u64(a - 8) - BASE):
            a -= 8
        while u64(a) == 0 or e.is_code(u64(a) - BASE):
            if u64(a):
                table.append(u64(a) - BASE)
            a += 8
print(f"{len(known)} named static initializers, {len(table)} in the C runtime's table")

globals_, dtors, objects = {}, {}, {}
dtor_uses = collections.Counter()
claimed = collections.Counter()
stats = collections.Counter()
res = {}
for f in sorted(set(table) | set(known)):
    res[f] = cluster(f)
    if res[f][0] is not None:
        claimed[res[f][0]] += 1
# does a global built from a string carry that string as its name? Count it per function the string goes to,
# over the initializers whose names are known
same = collections.Counter()
seen = collections.Counter()
for f, (g, td, why, dtor, text) in res.items():
    m = INIT.match(names.get(f, ""))
    if m and text and not m.group(3):
        seen[text[0]] += 1
        same[text[0]] += m.group(2).rpartition("::")[2] == text[1]
named_after = {t for t in seen if seen[t] >= 20 and same[t] == seen[t]}
for t in sorted(seen, key=lambda t: -seen[t])[:6]:
    print(f"  globals built by {names.get(t, hex(t))}: {same[t]} of {seen[t]} with a known name are named after their string")

for f, (g, td, why, dtor, text) in res.items():
    m = INIT.match(names.get(f, ""))
    if g is None:
        stats[("named: " if m else "unnamed: ") + why] += 1
        continue
    if claimed[g] > 1:
        stats[("named: " if m else "unnamed: ") + "several initializers write there"] += 1
        continue
    if td:
        objects[g] = (td, names.get(f, f"sub_{BASE + f:X}"))
    if m:
        scope, var, guess = m.group(1), m.group(2), m.group(3) or ""
        globals_[g] = ((f"{scope}::{var}" if scope else var) + guess, f"{why} of its static initializer")
        if dtor:
            dtors[dtor] = (f"{scope + '::' if scope else ''}`dynamic atexit destructor for '{var}''{guess}", f)
        stats["named: global found"] += 1
    elif text and text[0] in named_after:
        globals_[g] = (text[1], f"its static initializer passes this string to {names.get(text[0], hex(text[0]))}, "
                                "and every such global the Xbox 360 build names has its string's name")
        stats["unnamed: named after its string"] += 1
    elif text:
        globals_[g] = (f"{td + '::' if td else ''}`object '{text[1]}''",
                       f"its static initializer builds it from this string, with {names.get(text[0], hex(text[0]))}")
        stats["unnamed: named by its class and string"] += 1
    elif td:
        globals_[g] = (f"{td}::`object at {BASE + g:X}'", f"{why} of its static initializer")
        stats["unnamed: named by its class and address"] += 1
    else:
        stats["unnamed: no class and no string"] += 1
    if not m and dtor and g in globals_:
        n = globals_[g][0]
        dtors[dtor] = (n.replace("`object ", "`atexit destructor for object ") if "`object " in n
                       else f"`dynamic atexit destructor for '{n}''", f)
    if dtor:
        dtor_uses[dtor] += 1
for k, v in sorted(stats.items()):
    print(f"  {v:6d} {k}")

with open(os.path.join(HERE, "names-data.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Global variables and the functions that destroy them at exit, found by data.py from the game's\n"
            "; static initializers: <RVA> <name> ; <why>. A name in `...' is made up from what is known.\n"
            "; Generated; edit names.txt instead.\n")
    for g in sorted(globals_):
        f.write(f"0x{g:07X} {globals_[g][0]} ; {globals_[g][1]}\n")
    for a in sorted(a for a in dtors if dtor_uses[a] == 1):
        f.write(f"0x{a:07X} {dtors[a][0]} ; handed to atexit by the static initializer at 0x{dtors[a][1]:07X}\n")
with open(os.path.join(HERE, "objects.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Globals whose class is known, found by data.py: <RVA> <class> ; <the static initializer that builds it>.\n"
            "; Generated.\n")
    for g in sorted(objects):
        f.write(f"0x{g:07X} {objects[g][0]} ; {objects[g][1]}\n")
print(f"{len(globals_)} globals named, {sum(1 for a in dtors if dtor_uses[a] == 1)} atexit destructors, {len(objects)} globals with a known class")


# ---- class sizes: "mov ecx, size; call allocate; ...; mov rcx, rax; call Class::Class" ----------------
ctor_cls = {f: is_ctor(n) for f, n in names.items() if e.is_code(f) and is_ctor(n)}
lite = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
R64 = {"rax", "rcx", "rdx", "rbx", "rsi", "rdi", "rbp", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"}
VOL = {"rax", "rcx", "rdx", "r8", "r9", "r10", "r11"}
R32 = {"eax": "rax", "ecx": "rcx", "edx": "rdx", "ebx": "rbx", "esi": "rsi", "edi": "rdi", "r8d": "r8", "r9d": "r9"}
sites = collections.defaultdict(list)  # constructor -> [(allocator, size)]
vt_names = {vt: td_name(td) for vt, (td, offset) in vt_td.items() if offset == 0}
text = sec[".text"]
for b in sorted(fn_end):
    if not (text[1] <= b < text[1] + text[2]):
        continue
    o = e.off(b)
    arg = None  # the last "mov ecx, imm"
    ptr, alloc, left = set(), None, 0  # registers holding the fresh memory, (allocator, size), instructions to go
    pending = None  # a constructor call just seen: [constructor, allocator, size, instructions to go]
    for addr, sz, mn, ops in lite.disasm_lite(d[o:o + fn_end[b] - b], b):
        if pending:
            pending[3] -= 1
            if mn == "lea" and "rip" in ops:
                m = re.search(r"rip ([+-]) (0x[0-9a-f]+)", ops)
                tgt = addr + sz + (int(m.group(2), 16) if m.group(1) == "+" else -int(m.group(2), 16)) if m else None
                if tgt in vt_names and vt_names[tgt] != ctor_cls[pending[0]]:
                    pending = None  # another class's vtable goes in next: its constructor was inlined here
            if pending and pending[3] <= 0:
                sites[pending[0]].append((pending[1], pending[2]))
                pending = None
        if mn == "call":
            t = int(ops, 16) if ops.startswith("0x") else None
            if ptr and "rcx" in ptr and t in ctor_cls:
                if pending:
                    sites[pending[0]].append((pending[1], pending[2]))
                pending = [t, alloc[0], alloc[1], 10]
                ptr = set()
            else:
                ptr -= VOL
            if arg is not None and t is not None:
                ptr, alloc, left = {"rax"}, (t, arg), 24
            arg = None
            continue
        a, _, src = ops.partition(", ")
        if mn == "mov" and a == "ecx" and src.startswith("0x"):
            arg = int(src, 16)
        elif a in ("ecx", "rcx"):
            arg = None
        if ptr:
            left -= 1
            if left <= 0:
                ptr = set()
            elif mn == "mov" and a in R64 and src in R64:
                ptr.add(a) if src in ptr else ptr.discard(a)
            elif mn not in ("cmp", "test", "push") and R32.get(a, a) in R64:
                ptr.discard(R32.get(a, a))
    if pending:
        sites[pending[0]].append((pending[1], pending[2]))
allocators = collections.Counter(a for v in sites.values() for a, _ in v)
good = {a for a, n in allocators.items() if n >= 50}
print("allocators: " + ", ".join(f"{names.get(a, hex(a))} ({n} sites)" for a, n in allocators.most_common(6)))
sizes = {}
for f, v in sites.items():
    got = sorted(sz for a, sz in v if a in good and 0 < sz < 0x400000)
    if got:
        cls = ctor_cls[f]
        # a derived class's inlined constructor calls this one on a larger block, so the smallest is this class's
        if cls not in sizes or got[0] < sizes[cls][0]:
            sizes[cls] = (got[0], len(got), len(set(got)))
with open(os.path.join(HERE, "sizes.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Class sizes, found by data.py: <size> <class> ; <how many allocations were seen>. Where they differ\n"
            "; the smallest is taken: the larger ones are derived classes whose constructor was inlined.\n"
            "; Generated.\n")
    for cls in sorted(sizes):
        sz, n, kinds = sizes[cls]
        f.write(f"0x{sz:X} {cls} ; {n} allocation{'s' if n > 1 else ''}" + (f", {kinds} sizes" if kinds > 1 else "") + "\n")
print(f"{len(sizes)} class sizes from {sum(len(v) for v in sites.values())} allocations")

# ---- members: a constructor calls another class's constructor on this+N, or stores its vtable there ----
REG_ID = {X.X86_REG_RAX, X.X86_REG_RCX, X.X86_REG_RDX, X.X86_REG_RBX, X.X86_REG_RSI, X.X86_REG_RDI, X.X86_REG_RBP,
          X.X86_REG_R8, X.X86_REG_R9, X.X86_REG_R10, X.X86_REG_R11, X.X86_REG_R12, X.X86_REG_R13, X.X86_REG_R14,
          X.X86_REG_R15}
members = {}
for f, cls in sorted(ctor_cls.items()):
    if f not in fn_end:
        continue
    o = e.off(f)
    this = {X.X86_REG_RCX}  # registers holding this
    part = {}  # register -> N, where it holds this+N
    vt_in = {}  # register -> vtable rva
    found = {}  # N -> (class, how)
    for ins in md.disasm(d[o:o + fn_end[f] - f], f):
        ops = ins.operands
        if ins.id == X.X86_INS_CALL:
            t = ops[0].imm if ops[0].type == X.X86_OP_IMM else None
            n = part.get(X.X86_REG_RCX)
            if t in ctor_cls and n:
                found[n] = (ctor_cls[t], "its constructor is called there")
            for r in VOLATILE:
                this.discard(r); part.pop(r, None); vt_in.pop(r, None)
            continue
        if ins.id in (X.X86_INS_RET, X.X86_INS_INT3):
            break
        if ins.id == X.X86_INS_JMP:
            if ops[0].type == X.X86_OP_IMM and not f <= ops[0].imm < fn_end[f]:
                break
            continue
        if len(ops) == 2 and ops[0].type == X.X86_OP_REG:
            dst = ops[0].reg
            if ins.id == X.X86_INS_MOV and ops[1].type == X.X86_OP_REG and dst in REG_ID:
                src = ops[1].reg
                this.add(dst) if src in this else this.discard(dst)
                part.pop(dst, None); vt_in.pop(dst, None)
                if src in part:
                    part[dst] = part[src]
                if src in vt_in:
                    vt_in[dst] = vt_in[src]
                continue
            if ins.id == X.X86_INS_LEA:
                mem = ops[1].mem
                this.discard(dst); part.pop(dst, None); vt_in.pop(dst, None)
                if mem.base == X.X86_REG_RIP:
                    tgt = ins.address + ins.size + mem.disp
                    if tgt in vt_td and vt_td[tgt][1] == 0:
                        vt_in[dst] = tgt
                elif mem.base in this and mem.index == 0 and mem.disp > 0:
                    part[dst] = mem.disp
                elif mem.base in part and mem.index == 0:
                    part[dst] = part[mem.base] + mem.disp
                continue
        if len(ops) == 2 and ops[0].type == X.X86_OP_MEM and ins.id == X.X86_INS_MOV and ops[1].type == X.X86_OP_REG:
            mem = ops[0].mem
            if ops[1].reg in vt_in and mem.index == 0 and (mem.base in this or mem.base in part):
                n = mem.disp + part.get(mem.base, 0)
                if n > 0:
                    found[n] = (vt_names[vt_in[ops[1].reg]], "its vtable is stored there")
            continue
        if ops and ops[0].type == X.X86_OP_REG and ins.id not in (X.X86_INS_CMP, X.X86_INS_TEST, X.X86_INS_PUSH):
            r = FULL.get(ops[0].reg, ops[0].reg)
            this.discard(r); part.pop(r, None); vt_in.pop(r, None)
    for n, (mcls, how) in found.items():
        if mcls != cls:
            members.setdefault(cls, {})[n] = (mcls, how)
with open(os.path.join(HERE, "members.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Objects inside a class, found by data.py in its constructors:\n"
            "; <offset> <class> ; <the class of the object at that offset> ; <why>.\n"
            "; gen.py leaves out the ones that are the class's own bases or lie inside one.\n; Generated.\n")
    for cls in sorted(members):
        for n in sorted(members[cls]):
            f.write(f"0x{n:X} {cls} ; {members[cls][n][0]} ; {members[cls][n][1]}\n")
print(f"{sum(len(v) for v in members.values())} objects inside {len(members)} classes")
