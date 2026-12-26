import io
import zipfile

from app.database import Base, SessionLocal, engine
from app.models import CodeFile, Dependency, Repository, Snapshot, Symbol
from test_auth import _auth_header, _make_user, client


def test_zip_index_extracts_php_java_csharp_and_python_symbols_and_import_edges():
    Base.metadata.create_all(bind=engine)
    owner = _make_user("multilang-index@example.com")
    files = {
        "app/Controllers/ProductController.php": "<?php\nnamespace App\\Controllers;\nuse App\\Models\\Product;\nrequire_once __DIR__ . '/../Models/Product.php';\nclass ProductController {\n public function index() { return Product::all(); }\n}\n",
        "app/Models/Product.php": "<?php\nnamespace App\\Models;\nclass Product {\n public static function all() { return []; }\n}\n",
        "java/src/com/example/OrderController.java": "package com.example;\nimport com.example.OrderService;\npublic class OrderController {\n public void index() { new OrderService(); }\n}\n",
        "java/src/com/example/OrderService.java": "package com.example;\npublic class OrderService {\n public void list() {}\n}\n",
        "csharp/Controllers/InvoiceController.cs": "using App.Services;\nnamespace App.Controllers;\npublic class InvoiceController {\n private InvoiceService service;\n public void Index() {}\n}\n",
        "csharp/Services/InvoiceService.cs": "namespace App.Services;\npublic class InvoiceService {\n public void List() {}\n}\n",
        "app/api.py": "from app.service import calculate\ndef endpoint():\n    return calculate(2)\n",
        "app/service.py": "def calculate(value):\n    return value * 2\n",
    }
    files["app/worker.py"] = "from . import (\n    service as svc,\n)\nasync def chạy():\n    return svc.calculate(2)\n"
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        for path, content in files.items():
            bundle.writestr(path, content)

    response = client.post(
        "/api/repos/upload-zip", headers=_auth_header(owner["access_token"]),
        files={"file": ("multilang.zip", archive.getvalue(), "application/zip")},
        data={"name": "multilang-index"},
    )
    assert response.status_code == 200, response.text
    repo_id = response.json()["repository_id"]

    with SessionLocal() as db:
        repo = db.get(Repository, repo_id)
        snapshot = db.query(Snapshot).filter_by(repository_id=repo_id).one()
        commit_sha = snapshot.commit_sha
        symbols = db.query(Symbol).filter_by(snapshot_id=snapshot.id).all()
        file_paths = {file.id: file.path for file in db.query(CodeFile).filter_by(snapshot_id=snapshot.id).all()}
        edges = {(edge.source_path, edge.target_path) for edge in
                 db.query(Dependency).filter_by(snapshot_id=snapshot.id).all()}

    by_path = {}
    for symbol in symbols:
        by_path.setdefault(file_paths[symbol.file_id], set()).add(symbol.name)
    assert ("app/worker.py", "app/service.py") in edges
    assert [(s.name, s.line_start, s.line_end) for s in symbols if file_paths[s.file_id] == "app/worker.py"] == [("chạy", 4, 5)]
    assert repo.primary_language in {"php", "java", "csharp", "python"}
    assert {"ProductController", "index"} <= by_path["app/Controllers/ProductController.php"]
    assert {"OrderController", "index"} <= by_path["java/src/com/example/OrderController.java"]
    assert {"InvoiceController", "Index"} <= by_path["csharp/Controllers/InvoiceController.cs"]
    assert "endpoint" in by_path["app/api.py"]
    assert ("app/Controllers/ProductController.php", "app/Models/Product.php") in edges
    assert ("java/src/com/example/OrderController.java", "java/src/com/example/OrderService.java") in edges
    assert ("csharp/Controllers/InvoiceController.cs", "csharp/Services/InvoiceService.cs") in edges
    assert ("app/api.py", "app/service.py") in edges

    analysis = client.get(
        f"/api/repos/{repo_id}/analysis", params={"commit_sha": commit_sha},
        headers=_auth_header(owner["access_token"]),
    )
    assert analysis.status_code == 200, analysis.text
    ranking = {row["path"]: row for row in analysis.json()["importance"]["files"]}
    assert ranking["app/Controllers/ProductController.php"]["symbol_count"] >= 1
    assert ranking["app/Models/Product.php"]["in_degree"] >= 1
