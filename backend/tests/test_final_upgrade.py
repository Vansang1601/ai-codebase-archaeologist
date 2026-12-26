import io
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from app.database import Base, engine
from app.erd_extractor import extract_erd_from_files
from test_auth import client, _make_user, _auth_header
from test_essential_features import _build_fullstack_zip


def test_orm_matches_all_foreign_keys():
    files = [SimpleNamespace(path=p.name, content=p.read_text(encoding="utf8"))
             for p in (Path(__file__).resolve().parents[1] / "app").glob("*.py")]
    erd = extract_erd_from_files(files)
    actual = {(r["from_table"],r["from_column"],r["to_table"],r["to_column"]) for r in erd["relations"]}
    expected = {(t.name,k.parent.name,k.column.table.name,k.column.name)
                for t in Base.metadata.tables.values() for k in t.foreign_keys}
    assert {t["name"] for t in erd["tables"]} == set(Base.metadata.tables)
    assert actual == expected


def test_composite():
    src = """class Parent(Base):
    __tablename__ = "parent"
    a = Column(Integer)
    b = Column(Integer)
    __table_args__ = (PrimaryKeyConstraint('a','b'),)
links = Table("links", metadata,
    Column('a',Integer,primary_key=True), Column('b', Integer,primary_key=True),
    ForeignKeyConstraint(['a','b'], ['parent.a','parent.b']))
"""
    result = extract_erd_from_files([SimpleNamespace(path="db.py", content=src)])
    assert len(result["relations"]) == 2
    assert all(c["is_pk"] for t in result["tables"] for c in t["columns"])


def test_live_upload_pipeline(tmp_path, monkeypatch):
    import sys
    root = Path(__file__).resolve().parents[2]
    if not (root / "parser-worker").exists():
        import pytest
        pytest.skip("Run in source checkout")
    monkeypatch.syspath_prepend(str(root / "parser-worker"))
    from worker import pipeline
    monkeypatch.setattr(pipeline.get_settings(),"repo_workdir",str(tmp_path))
    monkeypatch.setenv("EMBEDDING_MODEL","")
    from app.database import SessionLocal
    from app.models import AnalysisJob
    assert engine.dialect.name == 'sqlite'
    Base.metadata.create_all(engine)
    h = _auth_header(_make_user(f"{uuid4().hex}@example.com")["access_token"])
    raw = _build_fullstack_zip()
    url = "/api/source-uploads"
    url += "/" + client.post(url,headers=h,json={"filename":"sample.zip","size_bytes":len(raw)}).json()["upload_id"]
    client.put(url+"/parts/0",content=raw,headers=h).raise_for_status()
    job = client.post(url+"/complete",headers=h).json()
    with SessionLocal() as db:
        j = db.get(AnalysisJob,job["job_id"])
        j.status="running"
        db.commit()
        pipeline.run_job(db,j)
    repo = "/api/repos/"+job["repository_id"]
    assert any(x["kind"]=="api_call" for x in client.get(repo+"/graph",headers=h).json()["edges"])
    impact = client.post(repo+"/impact",headers=h,json={"target_path":"backend/orders.py","depth":3}).json()
    assert "frontend/src/app/page.tsx" in impact["affected"]
    preview = client.get(repo+"/export/preview",headers=h).json()
    assert "Python" in str(preview)
    assert "frontend/src/lib/api.ts" in str(preview)
    from pypdf import PdfReader
    for fmt, signature in (("pdf",b"%PDF"),("docx",b"PK"),("md",b"#")):
        output = client.get(repo+"/export/report?format="+fmt,headers=h)
        assert output.content.startswith(signature)
    short = client.get(repo+"/export/report?template=summary1p",headers=h)
    assert len(PdfReader(io.BytesIO(short.content)).pages)==1

