from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.analysis_view import analyze
from app.erd_extractor import extract_erd_from_files
from app.source_range import SourceRange


def test_mysql_options_comments_and_composite_key():
    ddl = """-- CREATE TABLE fake (x INT);
CREATE TABLE basket(
  id INT AUTO_INCREMENT PRIMARY KEY,
  tenant INT, label VARCHAR(200) DEFAULT ');,'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE entry (
  id INT, tenant INT, bid INT,
  FOREIGN KEY (bid,tenant) REFERENCES basket(id,tenant)
) ENGINE=InnoDB;
INSERT INTO entry VALUES(1, 4, 6);"""
    schema = extract_erd_from_files([SimpleNamespace(path="schema.sql",content=ddl)])
    assert {t["name"]:len(t["columns"]) for t in schema["tables"]} == {"basket":3,"entry":3}
    assert {(r["from_column"],r["to_column"]) for r in schema["relations"]} == {("bid","id"),("tenant","tenant")}
    assert all(r["line_start"]==8 for r in schema["relations"])


def test_application_orm_schema():
    paths = ("models.py","auth_models.py","uploads.py")
    folder = Path(__file__).resolve().parents[1]/"app"
    schema = extract_erd_from_files([SimpleNamespace(path=p,content=(folder/p).read_text(encoding="utf8")) for p in paths])
    assert len(schema["tables"])==22
    assert len(schema["relations"])==27
    keys={(r["from_table"],r["from_column"]) for r in schema["relations"]}
    assert {("tenants","owner_user_id"),("tenant_members","tenant_id"),("tenant_members","user_id"),
            ("github_installations","tenant_id"),("auth_audit_log","user_id")} <= keys


def test_java_routes_and_only_proven_queries():
    source = '''import org.StockDAO;
import org.Account;
@WebServlet(name = "StockPage", urlPatterns = {"/stock","/stock/edit"})
class StockPage {
    private StockDAO dao = new StockDAO();
    public void doGet() {
        dao.read();
        req.getRequestDispatcher("/stock.jsp").forward(req, resp);
    }
}'''
    dao = '''class StockDAO {
        void read() { query("SELECT * FROM stock"); }
        void other() { query("SELECT * FROM private_table"); }
    }'''
    rows = [("StockPage.java","java",source),("StockDAO.java","java",dao),
            ("model/Account.java","java","class Account {private int id;}"),
            ("web/stock.jsp","jsp","<title>Kho hàng</title>")]
    result = analyze(rows, [("StockPage.java",p,"import") for p,_,_ in rows[1:3]], "Test")
    assert (result["route_count"],result["api_count"],len(result["features"])) == (2,0,1)
    group = result["features"][0]
    assert group["name"] == "Kho hàng"
    assert [t["label"] for t in group["tables"]] == ["stock"]
    assert result["tables"] == 0
    assert any(e["kind"]=="call" and e["line"]==7 for e in result["edges"])


def test_named_servlets_disambiguate_a_shared_view_title():
    rows = [
        ("src/AdminCatalogServlet.java", "java", '''@WebServlet(name = "AdminCatalogServlet", urlPatterns = {"/admin/catalog", "/admin/catalog/edit"})
public class AdminCatalogServlet {
    public void doGet() { req.getRequestDispatcher("/admin/shared.jsp").forward(req, resp); }
}'''),
        ("src/AdminOrderServlet.java", "java", '''@WebServlet(name = "AdminOrderServlet", urlPatterns = {"/admin/orders"})
public class AdminOrderServlet {
    public void doGet() { req.getRequestDispatcher("/admin/shared.jsp").forward(req, resp); }
}'''),
        ("src/admin/shared.jsp", "jsp", "<html><head><title>Haneul Admin</title></head></html>"),
    ]
    result = analyze(rows, [], "HaneulKorean")
    assert result["route_count"] == 3
    assert {feature["name"] for feature in result["features"]} == {
        "Quản trị · Danh mục", "Quản trị · Đơn hàng"
    }
    assert all(feature["views"][0]["label"] == "Haneul Admin" for feature in result["features"])


def test_access_roles_are_not_inferred_as_product_audience():
    source = '''@RolesAllowed("ADMIN")
@WebServlet(name = "StaffServlet", urlPatterns = {"/admin/staff"})
public class StaffServlet {
    public void doGet() {}
}'''
    result = analyze([("StaffServlet.java", "java", source)], [], "Staff")
    assert [role["label"] for role in result["roles"]] == ["ADMIN"]
    assert result["overview"]["audience"] == []


