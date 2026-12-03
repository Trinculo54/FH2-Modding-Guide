# FH2 PDB: symbols for Forza Horizon 2 PC

A PDB for `forza_durango_release_final.exe`, the Forza Horizon 2 build that Azimuth runs (24 Nov 2015,
TimeDateStamp 0x565501ED, SizeOfImage 0x3A18000). It carries the exe's own GUID and age, so tools accept it as
the game's real PDB, with no mismatch override.

It holds names, addresses and function sizes. It has no types, local variables or source lines.

Instead of `forza_durango_release_final+0x12CC7A0` you see `CollisionWorld::GetPolys+0x70`.

## Use it

Azimuth maps the game into `azimuth.exe` by hand, so the game is not a module and no tool finds this PDB on its
own: give the game a module entry first. Addresses below are as mapped at 0x140000000 (the base on Windows).

- **Crash reports and `game+0x...` addresses, no debugger** (tried):

  ```powershell
  python lookup.py C:\path\to\pdb-folder "C:\path\to\forza_durango_release_final.exe" 0x1412CC7A0
  ```

  That prints `CollisionWorld::GetPolys+0x70 (size 0x4e0)`.
- **lldb, on a platform minidump** (tried), with the exe and the PDB in the current folder:

  ```text
  lldb -c crash-....dmp
  (lldb) target modules add forza_durango_release_final.exe
  (lldb) target modules load --file forza_durango_release_final.exe --slide 0
  (lldb) image lookup -a 0x1412CC7A0
        Summary: forza_durango_release_final.exe`CollisionWorld::GetPolys + 112
  ```

  Under Wine or Proton the game sits elsewhere: the slide is its base minus 0x140000000.
- **WinDbg** (untested): `.sympath+ C:\path\to\pdb-folder`, `.exepath+` the game's `Mount` folder, then
  `.reload /f forza_durango_release_final.exe=0x140000000,0x3A18000`.
- **Ghidra** (tried with 12.2, headless, through the same PDB analyser the menus use): import the exe, then put the PDB beside it before auto-analysis, or use
  **File > Load PDB File**. It creates all 170,286 functions with their names in about 20 seconds. Names show spaces
  as `_`, and a few dozen C++/CX vtable warnings are harmless.
- **x64dbg** (tried), attached to `azimuth.exe` with the game running: in the command box,
  `virtualmod forza_durango_release_final.exe, 140000000, 3A18000`, then
  `symload forza_durango_release_final.exe, <path to the pdb>` (add `, 1` if it reports a mismatch). Leave with
  Debug > Detach; stopping the debugger ends the game.
- **IDA and other disassemblers** (untested): load the PDB onto the exe file; its GUID matches.

## Where the names come from

At each address the first of these wins:

1. **`names.txt`:** names people have worked out by hand. Add yours here (see below).
2. **The exe's exports and imports:** mostly FMOD's API, plus `__imp_...` for every imported function's slot.
3. **RTTI vtables:** every class's vtable, as `Class::`vftable'`.
4. **`names-found.txt`:** names gathered from FH2 mods' source code and research notes by `harvest.py`. A name
   only counts at a function's first byte or in a data section, never at a call site inside a function.
5. **`names-lib.txt`:** standard library and C runtime functions found by matching their bytes (see below).
   Element types in these names are the test code's: `std::vector<Elem16>` is a vector of some 16-byte type.
6. **"Class::Method" strings the game logs:** a function gets the name when it is the only one that uses that
   string. A few of these (`PartyManager::State`, `...::RouteType`) name an enum the function prints, not the
   function itself.
