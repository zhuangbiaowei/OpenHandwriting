"""Rank available reference glyphs by IDS structure and printed shape."""
import re
from functools import lru_cache
import numpy as np
from PIL import ImageOps, ImageFilter

OPS = "⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻"
ALIASES = dict(zip("氵扌亻讠饣钅忄礻衤灬", "水手人言食金心示衣火"))


def parse(expr):
    stream = iter(re.findall(r"&[^;]+;|.", expr.split("[")[0]))

    def node():
        c = next(stream)
        if c not in OPS:
            return ALIASES.get(c,c)
        return (c, *[node() for _ in range(3 if c in "⿲⿳" else 2)])
    try:
        tree = node()
        return tree if next(stream,None) is None else None
    except StopIteration:
        return None


def load_ids(path):
    table = {}
    with open(path,encoding="utf-8") as f:
        for line in f:
            fields = line.strip().split("\t")
            if len(fields) >= 3 and fields[0].startswith("U+"):
                variants = fields[2:]
                expr = next((s for s in variants if re.search(r"\[[A-Z]*G[A-Z]*\]",s)),variants[0])
                table[fields[1]] = parse(expr)
    return table


def parts(c, table):
    root = table.get(c) or c
    if isinstance(root,str):
        return "", {}, {root}
    direct, all_parts = {}, set()

    def visit(tree, depth):
        if depth > 3:
            return
        if isinstance(tree,str):
            all_parts.add(tree)
            sub = table.get(tree)
            if isinstance(sub,tuple):
                visit(sub,depth+1)
        else:
            for i, child in enumerate(tree[1:]):
                if depth == 0 and isinstance(child,str):
                    direct[(tree[0],i)] = child
                visit(child,depth+1)
    visit(root,0)
    return root[0], direct, all_parts


def selector(pool, table, template, count=8):
    pool = sorted(set(pool))

    @lru_cache(None)
    def info(c):
        ink = ImageOps.invert(template(c).convert("L")).filter(ImageFilter.GaussianBlur(4))
        v = np.asarray(ink.resize((16,16)),float).ravel()
        return (*parts(c,table), v/max(np.linalg.norm(v),1), v.sum())

    def choose(c):
        op, slots, tokens, v, area = info(c)
        ranked = []
        for r in pool:
            if r == c:
                continue
            other, fields, leaves, u, size = info(r)
            exact = [p for k,p in slots.items() if fields.get(k)==p]
            shared = sorted(tokens & leaves)
            shape = float(u @ v)*.7 + .3*min(size,area)/max(1,size,area)
            score = (3*len(exact) + 1.1*bool(op and op==other)
                     + 1.5*len(shared)/max(1,len(tokens|leaves))
                     + 1.2*(c in leaves or r in tokens) + shape)
            ranked.append(dict(char=r,score=round(score,6),same_slot=exact,shared=shared))
        if len(ranked)<count:
            raise ValueError("Insufficient references")
        return sorted(ranked,key=lambda x:-x["score"])[:count]
    return choose
