"""Read an Xbox 360 linker map and its unpacked image: symbols, demangled names, vtables."""
import bisect
import ctypes
import os
import pickle
import re
import struct

BASE = 0x82000000
_dbghelp = None


def undecorate(mangled, flags=0x1000):  # 0x1000: name only
    global _dbghelp
    if _dbghelp is None:
        _dbghelp = ctypes.WinDLL('dbghelp.dll')
        _dbghelp.UnDecorateSymbolName.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint, ctypes.c_uint]
    if not mangled.startswith('?'):
        return mangled
    buf = ctypes.create_string_buffer(4096)
    n = _dbghelp.UnDecorateSymbolName(mangled.encode('ascii', 'replace'), buf, 4096, flags)
    return buf.value.decode('ascii', 'replace') if n else mangled


LINE = re.compile(r'^ ([0-9a-f]{4}):([0-9a-f]{8})\s+(\S+)\s+([0-9a-f]{8})\s(.*)$')


def read_map(path):
    """-> list of (address, mangled, is_function, lib_object), sorted by address."""
    syms = []
    with open(path, 'r', errors='replace') as f:
        for line in f:
            m = LINE.match(line)
            if not m:
                continue
            seg, _off, name, addr, rest = m.groups()
            if seg == '0000':
                continue
            rest = rest.split()
            is_f = 'f' in rest[:-1]
            syms.append((int(addr, 16), name, is_f, rest[-1] if rest else ''))
    syms.sort()
    return syms


class Build:
    def __init__(self, map_path, image_path):
        cache = os.path.join(os.path.dirname(image_path), os.path.basename(map_path) + '.syms.pickle')
        if os.path.exists(cache) and os.path.getmtime(cache) > os.path.getmtime(map_path):
            self.syms = pickle.load(open(cache, 'rb'))
        else:
            self.syms = read_map(map_path)
            pickle.dump(self.syms, open(cache, 'wb'))
        self.image = open(image_path, 'rb').read()
        self.addrs = [s[0] for s in self.syms]
        self.by_addr = {}
        for a, n, f, o in self.syms:
            self.by_addr.setdefault(a, []).append((n, f, o))

    def u32(self, addr):
        o = addr - BASE
        return struct.unpack_from('>I', self.image, o)[0]

    def next_symbol(self, addr):
        i = bisect.bisect_right(self.addrs, addr)
        return self.addrs[i] if i < len(self.addrs) else None

    def func_at(self, addr):
        """The function symbol at addr, following a debug build's jump thunk; or None."""
        for hop in range(3):
            hit = self.by_addr.get(addr)
            if hit:
                for n, f, o in hit:
                    if not n.startswith('@ILT') and not n.startswith('??_'):
                        return n
                for n, f, o in hit:
                    if not n.startswith('@ILT'):
                        return n
            o = addr - BASE
            if not (0 <= o < len(self.image) - 4):
                return None
            ins = self.u32(addr)
            if ins >> 26 == 18 and not ins & 3:  # b rel
                d = ins & 0x03FFFFFC
                if d & 0x02000000:
                    d -= 0x04000000
                addr += d
                continue
            return None
        return None

    def funcs_at(self, addr):
        """Every function symbol at addr (the linker folds identical functions), through a jump thunk."""
        for hop in range(3):
            hit = self.by_addr.get(addr)
            if hit:
                names = [n for n, f, o in hit if f and not n.startswith('@ILT')]
                if names:
                    return names
                if not any(n.startswith('@ILT') for n, f, o in hit):
                    return []
            o = addr - BASE
            if not (0 <= o < len(self.image) - 4):
                return []
            ins = self.u32(addr)
            if ins >> 26 == 18 and not ins & 3:
                d = ins & 0x03FFFFFC
                if d & 0x02000000:
                    d -= 0x04000000
                addr += d
                continue
            return []
        return []

    def vtables(self):
        """-> {mangled vtable symbol: [function symbol or None per slot]}"""
        out = {}
        for a, n, f, o in self.syms:
            if not n.startswith('??_7'):
                continue
            end = self.next_symbol(a)
            slots = []
            p = a
            while end is None or p < end:
                t = self.u32(p)
                fn = self.func_at(t) if 0x82000000 <= t < BASE + len(self.image) else None
                if fn is None:
                    break
                slots.append(fn)
                p += 4
            out[n] = slots
        return out