def test_route_count_not_equal_to_api_or_features():
    rows = [("main.py","python",'''from fastapi import FastAPI
app = FastAPI(title="Garden")
@app.get("/api/plants")
def listing():
    return {"items":[]}
@app.post("/api/plants/new")
def create():
    return {"created":True}
'''),("entry.js","javascript",'fetch("/api/plants")')]
    facts = analyze(rows, [], "job2")
    assert facts["name"]=="Garden"
    assert len(facts["features"])==1
    assert facts["api_count"]==facts["route_count"]==2
    assert facts["edges"][0]["kind"]=="api_call"


def test_quality_points_at_real_imports():
    code = "package example;\n" + "".join(f"import org.X{i};\n" for i in range(8))
    rows = [("Y.java","java",code)] + [(f"X{i}.java","java",f"class X{i} {{}}") for i in range(8)]
    result = analyze(rows,[("Y.java",p,"import") for p,_,_ in rows[1:]],"Review")
    issue = next(i for i in result["issues"] if i["kind"]=="Phụ thuộc")
    assert issue["value"]==8
    assert {e["line_start"] for e in issue["evidence"]}==set(range(2,10))


def test_unicode_partial_selection_rejects_wrong_text_and_offsets():
    source="🪴đất\r\ncây"
    selected=SourceRange(path="garden.py",line_start=1,line_end=2,start_column=1,end_column=2,selected_text="đất\ncâ")
    assert selected.excerpt(source)==["đất","câ"]
    for patch in [dict(selected_text="other"),dict(end_column=30),dict(start_column=2),dict(line_end=3)]:
        with pytest.raises(HTTPException) as err:
            selected.model_copy(update=patch).excerpt(source)
        assert err.value.status_code==422

def test_package_wildcards_require_a_used_class_and_ignore_comments():
    from app.flow_graph import java_imports
    sources = {
        "app/Menu.java": "package app; import store.*;import system.Clock; class Menu { FoodDAO data; } // OrderDAO",
        "store/FoodDAO.java": "package store; class FoodDAO {}",
        "store/OrderDAO.java": "package store; class OrderDAO {}",
        "other/FoodDAO.java": "package other; class FoodDAO {}",
    }
    assert list(java_imports(sources)) == [("app/Menu.java","store/FoodDAO.java",1)]


def test_php_mvc_and_csharp_three_layer_analysis_view():
    php_rows = [
        ("index.php", "php", "<?php\n$router->add('/shop', 'ProductController', 'index');\n"),
        ("app/Controllers/ProductController.php", "php", "<?php\nrequire_once APP_PATH . '/Models/Product.php';\nclass ProductController {\n  public function index() {\n    $m = new Product();\n    $m->all();\n    $this->render('products/index', ['pageTitle' => 'Cửa Hàng']);\n  }\n}\n"),
        ("app/Models/Product.php", "php", "<?php\nclass Product {\n  public function all() { return $this->query('SELECT * FROM products'); }\n}\n"),
        ("app/Views/products/index.php", "php", "<h1>Cửa Hàng</h1>"),
        ("assets/css/style.css", "text", "body { color: #000; }"),
    ]
    php_out = analyze(php_rows, [], "SourceCode")
    assert php_out["route_count"] == 1
    assert len(php_out["features"]) == 1
    assert php_out["features"][0]["name"] == "Sản phẩm"
    assert php_out["features"][0]["name"] == "Sản phẩm" and "Text" not in php_out["languages"]
    assert any(l["id"] == "backend" and "app/Controllers/ProductController.php" in l["samples"] for l in php_out["architecture_layers"])
    assert any(l["id"] == "frontend" and "app/Views/products/index.php" in l["samples"] for l in php_out["architecture_layers"])

    cs_rows = [
        ("App/BLL/Patient_BLL.cs", "csharp", "using DAL;\nnamespace BLL {\n  public class Patient_BLL {\n    public static void getPatient() { Patient_DAL.getPatient(); }\n  }\n}\n"),
        ("App/DAL/Patient_DAL.cs", "csharp", "namespace DAL {\n  public class Patient_DAL {\n    public static void getPatient() { Exec(\"SELECT * FROM patient\"); }\n  }\n}\n"),
        ("App/Forms/frmMain.cs", "csharp", "using System.Windows.Forms;\nclass frmMain { void Load() { Patient_BLL.getPatient(); } }\n"),
        ("App/database.sql", "sql", "CREATE TABLE patient (pat_id INT PRIMARY KEY);"),
    ]
    cs_out = analyze(cs_rows, [], "FamilyDoctor")
    assert len(cs_out["features"]) == 1
    assert cs_out["features"][0]["name"] == "Patient"
    assert [t["label"] for t in cs_out["features"][0]["tables"]] == ["patient"]
    assert any(e["kind"] == "call" for e in cs_out["edges"])