def test_production_email_session_and_recovery(monkeypatch):
    from app import auth_routes as routes
    from app.main import app
    from fastapi.testclient import TestClient
    Base.metadata.create_all(engine)
    settings = routes.get_settings()
    for key, value in {"environment":"production", "allow_dev_login":False, "smtp_host":"mail.invalid",
                       "smtp_from":"tests@example.com", "allowed_email_domains":"example.com"}.items():
        monkeypatch.setattr(settings,key,value)
    sent={}
    monkeypatch.setattr(routes,"_send_code",lambda address,code,purpose: sent.update({purpose:code}))
    email = f"{uuid4().hex}@example.com"
    creds = {"email":email,"password":uuid4().hex}
    with TestClient(app,base_url="https://testserver") as web:
        def post(action,**body):
            return web.post("/api/auth/"+action,json=body)
        assert post("register",**creds).status_code==400
        assert post("email-code",email=email,purpose="register").status_code==200
        assert post("register",**creds,code=sent["register"]).status_code==200
        assert web.cookies.get("session_token")
        assert web.get("/api/auth/me").status_code==200
        assert post("logout").status_code==200
        assert web.get("/api/auth/me").status_code==401
        response=post("login",**creds)
        assert response.status_code==200 and not response.json()["access_token"]
        assert "HttpOnly" in response.headers["set-cookie"] and "Secure" in response.headers["set-cookie"]
        assert post("email-code",email=email,purpose="reset").status_code==200
        new = dict(email=email,password=uuid4().hex,code=sent["reset"])
        assert post("reset-password",**new).status_code==200
        assert web.get("/api/auth/me").status_code==401
        assert post("reset-password",**new).status_code==400
        assert post("login",**creds).status_code==401
        assert post("login",email=email,password=new["password"]).status_code==200


def test_chat_history_scopes_and_order():
    Base.metadata.create_all(engine)
    h1,h2=[_auth_header(_make_user(f"{uuid4().hex}@example.com")["access_token"]) for _ in range(2)]
    url="/api/chat/history/general"
    for headers in (h1,h2):
        assert client.post("/api/chat",headers=headers,json={"message":"Xin chào","stream":False,"session_id":"one"}).status_code==200
    assert client.patch(url,headers=h1,json={"session_id":"one","title":"Hướng dẫn"}).status_code==200
    def rows(h):
        return client.get(url,headers=h).json()["messages"]
    assert [m["role"] for m in rows(h1)]==["user","assistant"]
    assert all(m["title"]=="Hướng dẫn" for m in rows(h1))
    assert not rows(h2)[0]["title"]
    assert client.delete("/api/chat/history",headers=h1).status_code==400
    assert client.delete("/api/chat/history?confirm=true",headers=h1).status_code==200
    assert not rows(h1) and len(rows(h2))==2


def test_render_route_includes_sql_and_shared_helper():
    from app.flow_graph import extract_e2e_flows
    files=[("src/views.py","python",'''def render(template, sql):
    return template
@app.get("/catalog")
def catalog():
    return render("products.html", "SELECT * FROM products")
'''),("src/templates/products.html","html","<ul>{{items}}</ul>"),
           ("db.sql","sql","CREATE TABLE products (id INTEGER PRIMARY KEY);")]
    flow=extract_e2e_flows(files,[], "abc")["flows"][0]
    assert flow["frontend"]["path"]=="src/templates/products.html"
    assert flow["services"][0]["handler"]=="render"
    assert flow["data_models"][0]["path"]=="db.sql"

def test_read_only_sql_math():
    from app.static_calculations import add_calculations
    files=[("api.py","python",'sql = "SELECT x.qty - COUNT(y.id) FROM orders x LEFT JOIN items y ON x.id=y.parent_id GROUP BY x.id"'),
           ("schema.sql","sql","CREATE TABLE orders(id INTEGER, qty INTEGER); CREATE TABLE items(id INTEGER, parent_id INTEGER); INSERT INTO orders VALUES (7,9); INSERT INTO items VALUES (1,7),(2,7);")]
    flow={"backend":{"path":"api.py","line_start":1,"line_end":1},"data_models":[{"path":"schema.sql"}]}
    result=add_calculations({"flows":[flow]},files)
    assert result["flows"][0]["calculation"]["rows"]==[{"key":"7","amount":9,"count":2}]


