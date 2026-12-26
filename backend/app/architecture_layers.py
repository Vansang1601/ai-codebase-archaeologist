"""Universal language inference and mutually-exclusive architectural layer classification."""
from __future__ import annotations

from pathlib import PurePosixPath
from typing import Iterable


EXT_TO_LANG: dict[str, str] = {
    ".py": "python",
    ".pyw": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".php": "php",
    ".phtml": "php",
    ".java": "java",
    ".jsp": "jsp",
    ".jspx": "jsp",
    ".cs": "csharp",
    ".vb": "vbnet",
    ".fs": "fsharp",
    ".fsx": "fsharp",
    ".cshtml": "razor",
    ".razor": "razor",
    ".aspx": "aspnet",
    ".ascx": "aspnet",
    ".master": "aspnet",
    ".xaml": "xaml",
    ".go": "go",
    ".rs": "rust",
    ".rb": "ruby",
    ".erb": "erb",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".dart": "dart",
    ".scala": "scala",
    ".lua": "lua",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".m": "objc",
    ".mm": "objc",
    ".r": "r",
    ".rmd": "r",
    ".pl": "perl",
    ".pm": "perl",
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hs": "haskell",
    ".clj": "clojure",
    ".cljs": "clojure",
    ".groovy": "groovy",
    ".gradle": "gradle",
    ".sol": "solidity",
    ".zig": "zig",
    ".nim": "nim",
    ".jl": "julia",
    ".f90": "fortran",
    ".pas": "pascal",
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".sass": "sass",
    ".less": "less",
    ".vue": "vue",
    ".svelte": "svelte",
    ".astro": "astro",
    ".twig": "twig",
    ".ejs": "ejs",
    ".hbs": "handlebars",
    ".handlebars": "handlebars",
    ".pug": "pug",
    ".jade": "pug",
    ".jinja": "jinja",
    ".jinja2": "jinja",
    ".j2": "jinja",
    ".liquid": "liquid",
    ".mustache": "mustache",
    ".haml": "haml",
    ".sql": "sql",
    ".prisma": "prisma",
    ".graphql": "graphql",
    ".gql": "graphql",
    ".proto": "protobuf",
    ".xml": "xml",
    ".csproj": "xml",
    ".vbproj": "xml",
    ".config": "xml",
    ".sln": "text",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".properties": "properties",
    ".conf": "conf",
    ".md": "markdown",
    ".mdx": "mdx",
    ".rst": "markdown",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".fish": "shell",
    ".ps1": "powershell",
    ".bat": "batch",
    ".cmd": "batch",
    ".dockerfile": "dockerfile",
    ".tf": "terraform",
    ".tfvars": "terraform",
    ".hcl": "hcl",
    ".cmake": "cmake",
    ".mk": "makefile",
    ".ipynb": "jupyter",
}

SPECIAL_NAME_TO_LANG: dict[str, str] = {
    "dockerfile": "dockerfile",
    "makefile": "makefile",
    "caddyfile": "caddyfile",
    "cmakelists.txt": "cmake",
    "gemfile": "ruby",
    "rakefile": "ruby",
    "podfile": "ruby",
    "vagrantfile": "ruby",
    ".htaccess": "apache",
}

