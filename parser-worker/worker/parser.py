from __future__ import annotations
import ast
import re
from dataclasses import dataclass

@dataclass
class ParsedSymbol:
    kind: str
    name: str
    qualified_name: str
    line_start: int
    line_end: int

@dataclass
class ImportRef:
    raw: str
    kind: str='import'

@dataclass
class ParseResult:
    symbols: list[ParsedSymbol]
    imports: list[ImportRef]

JS_IMPORT_RE=re.compile(r"(?:import\s+.*?\s+from\s+|import\s*\(|require\s*\(|import\s+)\s*['\"]([^'\"]+)['\"]")
JS_CLASS_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)",re.M)
JS_FUNC_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(",re.M)
JS_ARROW_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^\n]*\)\s*=>",re.M)

def parse_file(path: str,language: str,content: str)->ParseResult:
    if language=='python':return _parse_python(path,content)
    if language in {'javascript','typescript'}:return _parse_js_ts(path,content)
    return ParseResult([],[])

def _parse_python(path,content):
    try:tree=ast.parse(content)
    except (SyntaxError,ValueError,RecursionError):return ParseResult([],[])
    symbols=[]; imports=[]
    def walk(node,prefix='',parent_class=False):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            name=node.name;qn=f'{prefix}.{name}' if prefix else name
            kind='class' if isinstance(node,ast.ClassDef) else ('method' if parent_class else 'function')
            symbols.append(ParsedSymbol(kind,name,qn,node.lineno,node.end_lineno or node.lineno))
            for child in node.body:walk(child,qn,kind=='class')
            return
        for child in ast.iter_child_nodes(node):walk(child,prefix,parent_class)
    walk(tree)
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):imports.extend(ImportRef(a.name) for a in node.names)
        elif isinstance(node,ast.ImportFrom):
            dots='.'*node.level
            if node.module:imports.append(ImportRef(dots+node.module))
            elif dots:imports.extend(ImportRef(dots+a.name) for a in node.names if a.name!='*')
    return ParseResult(symbols,list({(i.raw,i.kind):i for i in imports}.values()))

def _parse_js_ts(path,content):
    symbols=[];imports=[ImportRef(m.group(1)) for m in JS_IMPORT_RE.finditer(content)]
    for kind,regex in [('class',JS_CLASS_RE),('function',JS_FUNC_RE),('function',JS_ARROW_RE)]:
        for m in regex.finditer(content):
            line=content.count('\n',0,m.start())+1
            # Declaration line only; no guessed closing brace or range.
            symbols.append(ParsedSymbol(kind,m.group(1),m.group(1),line,line))
    return ParseResult(symbols,imports)