def test_erd_excludes_name_only_and_handles_optional_unique():
    code="CREATE TABLE a(id INTEGER PRIMARY KEY); CREATE TABLE b(id INTEGER, a_id INTEGER UNIQUE REFERENCES a(id), other_id INTEGER);"
    result=extract_erd_from_files([SimpleNamespace(path="db.sql",content=code)])
    assert len(result["relations"])==1
    rel=result["relations"][0]
    assert rel["optional"] and rel["cardinality"]=="1:1"

def test_safe_short_navigation():
    from app.website_agent import direct_target
    for q,dest in (("sc code đâu","code"),("cho xem erd","erd"),("mở sơ đồ code","dependencies"),("mở hướng dẫn","guide")):
        assert direct_target(q)==dest
    assert direct_target("đừng mở sơ đồ code") is None


def test_unseen_project_view_title_exact_output_lines_and_non_api_calls():
    from app.flow_graph import extract_e2e_flows
    from app.static_calculations import add_calculations

    template_lines = [
        "<!doctype html>",
        "<html>",
        "<head><title>Quản lý kho sách</title></head>",
        "<body>",
        "  <header><h1>Số sách còn trong kho</h1></header>",
        "  <p>Mô tả kho</p>",
        "  <p>Ghi chú 1</p>",
        "  <p>Ghi chú 2</p>",
        "  <p>Ghi chú 3</p>",
        "  <p>Ghi chú 4</p>",
        "  <p>Ghi chú 5</p>",
        "  <section>",
        "    <ul id='stock'>",
        "      {{items}}",
        "    </ul>",
        "  </section>",
        "</body></html>",
    ]
    files = [
        ("backend/server.py", "python", '''def render(tpl, sql):
    return tpl

@app.get("/stock")
def available_books():
    sql = "SELECT b.copies - COUNT(l.id) FROM books b LEFT JOIN loans l ON b.id = l.book_id GROUP BY b.id"
    return render("stock.html", sql)

@app.post("/borrow")
def borrow_book():
    return {"ok": True}
'''),
        ("backend/templates/stock.html", "html", "\n".join(template_lines)),
        ("frontend/borrow.ts", "typescript", "export function borrow() { return fetch('/borrow', { method: 'POST' }); }\n"),
        ("backend/schema.sql", "sql", """CREATE TABLE books (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    copies INTEGER NOT NULL
);
CREATE TABLE loans (
    id INTEGER PRIMARY KEY,
    book_id INTEGER REFERENCES books(id)
);
INSERT INTO books (id, title, copies) VALUES (1, 'Clean Code', 12);
INSERT INTO loans (id, book_id) VALUES (1, 1);
INSERT INTO loans (id, book_id) VALUES (2, 1);
"""),
    ]
    pack = add_calculations(extract_e2e_flows(files, [], "deadbeef"), files)
    stock_flow = next(f for f in pack["flows"] if f["route"] == "/stock")
    assert stock_flow["title"] == "Số sách còn trong kho"
    assert stock_flow["frontend"]["line_start"] == 13 and stock_flow["frontend"]["line_end"] == 15
    assert stock_flow["calculation"]["rows"] == [{"key": "1", "amount": 12, "count": 2, "label": "Clean Code"}]
    borrow_flow = next(f for f in pack["flows"] if f["route"] == "/borrow")
    assert borrow_flow["frontend"]["path"] == "frontend/borrow.ts"

    # Also verify commutative LEFT JOIN condition (ON child.fk = parent.pk) and ORDER BY
    files_rev = [
        ("backend/server.py", "python", '''@app.get("/stock")
def available_books():
    sql = """
        SELECT b.id, b.title, (b.copies - COUNT(l.id)) AS remaining
        FROM books b LEFT JOIN loans l ON l.book_id = b.id
        GROUP BY b.id ORDER BY b.id
    """
    return render("stock.html", sql)
'''),
        *files[1:],
    ]
    pack_rev = add_calculations(extract_e2e_flows(files_rev, [], "deadbeef"), files_rev)
    stock_rev = next(f for f in pack_rev["flows"] if f["route"] == "/stock")
    assert stock_rev["calculation"]["rows"] == [{"key": "1", "amount": 12, "count": 2, "label": "Clean Code"}]