def test_source_ast_edges_produce_useful_file_importance_for_legacy_php_snapshot():
    from app.file_importance import IndexedFile, rank_files

    rows = [
        ("core/Controller.php", "php", "<?php\nclass Controller {\n public function dispatch() {}\n}\n"),
        ("app/Controllers/ProductController.php", "php", "<?php\nrequire_once '../Models/Product.php';\nclass ProductController {\n public function index() {}\n}\n"),
        ("app/Models/Product.php", "php", "<?php\nclass Product {\n public function all() {}\n}\n"),
    ]
    facts = analyze(rows, [], "SourceCode")
    counts: dict[str, int] = {}
    first: dict[str, int] = {}
    for symbol in facts["symbols"]:
        path = symbol["path"]
        counts[path] = counts.get(path, 0) + 1
        first[path] = min(symbol["line_start"], first.get(path, symbol["line_start"]))
    ranking = rank_files(
        (IndexedFile(path, counts.get(path, 0), first.get(path)) for path, _, _ in rows),
        ((edge["source"], edge["target"]) for edge in facts["edges"]),
        limit=3,
    )
    by_path = {row["path"]: row for row in ranking}
    assert by_path["core/Controller.php"]["symbol_count"] >= 1
    assert by_path["app/Controllers/ProductController.php"]["symbol_count"] >= 1
    assert by_path["app/Models/Product.php"]["symbol_count"] >= 1
    assert by_path["app/Models/Product.php"]["in_degree"] >= 1