LANGUAGE_DISPLAY: dict[str, str] = {
    "python": "Python",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "php": "PHP",
    "blade": "Blade (PHP)",
    "java": "Java",
    "jsp": "JSP",
    "csharp": "C#",
    "vbnet": "VB.NET",
    "fsharp": "F#",
    "razor": "Razor",
    "aspnet": "ASP.NET",
    "xaml": "XAML",
    "go": "Go",
    "rust": "Rust",
    "ruby": "Ruby",
    "erb": "ERB",
    "kotlin": "Kotlin",
    "swift": "Swift",
    "dart": "Dart",
    "scala": "Scala",
    "lua": "Lua",
    "c": "C",
    "cpp": "C++",
    "objc": "Objective-C",
    "r": "R",
    "perl": "Perl",
    "elixir": "Elixir",
    "erlang": "Erlang",
    "haskell": "Haskell",
    "clojure": "Clojure",
    "groovy": "Groovy",
    "gradle": "Gradle",
    "solidity": "Solidity",
    "zig": "Zig",
    "nim": "Nim",
    "julia": "Julia",
    "fortran": "Fortran",
    "pascal": "Pascal",
    "html": "HTML",
    "css": "CSS",
    "scss": "SCSS",
    "sass": "Sass",
    "less": "Less",
    "vue": "Vue",
    "svelte": "Svelte",
    "astro": "Astro",
    "twig": "Twig",
    "ejs": "EJS",
    "handlebars": "Handlebars",
    "pug": "Pug",
    "jinja": "Jinja",
    "liquid": "Liquid",
    "mustache": "Mustache",
    "haml": "Haml",
    "sql": "SQL",
    "prisma": "Prisma",
    "graphql": "GraphQL",
    "protobuf": "Protobuf",
    "xml": "XML",
    "json": "JSON",
    "yaml": "YAML",
    "toml": "TOML",
    "ini": "INI",
    "properties": "Properties",
    "conf": "Config",
    "markdown": "Markdown",
    "mdx": "MDX",
    "shell": "Shell",
    "powershell": "PowerShell",
    "batch": "Batch",
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "caddyfile": "Caddyfile",
    "terraform": "Terraform",
    "hcl": "HCL",
    "cmake": "CMake",
    "apache": "Apache Config",
    "jupyter": "Jupyter Notebook",
}

TECH_DISPLAY_LANGS = {
    "php", "blade", "python", "typescript", "javascript", "csharp", "vbnet", "fsharp",
    "go", "rust", "java", "jsp", "razor", "aspnet", "xaml", "ruby", "sql", "dart",
    "kotlin", "swift", "scala", "lua", "c", "cpp", "objc", "r", "elixir", "haskell",
    "groovy", "solidity", "zig", "vue", "svelte", "astro", "html", "css", "scss", "sass", "less",
}

_FRONTEND_EXTS = {
    ".tsx", ".jsx", ".vue", ".svelte", ".astro",
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".jsp", ".jspx", ".cshtml", ".razor", ".aspx", ".ascx", ".master",
    ".twig", ".ejs", ".hbs", ".handlebars", ".pug", ".jade", ".erb", ".haml",
    ".jinja", ".jinja2", ".j2", ".liquid", ".mustache", ".xaml", ".phtml",
}

_DATABASE_EXTS = {".sql", ".prisma", ".dbml"}

_BACKEND_LANG_EXTS = {
    ".php", ".py", ".java", ".cs", ".vb", ".fs", ".go", ".rs", ".rb",
    ".kt", ".scala", ".c", ".cpp", ".cc", ".ex", ".exs", ".erl", ".hs", ".groovy", ".pl",
}

_INFRA_NAMES = {
    "dockerfile", "docker-compose.yml", "docker-compose.yaml", "caddyfile",
    "nginx.conf", "makefile", "jenkinsfile", ".htaccess", "procfile", "vercel.json", "netlify.toml",
}

_VENDOR_HINTS = (
    "/lib/", "/libs/", "/vendor/", "/plugins/", "/third_party/", "/third-party/",
    "bootstrap", "jquery", "owl.carousel", "owl.theme", "fontawesome", "font-awesome",
    "lightbox", "waypoints", "easing", "popper", "swiper", "slick", "animate.min",
)

_FRONTEND_SEGMENTS = {
    "views", "view", "templates", "template", "components", "component",
    "pages", "page", "screens", "screen", "layouts", "layout", "partials", "partial",
    "widgets", "widget", "ui", "gui", "forms", "form", "winforms",
    "assets", "static", "styles", "stylesheets", "css", "scss", "frontend", "client", "web", "webapp",
}

_DATABASE_SEGMENTS = {
    "models", "model", "dal", "dao", "repositories", "repository", "repos",
    "entities", "entity", "migrations", "migration", "alembic",
    "database", "databases", "db", "schema", "schemas", "prisma", "seeds", "seeders", "sql",
}

_BACKEND_SEGMENTS = {
    "controllers", "controller", "api", "routes", "route", "routers", "router",
    "handlers", "handler", "services", "service", "bll", "bus", "business",
    "core", "middleware", "middlewares", "servlets", "servlet", "backend", "server",
    "worker", "workers", "jobs", "actions", "usecases", "domain", "security", "auth",
    "config", "configs", "utils", "helpers", "guards", "filters", "interceptors", "providers",
}