def test_php_ecommerce_summary_and_deep_impact():
    from app.database import SessionLocal
    from app.models import CodeFile, Repository, Snapshot
    from app.main import snapshot_summary

    Base.metadata.create_all(engine)
    user = _make_user(f"php_{uuid4().hex}@example.com")
    h = _auth_header(user["access_token"])
    with SessionLocal() as db:
        repo = Repository(
            tenant_id=user["tenant_id"],
            canonical_url=f"zip://local/{uuid4().hex}",
            owner="local-zip",
            name="SourceCode",
            display_name="SourceCode",
            default_branch="zip-upload",
            status="ready",
        )
        db.add(repo)
        db.flush()
        snap = Snapshot(repository_id=repo.id, commit_sha=uuid4().hex, branch="zip-upload", status="ready", file_count=5)
        db.add(snap)
        db.flush()
        php_files = [
            ("Models/Product.php", "php", "<?php\nclass ProductModel {\n  public function findProduct($pdo, $id) {\n    return $pdo->query('SELECT * FROM products WHERE id=' . intval($id));\n  }\n  public function decrementStock($pdo, $id) {\n    return $pdo->exec('UPDATE products SET stock = stock - 1 WHERE id=' . intval($id));\n  }\n}\n"),
            ("Controllers/CheckoutController.php", "php", "<?php\nrequire_once '../Models/Product.php';\nclass CheckoutController {\n  public function placeOrder($pdo, $id) {\n    $m = new ProductModel();\n    $m->decrementStock($pdo, $id);\n    $pdo->exec('INSERT INTO orders (product_id) VALUES (' . intval($id) . ')');\n  }\n}\n"),
            ("Admin/AdminProductController.php", "php", "<?php\nrequire_once '../Models/Product.php';\nclass AdminProductController {\n  public function listProducts($pdo) {\n    $m = new ProductModel();\n    return $m->findProduct($pdo, 1);\n  }\n}\n"),
            ("views/checkout.php", "php", "<html><body><h1>Thanh toán đơn hàng</h1><form method='POST' action='Controllers/CheckoutController.php'></form></body></html>\n"),
            ("database.sql", "sql", "CREATE TABLE products (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(120), stock INT);\nCREATE TABLE orders (id INT AUTO_INCREMENT PRIMARY KEY, product_id INT);\n"),
        ]
        for p, lg, content in php_files:
            db.add(CodeFile(snapshot_id=snap.id, path=p, language=lg, size_bytes=len(content), line_count=content.count("\n") + 1, content_hash=uuid4().hex, content=content))
        db.commit()
        repo_id = repo.id
        summary = snapshot_summary(db, repo, snap, lang="vi")

    assert "PHP" in summary["technologies"], summary["technologies"]
    assert "Thư viện" not in summary["app_kind_label"], summary["app_kind_label"]
    assert "Thương mại Điện tử" in summary["app_kind_label"] or "Bán hàng" in summary["app_kind_label"], summary["app_kind_label"]
    assert "thư viện" not in summary["what_it_does"].lower(), summary["what_it_does"]

    imp = client.post(f"/api/repos/{repo_id}/impact", headers=h, json={"target_path": "Models/Product.php", "depth": 3})
    assert imp.status_code == 200, imp.text
    data = imp.json()
    assert "Controllers/CheckoutController.php" in data["affected"], data
    assert "Admin/AdminProductController.php" in data["affected"], data
    assert data["risk_level"] in ("high", "medium"), data
    assert any(t["table"] == "products" and t["writes_data"] for t in data["affected_tables"]), data["affected_tables"]
    assert len(data["symbol_callers"]) >= 1, data["symbol_callers"]
    assert len(data["affected_routes"]) >= 1, data["affected_routes"]
    assert len(data["test_checklist"]) >= 2, data["test_checklist"]


