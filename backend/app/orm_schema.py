"""Read SQLAlchemy declarations as data. Never import a scanned project."""
import ast


def name(node):
    return getattr(node, "id", getattr(node, "attr", ""))


def literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ""


def schema(content):
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError):
        return
    aliases = {a.asname: a.name for stmt in tree.body if isinstance(stmt, ast.ImportFrom)
               for a in stmt.names if a.asname}

    def kind(expr):
        key = name(expr.func) if isinstance(expr, ast.Call) else ""
        return aliases.get(key, key)

    for node in tree.body:
        table = ""
        declarations = []
        if isinstance(node, ast.ClassDef):
            for stmt in node.body:
                if not isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                    continue
                field = name(stmt.target if isinstance(stmt, ast.AnnAssign) else stmt.targets[0])
                if field == "__tablename__":
                    table = literal(stmt.value)
                elif field == "__table_args__" and isinstance(stmt.value, ast.Tuple):
                    declarations.extend(("", v, "") for v in stmt.value.elts)
                elif kind(stmt.value) in ("Column", "mapped_column"):
                    annotation = getattr(stmt, "annotation", None)
                    if isinstance(annotation, ast.Subscript) and name(annotation.value) == "Mapped":
                        annotation = annotation.slice
                    declarations.append((field, stmt.value, ast.unparse(annotation) if annotation else ""))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and kind(node.value) == "Table":
            if len(node.value.args) < 2:
                continue
            table = literal(node.value.args[0])
            declarations = [("", arg, "") for arg in node.value.args[2:]]
        if not table:
            continue
        columns, primary, refs = {}, set(), []
        unique, indexed = set(), set()
        for field, call, annotation in declarations:
            op = kind(call)
            if not op:
                continue
            args = list(call.args)
            if op == "PrimaryKeyConstraint":
                primary.update(map(literal, args))
            elif op == "UniqueConstraint" and len(args)==1:
                unique.add(literal(args[0]))
            elif op == "Index":
                indexed.update(literal(arg) for arg in args[1:])
            elif op == "ForeignKeyConstraint" and len(args) >= 2:
                local, remote = (getattr(arg, "elts", []) for arg in args[:2])
                if len(local) == len(remote):
                    refs.extend((literal(x), literal(y), call.lineno) for x, y in zip(local, remote))
            elif op in ("Column", "mapped_column"):
                opts = {kw.arg: kw.value for kw in call.keywords}
                if args and literal(args[0]):
                    field = literal(args.pop(0))
                field = literal(opts.get("name")) or field
                if not field:
                    continue
                if getattr(opts.get("primary_key"), "value", False):
                    primary.add(field)
                refs.extend((field, literal(arg.args[0]), arg.lineno) for arg in args
                            if kind(arg) == "ForeignKey" and arg.args)
                typ = next((kind(arg) or name(arg) for arg in args if kind(arg) != "ForeignKey"), "")
                columns[field] = dict(name=field, type=(typ or annotation or "unknown")[:48],
                                      is_fk=False, is_pk=False, fk_target="", line_start=call.lineno,
                                      unique=bool(getattr(opts.get("unique"),"value",False)),
                                      indexed=bool(getattr(opts.get("index"),"value",False)),
                                      nullable=getattr(opts.get("nullable"), "value",
                                                       not annotation or "Optional" in annotation or "None" in annotation))
        for key in primary & columns.keys():
            columns[key].update(is_pk=True, nullable=False)
        for key,col in columns.items():
            col["unique"] |= key in unique
            col["indexed"] |= key in indexed
        relations = []
        for key, target, line in refs:
            if key in columns and "." in target:
                parent, col = target.split(".")[-2:]
                columns[key].update(is_fk=True, fk_target=target)
                relations.append((key, parent, col, line))
        if columns:
            yield table, node.lineno, list(columns.values()), relations
