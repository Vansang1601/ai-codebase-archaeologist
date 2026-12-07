from __future__ import annotations
from pathlib import PurePosixPath
import posixpath
from .parser import ImportRef


def resolve_import(source_path: str, raw: str, available_paths: set[str]) -> str|None:
    if not raw: return None
    source=PurePosixPath(source_path)
    def find(paths):
        for path in paths:
            norm=posixpath.normpath(path)
            if norm in available_paths and norm!=source_path: return norm
        return None
    if source.suffix=='.py':
        if raw.startswith('.'):
            dots=len(raw)-len(raw.lstrip('.')); parent=source.parent
            if dots>len(parent.parts)+1: return None
            for _ in range(dots-1): parent=parent.parent
            base=(parent / raw[dots:].replace('.','/')).as_posix()
            return find([base+'.py',base+'/__init__.py'])
        module=raw.replace('.','/')
        for root in ('','src','backend','parser-worker'):
            base=posixpath.join(root,module)
            match=find([base+'.py',base+'/__init__.py'])
            if match: return match
        # Only use unambiguous suffix fallback (e.g. conventional src layout).
        hits=sorted(p for p in available_paths if p!=source_path and (p.endswith('/'+module+'.py') or p.endswith('/'+module+'/__init__.py')))
        return hits[0] if len(hits)==1 else None
    if raw.startswith('.'):
        base=posixpath.normpath((source.parent/raw).as_posix())
        candidates=[base]+[base+x for x in ('.ts','.tsx','.js','.jsx','.mjs','.cjs')]+[base+'/index'+x for x in ('.ts','.tsx','.js','.jsx')]
        if base.endswith('.js'): candidates += [base[:-3]+'.ts',base[:-3]+'.tsx']
        return find(candidates)
    return None


def build_dependencies(source_path: str, imports: list[ImportRef], available_paths: set[str]) -> list[tuple[str,str]]:
    out=[];seen=set()
    for ref in imports:
        target=resolve_import(source_path,ref.raw,available_paths)
        if target and target not in seen:
            seen.add(target);out.append((target,ref.kind))
    return out
