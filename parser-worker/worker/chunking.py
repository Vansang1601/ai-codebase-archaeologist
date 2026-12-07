from __future__ import annotations
from dataclasses import dataclass
from .parser import ParsedSymbol

@dataclass
class TextChunk:
    symbol_name: str|None
    line_start: int
    line_end: int
    content: str


def make_chunks(content: str, symbols: list[ParsedSymbol], max_lines: int=120, overlap: int=12) -> list[TextChunk]:
    if not 0<=overlap<max_lines: raise ValueError('Require 0 <= overlap < max_lines')
    lines=content.splitlines()
    if not lines: return []
    chunks=[]; covered=set()
    def add(start,end,name):
        cursor=start
        while cursor<=end:
            part_end=min(end,cursor+max_lines-1)
            chunks.append(TextChunk(name,cursor,part_end,'\n'.join(lines[cursor-1:part_end])))
            covered.update(range(cursor,part_end+1))
            if part_end==end: break
            cursor=part_end-overlap+1
    for sym in symbols:
        start=max(1,sym.line_start);end=min(len(lines),sym.line_end)
        if start<=end: add(start,end,sym.qualified_name)
    cursor=1
    while cursor<=len(lines):
        end=min(len(lines),cursor+max_lines-1)
        if any(i not in covered for i in range(cursor,end+1)):
            chunks.append(TextChunk(None,cursor,end,'\n'.join(lines[cursor-1:end])))
        if end==len(lines): break
        cursor=end-overlap+1
    return list({(c.symbol_name,c.line_start,c.line_end):c for c in chunks}.values())
