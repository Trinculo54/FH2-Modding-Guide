"""Collect names for game addresses from source code and notes, for gen.py.

Usage: python harvest.py <exe> <report.txt> <folder>...
Writes names-found.txt beside this script (address and name only, safe to share) and a report with where
each name came from and every conflict (keep that one to yourself: it lists your files).

A pair counts only when the address is a function's first byte (per .pdata) or lies in a data section, so
call sites and hook points inside functions are never named as if they were functions.
"""
import bisect, collections, os, re, struct, sys

exe, report, roots = sys.argv[1], sys.argv[2], sys.argv[3:]
HERE = os.path.dirname(os.path.abspath(__file__))
BASE = 0x140000000
SKIP_DIRS = {".git", "node_modules", "third_party", "build", "_trash", "_backups", "dist", "out", ".vs"}
EXTS = {".c", ".cc", ".cpp", ".h", ".hpp", ".inc", ".cs", ".go", ".py", ".md", ".txt", ".ini", ".toml"}
# harvest-private.txt (optional, keep it out of git): "dir <folder name>" lines skip folders you must not share
# from, "name <regex>" lines drop names that would give away something private, such as an unreleased mod
private_words = ["(?!)"]  # matches nothing
pf = os.path.join(HERE, "harvest-private.txt")
for line in open(pf, encoding="utf-8") if os.path.exists(pf) else []:
    kind_, _, value = line.split(";")[0].strip().partition(" ")
    if kind_ == "dir":
        SKIP_DIRS.add(value.strip())
    elif kind_ == "name":
        private_words.append(value.strip())
PRIVATE = re.compile("|".join(private_words), re.I)