_NON_LAYER_NAMES = {
    "license", "license.txt", "license.md", "readme", "readme.md", "readme.txt",
    ".gitignore", ".gitattributes", ".editorconfig", "changelog.md", "contributing.md",
}


def infer_file_language(path: str, stored_lang: str | None = None) -> str:
    """Return normalized canonical language key, repairing legacy 'text'/'other' entries from path."""
    norm_stored = (stored_lang or "").strip().lower()
    norm_path = (path or "").replace("\\", "/")
    p = PurePosixPath(norm_path)
    name_low = p.name.lower()

    if name_low.endswith(".blade.php"):
        return "blade"
    if name_low in SPECIAL_NAME_TO_LANG:
        return SPECIAL_NAME_TO_LANG[name_low]

    ext = p.suffix.lower()
    inferred = EXT_TO_LANG.get(ext, "")

    if inferred == "jsp" and norm_stored == "java":
        return inferred

    # Always prefer accurate extension inference when stored language is generic/empty/text
    if not norm_stored or norm_stored in {"text", "other", "unknown", "plain"}:
        return inferred or (norm_stored or "text")
    return norm_stored


def display_language(lang_key: str) -> str:
    low = (lang_key or "").strip().lower()
    return LANGUAGE_DISPLAY.get(low, low.capitalize() if low else "Other")


def is_vendor_or_minified(path: str) -> bool:
    low = "/" + (path or "").replace("\\", "/").lower().lstrip("/")
    if ".min." in low:
        return True
    return any(hint in low for hint in _VENDOR_HINTS)


def classify_file_layer(path: str, content: str = "", language: str = "") -> str | None:
    """Classify a file into a single primary layer: 'frontend' | 'backend' | 'database' | 'infra' | None."""
    norm = (path or "").replace("\\", "/").strip("/")
    low = norm.lower()
    parts = [seg for seg in low.split("/") if seg]
    if not parts:
        return None
    name = parts[-1]
    dir_parts = set(parts[:-1])
    ext = PurePosixPath(low).suffix.lower()

    if name in _NON_LAYER_NAMES:
        return None

    # 0. Infrastructure / DevOps files
    if (
        name in _INFRA_NAMES
        or name.startswith("docker-compose")
        or ".github/workflows/" in low
        or ext in {".dockerfile", ".tf", ".tfvars", ".hcl"}
        or any(seg in dir_parts for seg in ("k8s", "helm", "terraform", "deploy", "infra"))
    ):
        return "infra"

    # 1. Next.js / SvelteKit / Nuxt explicit API route inside frontend/app -> backend
    if (
        name in {"route.ts", "route.js", "route.mts", "route.mjs"}
        and ("api" in dir_parts or "app" in dir_parts)
    ) or ("pages/api/" in low) or ("/api/" in f"/{low}" and ext in {".ts", ".js", ".php", ".py"}):
        if not dir_parts.intersection({"views", "view", "templates", "components"}):
            return "backend"

    # 2. Explicit Database / ORM / Data Access layer
    if ext in _DATABASE_EXTS:
        return "database"
    if (
        dir_parts.intersection(_DATABASE_SEGMENTS)
        and not dir_parts.intersection({"views", "view", "templates", "components", "assets"})
    ):
        return "database"
    if any(
        name.endswith(sfx)
        for sfx in (
            "model.php", "model.ts", "model.js", "dao.java", "dal.cs", "dto.cs",
            "repository.java", "repository.cs", "repository.ts", "dbcontext.cs",
            "database.php", "database.py", "database.ts", "database.js",
            "models.py", "schema.py", "schemas.py", "db.py", "db.ts", "db.js", "db.php",
        )
    ):
        return "database"

    # 3. Explicit Frontend UI layer
    if ext in _FRONTEND_EXTS:
        return "frontend"
    # Views / Templates / Layouts / Assets / GUI / Forms folders (even for .php, .js, .cs!)
    if dir_parts.intersection(_FRONTEND_SEGMENTS):
        # Guard: if path is e.g. app/Controllers/Admin/WebController.php, controller wins over generic segment
        if not dir_parts.intersection({"controllers", "controller", "services", "service", "bll", "bus", "dal", "dao", "models", "model", "api", "servlets", "servlet"}):
            return "frontend"
    # C# WinForms / Desktop UI naming patterns
    if ext == ".cs" and (
        name.endswith(".designer.cs")
        or name.startswith(("form", "frm", "uc_", "uc", "dlg"))
        or "using system.windows.forms" in (content or "").lower()[:600]
    ):
        return "frontend"
    # Next.js / React App Router files under app/ ONLY when JS/TS page/layout/component
    if "app" in dir_parts and ext in {".ts", ".js"} and name in {
        "page.ts", "page.js", "layout.ts", "layout.js", "loading.ts", "error.ts", "template.ts",
    }:
        return "frontend"
    # PHP file outside controllers/core/models/config/api that directly renders HTML document
    if ext == ".php" and not dir_parts.intersection(_BACKEND_SEGMENTS | _DATABASE_SEGMENTS):
        head = (content or "")[:2000].lower()
        if "<!doctype html" in head or "<html" in head:
            return "frontend"

    # 4. Explicit Backend / Business Logic / API layer
    if dir_parts.intersection(_BACKEND_SEGMENTS):
        return "backend"
    if ext in _BACKEND_LANG_EXTS:
        return "backend"

    # JS / TS files not in frontend folders: inspect content for server-side handlers (NEVER browser fetch!)
    if ext in {".js", ".ts", ".mjs", ".cjs", ".mts", ".cts"}:
        body = content or ""
        if is_vendor_or_minified(norm):
            return "frontend"
        if any(
            sig in body
            for sig in (
                "express()", "new Fastify", "NestFactory", "@Controller(",
                "createServer(", "app.listen(", "router.get(", "router.post(",
                "app.get(", "app.post(", "app.put(", "app.delete(",
                "module.exports", "export async function GET", "export async function POST",
                "prisma.", "mongoose.", "pg.Pool", "mysql2",
            )
        ):
            return "backend"
        if any(sig in body for sig in ("document.", "window.", "localStorage", "addEventListener", "jQuery", "$(", "React.")):
            return "frontend"
        # Default remaining project JS/TS scripts to frontend unless in server/backend
        return "frontend"

    return None


