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
PHP_INCLUDE_RE=re.compile(r"\b(?:require_once|require|include_once|include)\s*\(?\s*(?:__DIR__\s*\.\s*|dirname\([^)]*\)\s*\.\s*|[A-Z_]+_PATH\s*\.\s*|BASE_PATH\s*\.\s*|ROOT_PATH\s*\.\s*)?['\"]([^'\"]+\.php)['\"]", re.I)
PHP_USE_RE=re.compile(r"(?m)^\s*use\s+([A-Za-z_][A-Za-z0-9_\\]+)")
JAVA_IMPORT_RE=re.compile(r"(?m)^\s*import\s+(?:static\s+)?([A-Za-z_][A-Za-z0-9_.]+)\s*;")
CSHARP_USING_RE=re.compile(r"(?m)^\s*using\s+([A-Za-z_][A-Za-z0-9_.]+)\s*;")
GO_IMPORT_RE=re.compile(r'"([A-Za-z0-9_.\-/]+)"')
RUBY_REQ_RE=re.compile(r"\brequire_relative\s+['\"]([^'\"]+)['\"]")
C_INCLUDE_RE=re.compile(r'(?m)^\s*#\s*include\s*"([^"]+)"')
JS_CLASS_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)",re.M)
JS_FUNC_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(",re.M)
JS_ARROW_RE=re.compile(r"^[ \t]*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^\n]*\)\s*=>",re.M)

def parse_file(path: str,language: str,content: str)->ParseResult:
    if language=='python':return _parse_python(path,content)
    grammar = {
        ".tsx": "tsx", ".jsx": "javascript", ".cs": "csharp", ".kt": "kotlin", ".kts": "kotlin",
        ".scala": "scala", ".lua": "lua", ".swift": "swift", ".dart": "dart", ".rb": "ruby",
        ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp",
        ".sh": "bash", ".bash": "bash", ".scss": "scss", ".r": "r", ".ex": "elixir", ".exs": "elixir",
        ".hs": "haskell", ".pl": "perl", ".groovy": "groovy", ".zig": "zig", ".phtml": "php",
    }.get("." + path.rsplit(".", 1)[-1].lower(), "php" if language == "blade" else language)
    if grammar in {
        "tsx", "typescript", "javascript", "java", "csharp", "go", "rust", "php", "ruby",
        "kotlin", "scala", "swift", "dart", "lua", "sql", "bash", "css", "scss", "html",
        "c", "cpp", "r", "elixir", "haskell", "perl", "groovy", "zig",
    }:
        from tree_sitter_language_pack import get_parser
        try:
            root = get_parser(grammar).parse(content.encode("utf8")).root_node
        except (ValueError, LookupError):
            return ParseResult([], [])
        imports = _extract_lang_imports(language, content)
        symbols = []
        stack = [root]
        while stack:
            node = stack.pop()
            stack.extend(reversed(node.named_children))
            typ = node.type
            ident = node.child_by_field_name("name")
            if typ == "variable_declarator" and getattr(node.child_by_field_name("value"), "type", "") in ("arrow_function","function_expression"):
                typ = "function"
            if typ in {"class_declaration","interface_declaration","class_definition","class","struct_item","type_declaration","trait_item","enum_declaration",
                       "function","function_declaration","method_declaration","function_definition","method_definition","function_item","method","singleton_method","local_function_statement"}:
                ident = ident or next((x for x in node.named_children if "identifier" in x.type), None)
                if ident:
                    label = ident.text.decode("utf8","replace")[:200]
                    kind = "method" if "method" in typ else "function" if "function" in typ else "class"
                    symbols.append(ParsedSymbol(kind,label,label,node.start_point.row+1,node.end_point.row+1))
        return ParseResult(symbols,imports)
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

def _extract_lang_imports(language: str, content: str) -> list[ImportRef]:
    refs: list[ImportRef] = []
    if language in {"typescript", "javascript"}:
        refs.extend(ImportRef(m.group(1)) for m in JS_IMPORT_RE.finditer(content))
    elif language == "php":
        refs.extend(ImportRef(m.group(1), "include") for m in PHP_INCLUDE_RE.finditer(content))
        refs.extend(ImportRef(m.group(1), "use") for m in PHP_USE_RE.finditer(content))
    elif language == "java":
        refs.extend(ImportRef(m.group(1), "import") for m in JAVA_IMPORT_RE.finditer(content))
    elif language == "csharp":
        refs.extend(ImportRef(m.group(1), "using") for m in CSHARP_USING_RE.finditer(content))
    elif language == "ruby":
        refs.extend(ImportRef(m.group(1), "require") for m in RUBY_REQ_RE.finditer(content))
    elif language == "go":
        for blk in re.finditer(r"\bimport\s*(?:\(([^)]*)\)|(\"[^\"]+\"))", content, re.S):
            chunk = blk.group(1) or blk.group(2) or ""
            refs.extend(ImportRef(m.group(1), "import") for m in GO_IMPORT_RE.finditer(chunk))
    elif language in {"c", "cpp"}:
        refs.extend(ImportRef(m.group(1), "include") for m in C_INCLUDE_RE.finditer(content))
    return list({(r.raw, r.kind): r for r in refs}.values())


def _parse_js_ts(path,content):
    symbols=[];imports=[ImportRef(m.group(1)) for m in JS_IMPORT_RE.finditer(content)]
    for kind,regex in [('class',JS_CLASS_RE),('function',JS_FUNC_RE),('function',JS_ARROW_RE)]:
        for m in regex.finditer(content):
            line=content.count('\n',0,m.start())+1
            # Declaration line only; no guessed closing brace or range.
            symbols.append(ParsedSymbol(kind,m.group(1),m.group(1),line,line))
    return ParseResult(symbols,imports)
