from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
from .config import get_settings

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build", "target",
    ".next", ".cache", ".venv", "venv", "__pycache__", "coverage", ".idea", ".vscode",
    "obj", "bin", "__macosx", ".ssh", ".aws", ".pytest_cache", ".mypy_cache",
}
SECRET_NAMES = {
    ".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials.json",
}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
TEXT_SUFFIXES = {
    ".py", ".pyw", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts",
    ".java", ".kt", ".kts", ".go", ".rs", ".cs", ".vb", ".fs", ".fsx",
    ".php", ".phtml", ".rb", ".erb", ".swift", ".dart", ".scala", ".lua",
    ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".hh", ".m", ".mm",
    ".r", ".rmd", ".pl", ".pm", ".ex", ".exs", ".erl", ".hs", ".clj", ".cljs",
    ".groovy", ".gradle", ".sol", ".zig", ".nim", ".jl", ".f90", ".pas",
    ".vue", ".svelte", ".astro", ".md", ".mdx", ".rst", ".txt",
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".properties",
    ".xml", ".csproj", ".vbproj", ".sln", ".config", ".xaml",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".jinja", ".jinja2", ".j2", ".jsp", ".jspx", ".cshtml", ".razor",
    ".aspx", ".ascx", ".master", ".twig", ".ejs", ".hbs", ".handlebars",
    ".pug", ".jade", ".haml", ".liquid", ".mustache",
    ".sql", ".graphql", ".gql", ".proto", ".prisma",
    ".sh", ".bash", ".zsh", ".fish", ".ps1", ".bat", ".cmd",
    ".dockerfile", ".tf", ".tfvars", ".hcl", ".cmake", ".mk", ".ipynb",
}
SPECIAL_TEXT_NAMES = {
    "Dockerfile", "Makefile", "README", "LICENSE", ".gitignore", ".env.example",
    "Caddyfile", "CMakeLists.txt", "Gemfile", "Rakefile", "Podfile", ".htaccess",
}


@dataclass
class ScannedFile:
    path: str
    language: str
    size_bytes: int
    line_count: int
    content_hash: str
    content: str


def language_for(path: Path) -> str:
    name_low = path.name.lower()
    if name_low.endswith(".blade.php"):
        return "blade"
    special = {
        "dockerfile": "dockerfile", "caddyfile": "caddyfile", "makefile": "makefile",
        "cmakelists.txt": "cmake", "gemfile": "ruby", "rakefile": "ruby",
        "podfile": "ruby", ".htaccess": "apache",
    }
    if name_low in special:
        return special[name_low]
    suffix = path.suffix.lower()
    return {
        ".py": "python", ".pyw": "python", ".pyi": "python",
        ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
        ".java": "java", ".go": "go", ".rs": "rust",
        ".cs": "csharp", ".vb": "vbnet", ".fs": "fsharp", ".fsx": "fsharp",
        ".php": "php", ".phtml": "php", ".rb": "ruby", ".erb": "erb",
        ".md": "markdown", ".mdx": "mdx", ".rst": "markdown", ".sql": "sql",
        ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".dart": "dart",
        ".scala": "scala", ".lua": "lua",
        ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
        ".m": "objc", ".mm": "objc", ".r": "r", ".rmd": "r",
        ".pl": "perl", ".pm": "perl", ".ex": "elixir", ".exs": "elixir", ".erl": "erlang",
        ".hs": "haskell", ".clj": "clojure", ".cljs": "clojure",
        ".groovy": "groovy", ".gradle": "gradle", ".sol": "solidity",
        ".zig": "zig", ".nim": "nim", ".jl": "julia", ".f90": "fortran", ".pas": "pascal",
        ".html": "html", ".htm": "html", ".jinja": "jinja", ".jinja2": "jinja", ".j2": "jinja",
        ".cshtml": "razor", ".razor": "razor", ".aspx": "aspnet", ".ascx": "aspnet", ".master": "aspnet",
        ".xaml": "xaml", ".jsp": "jsp", ".jspx": "jsp",
        ".vue": "vue", ".svelte": "svelte", ".astro": "astro",
        ".twig": "twig", ".ejs": "ejs", ".hbs": "handlebars", ".handlebars": "handlebars",
        ".pug": "pug", ".jade": "pug", ".haml": "haml", ".liquid": "liquid", ".mustache": "mustache",
        ".css": "css", ".scss": "scss", ".sass": "sass", ".less": "less",
        ".xml": "xml", ".csproj": "xml", ".vbproj": "xml", ".config": "xml",
        ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
        ".ini": "ini", ".cfg": "ini", ".conf": "conf", ".properties": "properties",
        ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".fish": "shell",
        ".ps1": "powershell", ".bat": "batch", ".cmd": "batch",
        ".dockerfile": "dockerfile", ".tf": "terraform", ".tfvars": "terraform", ".hcl": "hcl",
        ".cmake": "cmake", ".mk": "makefile", ".ipynb": "jupyter",
        ".prisma": "prisma", ".proto": "protobuf", ".gql": "graphql", ".graphql": "graphql",
    }.get(suffix, "text")


def scan_repository(root: Path) -> tuple[list[ScannedFile], dict[str, int]]:
    settings = get_settings()
    root = root.resolve(strict=True)
    files: list[ScannedFile] = []
    skipped = {"read_error": 0, "excluded_dir": 0, "symlink": 0, "secret": 0, "large": 0, "binary_or_unsupported": 0, "limit": 0}
    def walk_source():
        for directory, dirs, names in os.walk(root):
            readable_dirs = []
            for name in sorted(dirs):
                if name.casefold() in EXCLUDED_DIRS:
                    skipped["excluded_dir"] += 1
                elif (Path(directory) / name).is_symlink():
                    skipped["symlink"] += 1
                else:
                    readable_dirs.append(name)
            dirs[:] = readable_dirs
            yield from (Path(directory) / name for name in sorted(names))

    for path in walk_source():
        if len(files) >= settings.max_repo_files:
            skipped["limit"] += 1
            break
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            skipped["symlink"] += 1
            continue
        if any(part in EXCLUDED_DIRS for part in rel_parts[:-1]):
            continue
        if not path.is_file():
            continue
        if path.is_symlink():
            skipped["symlink"] += 1
            continue
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(root)
        except ValueError:
            skipped["symlink"] += 1
            continue
        name_lower = path.name.lower()
        if name_lower in SECRET_NAMES or path.suffix.lower() in SECRET_SUFFIXES:
            skipped["secret"] += 1
            continue
        try:
            size = path.stat().st_size
        except OSError:
            skipped["read_error"] += 1
            continue
        if size > settings.max_file_bytes:
            skipped["large"] += 1
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in SPECIAL_TEXT_NAMES:
            skipped["binary_or_unsupported"] += 1
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            skipped["read_error"] += 1
            continue
        if b"\x00" in raw[:4096]:
            skipped["binary_or_unsupported"] += 1
            continue
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            content = raw.decode("utf-8", errors="replace")
        rel = path.relative_to(root).as_posix()
        files.append(ScannedFile(
            path=rel,
            language=language_for(path),
            size_bytes=size,
            line_count=max(1, content.count("\n") + 1),
            content_hash=hashlib.sha256(raw).hexdigest(),
            content=content,
        ))
    return files, skipped
