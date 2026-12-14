"""Take declarations from the Xbox 360 build's symbols, for gen.py to turn into types.

A linker map holds decorated names, and a decorated name carries the whole declaration: a function's return
type, argument types and whether it is static, virtual or const; a variable's type. This reads them and keeps
what the PC exe can use, by name:

signatures-x360.txt   The signature of each PC function that has the name of an Xbox 360 function.
classes-x360.txt      Every member function and static data member the Xbox 360 build has for a class the PC
                      exe has too.
data-x360.txt         The type of each PC global that has the name of an Xbox 360 variable.

Usage: python decls.py <Xbox 360 .map> [more maps]   (reads ../out/names.txt, which gen.py writes)
"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import x360  # noqa: E402
from util import norm, class_of, method_of  # noqa: E402

UP = os.path.dirname(HERE)
ACCESS = ('public: ', 'protected: ', 'private: ')
CONV = (' __cdecl', ' __thiscall', ' __stdcall', ' __fastcall')


def split_args(text):
    out, depth, cur = [], 0, ''
    for c in text:
        if c in '<(':
            depth += 1
        elif c in '>)':
            depth -= 1
        if c == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += c
    if cur.strip():
        out.append(cur.strip())
    return [] if out == ['void'] else out


def parse(mangled, is_function):
    """-> (qualified name, kind, return or variable type, [argument types]) or None"""
    name = x360.undecorate(mangled)
    full = x360.undecorate(mangled, 0)
    if name == mangled or full == mangled or '`' in name or '$' in name:
        return None
    access = ''
    rest = full
    for a in ACCESS:
        if rest.startswith(a):
            access, rest = a[:-2], rest[len(a):]
    flag = ''
    for f in ('static ', 'virtual '):
        if rest.startswith(f):
            flag, rest = f.strip(), rest[len(f):]
    if not is_function:
        if not rest.endswith(name) or '(' in rest:
            return None
        return name, ('static ' if flag else '') + (access or 'global'), rest[:-len(name)].strip(), None
    at = rest.find(name + '(')
    if at == -1:
        return None
    ret = rest[:at].strip()
    for c in CONV:
        if (' ' + ret).endswith(c):
            ret = (' ' + ret)[:-len(c)].strip()
    depth, end = 0, None
    for i in range(at + len(name), len(rest)):
        depth += {'(': 1, ')': -1}.get(rest[i], 0)
        if depth == 0:
            end = i
            break
    if end is None:
        return None
    args = split_args(rest[at + len(name) + 1:end])
    const = ' const' if re.match(r'^\s*const\b', rest[end + 1:]) else ''
    kind = (flag or ('member' if access else 'free')) + const
    return name, (access + ' ' if access else '') + kind, ret, args


def main():
    funcs = collections.defaultdict(dict)  # normalised name -> {mangled: parsed}
    data = collections.defaultdict(dict)
    for path in sys.argv[1:]:
        for addr, mangled, is_f, obj in x360.read_map(path):
            if not mangled.startswith('?') or mangled.startswith('??_') or mangled.startswith('??@'):
                continue
            key_seen = funcs if is_f else data
            p = parse(mangled, is_f)
            if p:
                key_seen[norm(p[0])].setdefault(mangled, p)
    print('%d function names and %d variable names read' % (len(funcs), len(data)))

    pc = {}
    for line in open(os.path.join(UP, 'out', 'names.txt'), encoding='utf-8'):
        rva, name = line.rstrip('\n').split(' ', 1)
        pc[int(rva, 16)] = name
    matched = {}  # rva -> the normalised full signature merge.py stored
    for fn in ('names-x360.txt', 'names-x360-guess.txt'):
        for line in open(os.path.join(UP, fn), encoding='utf-8'):
            parts = line.rstrip('\n').split(' ; ')
            if len(parts) >= 3 and not line.startswith(';'):
                matched[int(parts[0].split(None, 1)[0], 16)] = parts[1]
    classes = set()  # the PC exe's classes that RTTI describes
    for name in pc.values():
        if name.startswith('??_7'):
            classes.add(norm(x360.undecorate(name).replace("::`vftable'", '').replace('const ', '')))

    stats = collections.Counter()
    sigs = []
    for rva, name in sorted(pc.items()):
        if name.startswith(('?', 'sub_', 'stub_', '__imp_')) or '$' in name or '`' in name or ' (or ' in name:
            continue
        guess = name.endswith('?') or bool(re.search(r'\?_x\d+$', name))
        key = norm(re.sub(r'_x\d+$', '', name).rstrip('?'))
        if key in data and rva not in matched:
            continue
        cands = list(funcs.get(key, {}).items())
        if not cands:
            continue
        distinct = {}
        for mangled, p in cands:
            distinct.setdefault((p[1].split()[-1] if 'const' not in p[1] else p[1], p[2], tuple(p[3])), (mangled, p))
        if len(distinct) > 1 and rva in matched:  # overloads: the one merge.py matched
            pick = [v for v in distinct.values() if norm(x360.undecorate(v[0], 0)) == matched[rva]]
            distinct = {0: pick[0]} if len(pick) == 1 else distinct
        if len(distinct) > 1:
            stats['PC functions whose name is overloaded on the Xbox 360: left out'] += 1
            continue
        mangled, p = next(iter(distinct.values()))
        if any('...' in a for a in p[3]):
            stats['takes a variable number of arguments: left out'] += 1
            continue
        why = 'matched' if rva in matched else 'same name'
        sigs.append((rva, p, why + (', a guess' if guess else '')))
        stats['signatures: ' + why] += 1
    with open(os.path.join(UP, 'signatures-x360.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write("; Function signatures from the Xbox 360 build's symbols, by x360/decls.py:\n"
                "; <RVA> <kind> ; <return type> ; <argument types, | between them> ; <why this function>.\n"
                "; Generated.\n")
        for rva, p, why in sigs:
            f.write('0x%07X %s ; %s ; %s ; %s\n' % (rva, p[1], p[2], ' | '.join(p[3]), why))

    n_cls = n_mem = 0
    with open(os.path.join(UP, 'classes-x360.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write("; What the Xbox 360 build's symbols declare in classes the PC exe has too, by x360/decls.py:\n"
                "; <class> ; <member> ; <kind> ; <return or variable type> ; <argument types, | between them>.\n"
                "; Generated.\n")
        by_class = collections.defaultdict(list)
        for table in (funcs, data):
            for key, syms in table.items():
                cls = class_of(key)
                if cls in classes:
                    for mangled, p in sorted(syms.items()):
                        by_class[cls].append(p)
        for cls in sorted(by_class):
            seen = set()
            n_cls += 1
            for p in sorted(by_class[cls], key=lambda p: (method_of(p[0]), p[1], str(p[3]))):
                row = (method_of(p[0]), p[1], p[2], ' | '.join(p[3]) if p[3] is not None else '')
                if row in seen or (p[3] and any('...' in a for a in p[3])):
                    continue
                seen.add(row)
                n_mem += 1
                f.write('%s ; %s ; %s ; %s ; %s\n' % (class_of(p[0]), row[0], row[1], row[2], row[3]))
    stats['classes with declarations'] = n_cls
    stats['members declared in them'] = n_mem

    n = 0
    with open(os.path.join(UP, 'data-x360.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write("; Types of globals from the Xbox 360 build's symbols, by x360/decls.py: <RVA> <type> ; <name>.\n"
                "; Generated.\n")
        for rva, name in sorted(pc.items()):
            syms = data.get(norm(name.rstrip('?')))
            if syms and len({p[2] for p in syms.values()}) == 1 and not name.startswith('?'):
                f.write('0x%07X %s ; %s\n' % (rva, next(iter(syms.values()))[2], name))
                n += 1
    stats['globals with a type'] = n
    for k, v in sorted(stats.items()):
        print('  %-66s %d' % (k, v))


main()
