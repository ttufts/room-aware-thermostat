"""Minimal S-expression reader/writer for KiCad files."""
import re

_TOK = re.compile(r'\s*(?:(\()|(\))|("(?:[^"\\]|\\.)*")|([^\s()"]+))')


class Sym(str):
    """Bare (unquoted) atom."""


def parse(text):
    stack, cur = [], []
    pos = 0
    while True:
        m = _TOK.match(text, pos)
        if not m or m.end() == pos:
            break
        pos = m.end()
        o, c, s, a = m.groups()
        if o:
            stack.append(cur)
            cur = []
        elif c:
            done, cur = cur, stack.pop()
            cur.append(done)
        elif s is not None:
            cur.append(s[1:-1].replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(Sym(a))
    return cur[0]


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def dump(x, ind=0):
    if isinstance(x, list):
        simple = all(not isinstance(i, list) for i in x)
        if simple:
            return "(" + " ".join(dump(i) for i in x) + ")"
        head = [dump(i) for i in x if not isinstance(i, list)]
        out = "(" + " ".join(head)
        for i in x:
            if isinstance(i, list):
                out += "\n" + "\t" * (ind + 1) + dump(i, ind + 1)
        return out + "\n" + "\t" * ind + ")"
    if isinstance(x, Sym):
        return str(x)
    if isinstance(x, (int, float)):
        return f"{x:g}" if isinstance(x, float) else str(x)
    return q(x)


def find(x, key):
    return [i for i in x if isinstance(i, list) and i and i[0] == key]


def first(x, key):
    r = find(x, key)
    return r[0] if r else None
