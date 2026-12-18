from types import SimpleNamespace

from app.architecture_layers import (
    classify_architecture_layers,
    classify_file_layer,
    display_language,
    infer_file_language,
)


def _f(path: str, content: str = "", language: str = ""):
    return SimpleNamespace(path=path, content=content, language=language)


def test_php_mvc_layers_are_not_inverted():
    files = [
        _f("app/Controllers/AuthController.php", "<?php class AuthController {}"),
        _f("app/Controllers/CartController.php", "<?php class CartController {}"),
        _f("app/Controllers/Admin/AdminOrderController.php", "<?php class AdminOrderController {}"),
        _f("app/Models/Product.php", "<?php class Product extends Model {}"),
        _f("app/Models/Order.php", "<?php class Order extends Model {}"),
        _f("app/Views/cart/index.php", "<div>Cart</div><script>fetch('/api/cart')</script>"),
        _f("app/Views/layouts/footer.php", "<footer>Footer</footer><script>fetch('/api/news')</script>"),
        _f("assets/css/style.css", "body { color: #111; }", "text"),
        _f("assets/css/bootstrap.min.css", ".btn{}", "text"),
        _f("assets/js/main.js", "document.querySelector('.btn');", "javascript"),
        _f("assets/lib/owlcarousel/owl.carousel.js", "fetch('/api/x'); jQuery();", "javascript"),
        _f("assets/lib/owlcarousel/LICENSE", "MIT", "text"),
        _f("core/Controller.php", "<?php class Controller {}"),
        _f("core/Model.php", "<?php class Model {}"),
        _f("core/Router.php", "<?php class Router {}"),
        _f("config/database.php", "<?php return ['db' => 'shop'];"),
        _f("config/app.php", "<?php return ['name' => 'Shop'];"),
        _f("index.php", "<?php require 'core/Router.php';"),
    ]
    layers, groups = classify_architecture_layers(files, ["PHP", "MySQL"], is_vi=True)
    by_id = {layer["id"]: layer for layer in layers}
    fe_paths = {f.path for f in groups["frontend"]}
    be_paths = {f.path for f in groups["backend"]}
    db_paths = {f.path for f in groups["database"]}

    assert "app/Controllers/AuthController.php" in be_paths
    assert "app/Controllers/AuthController.php" not in fe_paths
    assert "app/Controllers/Admin/AdminOrderController.php" in be_paths
    assert "core/Router.php" in be_paths
    assert "index.php" in be_paths

    assert "app/Views/cart/index.php" in fe_paths
    assert "app/Views/cart/index.php" not in be_paths
    assert "app/Views/layouts/footer.php" in fe_paths
    assert "assets/lib/owlcarousel/owl.carousel.js" in fe_paths
    assert "assets/lib/owlcarousel/owl.carousel.js" not in be_paths

    assert "app/Models/Product.php" in db_paths
    assert "core/Model.php" in db_paths
    assert "config/database.php" in db_paths

    # Vendor/minified assets should not crowd out real app views/styles in top samples
    assert by_id["frontend"]["samples"][0] != "assets/css/bootstrap.min.css"
    assert "assets/lib/owlcarousel/LICENSE" not in fe_paths | be_paths | db_paths


def test_java_csharp_and_nextjs_layers():
    assert classify_file_layer("src/main/webapp/admin_payments.jsp", "<html>") == "frontend"
    assert classify_file_layer("src/main/java/com/app/servlet/LoginServlet.java", "class LoginServlet") == "backend"
    assert classify_file_layer("src/main/java/com/app/dao/PaymentDAO.java", "class PaymentDAO") == "database"
    assert classify_file_layer("database/schema.sql", "CREATE TABLE users (id INT);") == "database"

    assert classify_file_layer("DoAnCNPM/GUI/FormPatient.cs", "using System.Windows.Forms;") == "frontend"
    assert classify_file_layer("DoAnCNPM/BLL/Patient_BLL.cs", "class Patient_BLL") == "backend"
    assert classify_file_layer("DoAnCNPM/DAL/Patient_DAL.cs", "class Patient_DAL") == "database"

    assert classify_file_layer("frontend/app/page.tsx", "export default function Page() {}") == "frontend"
    assert classify_file_layer("frontend/app/api/ping/route.ts", "export async function GET() {}") == "backend"
    assert classify_file_layer("backend/app/main.py", "from fastapi import FastAPI") == "backend"
    assert classify_file_layer("backend/app/models.py", "class User(Base): pass") == "database"


def test_language_inference_repairs_legacy_text_and_supports_many_languages():
    assert infer_file_language("assets/css/style.css", "text") == "css"
    assert infer_file_language("resources/views/home.blade.php", "text") == "blade"
    assert infer_file_language("Views/Home/Index.cshtml", "text") == "razor"
    assert infer_file_language("WebForm1.aspx", "") == "aspnet"
    assert infer_file_language("MainWindow.xaml", "") == "xaml"
    assert infer_file_language("src/engine.cpp", "text") == "cpp"
    assert infer_file_language("contracts/Token.sol", "") == "solidity"
    assert infer_file_language("notebooks/train.ipynb", "") == "jupyter"
    assert infer_file_language("infra/main.tf", "") == "terraform"
    assert infer_file_language("Dockerfile", "text") == "dockerfile"
    assert display_language("css") == "CSS"
    assert display_language("cpp") == "C++"
    assert display_language("csharp") == "C#"
    assert display_language("blade") == "Blade (PHP)"