def test_java_servlet_routes_and_concrete_feature_details():
    from app.database import SessionLocal
    from app.flow_graph import extract_e2e_flows
    from app.main import snapshot_summary
    from app.models import CodeFile, Repository, Snapshot

    Base.metadata.create_all(engine)
    user = _make_user(f"java_{uuid4().hex}@example.com")
    java_files = [
        ("src/main/java/servlet/BookCheckoutServlet.java", "java", '@WebServlet("/book-checkout")\npublic class BookCheckoutServlet extends HttpServlet {\n  protected void doGet(HttpServletRequest req, HttpServletResponse resp) {\n    req.getRequestDispatcher("/book_checkout.jsp").forward(req, resp);\n  }\n  protected void doPost(HttpServletRequest req, HttpServletResponse resp) {\n    String sql = "INSERT INTO book_orders (user_id) VALUES (?)";\n  }\n}\n'),
        ("src/main/java/servlet/AdminPaymentServlet.java", "java", '@WebServlet("/admin/payments")\npublic class AdminPaymentServlet extends HttpServlet {\n  protected void doGet(HttpServletRequest req, HttpServletResponse resp) {\n    String sql = "SELECT * FROM payments";\n  }\n}\n'),
        ("src/main/java/servlet/FlashcardServlet.java", "java", '@WebServlet("/flashcards")\npublic class FlashcardServlet extends HttpServlet {\n  protected void doGet(HttpServletRequest req, HttpServletResponse resp) {\n    String sql = "SELECT * FROM flashcards";\n  }\n}\n'),
        ("src/main/java/service/HaneulAIService.java", "java", "public class HaneulAIService { public String askKorean(String q) { return q; } }\n"),
        ("src/main/java/servlet/AdminDashboardServlet.java", "java", '@WebServlet("/admin/dashboard")\npublic class AdminDashboardServlet extends HttpServlet { protected void doGet(HttpServletRequest req, HttpServletResponse resp) {} }\n'),
        ("src/main/java/dao/LearningDashboardDAO.java", "java", 'public class LearningDashboardDAO { String q = "SELECT * FROM user_progress"; }\n'),
        ("src/main/webapp/book_checkout.jsp", "jsp", "<html><body><h1>Thanh toán mua sách</h1></body></html>\n"),
    ]
    e2e = extract_e2e_flows(java_files, [], "cafebabe")
    assert e2e["summary"]["total_routes"] >= 4, e2e["summary"]
    checkout_flow = next(f for f in e2e["flows"] if f["route"] == "/book-checkout")
    assert checkout_flow["frontend"] and checkout_flow["frontend"]["path"].endswith("book_checkout.jsp")
    assert checkout_flow["title"] == "Thanh toán mua sách"

    with SessionLocal() as db:
        repo = Repository(
            tenant_id=user["tenant_id"],
            canonical_url=f"zip://local/{uuid4().hex}",
            owner="local-zip",
            name="HaneulKorean",
            display_name="HaneulKorean",
            default_branch="zip-upload",
            status="ready",
        )
        db.add(repo)
        db.flush()
        snap = Snapshot(repository_id=repo.id, commit_sha=uuid4().hex, branch="zip-upload", status="ready", file_count=len(java_files))
        db.add(snap)
        db.flush()
        for p, lg, content in java_files:
            db.add(CodeFile(snapshot_id=snap.id, path=p, language=lg, size_bytes=len(content), line_count=content.count("\n") + 1, content_hash=uuid4().hex, content=content))
        db.commit()
        summary = snapshot_summary(db, repo, snap, lang="vi")

    caps = {c["id"]: c for c in summary["domain_capabilities"]}
    assert "commerce" in caps and len(caps["commerce"]["actions"]) >= 2, caps
    assert any("Đặt mua sách" in a["title"] for a in caps["commerce"]["actions"]), caps["commerce"]["actions"]
    assert "admin_report" in caps and "Xuất báo cáo" not in caps["admin_report"]["title"], caps["admin_report"]
    assert all("Endpoint ROUTE" not in fc["title"] for fc in summary["feature_cards"]), summary["feature_cards"]