7. **Destructors:** slot 0 of a vtable is usually the class's scalar deleting destructor, which calls the
   destructor, then frees the object if asked to. Where slot 0 has that shape it is named
   ``Class::`scalar deleting destructor'``, and the destructor it calls `Class::~Class`, after the vtable that
   destructor stores first. That isn't always the calling class: when a class's own destructor does nothing, its
   deleting destructor calls its base class's.
8. **RTTI virtual functions:** `Class::vfN`, named after the most basic class that has the function in slot N.
   `_xN` means N vtables share it. `vfshared_...` means it sits in different slots, usually a tiny function
   the linker merged (`return 0;` and the like), so it has no owner.
9. **Everything else in `.pdata`:** `sub_<address>`. Without these, an address in an unnamed function would
   show as the nearest name plus a big, misleading offset.

Pieces split off a function (about 22,500) are named after it: `Parent$chunk1`, `$chunk2` and so on, by
address. Most continue the same function's code, split where its unwind state changes.

Every function in `.pdata` (about 170,000) has its size, so debuggers know where it ends. Small leaf functions
without a `.pdata` entry have a name but no size. An address in the padding after a function still shows as
that function, with an offset at or past its size: that's how debuggers pick the nearest symbol.

## Add names

Add a line to `names.txt`: the address minus 0x140000000, then the name.

```
0x12CC730 CollisionWorld::GetPolys
```

Then rebuild. Names in `names.txt` beat every other source, so they also fix a wrong guess.

## Rebuild it

```powershell
python gen.py "C:\path\to\forza_durango_release_final.exe"
```

It writes `out\forza_durango_release_final.pdb` in about 25 seconds. It needs Python 3, Windows (for
dbghelp.dll) and `llvm-pdbutil` from LLVM or llvm-mingw, on PATH or named by the `LLVM_PDBUTIL` environment
variable.

To gather names from source code and notes on your own disk:

```powershell
python harvest.py "C:\path\to\forza_durango_release_final.exe" report.txt C:\path\to\your\mods
```

That rewrites `names-found.txt` and writes `report.txt`, listing where each name came from and every address
with more than one name. The report holds your file paths, so keep it to yourself.

To keep things out of the shared list, write a `harvest-private.txt` beside the script (git ignores it): a line
`dir <folder name>` skips every folder of that name, and `name <regex>` drops any name that matches, such as the
name of a mod you haven't released.

## Name library code

The game was built with Visual C++ 2012, compiler build 65501, with `/O2 /arch:AVX` (the guide's chapter 15.6 has
the evidence). Code compiled with a compiler of that same build and those flags comes out byte for byte as in the
game, apart from the addresses the linker fills in, so library functions can be found by their bytes:

```powershell
cl /nologo /c /O2 /Gy /GR /EHsc /bigobj /arch:AVX /DNDEBUG stl-corpus.cpp
python libmatch.py "C:\path\to\forza_durango_release_final.exe" stl.txt stl-corpus.obj
python libmatch.py "C:\path\to\forza_durango_release_final.exe" crt.txt msvcrt.lib msvcprt.lib vccorlib.lib
python libnames.py crt.txt stl.txt
```

`libmatch.py` takes objects or libraries, masks every relocated field, and names a game function only where a
pattern matches whole, at a function's start, in no more than three places. Where a function reads its own
object's data (a string, a table), the game's bytes there must match too, which tells apart functions with the
same code. A short function with nothing to check (under 40 bytes) counts only between two surer matches from
the same object, close together. `stl-corpus.cpp` instantiates the containers and algorithms the game is likely
to use, for element types of common sizes. `libnames.py` merges the results into `names-lib.txt` with shorter
names. A compiler of any other build gives few or no matches.

Third-party C libraries the game links were built with their own flags. These match:

| Library | Version | Flags |
|---|---|---|
| zlib | 1.2.7 | `/O1` (one function more with `/GS-`) |
| SQLite | 3.6.19 | `/Od`, `SQLITE_THREADSAFE=0`, built for the console (`/D_DURANGO /DWINAPI_FAMILY=WINAPI_FAMILY_TV_TITLE /DWIN32_LEAN_AND_MEAN`) |

## How the PDB is made

`llvm-pdbutil yaml2pdb` writes the names (as public symbols) and the sized functions (as procedures in one
module). It leaves out three things debuggers need, which `gen.py` adds while rewriting the PDB's MSF container:

- the exe's section headers and a section map, so section:offset pairs become addresses;
- section contributions that give each code section to that module, or dbghelp ignores the procedures;
- (in the YAML) an object-name and compiler record at the module's start, and one `void()` type for every
  procedure, or lldb ignores the procedures;
- free-block maps that read 0xFF past the last block, or dbghelp refuses the file.
