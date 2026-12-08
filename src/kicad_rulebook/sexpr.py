"""Minimal S-expression reader for KiCad files (.kicad_sch, .kicad_pcb, .kicad_dru).

Returns nested Python lists. Atoms stay strings; use ``num()`` to convert.
"""
from __future__ import annotations

import re
from typing import Iterator, List, Union

Node = Union[str, List["Node"]]

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)


def parse(text: str) -> list:
    stack: list = [[]]
    pos, n = 0, len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            if text[pos:].strip() == "":
                break
            raise ValueError(f"bad s-expression near offset {pos}")
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        elif m.group(3) is not None:
            stack[-1].append(m.group(3).replace('\\"', '"').replace("\\\\", "\\"))
        elif m.group(4) is not None:
            stack[-1].append(m.group(4))
    if len(stack) != 1 or not stack[0]:
        raise ValueError("unbalanced s-expression")
    return stack[0][0]


def load(path) -> list:
    with open(path, encoding="utf-8") as f:
        return parse(f.read())


def tag(node) -> str:
    return node[0] if isinstance(node, list) and node and isinstance(node[0], str) else ""


def children(node, name: str) -> Iterator[list]:
    for c in node[1:] if isinstance(node, list) else ():
        if isinstance(c, list) and c and c[0] == name:
            yield c


def child(node, name: str):
    return next(children(node, name), None)


def value(node, name: str, default=None, idx: int = 1):
    c = child(node, name)
    if c is None or len(c) <= idx:
        return default
    return c[idx]


def num(x, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def walk(node) -> Iterator[list]:
    """Every list node, depth first."""
    if isinstance(node, list):
        yield node
        for c in node[1:]:
            if isinstance(c, list):
                yield from walk(c)