def test_discovers_project_name_from_layout_title_and_repeated_suffix():
    fruitables_rows = [
        ("index.php", "php", "<?php\n$router->add('/shop', 'ProductController', 'index');\n"),
        (
            "app/Views/layouts/header.php",
            "php",
            "<!DOCTYPE html><html><head>\n<meta charset='utf-8'>\n"
            "<title><?= isset($pageTitle) ? htmlspecialchars($pageTitle) . ' - Fruitables' : 'Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch' ?></title>\n"
            "</head><body>\n",
        ),
        ("app/Controllers/ProductController.php", "php", "<?php\nclass ProductController {\n  public function index() {}\n}\n"),
    ]
    out = analyze(fruitables_rows, [], "SourceCode")
    assert out["name"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"
    assert out["overview"]["suggested_name"] == "Fruitables - Cửa Hàng Rau Củ & Hoa Quả Sạch"
    assert out["overview"]["suggested_source"]["path"] == "app/Views/layouts/header.php"

    classroom_rows = [
        ("views/classes.html", "html", "<html><head><title>Danh sách lớp | Quản lý lớp học</title></head><body><h1>Lớp</h1></body></html>"),
        ("views/students.html", "html", "<html><head><title>Sinh viên | Quản lý lớp học</title></head><body><h1>SV</h1></body></html>"),
        ("views/attendance.html", "html", "<html><head><title>Điểm danh | Quản lý lớp học</title></head><body><h1>Điểm danh</h1></body></html>"),
    ]
    assert analyze(classroom_rows, [], "submission-852.zip")["name"] == analyze(classroom_rows, [], "job1")["name"]
    out_classroom = analyze(classroom_rows, [], "do-an")
    assert out_classroom["name"] == "Quản lý lớp học"
    assert out_classroom["overview"]["suggested_name"] == "Quản lý lớp học"

    slug_repo = analyze(classroom_rows, [], "Lop-hoc")
    assert slug_repo["name"] == "Lop-hoc"
    assert slug_repo["overview"]["suggested_name"] == "Quản lý lớp học"

    named_repo = analyze(classroom_rows, [], "SchoolPortal")
    assert named_repo["name"] == "SchoolPortal"
    assert named_repo["overview"]["suggested_name"] == "Quản lý lớp học"

    haneul_rows = [
        ("src/main/webapp/admin_catalog.jsp", "jsp", "<title>Kho học liệu · Haneul Admin</title>"),
        ("src/main/webapp/admin_payments.jsp", "jsp", "<title>Thanh toán · Haneul Admin</title>"),
        ("src/main/webapp/books.jsp", "jsp", "<title>Nhà sách · Haneul Korean</title>"),
        ("src/main/webapp/grammar.jsp", "jsp", "<title>Ngữ pháp · Haneul Korean</title>"),
        ("src/main/webapp/index.jsp", "jsp", "<title>Haneul Korean · Học tiếng Hàn</title>"),
    ]
    out_haneul = analyze(haneul_rows, [], "do-an")
    assert out_haneul["overview"]["suggested_name"] == "Haneul Korean"

    clinic_rows = [
        ("README.md", "markdown", "# Đồ án Công nghệ phần mềm - Sinh viên minh họa\n\n### Đề tài: <b> Xây dựng hệ thống quản lý phòng khám bác sĩ gia đình </b>\n"),
        ("FamilyDoctor/Forms/frmMain.Designer.cs", "csharp", 'partial class frmMain { void Init() { this.Text = "Family Doctor"; } }\n'),
    ]
    out_clinic = analyze(clinic_rows, [], "do-an")
    assert out_clinic["overview"]["suggested_name"] == "Hệ thống quản lý phòng khám bác sĩ gia đình"




def test_architecture_exposes_all_source_paths_beyond_preview_limit():
    rows = [(f"views/screen{i}.html", "html", "<body>Screen</body>") for i in range(9)]
    result = analyze(rows, [], "job1")
    ui = next(layer for layer in result["architecture_layers"] if layer["id"] == "frontend")
    assert ui["count"] == len(ui["samples"]) == 9
    assert set(ui["samples"]) == {path for path, _, _ in rows}


def test_legacy_jsp_is_not_counted_as_java_and_empty_layers_have_no_paths():
    result = analyze([("src/Entry.java", "java", "class Entry {}"),
                      ("views/page.jsp", "java", "<body>View</body>")], [], "job1")
    assert result["languages"] == {"Java": 1, "JSP": 1}
    for layer in result["architecture_layers"]:
        assert layer["count"] == len(layer["samples"])


def test_tarjan_components_and_closed_paths_on_deep_graph():
    from app.analysis_view import strongly_connected, cycles
    graph = {str(i): [str(i+1)] for i in range(2500)}
    graph["2499"].append("2497")
    graph["2500"] = ["2501"]
    graph["2501"] = ["2500"]
    groups = [set(g) for g in strongly_connected(graph) if len(g) > 1]
    assert groups == [{"2500", "2501"}, {"2497", "2498", "2499"}]
    paths = list(cycles(graph))
    assert len(paths) == 2
    for path in paths:
        assert path[0] == path[-1]
        assert all(b in graph[a] for a, b in zip(path, path[1:]))


def test_duplicate_tokens_ignore_spacing_and_preserve_quoted_strings():
    lines = [f"result_{i} = transform(value_{i}, 'one two')" for i in range(8)]
    compact = [line.replace(" = ", "=").replace(", ", ",") for line in lines]
    result = analyze([("a.py", "python", "\n".join(lines)),
                      ("b.py", "python", "\n".join(compact)),
                      ("c.py", "python", "\n".join(compact).replace("one two", "onetwo"))], [], "job1")
    matches = [i for i in result["issues"] if i["kind"] == "Trùng mã"]
    assert [(i["where"]["path"], i["evidence"][0]["path"]) for i in matches] == [("b.py", "a.py")]


def test_pagerank_scores_conserve_mass_and_prioritize_shared_target():
    from app.file_importance import IndexedFile, rank_files
    files = [IndexedFile(p) for p in ("a.py", "b.py", "c.py")]
    ranking = rank_files(files, [("a.py", "b.py"), ("c.py", "b.py")])
    assert ranking[0]["path"] == "b.py"
    assert sum(row["score"] for row in ranking) == pytest.approx(1)


def test_ignores_aux_tests_demos_and_regex_literals_in_primary_repo():
    rows = [
        ("backend/app/main.py", "python", '''from fastapi import FastAPI
app = FastAPI(title="Codebase Archaeologist")
TECH = {
    "Java Servlet": r"(?:javax|jakarta)\\.servlet",
    "ASP.NET Core": r"\\bMicrosoft\\.AspNetCore\\b",
    "Express": r"['\\"]express['\\"]",
}
@app.get("/api/repos")
def list_repos():
    return {"items": []}
'''),
        ("backend/tests/test_sample.py", "python", '''from fastapi import FastAPI
@app.get("/api/products")
def fake_products():
    return []
'''),
        ("Archaeologist-Demo/demo.php", "php", "<?php\n$router->add('/cart', 'CartController', 'index');\n"),
    ]
    out = analyze(rows, [], "ai-codebase-archaeologist")
    tech_names = {t["label"] for t in out["tech"]}
    feature_names = {f["name"] for f in out["features"]}
    assert "FastAPI" in tech_names
    assert not ({"Java Servlet", "ASP.NET Core", "Express", "PHP"} & tech_names)
    assert "Products" not in feature_names
    assert "Cart" not in feature_names
    assert out["route_count"] == 1