def _sample_sort_key(path: str) -> tuple[int, int, str]:
    """Put primary application source files ahead of minified/vendor libraries."""
    return (1 if is_vendor_or_minified(path) else 0, path.count("/"), path.lower())


def classify_architecture_layers(
    files: Iterable,
    tech_stack: Iterable[str],
    is_vi: bool = True,
    max_samples: int = 6,
) -> tuple[list[dict], dict[str, list]]:
    """Return (architecture_layers payload, grouped file lists by layer id)."""
    groups: dict[str, list] = {"frontend": [], "backend": [], "database": [], "infra": []}
    for f in files:
        layer = classify_file_layer(getattr(f, "path", ""), getattr(f, "content", "") or "", getattr(f, "language", "") or "")
        if layer in groups:
            groups[layer].append(f)

    for key in groups:
        groups[key].sort(key=lambda item: _sample_sort_key(item.path))

    infra_techs = sorted(
        t for t in set(tech_stack)
        if t in {
            "PostgreSQL", "MySQL", "MariaDB", "SQL Server", "SQLite", "MongoDB",
            "Redis", "Docker", "Kubernetes", "Nginx", "Firebase", "Supabase", "AWS",
        }
    )
    infra_samples = infra_techs[:max_samples] or [f.path for f in groups["infra"][:max_samples]]
    infra_count = len(infra_techs) + (len(groups["infra"]) if not infra_techs else 0)

    layers = [
        {
            "id": "frontend",
            "label": "Frontend UI",
            "count": len(groups["frontend"]),
            "samples": [f.path for f in groups["frontend"][:max_samples]],
        },
        {
            "id": "backend",
            "label": "Backend & API",
            "count": len(groups["backend"]),
            "samples": [f.path for f in groups["backend"][:max_samples]],
        },
        {
            "id": "database",
            "label": "Database & ORM",
            "count": len(groups["database"]),
            "samples": [f.path for f in groups["database"][:max_samples]],
        },
        {
            "id": "external",
            "label": "Dịch vụ & Hạ tầng" if is_vi else "Services & Infrastructure",
            "count": infra_count,
            "samples": infra_samples,
        },
    ]
    return layers, groups
