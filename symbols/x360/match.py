"""Pair PC functions with Xbox 360 functions by evidence, starting from what is known and following calls.

usage: match.py 360.map 360.bin pc.exe pc-publics.txt out-prefix [--holdout]

Evidence for a pair (PC function, 360 function), each with a weight:
  vtable  2    the same slot of a class both builds have, with the same number of slots
  name    2    the PC list already has this unique name
  str     1-2  strings only these two functions load (1 for one string, 2 for two or more)
  strset  1.5  the same set of two or more strings, though other functions load some of them
  data    1-2  globals with the same name in both builds that only these two functions use, counted
               together with the strings
  const 0.5-2  floating-point constants only these two functions use, likewise; one constant and nothing
               else is 0.5, because one compiler often inlines the function that holds it
  kinds   .5-1 they make the same run of direct, indirect and import calls (.5 for 2-3 calls, 1 for 4+)
  down    1-2  a sure pair calls them at the same place (1 for one caller pair, 2 for two or more)
  up      1-1.5 their callees are sure pairs, position by position (1 for two, 1.5 for three or more)
  up1     1    they are the only callers of a sure pair
A pair is sure at 2 or more, a guess at 1 or more. Strings that both load but none in common take 1 off.
--holdout keeps every same-name pair back, then reports how many the other evidence finds, right and wrong.
"""
import collections
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pc  # noqa: E402
import pcscan  # noqa: E402
import ppc  # noqa: E402
import x360  # noqa: E402
from util import method_of, norm, pc_kind  # noqa: E402

X_IGNORE = re.compile(r'^(__save|__rest)(gpr|fpr|vmx|gprlr)|^(memcpy|memset|memmove|XMemCpy|XMemSet|_alloca_probe|'
                      r'__chkstk|__security_check_cookie|_purecall|__C_specific_handler|_RTC_\w+|__CxxFrameHandler\w*)$')
P_IGNORE = {'memcpy', 'memset', 'memmove', 'memcpy_s', '_alloca_probe', '__chkstk', '__security_check_cookie',
            '_purecall', '__C_specific_handler'}
NOT_A_NAME = re.compile(r"[`$?@ ]|_x\d+$|^sub_|^stub_|^vfshared_|::vf\d+$|^__imp_|!#")


def log(*a):
    print(*a)
    sys.stdout.flush()


