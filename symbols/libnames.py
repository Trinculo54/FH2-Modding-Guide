"""Merge libmatch.py outputs into names-lib.txt, with the names shortened for reading.

Usage: python libnames.py <match.txt>...   (earlier files win where two name one address)
Template arguments that only repeat a default (allocator, char_traits, less, hash, equal_to) are dropped, and the
stand-in element types of the test code (Pod4 ... Pod64) become Elem4 ... Elem64: "some 4-byte type".
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULTS = ("std::allocator<", "std::char_traits<", "std::less<", "std::hash<", "std::equal_to<")


def drop_defaults(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == "," and s.startswith(DEFAULTS, i + 1):
            depth, j = 0, i + 1  # skip the argument, up to the , or > that ends it
            while j < len(s) and not (depth == 0 and s[j] in ",>"):
                depth += {"<": 1, ">": -1}.get(s[j], 0)
                j += 1
            i = j
            continue
        out.append(s[i])
        i += 1
    return "".join(out)


def tidy(name):
    for a, b in ((" __ptr64", ""), ("std::basic_string<char,std::char_traits<char>,std::allocator<char> >", "std::string"),
                 ("std::basic_string<wchar_t,std::char_traits<wchar_t>,std::allocator<wchar_t> >", "std::wstring")):
        name = name.replace(a, b)
    for n in (64, 48, 32, 24, 16, 12, 8, 4):
        name = name.replace(f"Pod{n}", f"Elem{n}")
    name = drop_defaults(name)
    while " >" in name:
        name = name.replace(" >", ">")
    return name


assert tidy("std::vector<Pod16,std::allocator<Pod16> >::clear") == "std::vector<Elem16>::clear"
assert tidy("std::_Tree<std::_Tmap_traits<int,int,std::less<int>,std::allocator<std::pair<int const ,int> >,0> >::x") \
    == "std::_Tree<std::_Tmap_traits<int,int,0>>::x"

names = {}
for fn in sys.argv[1:]:
    for line in open(fn, encoding="utf-8"):
        rva, _, name = line.rstrip("\n").partition(" ")
        names.setdefault(int(rva, 16), tidy(name))
with open(os.path.join(HERE, "names-lib.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write("; Library code matched byte for byte by libmatch.py: <RVA> <name>. Generated; edit names.txt instead.\n"
            "; Element types are the test code's: ElemN, int, void* and the like stand for any type of that size and\n"
            "; kind (the game's real type is unknown); \"or N other\" means N more names share the same code.\n")
    for rva in sorted(names):
        f.write(f"0x{rva:07X} {names[rva]}\n")
print(f"{len(names)} names -> names-lib.txt")
