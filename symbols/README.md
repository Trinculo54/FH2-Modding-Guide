# FH2 PDB: symbols for Forza Horizon 2 PC

A PDB for `forza_durango_release_final.exe`, the Forza Horizon 2 build that Azimuth runs (24 Nov 2015,
TimeDateStamp 0x565501ED, SizeOfImage 0x3A18000). It carries the exe's own GUID and age, so tools accept it as
the game's real PDB, with no mismatch override.

It holds names for code and data, function sizes, and types for the game's classes: their base classes,
vtables, and the member functions the Xbox 360 build's symbols declare, with their signatures. It has no local
variables or source lines, and only the data members described under "Types" below.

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
  **File > Load PDB File**. It creates all 170,286 functions with their names, and the types, in about 85 seconds
  ("In Ghidra" under "Types" below says what it shows). Names show spaces as `_`, and a few dozen C++/CX vtable
  warnings are harmless.
- **x64dbg** (tried), attached to `azimuth.exe` with the game running: in the command box,
  `virtualmod forza_durango_release_final.exe, 140000000, 3A18000`, then
  `symload forza_durango_release_final.exe, <path to the pdb>` (add `, 1` if it reports a mismatch). Leave with
  Debug > Detach; stopping the debugger ends the game.
- **IDA and other disassemblers** (untested): load the PDB onto the exe file; its GUID matches.

## Where the names come from

At each address the first of these wins:

1. **`names.txt`:** names people have worked out by hand. Add yours here (see below).
2. **The exe's exports and imports:** mostly FMOD's API, plus `__imp_...` for every imported function's slot.
3. **RTTI vtables and records:** every class's vtable, as `Class::`vftable'`, and RTTI's own records under
   the names the compiler gives them: ``Class `RTTI Type Descriptor'``, ``Class::`RTTI Complete Object
   Locator'`` (what the pointer just before a vtable points at), ``Class::`RTTI Class Hierarchy Descriptor'``
   and ``Class::`RTTI Base Class Array'``.
4. **`names-reflect.txt`:** the game has its own reflection system (the `RTTI` namespace), and about 1,000
   classes register their methods and properties with it by name, each with a pointer to its code. `derive.py`
   reads those registrations, so these are the developers' own names: `Class::Method`, and
   `Class::get_Property` and `Class::set_Property` for a property's two accessors, with the property's type
   in the list as a note. An accessor is often a three-instruction function that reads or writes one field, so
   it also tells you where that field sits in the object, and `gen.py` writes those fields into the class
   (see "Types"). `_xN` means N members share one piece of code.
   ``Class::`reflection registration'`` is the function that does the registering.
5. **`names-found.txt`:** names gathered from FH2 mods' source code and research notes by `harvest.py`. A name
   only counts at a function's first byte or in a data section, never at a call site inside a function.
6. **`names-lib.txt` and `names-libref.txt`:** standard library and C runtime functions found by matching
   their bytes, and what those functions call (see below). Element types in these names are the test code's:
   `std::vector<Elem16>` is a vector of some 16-byte type.
7. **`names-code.txt`:** names `derive.py` works out from what the code does.
   - **Constructors**, `Class::Class`: a function that stores vtables into its own object, base classes
     first, and returns the object. The last vtable it stores at the object's start is its class. A class
     with several constructors has several functions of that name. Of the 768 constructors the reflection
     code calls (so their class is known for certain), this finds 767, all with the right class.
   - **Deleting destructors**, ``Class::`scalar deleting destructor'``: the virtual function `delete` goes
     through. It calls the destructor, then frees the object if asked to. It's usually slot 0, but not in
     every class.
   - **Destructors**, `Class::~Class`: the function a deleting destructor calls first is that class's
     destructor. Where only the vtable it stores is known, it's named after that, and only when no other
     function fits the same class, because a destructor may leave out the store of its own vtable and then
     looks like its base class's.
   - **Thunks:** `` `vcall'{N}`` jumps to the virtual function at offset N in the vtable; a function named
     after an import (`memcpy`) is the jump to that import.
   - **Deferred calls:** calls into the render and audio threads are queued. The class that carries the
     arguments is named after the interface and method it will call
     (`CTrackPresentationDeferred::CParams1ITrackPresentationResetObjectPose`), and the small function queued
     with it calls that method through the real object's vtable. That function is
     ``CTrackPresentationDeferred::ResetObjectPose`deferred call'``, and the vtable offset it uses gives the
     interface's slot for the method (`slots-code.txt`, used in step 12). The slot is only taken where the
     queueing class's own method sits in the same slot.
   - **The UI library's types:** AVUI keeps an `AVUI::Type` object for each UI class, built at start-up from
     the class's name. The object is ``Class::`AVUI type'``, the function that builds it
     ``Class::`AVUI type initializer'``, and the stub that destroys it at exit
     ``Class::`AVUI type atexit destructor'``.
   - **FMOD Studio's command table:** the two functions listed beside each recordable API call's name:
     ``FMOD::Studio::System::getBank`command parser'`` and ``...`command function 2'``.
