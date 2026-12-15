"""The PC exe: its RTTI vtables and the names the PDB gives (from an llvm-pdbutil publics dump)."""
import re
import struct

IMAGE_BASE = 0x140000000


class Exe:
    def __init__(self, path, publics=None):
        self.d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', self.d, 0x3C)[0]
        nsec = struct.unpack_from('<H', self.d, pe + 6)[0]
        opt = struct.unpack_from('<H', self.d, pe + 20)[0]
        self.secs = []
        for i in range(nsec):
            o = pe + 24 + opt + i * 40
            name = self.d[o:o + 8].rstrip(b'\0').decode()
            vsize, va, rsize, raw = struct.unpack_from('<IIII', self.d, o + 8)
            chars = struct.unpack_from('<I', self.d, o + 36)[0]
            self.secs.append((name, va, vsize, raw, rsize, chars))
        self.names = {}
        if publics:
            self.read_publics(publics)

    def read_publics(self, path):
        pat = re.compile(r'S_PUB32 \[size = \d+\] `(.*)`$')
        adr = re.compile(r'addr = (\d+):(\d+)')
        name = None
        for line in open(path, 'r', errors='replace'):
            m = pat.search(line)
            if m:
                name = m.group(1)
                continue
            m = adr.search(line)
            if m and name is not None:
                s, o = int(m.group(1)), int(m.group(2))
                self.names[self.secs[s - 1][1] + o] = name
                name = None

    def sec(self, rva):
        for s in self.secs:
            if s[1] <= rva < s[1] + max(s[2], s[4]):
                return s
        return None

    def off(self, rva):
        s = self.sec(rva)
        if s and rva - s[1] < s[4]:
            return s[3] + rva - s[1]
        return None

    def is_code(self, rva):
        s = self.sec(rva)
        return bool(s and s[5] & 0x20000000)

    def cstr(self, rva):
        o = self.off(rva)
        e = self.d.index(b'\0', o)
        return self.d[o:e].decode('ascii', 'replace')

    def initializers(self):
        """-> the static initializers: the longest run of code pointers in .rdata is the C runtime's table of them"""
        d = self.d
        best, run = [], []
        for name, va, vsize, raw, rsize, chars in self.secs:
            if name != '.rdata':
                continue
            for o in range(raw, raw + rsize - 8, 8):
                q = struct.unpack_from('<Q', d, o)[0]
                if q == 0 and run:
                    continue
                if q and 0 < q - IMAGE_BASE < 0x4000000 and self.is_code(q - IMAGE_BASE):
                    run.append(q - IMAGE_BASE)
                    continue
                if len(run) > len(best):
                    best = run
                run = []
        return set(best if len(best) >= len(run) else run)

    def vtables(self):
        """-> list of (type descriptor name, offset in object, vtable rva, [slot rvas])"""
        d = self.d
        cols = {}
        for name, va, vsize, raw, rsize, chars in self.secs:
            if name != '.rdata':
                continue
            for o in range(raw, raw + rsize - 24, 4):
                if d[o:o + 4] != b'\x01\0\0\0':
                    continue
                rva = va + o - raw
                sig, offset, cd, td, chd, selfrva = struct.unpack_from('<IIIIII', d, o)
                if selfrva != rva:
                    continue
                to = self.off(td)
                if to is None or d[to + 16:to + 20] not in (b'.?AV', b'.?AU'):
                    continue
                cols[rva] = (self.cstr(td + 16), offset)
        out = []
        starts = set()
        found = []
        for name, va, vsize, raw, rsize, chars in self.secs:
            if name not in ('.rdata', '.data'):
                continue
            for o in range(raw, raw + rsize - 16, 8):
                q = struct.unpack_from('<Q', d, o)[0] - IMAGE_BASE
                if q in cols:
                    found.append((va + o - raw + 8, cols[q]))
                    starts.add(va + o - raw)
        for vt, (tdn, offset) in found:
            slots = []
            p = vt
            while True:
                if p in starts:
                    break
                o = self.off(p)
                if o is None:
                    break
                q = struct.unpack_from('<Q', d, o)[0] - IMAGE_BASE
                if not (0 < q < 0x4000000) or not self.is_code(q):
                    break
                slots.append(q)
                p += 8
            out.append((tdn, offset, vt, slots))
        return out
