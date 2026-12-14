"""Helpers the x360 scripts share: tidy a demangled name, split it, say what kind of name the PC list has."""
import re


def norm(s):
    s = s.replace(' __ptr64', '').replace('class ', '').replace('struct ', '').replace('enum ', '')
    return re.sub(r'\s+', ' ', s).strip()


def method_of(name):
    """'A::B<C::D>::f' -> 'f' (the last part outside template brackets)."""
    depth = 0
    last = 0
    i = 0
    while i < len(name):
        c = name[i]
        if c == '<':
            depth += 1
        elif c == '>':
            depth -= 1
        elif c == ':' and depth == 0 and name[i:i + 2] == '::':
            last = i + 2
            i += 1
        i += 1
    return name[last:]


def class_of(name):
    m = method_of(name)
    return name[:len(name) - len(m) - 2] if len(m) < len(name) else ''


PLACEHOLDER = re.compile(r'^(vf\d+|vfshared_.*|sub_[0-9A-F]+.*|stub_.*)$')


def pc_kind(name):
    if name is None:
        return 'none'
    m = method_of(name)
    m = re.sub(r'_x\d+$', '', m)
    if PLACEHOLDER.match(m) or name.startswith('sub_') or name.startswith('stub_'):
        return 'placeholder'
    if m.endswith('?'):
        return 'guess'
    if "adjustor{" in name:
        return 'real'
    return 'real'