d = open(exe, "rb").read()
pe = struct.unpack_from("<I", d, 0x3C)[0]
nsec, optsz = struct.unpack_from("<HH", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
opt = pe + 24
size_of_image = struct.unpack_from("<I", d, opt + 56)[0]
secs = []
for i in range(nsec):
    o = opt + optsz + 40 * i
    secs.append((d[o:o + 8].rstrip(b"\0").decode(), *struct.unpack_from("<II", d, o + 8), struct.unpack_from("<I", d, o + 20)[0]))
raw = lambda rva: next(s[3] + rva - s[2] for s in secs if s[2] <= rva < s[2] + s[1])
pdrva, pdsize = struct.unpack_from("<II", d, opt + 112 + 8 * 3)
starts = set()
for k in range(pdsize // 12):
    b, _, u = struct.unpack_from("<3I", d, raw(pdrva) + 12 * k)
    o = raw(u) if not u & 1 else None
    if o is not None and not d[o] >> 3 & 4:  # not a chained chunk: a real function start
        starts.add(b)
data = [(s[2], s[2] + s[1]) for s in secs if s[0] in (".rdata", ".data", "_RDATA", ".tls")]


def kind(rva):
    if rva in starts:
        return "func"
    if any(a <= rva < b for a, b in data):
        return "data"
    return None


ADDR = re.compile(r"\b0x0*(14[0-9A-Fa-f]{7})\b|\bgame\s*\+\s*0x([0-9A-Fa-f]{3,7})\b"
                  # constants only as NAME = 0x... or #define NAME 0x...; values under 0x100000 are sizes
                  r"|\b([A-Za-z_]\w*)\s*=\s*0x0*([1-9A-Fa-f][0-9A-Fa-f]{5})u?\b"
                  r"|#define\s+(\w+)\s+0x0*([1-9A-Fa-f][0-9A-Fa-f]{5})\b")
QUAL = re.compile(r"\b((?:[A-Z_a-z]\w*::)+~?[A-Za-z_]\w*)\b")
IDENT_PREFIX = re.compile(r"^(?:GAME_RVA_|RVA_|kRva|k_|k(?=[A-Z])|ADDR_|OFF_|G_)|_RVA$")  # FH2_GAME_ stays: grep-able
NOT_NAMES = {"std", "uint32_t", "uintptr_t", "size_t", "return", "case", "if"}
DISASM = re.compile(r"^\s*(?:0x)?1?4[0-9a-f]{7}:\s", re.M)  # an llvm-objdump line: a dump, not notes
# RTTI class names ("Bar::Foo" from ".?AVFoo@Bar@@"): a class name is not a function's name
CLASSES = {"::".join(reversed(m.group(1).decode().split("@")))
           for m in re.finditer(rb"\.\?A[VU]([A-Za-z_][\w@]*?)@@", d) if b"?" not in m.group(1)}

found = collections.defaultdict(collections.Counter)  # rva -> name -> votes
where = collections.defaultdict(set)
seen = set()  # contents already read: every mod carries a copy of the platform, which gets one vote
for root in roots:
    print(f"scanning {root}", flush=True)
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if x not in SKIP_DIRS and not x.startswith("build")]
        for fn in fns:
            if os.path.splitext(fn)[1].lower() not in EXTS:
                continue
            path = os.path.join(dp, fn)
            try:
                if os.path.getsize(path) > 4 << 20:
                    continue
                with open(path, encoding="utf-8", errors="replace") as fh:
                    head = fh.read(4096)
                    if len(DISASM.findall(head)) > 5:  # skip disassembly dumps unread
                        continue
                    text = head + fh.read()
            except OSError:
                continue
            if "0x" not in text or hash(text) in seen:
                continue
            seen.add(hash(text))
            lines = text.splitlines()
            for ln, line in enumerate(lines, 1):
                if "0x" not in line or DISASM.match(line):
                    continue
                quals = [(m.start(), m.group(1)) for m in QUAL.finditer(line)
                         if m.group(1).split("::")[0] not in NOT_NAMES]
                for m in ADDR.finditer(line):
                    if m.group(1):
                        rva, ident = int(m.group(1), 16) - BASE, None
                    elif m.group(2):
                        rva, ident = int(m.group(2), 16), None
                    elif m.group(4):
                        rva, ident = int(m.group(4), 16), m.group(3)
                    else:
                        rva, ident = int(m.group(6), 16), m.group(5)
                    if not 0x10000 <= rva < size_of_image or kind(rva) is None:
                        continue
                    # the nearest Class::Method on the line, else the constant's own name
                    near = min((q for q in quals if q[1] not in CLASSES),
                               key=lambda q: abs(q[0] - m.start()), default=None)
                    if near and abs(near[0] - m.start()) <= 80:
                        name = near[1]
                    elif ident and len(ident) > 3 and (ident.isupper() or re.match(r"k[A-Z]", ident)):
                        name = IDENT_PREFIX.sub("", ident)  # constant-style names only: FOO_BAR, kFooBar
                    else:
                        continue
                    if PRIVATE.search(name):
                        continue
                    found[rva][name] += 1
                    where[(rva, name)].add(f"{path}:{ln}")

# A Class::Method name belongs to the one address with the most votes for it, and to none on a tie: notes often
# say "Foo::Update calls 0x...", which puts the caller's name on the callee as well
owner, top = {}, {}
for rva, votes in found.items():
    for n, c in votes.items():
        if "::" in n:
            if c > top.get(n, 0):
                owner[n], top[n] = rva, c
            elif c == top[n]:
                owner[n] = None
assert not owner or all(o is None or found[o][n] == top[n] for n, o in owner.items())
chosen, conflicts = {}, []
for rva, votes in found.items():
    # a Class::Method name seen twice or more, then the platform's FH2_GAME_ name, then a Class::Method seen
    # once, then any constant; votes decide within a tier
    tier = lambda n, c: 0 if "::" in n and c > 1 else 1 if n.startswith("FH2_GAME_") else 2 if "::" in n else 3
    best = sorted(((n, c) for n, c in votes.items() if "::" not in n or owner[n] == rva),
                  key=lambda kv: (tier(*kv), -kv[1], len(kv[0])))
    if not best:
        continue
    chosen[rva] = best[0][0]
    if len(best) > 1:
        conflicts.append((rva, best))

with open(os.path.join(HERE, "names-found.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Names found in mod source code and notes by harvest.py: <RVA> <name>. Generated; edit names.txt instead.\n")
    for rva in sorted(chosen):
        f.write(f"0x{rva:07X} {chosen[rva]}\n")
with open(report, "w", encoding="utf-8") as f:
    f.write(f"{len(chosen)} addresses named; {len(conflicts)} with more than one name\n\n== conflicts\n")
    for rva, best in conflicts:
        f.write(f"0x{rva:07X} ({kind(rva)}): " + " | ".join(f"{n} x{c}" for n, c in best) + "\n")
    f.write("\n== sources\n")
    for rva in sorted(chosen):
        f.write(f"0x{rva:07X} {kind(rva)} {chosen[rva]}\n")
        for src in sorted(where[(rva, chosen[rva])])[:3]:
            f.write(f"      {src}\n")
print(f"{len(chosen)} addresses named ({sum(kind(r) == 'func' for r in chosen)} functions), "
      f"{len(conflicts)} conflicts; report in {report}")