8. **"Class::Method" strings the game logs:** a function gets the name when it is the only one that uses that
   string. A few of these (`PartyManager::State`, `...::RouteType`) name an enum the function prints, not the
   function itself.
9. **Destructors `gen.py` finds itself:** the same shapes as above, for slot 0 only, when `names-code.txt` is
   missing.
10. **`names-x360.txt`:** the developers' own names for single functions, carried over from the symbols of
    the game's Xbox 360 version, which shares its older code with this one (see "Names from the Xbox 360
    build" below). They come after every name this exe gives itself, so they only fill gaps. A function that
    several vtables share is not named here: its name goes to step 12 as a vote for its slot.
11. **Shared one-line functions:** the linker keeps one copy of identical functions, so every `return 0;` in
    the game is a single function that sits in thousands of unrelated vtables. A name taken from one of its
    uses would be wrong for all the others, so a one-line function found in different slots of different
    vtables is named after what it does, whatever an earlier source called it: `stub_do_nothing` (in about
    49,000 vtable slots), `stub_return_0`, `stub_return_true`, `stub_return_arg1`, `stub_get_qword_at_18`
    (returns the 8 bytes at +0x18 of its first argument), `stub_call_virtual_at_98` (calls the virtual function
    at offset 0x98 of its first argument's vtable), `stub_return_float_0.5`. About 215 of them. A second
    function that does the same thing has its address on the end.
12. **Virtual functions named through their hierarchy:** a derived class's vtable starts with its base's
    slots in the same order, so when slot N has a name in one class, the function in slot N of every related
    class is its version of the same method. The names come from five places: `slots.txt`, hand-kept vtable
    layouts taken from headers (`std::function`'s holder, `shared_ptr`'s control block, C++/CX objects);
    `slots-reflect.txt`, the virtual methods the reflection code registers; `slots-code.txt`, the interface
    methods the deferred calls go to; `slots-x360.txt`, the Xbox 360 build's vtable layouts for classes both
    versions have; and any name above that belongs to a function sitting in a vtable. So
    one known `Update` names the `Update` of every class derived from the same base. `A (or B)` is one body
    the linker merged for two slots. ``Name`adjustor{N}'`` is the small thunk a second base class's vtable
    holds, which moves the object pointer back by N and jumps to `Name`. Where none of those knows a slot,
    a guess from `slots-guess.txt` is used and marked (see "Guessed names" below).
13. **Guessed names:** `names-guess.txt`, best guesses for single functions, and `names-x360-guess.txt`,
    Xbox 360 names that rest on one piece of evidence (see "Guessed names" below).
14. **`names-data.txt`:** global variables, and the functions that destroy them when the game exits, found by
    `data.py` from the game's static initializers (see "Global variables" below).
15. **RTTI virtual functions:** `Class::vfN`, named after the most basic class that has the function in slot N.
    `_xN` means N vtables share it. `vfshared_...` means it sits in different slots and is not one of the
    one-line shapes above, so it has no owner.
16. **Catch blocks and unwind actions:** a function with a `try` block, or with objects to destroy when an
    exception passes through, has small pieces of code for that ("funclets") which the linker puts far away
    from it. The C++ exception data lists them for each function, so they are named after it:
    `Function$catch$0`, `Function$dtor$0`, `$dtor$1` and so on, numbered by address. About 89,000 of them, and
    72,000 had no symbol at all. One the linker merged for several functions has no single owner and reads
    `dtor$<address>_xN` or `catch$<address>_xN`, N being how many functions use it. A "Class::Method" string
    that only a catch block uses names the function the catch block belongs to.
17. **Everything else:** `sub_<address>`, for each function in `.pdata` and for each function without unwind
    data that `derive.py` saw called, jumped to or pointed at (`functions-found.txt`, about 10,400 small leaf
    functions). Without these, an address in an unnamed function would show as the nearest name plus a big,
    misleading offset.

Of about 427,000 names, some 108,000 are RTTI records, 89,000 are catch blocks and unwind actions, some
95,000 are names of code, vtables and globals, and about 17,000 are guesses, marked `?` (12,000 functions and
the catch blocks and chunks named after them); the rest are `vfN` and `sub_` placeholders.

### Guessed names

Every name above this point is one the game gives, or one that follows from what the code does. A name that
ends in `?` is different: it is somebody's best guess from reading the code.

```
RTTI::Private::CConstructor0<class EntityModel::AICarUpgradeComponent>::Construct?
States::AdvanceIE::Enter?
AVUI::Object::operator new?
```

A guess is used only where no other source has a name, so a real name always wins. There are three files,
and each line says why:

- **`slots-guess.txt`:** what a virtual function slot of a base class is. One line names that slot in every
  derived class, so about 50 guesses name about 11,700 functions that were `Class::vfN`. The class in such a
  name is certain; only the method is the guess. Most are the reflection system's helpers (`Construct?`,
  `Destroy?`, `GetValue?`, `SetValue?`, `Invoke?`, `ToString?`), the UI library's `GetType?` and `IsType?`,
  and the state machine's `Enter?`. The UI library follows WPF closely, so WPF's names are used where a slot
  behaves like WPF's method (`GetNaturalDurationCore?`, `CreateInstanceCore?`).
- **`names-guess.txt`:** single functions, starting with the ones the rest of the game calls most. Here the
  class can be a guess too, and two are made up because the exe has no name for them (`RTTI::Value`,
  `RTTI::TypeHandle`); the file says so.
- **`names-x360-guess.txt`:** a name from the Xbox 360 build for a function matched on one piece of evidence
  only: one string, or one place it is called from (see "Names from the Xbox 360 build" below).
- `gen.py` adds one kind itself: a function that only returns a class's `AVUI::Type` object is
  `Class::GetStaticType?` (about 280).

To add one, read the function (and for a slot, two or three classes' versions of it), then add a line with the
reason after a `;`. To promote a guess you have confirmed, move its line to `names.txt` or `slots.txt`. To
build a PDB without guesses, rename the three files away. To drop the mark, set `GUESS = ""` in `gen.py`.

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

It writes `out\forza_durango_release_final.pdb` in about a minute. It needs Python 3, Windows (for
dbghelp.dll) and `llvm-pdbutil` from LLVM or llvm-mingw, on PATH or named by the `LLVM_PDBUTIL` environment
variable.

To read the names out of the game's code again (after changing `derive.py` or `slots.txt`):

```powershell
python derive.py "C:\path\to\forza_durango_release_final.exe"
```

That rewrites `names-reflect.txt`, `slots-reflect.txt`, `slots-code.txt`, `names-code.txt` and
`functions-found.txt` in about half a minute. It needs the capstone disassembler (`pip install capstone`). To
add a vtable layout you know, add lines to `slots.txt`: the slot number, then `Class::Method`. A layout you
have only worked out by reading the code goes in `slots-guess.txt`, in the same form.

To read the globals, class sizes and member objects out of the code again (after changing `data.py`, or
after names changed that it relies on: constructors and static initializers):

```powershell
python gen.py "C:\path\to\forza_durango_release_final.exe"
python data.py "C:\path\to\forza_durango_release_final.exe"
python gen.py "C:\path\to\forza_durango_release_final.exe"
```

`data.py` reads `out\names.txt`, which `gen.py` writes, and rewrites `names-data.txt`, `objects.txt`,
`sizes.txt` and `members.txt` in about half a minute. It needs capstone too.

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

Much of a library still doesn't match by its bytes, but the calls give it away. `libref.py` starts from the
matched functions of a C library. A matched function has its relocations in the same places in the game, so
what each one points at in the game is the symbol the object names there. From those it follows the calls
down: when a named function makes the same number of calls as the object's version, call N in the game is
call N in the object. A name found that way is kept only if the two functions are the same size (within a
tenth) with the same number of calls, and no other address got the same name.

```powershell
python libref.py "C:\path\to\forza_durango_release_final.exe" sqlite3.obj deflate.obj trees.obj ...
```

That writes `names-libref.txt`: about 560 more SQLite and zlib names. Give it several builds of a library to
cover more. It's for C libraries only, where every symbol in the object is the library's own.

## Names from the Xbox 360 build

Forza Horizon 2 for the Xbox 360 is a different game inside: another studio built it on the previous game's
engine. Both versions still carry the older Forza code, though: collision and physics, the presentation
layer and its deferred calls, liveries, replays, particles, ambient audio, file reading, the Xbox Live client
(`Xls`), SQLite, granny and FMOD. Development builds of the 360 version from October 2014 are in circulation
with their linker map files, which give every function's full decorated name. The scripts in `x360/` carry a
name over to the PC exe where they can show the two functions are the same one. The builds themselves are not
in this repository.

Of 8,782 classes with a vtable in the 360 build and 24,726 in the PC exe, 738 have the same name, and 493 of
those have the same number of virtual functions.

- **`slots-x360.txt`** (`x360/slots.py`): the vtable layout of each of those 493 classes, 1,012 slots. A slot
  gets a line only when the 360 function in it belongs to that class or one of its bases, so a pure virtual
  and a one-line function the linker folded with another class's get none. In the 38 of those slots where
  this exe already had a name, 15 agree. The other 23 are a hand-made name (`GetPolys`, which the developers
  called `GetPolysABB`) or a one-line function the PC linker folded with an unrelated one.
- **`names-x360.txt`** and **`names-x360-guess.txt`** (`x360/match.py`, then `x360/merge.py`): single
  functions, each paired with a 360 function on evidence that carries a weight:

  | Evidence | Weight |
  |---|---|
  | They sit in the same slot of a class both versions have, with the same number of slots | 2 |
  | A string only these two functions load | 1, or 2 for two or more strings |
  | The same set of two or more strings, though other functions load some of them | 1.5 |
  | A global with the same name in both versions that only these two functions use | counted as a string |
  | A floating-point constant only these two functions use | counted as a string, but 0.5 if it is all there is |
  | They make the same run of direct, indirect and import calls | 0.5 for two or three calls, 1 for four or more |
  | A sure pair calls them at the same place | 1, or 2 from two or more pairs |
  | Their callees are sure pairs, position by position | 1, or 1.5 for three or more |
  | They are the only callers of a sure pair | 1 |

  A pair is sure at 2 or more and a guess from 1. Strings that both load, with none in common, take 1 off. The
  matcher runs over three optimised 360 builds, and a function keeps a name only if every build that paired it
  offers that name. A pair that rests on one caller pair alone is a guess whatever its weight. A name is
  dropped when its class has a vtable on the 360 and none in the PC exe: that class is not in this game.

  The globals are the ones `data.py` names, mostly string ids such as
  `Livery_StringTable::IDS_CantPaintHood`: the function that shows that message is the only one to read it in
  either version. A constant is a number such as a tuning value that one function alone holds. Where one of
  these points to another function than the strings do (one compiler inlined a function the other kept), the
  side with more to show stays, and the strings stay when it is even. A name that rests on constants and
  globals alone is a guess when the PC exe's vtables put the function in another class.

`names-x360.txt` has 2,867 names. 2,169 of them are static initializers, such as
``Main_StringTable::`dynamic initializer for 'IDS_Sync_Car''``: the start-up function that builds one global,
so the name says what that global is. They are taken as sure on their one string, because on both sides the
function is a few instructions that load the string and make one call. The other 698 are ordinary functions:
about 140 C functions, nearly all SQLite's, about 90 in `Xls`, and the rest spread over the replay, camera,
physics, render-settings, audio and menu classes, granny and FMOD. 69 of them rest on a constant or a global.
`names-x360-guess.txt` has 725, 42 of them on a constant or a global.

In the PDB that comes to 3,159 functions that were `sub_` or `vfN` and now have a name, 357 earlier guesses
replaced by the developers' name (`AddRef?` is `IncRef`), 651 new guesses, and about 4,600 catch blocks,
unwind actions and chunks named after them.

Each line of the two name files reads `<RVA> <name> ; <signature> ; <evidence>`. The signature is the 360
function's, with its argument and return types; "Declarations from the Xbox 360 build" under "Types" says how
those reach the PDB.

How far to trust them: every pair of functions that already had the same name in both lists (651 to 714 of
them, by build) was held back, and the matcher run without them. It found 80 to 141 of them again as sure
pairs and got 1 or 2 wrong, each time on one caller pair alone, which is why that evidence is now always a
guess. As guesses it found 76 to 78, with 1 to 3 wrong. Constants and globals decide only three of those
pairs in each build, all of them right. A constant with nothing beside it made one more guess in two of the
builds, a wrong one, which is why it now counts for half and needs other evidence with it. That test only
covers code the two versions share.
Where the PC game's code was rewritten, a string can pair a function with its counterpart in the old design;
the class check removes the ones it can see, and the rest is why a single string makes a guess.

Most of the shared code is still unnamed. About 10,000 of the 360 build's functions belong to the 738 shared
classes, and a function that is not virtual and loads no string can only be reached through calls, where the
two compilers inline differently.

To make the files again you need the 360 builds' `.map` and `.xex` files, capstone and pycryptodome. Build the
PDB without the three `x360` name files first (move them away), so the matcher isn't fed its own results.
`names-data.txt` stays: the matcher pairs functions through the globals it names, and most of those have their
names from static initializers matched in an earlier round. Starting from nothing therefore takes two rounds:
match, then `gen.py`, `data.py` and `gen.py` again, then match once more.

```powershell
python x360/xexunpack.py Forza2.xex work/Forza2.bin
llvm-pdbutil dump -publics out/forza_durango_release_final.pdb > work/pc-publics.txt
python x360/slots.py Forza2_DBG.map work/Forza2_DBG.bin "C:\path\to\forza_durango_release_final.exe" work/pc-publics.txt slots-x360.txt
python x360/match.py Forza2.map work/Forza2.bin "C:\path\to\forza_durango_release_final.exe" work/pc-publics.txt work/Forza2
python x360/merge.py names-x360.txt names-x360-guess.txt work/Forza2-pairs.txt work/default-pairs.txt work/Forza2_PRF-pairs.txt
```

Unpack and match `default` and `Forza2_PRF` the same way as `Forza2`, and unpack `Forza2_DBG` for `slots.py`.
`match.py --holdout` runs the test above.

The declarations (signatures, class members and variable types) come from the maps alone, once the PDB is
built with the names above:

```powershell
python x360/decls.py Forza2_DBG.map Forza2.map default.map Forza2_PRF.map
```

## Global variables

A static initializer is the small start-up function that builds one global. The C runtime keeps a table of
them, and this exe's has 19,799. `data.py` reads each one and works out which address it builds: the address
a constructor is called on, else the address a class's vtable is stored at, else the lowest address it
writes to, when everything it writes is close enough together to be one object. Where two initializers claim
one address, neither is used.

That names 11,315 globals (9,677 of them had no name at all):

| The initializer | The global is named | How many |
|---|---|---|
| Has a name from the Xbox 360 build, `` `dynamic initializer for 'X'' `` | `X`, with the initializer's namespace | 2,165 |
| Turns a string id into its number, and has no name | The string id, `IDS_MonthlyRivals` | 2,161 |
| Builds an object from a string | ``Class::`object 'the string'' `` | 5,237 |
| Builds an object of a known class, with no string | ``Class::`object at <address>' `` | 1,752 |

- The second row rests on the first: in all 2,120 cases where the Xbox 360 build names a global that is built
  this way, the name is the string. The namespace (`Main_StringTable::` and so on) is not known for these.
- The third row covers the game's registry values, which are its tunable numbers: 616 globals such as
  ``Registry::TValueRanged<float>::`object 'HandOfGod/MaxRolledOverTimeBeforeReset'' ``. The string is the
  value's path in the registry. It also covers UI scene transitions, UI types and event names. Without a
  class, the name is just `` `object 'the string'' ``.
- A name in `` `...' `` is made up from what is known, like `` `AVUI type' `` elsewhere in the PDB. The class
  and the string in it are the game's own.

The function an initializer hands to `atexit` destroys the same global, so it is named after it:
`` `dynamic atexit destructor for 'X'' ``, or ``Class::`atexit destructor for object '...'' ``. 5,125 of
those, 3,486 of which were `sub_`.

Where the Xbox 360 build's signature gives a global's type, it agrees with the class found here in 36 cases
of 36. Still unnamed: 5,788 globals whose initializer shows neither a class nor a string, 1,778 whose
initializer writes to places far apart, and every global that needs no initializer at all, which is most of
them.

## Types

The exe's RTTI describes every class that has virtual functions, and `gen.py` writes that out as types:

- **26,215 classes**, each with its base classes at their offsets. Virtual bases are left out, because their
  offset is not fixed.
- **24,756 vtables as structs**, `<Class>_vtbl`, with one function pointer per slot under the slot's name
  (`LoadWorldColl`, or `vf12` where the name is not known; a guess ends in `_maybe`). The class that brings in
  the vtable pointer has it as `__vftable`, pointing to that struct. Those are the names IDA's decompiler
  looks for (IDA has not been tried with this PDB); other tools show a plain struct. Each vtable in the exe
  has its struct as its type.
- **1,860 class sizes** (`sizes.txt`): the size the game asks its allocator for just before it calls the
  class's constructor on the memory. Without one, a class is only as large as its known parts.
- **2,528 objects inside classes** (`members.txt`): a constructor calls another class's constructor on
  `this+N`, or stores another class's vtable there. They are named `field_<offset>`, which is made up; the
  offset and the class are not.
- **371 data members read from accessors.** A function that only returns one field of its object, or only
  stores its argument there, shows where that field is and how many bytes it has. The member takes the
  accessor's name (`GetStatus` and `SetStatus` make `Status`), which need not be what the source calls the
  field. 225 have the type the Xbox 360 build declares for the accessor, such as `eWaitStatus Status` and
  `long RefCount`; the rest are a plain integer, float or bool of the right width. The accessors are virtual
  functions whose slot has a name, and the properties the game's reflection code registers. 195 of the 371
  are a reference count. `out\fields.txt` lists each one with the accessor it came from.
- **4,950 unknown stretches as byte arrays**, named `gap_<offset>`: whatever lies between a class's known
  parts, and after them up to its size. Nothing is known about those bytes; the member is there so a tool has
  the whole object laid out. Ghidra needs that: it fills what a class leaves open itself, one small field at
  a time, and took 84 minutes over this PDB before the gaps were written out.
- **4,307 globals with their class** (`objects.txt`), so a tool can show a global's members.

A class with a vtable pointer is rounded up to a whole number of pointers, as the compiler pads it.

What is not there: most plain data members (numbers, pointers, strings, arrays), which no part of the exe
describes beyond the few an accessor gives away; the values of enums; and full types for classes without virtual functions, unless one is a base of
a class that has them. Such a class, and every enum, is there by name only.

Two things to know when reading them:

- A class without a known size is only as large as its known parts, often just the vtable pointer. A
  decompiler then writes a read past that as `this[1]` or `this + 2`. That is the same object, not the next
  one.
- 15 classes with more than 32 KB of base classes (`SkidMarks11`, the `PopupShare...` screens, the three
  `TrackPresentation` classes, and the reference-counting wrappers around five large classes) have their
  bases and size but no members of their own, 4 objects and 5 reference counts in all.
  Ghidra leaves base classes out of a class's layout and would fill that part itself.

### In Ghidra

Tried with Ghidra 12.2. The PDB analyser takes about 85 seconds and gives:

- 51,979 structures, among them the 24,726 `_vtbl` structs with their named slots, and 26,568 vtables in the
  exe typed with theirs.
- Signatures on the functions that have one: `void __thiscall Update(CFrictionModifier * this, float
  param_1, TCircularArray<class_CParticleNew> * param_2)`. The PDB has no parameter names.
- The typed globals, such as `CCar::s_maxRolledOverTimeBeforeReset` as a `Registry::TValueRanged<float>`.
- In the decompiler, a field nothing describes reads as `this->gap_38 + 0x228`: offset 0x38 + 0x228.

Ghidra shows a class's own members only. It leaves base classes out unless it is started in its PDB
developer mode, so the bases' part of a class is a row of `_padding_` fields, and `__vftable` shows in the
3,164 classes that bring the pointer in, not in the classes derived from them. It does not read the lists of
overloaded member functions, and warns that it "failed to align" some 360 structures; both are harmless.

### Declarations from the Xbox 360 build

The Xbox 360 build's map files hold decorated names, and a decorated name carries the whole declaration: a
function's return type, its argument types and whether it is static, virtual or const, and a variable's type.
`x360/decls.py` reads them, and `gen.py` writes them as types:

- **1,652 functions have their signature** (`signatures-x360.txt`), so a tool can show
  `void CFrictionModifier::Update(float, TCircularArray<CParticleNew> &)` and name the arguments' types in
  the code. Of the 1,853 found, 1,054 are functions matched to their Xbox 360 counterpart, so the signature is
  that function's own. The other 799 have the same class and name as exactly one Xbox 360 function, and take
  its signature. 523 of the 1,853 belong to names marked as guesses. `gen.py` adds 131 more: an override
  takes the arguments of the virtual function it overrides, so a virtual function whose name is known takes
  the signature a base class declares under that name. Of those 1,981 in all, 1,652 are in the PDB. The rest
  are small functions without unwind data, which have a name here but no procedure record to carry a type.
- **664 classes list their member functions** (`classes-x360.txt`): 10,924 of them, with signatures, and 260
  static data members. `CWorldCollObjMan` shows its 52: `AddInstance`, `AddStreamedInstance`,
  `BatchRecycleObjects` and so on. These are declarations only: most have no address in the PDB yet, because
  the function has not been found in the PC exe. They say what to look for.
- **2,124 globals have their declared type** (`data-x360.txt`), mostly `unsigned int const` for string ids.

How far to trust them:

- A signature for a matched function is as sure as the match. One taken by name is as sure as the name, and
  it assumes the function kept its arguments between the two versions.
- A class's list is what the Xbox 360 build declares. The PC game may have dropped some of those functions
  and added others. A function whose name is overloaded on the Xbox 360 gets no signature unless it was
  matched (92 left out).
- The Xbox 360 is a 32-bit machine. Pointers are written as 64-bit here, but a `size_t` reads `unsigned int`
  in these names and is really 64-bit on PC.
- Types are read back through dbghelp: signatures, `this`, and a class named in an argument leading to that
  class's own record. Pointers to functions are all one type, and 3 signatures with array types are not read.

How far to trust it:

- Base classes and vtable layouts come straight from RTTI and the vtables.
- Sizes and member objects are read from code, and they check each other: 149 of 2,685 member objects did not
  fit the class's size or overlapped the one before, and are left out. One size was larger than a derived
  class's and is left out.
- Where a base class's constructor is inlined into the derived class's, and the base's size is not known, the
  base's member objects are listed under the derived class. The offset is still right.
- The types were read back through dbghelp, every class and every member of each, and loaded in Ghidra 12.2
  ("In Ghidra" above). IDA has not been tried.

## How the PDB is made

`llvm-pdbutil yaml2pdb` writes the names (as public symbols), the sized functions (as procedures in one
module, each with its signature where one is known), the types, and a data symbol for each vtable and global
whose type is known. It leaves out three things debuggers need, which `gen.py` adds while rewriting the PDB's MSF container:

- the exe's section headers and a section map, so section:offset pairs become addresses;
- section contributions that give each code section to that module, or dbghelp ignores the procedures;
- (in the YAML) an object-name and compiler record at the module's start, and one `void()` type for every
  procedure, or lldb ignores the procedures;
- free-block maps that read 0xFF past the last block, or dbghelp refuses the file.
