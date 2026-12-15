"""Merge the pair lists of several Xbox 360 builds into names for the PC exe.

usage: merge.py out-sure.txt out-guess.txt pairs1.txt pairs2.txt ...

A PC function keeps a name only if every build that paired it offers that name. It is sure if some build's
evidence is more than one caller pair alone; otherwise a guess.
"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import x360  # noqa: E402
from util import class_of, norm  # noqa: E402

SKIP = re.compile(r"^(_|std::)|`(vector|scalar) deleting destructor'|`vftable'|`eh vector|`RTTI|\$")
INIT = re.compile(r"`dynamic (initializer|atexit destructor) for '")
WHY = {'vtable': 'same vtable slot', 'str': 'unique string', 'strset': 'same strings', 'const': 'unique constant',
       'data': 'unique global', 'down': 'called at the same place',
       'up': 'same callees', 'up1': 'only caller', 'kinds': 'same run of calls', 'name': 'same name'}


def main():
    out_sure, out_guess = sys.argv[1:3]
    per = collections.defaultdict(list)  # rva -> [(tier, label, [names], [mangled], pc kind, pc name)]
    x_poly, p_poly = set(), set()  # classes with a vtable in the 360 builds, and in the PC exe
    for path in sys.argv[3:]:
        for line in open(path.replace('-pairs.txt', '-classes.txt'), encoding='utf-8'):
            side, cls = line.rstrip('\n').split('\t')
            (x_poly if side == 'x' else p_poly).add(cls)

    def gone(name):  # the name's class (or one it sits in) has a vtable on the 360 and none on the PC
        m = INIT.search(name)
        if m:
            name = name[m.end():].rstrip("'")
        cls = class_of(name)
        while cls:
            if cls in x_poly and cls not in p_poly:
                return True
            cls = class_of(cls)
        return False

    for path in sys.argv[3:]:
        for line in open(path, encoding='utf-8'):
            tier, rva, x, label, kind, pname, names, mangled, _strs = line.rstrip('\n').split('\t')
            per[int(rva, 16)].append((tier, label, names.split(' | '), mangled.split(' '), kind, pname))
    stats = collections.Counter()
    sure, guess = [], []
    for rva in sorted(per):
        rows = per[rva]
        kind, pname = rows[0][4], rows[0][5]
        common = set(rows[0][2])
        for r in rows[1:]:
            common &= set(r[2])
        if not common:
            stats['builds disagree'] += 1
            continue
        common = sorted(common)
        if len(common) > 1:  # the linker folded several functions: take the PC class's own, if the PC knows the class
            pcls = class_of(norm(pname)) if kind != 'real' and pname and '::vf' in pname else None
            own = [n for n in common if pcls and class_of(n) == pcls]
            if len(own) == 1:
                common = own
        if len(common) > 2:
            stats['more than two functions share the code'] += 1
            continue
        raw = {}  # the names as the symbols give them, with "class" and "struct" in template arguments
        for r in rows:
            for m in r[3]:
                raw[norm(x360.undecorate(m))] = re.sub(r'\s+', ' ', x360.undecorate(m))
        shown = [raw.get(n, n) for n in common]
        name = shown[0] if len(shown) == 1 else '%s (or %s)' % (shown[0], shown[1])
        if any(SKIP.search(n) for n in common):
            stats['runtime or compiler-made function'] += 1
            continue
        if any(gone(n) for n in common) and not any('vtable' in r[1] for r in rows):
            stats['class is not in the PC game'] += 1
            continue
        if kind == 'real' and norm(pname) in common:
            stats['the PC list has this name already'] += 1
            continue
        labels = set(r[1] for r in rows)
        is_sure = any(r[0] == 'sure' and r[1] != 'down' for r in rows)
        if not is_sure and all(INIT.search(n) for n in common) and any(r[1].startswith('str') for r in rows):
            is_sure = True  # a static object's initializer that loads one string no other function loads
        if is_sure and kind != 'real' and pname and '::vf' in pname \
                and all(set(r[1].split('+')) <= {'const', 'data', 'kinds'} for r in rows):
            # constants and globals alone, and the PC knows the function's class from its vtable: the 360 name
            # is a guess unless it is in that class (the PC dropped the C from many class names)
            short = lambda c: re.sub(r'^C(?=[A-Z])', '', (c or '').split('::')[-1])
            if not any(short(class_of(n)) == short(class_of(norm(pname))) for n in common):
                is_sure = False
                stats['(sure on constants or globals, but another class: made a guess)'] += 1
        if all(INIT.search(n) for n in common):
            stats['(static initializers among those below)'] += 1
        sig = ''
        for r in rows:
            for m in r[3]:
                if norm(x360.undecorate(m)) == common[0]:
                    sig = norm(x360.undecorate(m, 0))
        best = max(labels, key=lambda s: (s.count('+'), s))
        why = ', '.join(WHY[w] for w in best.split('+'))
        row = (rva, name, sig, why, len(rows), kind, pname)
        (sure if is_sure else guess).append(row)
        stats[('sure' if is_sure else 'guess') + (', PC had a real name' if kind == 'real' else ', new')] += 1
    head_sure = ("; Names from the Xbox 360 build's symbols, for functions matched by merge.py's evidence:\n"
                 "; <RVA> <name> ; <the 360 function's full signature> ; <evidence>. Generated by x360/merge.py; edit names.txt instead.\n")
    head_guess = ("; As names-x360.txt, but on one piece of evidence only: gen.py marks these as guesses.\n"
                  "; <RVA> <name> ; <the 360 function's full signature> ; <evidence>. Generated by x360/merge.py; edit names.txt instead.\n")
    for path, rows, head in ((out_sure, sure, head_sure), (out_guess, guess, head_guess)):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(head)
            for rva, name, sig, why, n, kind, pname in rows:
                f.write('0x%07X %s ; %s ; %s\n' % (rva, name, sig.replace(';', ','), why))
    for k, v in sorted(stats.items()):
        print('  %-46s %d' % (k, v))
    review = os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])), 'review.txt')  # where the PC list differs
    with open(review, 'w', encoding='utf-8') as f:
        for rva, name, sig, why, n, kind, pname in sure + guess:
            if kind == 'real':
                f.write('0x%07X\tPC %s\t360 %s\t%s\n' % (rva, pname, name, why))


main()