def test_analysis_auto_discovers_project_name_exposes_root_entry_and_renames():
    from app.database import SessionLocal
    from app.models import AnalysisJob, CodeFile, Repository, Snapshot
    from app.uploads import SourceUpload

    Base.metadata.create_all(engine)
    user = _make_user(f"rename_{uuid4().hex}@example.com")
    h = _auth_header(user["access_token"])
    with SessionLocal() as db:
        repo = Repository(
            tenant_id=user["tenant_id"],
            canonical_url=f"zip://local/{uuid4().hex}",
            owner="local-zip",
            name="SourceCode",
            display_name="SourceCode",
            default_branch="zip-upload",
            status="ready",
        )
        db.add(repo)
        db.flush()
        snap_sha = uuid4().hex
        snap = Snapshot(repository_id=repo.id, commit_sha=snap_sha, branch="zip-upload", status="ready", file_count=4)
        db.add(snap)
        db.flush()
        job = AnalysisJob(
            repository_id=repo.id,
            tenant_id=user["tenant_id"],
            status="completed",
            snapshot_id=snap.id,
        )
        db.add(job)
        db.flush()
        db.add(SourceUpload(
            tenant_id=user["tenant_id"],
            filename="SourceCode.zip",
            source_mode="zip",
            size_bytes=2048,
            received=2048,
            job_id=job.id,
        ))
        files = [
            ("SourceCode/index.php", "php", "<?php\nrequire_once __DIR__ . '/app/Controllers/ProductController.php';\n$router->add('/shop', 'ProductController', 'index');\n$router->add('/cart/add', 'CartController', 'add');\n"),
            (
                "SourceCode/app/Views/layouts/header.php",
                "php",
                "<!DOCTYPE html><html><head>\n"
                "<title><?= isset($pageTitle) ? htmlspecialchars($pageTitle) . ' - Fruitables' : 'Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch' ?></title>\n"
                "</head><body><nav>Fruitables</nav></body></html>\n",
            ),
            ("SourceCode/app/Controllers/ProductController.php", "php", "<?php\nclass ProductController {\n  public function index() {\n    return $this->query('SELECT * FROM products');\n  }\n}\n"),
            ("SourceCode/app/Controllers/CartController.php", "php", "<?php\nclass CartController {\n  public function add() {\n    $pid = $_POST['product_id'] ?? 0;\n    return $this->query('INSERT INTO orders (product_id) VALUES (?)');\n  }\n}\n"),
            ("SourceCode/app/Views/products/index.php", "php", "<h1>Sản phẩm</h1><form method='POST' action='/cart/add'></form>\n"),
        ]
        for p, lg, content in files:
            db.add(CodeFile(
                snapshot_id=snap.id,
                path=p,
                language=lg,
                size_bytes=len(content),
                line_count=content.count("\n") + 1,
                content_hash=uuid4().hex,
                content=content,
            ))
        db.commit()
        repo_id = repo.id

    res = client.get(f"/api/repos/{repo_id}/analysis?commit_sha={snap_sha}", headers=h)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"
    assert body["overview"]["title"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"
    assert body["overview"]["archive_name"] == "SourceCode.zip"
    assert body["overview"]["source_mode"] == "zip"
    assert body["overview"]["has_custom_name"] is False
    assert body["overview"]["root_entry_path"] == "SourceCode/index.php"
    assert body["overview"]["what_it_does"].startswith("Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch ")

    repo_res = client.get(f"/api/repos/{repo_id}", headers=h)
    assert repo_res.status_code == 200
    assert repo_res.json()["display_name"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"

    patch_res = client.patch(f"/api/repos/{repo_id}", headers=h, json={"display_name": "Nông Sản Sạch Fruitables"})
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["display_name"] == "Nông Sản Sạch Fruitables"

    res2 = client.get(f"/api/repos/{repo_id}/analysis?commit_sha={snap_sha}", headers=h)
    assert res2.status_code == 200, res2.text
    body2 = res2.json()
    assert body2["name"] == "Nông Sản Sạch Fruitables"
    assert body2["overview"]["has_custom_name"] is True
    assert body2["overview"]["archive_name"] == "SourceCode.zip"
    assert body2["overview"]["root_entry_path"] == "SourceCode/index.php"
    assert body2["overview"]["what_it_does"].startswith("Nông Sản Sạch Fruitables ")

    reset_res = client.patch(f"/api/repos/{repo_id}", headers=h, json={"display_name": ""})
    assert reset_res.status_code == 200
    assert reset_res.json()["display_name"] is None

    res3 = client.get(f"/api/repos/{repo_id}/analysis?commit_sha={snap_sha}", headers=h)
    assert res3.status_code == 200
    assert res3.json()["name"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"
    assert res3.json()["overview"]["has_custom_name"] is False


def test_superseded_auto_name_upgrades_while_explicit_custom_name_stays_pinned():
    from app.database import SessionLocal
    from app.models import CodeFile, Repository, Snapshot

    Base.metadata.create_all(engine)
    user = _make_user(f"upgrade_name_{uuid4().hex}@example.com")
    h = _auth_header(user["access_token"])
    with SessionLocal() as db:
        repo = Repository(
            tenant_id=user["tenant_id"],
            canonical_url=f"zip://local/{uuid4().hex}",
            owner="local-zip",
            name="HaneulKorean",
            display_name="Haneul Admin",
            default_branch="zip-upload",
            status="ready",
        )
        db.add(repo)
        db.flush()
        snap_sha = uuid4().hex
        snap = Snapshot(repository_id=repo.id, commit_sha=snap_sha, branch="zip-upload", status="ready", file_count=4)
        db.add(snap)
        db.flush()
        for p, lg, content in [
            ("src/main/webapp/admin_catalog.jsp", "jsp", "<html><head><title>Kho học liệu · Haneul Admin</title></head></html>\n"),
            ("src/main/webapp/books.jsp", "jsp", "<html><head><title>Nhà sách · Haneul Korean</title></head></html>\n"),
            ("src/main/webapp/grammar.jsp", "jsp", "<html><head><title>Ngữ pháp · Haneul Korean</title></head></html>\n"),
            ("src/main/webapp/index.jsp", "jsp", "<html><head><title>Haneul Korean · Học tiếng Hàn</title></head></html>\n"),
        ]:
            db.add(CodeFile(snapshot_id=snap.id, path=p, language=lg, size_bytes=len(content), line_count=2, content_hash=uuid4().hex, content=content))
        db.commit()
        repo_id = repo.id

    res = client.get(f"/api/repos/{repo_id}/analysis?commit_sha={snap_sha}", headers=h)
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "Haneul Korean"
    assert res.json()["overview"]["has_custom_name"] is False

    # User explicitly choosing "Haneul Admin" via PATCH must stay pinned
    pin = client.patch(f"/api/repos/{repo_id}", headers=h, json={"display_name": "Haneul Admin"})
    assert pin.status_code == 200
    res_pinned = client.get(f"/api/repos/{repo_id}/analysis?commit_sha={snap_sha}", headers=h)
    assert res_pinned.status_code == 200
    assert res_pinned.json()["name"] == "Haneul Admin"
    assert res_pinned.json()["overview"]["has_custom_name"] is True
