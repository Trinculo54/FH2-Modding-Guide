"""Look up game addresses through dbghelp (what WinDbg uses), with the PDB folder given.
Usage: lookup.py <pdb-folder> <exe> <hex-address>...  (SYMDEBUG=1 shows why a PDB is refused)"""
import ctypes as C, ctypes.wintypes as W, sys

dbg = C.WinDLL(r"C:\Windows\System32\dbghelp.dll")
BASE, SIZE = 0x140000000, 0x3A18000


class SYMBOL_INFO(C.Structure):
    _fields_ = [("SizeOfStruct", W.ULONG), ("TypeIndex", W.ULONG), ("Reserved", C.c_uint64 * 2),
                ("Index", W.ULONG), ("Size", W.ULONG), ("ModBase", C.c_uint64), ("Flags", W.ULONG),
                ("Value", C.c_uint64), ("Address", C.c_uint64), ("Register", W.ULONG),
                ("Scope", W.ULONG), ("Tag", W.ULONG), ("NameLen", W.ULONG), ("MaxNameLen", W.ULONG),
                ("Name", C.c_char * 1024)]


dbg.SymLoadModuleEx.restype = C.c_uint64
dbg.SymLoadModuleEx.argtypes = [W.HANDLE, W.HANDLE, C.c_char_p, C.c_char_p, C.c_uint64, W.DWORD,
                                C.c_void_p, W.DWORD]
dbg.SymFromAddr.argtypes = [W.HANDLE, C.c_uint64, C.POINTER(C.c_uint64), C.POINTER(SYMBOL_INFO)]
import os
dbg.SymSetOptions(0x2 | (0x80000000 if os.environ.get("SYMDEBUG") else 0))  # UNDNAME (+ DEBUG)
h = W.HANDLE(0x1234)  # fake process handle: dbghelp only uses it as a key
assert dbg.SymInitialize(h, sys.argv[1].encode(), False)
CB = C.WINFUNCTYPE(W.BOOL, W.HANDLE, W.ULONG, C.c_uint64, C.c_uint64)
_cb = CB(lambda hp, act, data, ctx: (print("dbghelp:", C.c_char_p(data).value.decode(errors="replace").rstrip())
                                     if act == 0x10000000 else None) or False)
dbg.SymRegisterCallback64(h, _cb, C.c_uint64(0))
base = dbg.SymLoadModuleEx(h, None, sys.argv[2].encode(), None, BASE, SIZE, None, 0)
assert base, "SymLoadModuleEx failed"


class IMAGEHLP_MODULE64(C.Structure):
    _fields_ = [("SizeOfStruct", W.DWORD), ("BaseOfImage", C.c_uint64), ("ImageSize", W.DWORD),
                ("TimeDateStamp", W.DWORD), ("CheckSum", W.DWORD), ("NumSyms", W.DWORD),
                ("SymType", W.DWORD), ("ModuleName", C.c_char * 32), ("ImageName", C.c_char * 256),
                ("LoadedImageName", C.c_char * 256), ("LoadedPdbName", C.c_char * 256),
                ("CVSig", W.DWORD), ("CVData", C.c_char * 780), ("PdbSig", W.DWORD),
                ("PdbSig70", C.c_byte * 16), ("PdbAge", W.DWORD), ("PdbUnmatched", W.BOOL),
                ("DbgUnmatched", W.BOOL), ("LineNumbers", W.BOOL), ("GlobalSymbols", W.BOOL),
                ("TypeInfo", W.BOOL), ("SourceIndexed", W.BOOL), ("Publics", W.BOOL),
                ("MachineType", W.DWORD), ("Reserved", W.DWORD)]


m = IMAGEHLP_MODULE64(SizeOfStruct=C.sizeof(IMAGEHLP_MODULE64))
dbg.SymGetModuleInfo64(h, C.c_uint64(BASE), C.byref(m))
print("symtype", m.SymType, "(3=PDB, 4=export)", "pdb", m.LoadedPdbName.decode(),
      "unmatched", m.PdbUnmatched)
bad = 0
for a in sys.argv[3:]:
    s = SYMBOL_INFO(SizeOfStruct=88, MaxNameLen=1024)
    disp = C.c_uint64()
    if dbg.SymFromAddr(h, int(a, 16), C.byref(disp), C.byref(s)):
        print(f"{a}: {s.Name.decode()}+{disp.value:#x}" + (f" (size {s.Size:#x})" if s.Size else ""))
    else:
        print(f"{a}: none ({C.GetLastError()})"); bad += 1
sys.exit(1 if bad or m.SymType != 3 else 0)