def lcs_anchors(a, b, same):
    """Longest run of positions (i, j), in order, where same(a[i], b[j])."""
    n, m = len(a), len(b)
    if n * m > 40000:
        return []
    t = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        row, nxt = t[i], t[i + 1]
        for j in range(m - 1, -1, -1):
            row[j] = nxt[j + 1] + 1 if same(a[i], b[j]) else max(nxt[j], row[j + 1])
    out = []
    i = j = 0
    while i < n and j < m:
        if same(a[i], b[j]):
            out.append((i, j))
            i += 1
            j += 1
        elif t[i + 1][j] >= t[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def main():
    args = sys.argv[1:]
    holdout = '--holdout' in args
    args = [a for a in args if a != '--holdout']
    map_path, img_path, exe_path, pub_path, prefix = args[:5]

    X = ppc.scan(map_path, img_path)
    P = pcscan.scan(exe_path, os.path.dirname(prefix))
    exe = pc.Exe(exe_path, pub_path)
    build = x360.Build(map_path, img_path)

    xnames = {}
    for a, ns in X['names'].items():
        xnames[a] = sorted(set(norm(x360.undecorate(n)) for n, o in ns))
    x_ignore = set(a for a, ns in xnames.items() if any(X_IGNORE.match(n) for n in ns))
    p_ignore = set(r for r, n in exe.names.items() if n in P_IGNORE)

    d = exe.d
    pfuncs = P['funcs']
    imports = P['imports']

    def resolve(t):
        o = exe.off(t)
        if o is None:
            return ('D', t)
        if d[o:o + 2] == b'\xFF\x25':
            s = t + 6 + struct.unpack_from('<i', d, o + 2)[0]
            if s in imports:
                return ('M', s)
        if d[o] == 0xE9 and t not in pfuncs:
            return ('D', t + 5 + struct.unpack_from('<i', d, o + 1)[0])
        return ('D', t)

    res_cache = {}
    pseq = {}
    for p, (size, tokens, refs) in pfuncs.items():
        out = []
        for k, t in tokens:
            if k == 'D':
                if t not in res_cache:
                    res_cache[t] = resolve(t)
                k, t = res_cache[t]
                if t in p_ignore:
                    continue
            if k == 'M' and imports.get(t) in P_IGNORE:
                continue
            out.append((k, t))
        pseq[p] = out
    xfuncs = X['funcs']
    xseq = {x: [(k, t) for k, t in v[1] if t not in x_ignore] for x, v in xfuncs.items()}
    ptypes = {p: ''.join(k for k, t in s) for p, s in pseq.items()}
    xtypes = {x: ''.join(k for k, t in s) for x, s in xseq.items()}
    pdir = {p: [t for k, t in s if k == 'D'] for p, s in pseq.items()}
    xdir = {x: [t for k, t in s if k == 'D'] for x, s in xseq.items()}
    psize = {p: v[0] for p, v in pfuncs.items()}
    xsize = {x: v[0] for x, v in xfuncs.items()}

    def size_ok(p, x):
        a, b = psize.get(p), xsize.get(x)
        if not a or not b:
            return True
        return 0.2 <= a / b <= 4.0

    # ---- strings ---------------------------------------------------------------------------------
    xstr = X['strings']
    x_users = collections.defaultdict(set)
    for x, v in xfuncs.items():
        for s in v[2]:
            if len(xstr[s][1]) >= 6:
                x_users[xstr[s]].add(x)
    wanted = set(x_users)
    pstr_cache = {}

    def pc_string(rva):
        if rva in pstr_cache:
            return pstr_cache[rva]
        out = None
        o = exe.off(rva)
        if o is not None:
            e = d.find(b'\0', o, o + 4096)
            if e > o + 3:
                key = ('a', d[o:e].decode('latin-1'))
                if key in wanted:
                    out = key
            if out is None:
                e = o
                while e < o + 8192 and d[e:e + 2] != b'\0\0':
                    e += 2
                if e > o + 6:
                    key = ('w', d[o:e].decode('utf-16-le', 'replace'))
                    if key in wanted:
                        out = key
        pstr_cache[rva] = out
        return out

    p_users = collections.defaultdict(set)
    p_strs = collections.defaultdict(set)
    for p, v in pfuncs.items():
        for r in v[2]:
            s = pc_string(r)
            if s:
                p_users[s].add(p)
                p_strs[p].add(s)
    x_strs = collections.defaultdict(set)
    for s, xs in x_users.items():
        if s in p_users:
            for x in xs:
                x_strs[x].add(s)
    log('strings both builds load: %d' % len(p_users))

    # ---- constants and named globals -------------------------------------------------------------
    # A floating-point constant pairs two functions the way a string does when they are its only users.
    # So does a global with the same name in both builds. Vtables are left out: a constructor that one
    # compiler inlines takes the vtable into its caller. A static initializer does not count as a user.
    init = re.compile(r"`dynamic (initializer|atexit destructor) for '")
    canon = lambda n: norm(x360.undecorate(n)) if n.startswith('?') else norm(n)
    x_key = {}
    x_seen = collections.Counter()
    for a, n, f, o in build.syms:
        if f or a in xfuncs:
            continue
        if n.startswith('__real@'):
            if len(n) in (15, 23):
                x_key[a] = ('f' if len(n) == 15 else 'd', n[7:])
        elif not n.startswith(('??_', '__imp_', '@ILT', '__mask@', '__xmm@', '__vmx@', '_')):
            c = ('g', canon(n))
            x_seen[c] += 1
            x_key.setdefault(a, c)
    p_key = {}
    p_seen = collections.Counter()
    for r, n in exe.names.items():
        if exe.is_code(r) or n.startswith(('??_', '__imp_', '`', '_')) or "`" in n:
            continue
        c = ('g', canon(n))
        p_seen[c] += 1
        p_key[r] = c
    shared = set(c for c, k in p_seen.items() if k == 1 and x_seen.get(c) == 1)
    xk_users = collections.defaultdict(set)
    for x, refs in X['data'].items():
        if any(init.search(n) for n in xnames.get(x, ())):
            continue
        for t in refs:
            c = x_key.get(t)
            if c and (c[0] != 'g' or c in shared):
                xk_users[c].add(x)
    scalar = re.compile(r'^v?(mov|mul|add|sub|div|comi|ucomi|min|max|sqrt)s([sd])$')
    pk_users = collections.defaultdict(set)
    p_init = exe.initializers()
    for p, refs in P['data'].items():
        if p in p_init or init.search(exe.names.get(p, '')):
            continue
        for t, mn in refs:
            c = p_key.get(t)
            if c in shared:
                pk_users[c].add(p)
                continue
            m = scalar.match(mn)
            sec = exe.sec(t) if m else None
            if sec and sec[0] == '.rdata':
                o = exe.off(t)
                n = 4 if m.group(2) == 's' else 8
                c = ('f' if n == 4 else 'd', d[o:o + n][::-1].hex())
                if c in xk_users:
                    pk_users[c].add(p)
    log('constants both builds use: %d, named globals: %d'
        % (sum(c[0] != 'g' for c in pk_users), sum(c[0] == 'g' for c in pk_users)))
    log('static initializers in the PC exe: %d' % len(p_init))

    # ---- evidence --------------------------------------------------------------------------------
    fixed = collections.defaultdict(dict)  # (p, x) -> {label: weight}; does not change between rounds

    # vtable slots
    x_vt = {}
    for a, n, f, o in build.syms:
        if n.startswith('??_7') and n.endswith('@@6B@'):
            cls = norm(x360.undecorate(n)).replace("::`vftable'", '')
            end = build.next_symbol(a)
            slots = []
            q = a
            while end is None or q < end:
                t = build.u32(q)
                if t not in xfuncs:
                    break
                slots.append(t)
                q += 4
            x_vt[cls] = slots
    p_vt = {}
    for tdn, offset, vt, slots in exe.vtables():
        if offset:
            continue
        cls = norm(x360.undecorate('??_7' + tdn[4:] + '6B@')).replace("::`vftable'", '')
        if cls not in p_vt or len(slots) > len(p_vt[cls]):
            p_vt[cls] = slots
    with open(prefix + '-classes.txt', 'w', encoding='utf-8') as f:
        for c in sorted(x_vt):
            f.write('x\t%s\n' % c)
        for c in sorted(p_vt):
            f.write('p\t%s\n' % c)
    vt_pairs = set()
    for cls in set(x_vt) & set(p_vt):
        if len(x_vt[cls]) != len(p_vt[cls]):
            continue
        for x, p in zip(x_vt[cls], p_vt[cls]):
            if psize.get(p, 0) < 16 or xsize.get(x, 0) < 16 or x in x_ignore:
                continue
            vt_pairs.add((p, x))
    by_p = collections.Counter(p for p, x in vt_pairs)
    by_x = collections.Counter(x for p, x in vt_pairs)
    for p, x in vt_pairs:
        if by_p[p] == 1 and by_x[x] == 1:
            fixed[(p, x)]['vtable'] = 2

    # the same unique name
    p_by_name = collections.defaultdict(list)
    for r, n in exe.names.items():
        if r in pfuncs and not NOT_A_NAME.search(n) and pc_kind(n) == 'real':
            p_by_name[norm(n)].append(r)
    x_by_name = collections.defaultdict(list)
    for x, ns in xnames.items():
        for n in ns:
            x_by_name[n].append(x)
    truth = {}
    for n, ps in p_by_name.items():
        xs = x_by_name.get(n)
        if xs and len(ps) == 1 and len(xs) == 1 and ('::' in n or n.startswith('sqlite3')):
            if size_ok(ps[0], xs[0]):
                truth[ps[0]] = xs[0]
    if not holdout:
        for p, x in truth.items():
            fixed[(p, x)]['name'] = 2

    # strings
    str_votes = collections.Counter()
    for s, ps in p_users.items():
        xs = x_users[s]
        if len(ps) == 1 and len(xs) == 1:
            str_votes[(next(iter(ps)), next(iter(xs)))] += 1
    key_votes = collections.Counter()  # (pair, 'const' or 'data') -> how many
    for c, ps in pk_users.items():
        xs = xk_users[c]
        if len(ps) == 1 and len(xs) == 1:
            key_votes[((next(iter(ps)), next(iter(xs))), 'data' if c[0] == 'g' else 'const')] += 1
    # Where these disagree with the strings (one compiler inlined a function the other kept), the side with
    # more to show stays, and the strings stay when it is even.
    str_p = {p: (x, n) for (p, x), n in str_votes.items()}
    str_x = {x: (p, n) for (p, x), n in str_votes.items()}
    key_n = collections.Counter()
    for (pair, kind), n in key_votes.items():
        key_n[pair] += n
    for (pair, kind) in list(key_votes):
        p, x = pair
        if (p in str_p and str_p[p][0] != x and str_p[p][1] >= key_n[pair]) \
                or (x in str_x and str_x[x][0] != p and str_x[x][1] >= key_n[pair]):
            del key_votes[(pair, kind)]
    both = collections.Counter(str_votes)
    for (pair, kind), n in key_votes.items():
        both[pair] += n
    for (p, x), n in str_votes.items():
        fixed[(p, x)]['str'] = 2 if both[(p, x)] >= 2 else 1
    for ((p, x), kind), n in key_votes.items():
        fixed[(p, x)][kind] = 2 if both[(p, x)] >= 2 else 1 if kind == 'data' else 0.5
    n_set = 0
    best_p = {}
    for p, ss in p_strs.items():
        if len(ss) < 2:
            continue
        rare = min(ss, key=lambda s: len(x_users[s]))
        scored = []
        for x in x_users[rare]:
            xs = x_strs[x]
            inter = len(ss & xs)
            if inter >= 2:
                scored.append((inter / len(ss | xs), x))
        scored.sort(reverse=True)
        if scored and scored[0][0] >= 0.6 and (len(scored) == 1 or scored[0][0] > scored[1][0] + 0.15):
            best_p[p] = scored[0]
    best_x = collections.defaultdict(list)
    for p, (j, x) in best_p.items():
        best_x[x].append((j, p))
    for x, lst in best_x.items():
        lst.sort(reverse=True)
        if len(lst) == 1 or lst[0][0] > lst[1][0] + 0.15:
            p = lst[0][1]
            if 'str' not in fixed[(p, x)] or fixed[(p, x)]['str'] < 2:
                fixed[(p, x)]['strset'] = 1.5
                n_set += 1
    log('evidence to start with: %d vtable, %d same name%s, %d unique string, %d string set, %d unique constant, '
        '%d unique global'
        % (sum('vtable' in e for e in fixed.values()), len(truth), ' (held back)' if holdout else '',
           len(str_votes), n_set, sum(k == 'const' for _, k in key_votes), sum(k == 'data' for _, k in key_votes)))

    def base_score(p, x, ev):
        s = 0.0
        if 'vtable' in ev or 'name' in ev:
            s += 2
        s += max(ev.get('str', 0), ev.get('strset', 0), ev.get('const', 0), ev.get('data', 0))
        s += ev.get('down', 0) + max(ev.get('up', 0), ev.get('up1', 0))
        if p in ptypes and x in xtypes and ptypes[p] == xtypes[x] and len(ptypes[p]) >= 2:
            s += 1 if len(ptypes[p]) >= 4 else 0.5
        if 'str' not in ev and 'strset' not in ev and p_strs.get(p) and x_strs.get(x) and not p_strs[p] & x_strs[x]:
            s -= 1
        return s

    p_callers = collections.defaultdict(set)
    for p, s in pdir.items():
        for t in s:
            p_callers[t].add(p)
    x_callers = collections.defaultdict(set)
    for x, s in xdir.items():
        for t in s:
            x_callers[t].add(x)

    p2x, x2p = {}, {}
    final_ev = {}

    def resolve_round(ev_all):
        """Sure pairs (score >= 2), one to one: the best for both sides, clearly ahead of any rival."""
        scored = {}
        for (p, x), ev in ev_all.items():
            if not ev or not size_ok(p, x):
                continue
            s = base_score(p, x, ev)
            if s >= 1:
                scored[(p, x)] = s
        rp = collections.defaultdict(list)
        rx = collections.defaultdict(list)
        for (p, x), s in scored.items():
            rp[p].append((s, x))
            rx[x].append((s, p))
        out = {}
        for (p, x), s in scored.items():
            a = sorted(rp[p], reverse=True)
            b = sorted(rx[x], reverse=True)
            if a[0][1] != x or b[0][1] != p:
                continue
            if (len(a) > 1 and a[1][0] > s - 1) or (len(b) > 1 and b[1][0] > s - 1):
                continue
            out[(p, x)] = s
        return out

    for rnd in range(30):
        ev_all = collections.defaultdict(dict)
        for k, v in fixed.items():
            ev_all[k].update(v)
        # down: callees of sure pairs, aligned
        votes = collections.defaultdict(set)
        for p, x in p2x.items():
            a, b = pdir.get(p), xdir.get(x)
            if not a or not b:
                continue
            if ptypes[p] == xtypes[x]:
                for pt, xt in zip(a, b):
                    votes[(pt, xt)].add(p)
                continue
            anchors = lcs_anchors(a, b, lambda u, v: p2x.get(u) == v)
            if len(anchors) < 1:
                continue
            marks = [(-1, -1)] + anchors + [(len(a), len(b))]
            for (i0, j0), (i1, j1) in zip(marks, marks[1:]):
                if i1 - i0 == j1 - j0 and i1 - i0 > 1:
                    for k in range(1, i1 - i0):
                        votes[(a[i0 + k], b[j0 + k])].add(p)
        for (pt, xt), who in votes.items():
            if p2x.get(pt) == xt:
                continue
            if pt in p2x or xt in x2p:
                continue
            ev_all[(pt, xt)]['down'] = 2 if len(who) >= 2 else 1
        # up: an unpaired function whose callees are sure pairs
        cand = {}
        claimed = collections.Counter()
        for x, s in xdir.items():
            if x in x2p or not s:
                continue
            anchors = [(i, x2p[t]) for i, t in enumerate(s) if t in x2p]
            if not anchors:
                continue
            i0, p0 = min(anchors, key=lambda ip: len(p_callers[ip[1]]))
            found = []
            for p in p_callers[p0]:
                if p in p2x or ptypes.get(p) != xtypes[x]:
                    continue
                if all(p2x.get(pt, xt) == xt and x2p.get(xt, pt) == pt for pt, xt in zip(pdir[p], s)):
                    found.append(p)
            if len(found) == 1:
                cand[x] = (found[0], len(set(a[1] for a in anchors)), len(p_callers[p0]) == 1 and len(x_callers[s[i0]]) == 1)
                claimed[found[0]] += 1
        for x, (p, n, only) in cand.items():
            if claimed[p] != 1:
                continue
            if n >= 2:
                ev_all[(p, x)]['up'] = 1.5 if n >= 3 else 1
            elif only:
                ev_all[(p, x)]['up1'] = 1
        scored = resolve_round(ev_all)
        new = 0
        for (p, x), s in sorted(scored.items(), key=lambda kv: -kv[1]):
            if s >= 2 and p not in p2x and x not in x2p:
                p2x[p] = x
                x2p[x] = p
                final_ev[(p, x)] = dict(ev_all[(p, x)])
                new += 1
        log('round %d: +%d sure pairs, %d in all' % (rnd + 1, new, len(p2x)))
        if not new:
            break
    for (p, x) in list(final_ev):
        final_ev[(p, x)] = dict(ev_all.get((p, x), final_ev[(p, x)])) or final_ev[(p, x)]
    guesses = {}
    for (p, x), s in scored.items():
        if s < 2 and p not in p2x and x not in x2p:
            guesses[p] = (x, s, dict(ev_all[(p, x)]))

    def label(p, x, ev):
        parts = sorted(ev)
        if p in ptypes and x in xtypes and ptypes[p] == xtypes[x] and len(ptypes[p]) >= 2:
            parts.append('kinds')
        return '+'.join(parts)

    # ---- test ------------------------------------------------------------------------------------
    if holdout:
        for title, pairs in (('sure', [(p, x, final_ev[(p, x)]) for p, x in p2x.items()]),
                             ('guess', [(p, v[0], v[2]) for p, v in guesses.items()])):
            right = collections.Counter()
            wrong = collections.Counter()
            bad = []
            for p, x, ev in pairs:
                if p in truth:
                    k = label(p, x, ev)
                    if truth[p] == x:
                        right[k] += 1
                    else:
                        wrong[k] += 1
                        bad.append((p, x, k))
            log('%s pairs among the %d held-back names: %d right, %d wrong'
                % (title, len(truth), sum(right.values()), sum(wrong.values())))
            for k in sorted(set(right) | set(wrong)):
                log('   %-34s right %4d wrong %4d' % (k, right[k], wrong[k]))
            for p, x, k in bad[:40]:
                log('   wrong: PC %s | paired %s | true %s | %s'
                    % (exe.names.get(p), '/'.join(xnames[x])[:60], '/'.join(xnames[truth[p]])[:60], k))

    # ---- output ----------------------------------------------------------------------------------
    kinds = collections.Counter()
    gain = collections.Counter()
    with open(prefix + '-pairs.txt', 'w', encoding='utf-8') as f:
        for title, pairs in (('sure', [(p, x, final_ev[(p, x)]) for p, x in sorted(p2x.items())]),
                             ('guess', [(p, v[0], v[2]) for p, v in sorted(guesses.items())])):
            for p, x, ev in pairs:
                pname = exe.names.get(p)
                k = pc_kind(pname)
                lab = label(p, x, ev)
                kinds[(title, lab)] += 1
                if k != 'real':
                    gain[(title, lab)] += 1
                shared = sorted(s[1] for s in (p_strs.get(p, set()) & x_strs.get(x, set())))
                f.write('%s\t0x%07X\t%08X\t%s\t%s\t%s\t%s\t%s\t%s\n' % (title, p, x, lab, k, pname, ' | '.join(xnames[x]),
                                                                   ' '.join(sorted(set(n for n, o in X['names'][x]))),
                                                                   repr(shared[:3])))
    log('pairs by evidence (count, and how many name a PC function that had no real name):')
    for k, n in sorted(kinds.items(), key=lambda kv: (kv[0][0] != 'sure', -kv[1])):
        log('   %-6s %-34s %6d  %6d' % (k[0], k[1], n, gain[k]))
    for title in ('sure', 'guess'):
        log('%s: %d pairs, %d give a new name' % (title, sum(n for k, n in kinds.items() if k[0] == title),
                                                  sum(n for k, n in gain.items() if k[0] == title)))


if __name__ == '__main__':
    main()
