from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import json
def export(root):
    shop={
"README.md":"""# Góc sách
Khách hàng xem các đầu sách, thêm sách vào giỏ và đặt hàng. Người bán tra cứu danh sách đơn vừa tạo.
Mẫu học tập lưu đơn trong bộ nhớ, dùng chung một giỏ, chưa có tài khoản và thanh toán.
Chạy cục bộ từ thư mục chứa main.py với uvicorn main:app khi đã có FastAPI và Uvicorn.
""",
"main.py":'''from pathlib import Path
import sqlite3
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

app = FastAPI()
ROOT = Path(__file__).parent
db = sqlite3.connect(":memory:", check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))

@app.get("/")
async def index():
    return FileResponse(ROOT / "static/index.html")

@app.get("/api/products")
async def list_books():
    return [dict(row) for row in db.execute("SELECT id, title, price FROM products ORDER BY id")]

@app.post("/api/cart")
async def add_item(product_id: int):
    found = db.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
    if not found:
        raise HTTPException(404, "Không tìm được sách")
    with db:
        db.execute("INSERT INTO cart(product_id) VALUES (?)", (product_id,))
    return {"added": product_id}

@app.get("/api/cart")
async def view_cart():
    sql = "SELECT products.title, products.price FROM cart JOIN products ON products.id = cart.product_id"
    return [dict(row) for row in db.execute(sql)]

@app.post("/api/orders")
async def place_order():
    with db:
        total = db.execute("SELECT SUM(price) FROM cart JOIN products ON products.id = cart.product_id").fetchone()[0]
        if total is None:
            raise HTTPException(400, "Giỏ hàng trống")
        number = db.execute("INSERT INTO orders(total) VALUES (?)", (total,)).lastrowid
        db.execute("DELETE FROM cart")
    return {"id": number, "total": total}

@app.get("/api/orders")
async def recent_orders():
    return [dict(row) for row in db.execute("SELECT id,total FROM orders ORDER BY id DESC")]
''',
"schema.sql":"""CREATE TABLE products (
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  price INTEGER NOT NULL
);
CREATE TABLE cart (
  id INTEGER PRIMARY KEY,
  product_id INTEGER NOT NULL REFERENCES products(id)
);
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  total INTEGER NOT NULL
);
INSERT INTO products VALUES (1, 'Dế Mèn', 45000), (2, 'Học Python', 82000);
""",
"static/index.html":'''<!doctype html><html lang="vi"><meta charset="UTF-8"><title>Góc sách</title>
<style>body{max-width:780px;margin:4rem auto;font:18px/1.7 system-ui;color:#123}button{cursor:pointer;padding:.5rem;margin:.3rem}</style>
<h1>Góc sách</h1>
<section id="books"></section>
<h2>Giỏ hàng</h2><div id="items"></div>
<button id="buy">Đặt hàng</button><p id="msg" role="status"></p>
<h2>Đơn hàng</h2><div id="recent"></div>
<script>
async function refresh(){
  let data=await fetch("/api/cart").then(r=>r.json())
  items.textContent=data.map(x=>x.title).join(", ")||"Chưa có sách"
  let orders=await fetch("/api/orders").then(r=>r.json())
  recent.textContent=orders.map(x=>"#"+x.id+" · "+x.total+" đ").join(" / ")
}
async function add(id){
  await fetch("/api/cart?product_id="+id,{method:"POST"})
  await refresh()
}
async function order(){
  let response=await fetch("/api/orders",{method:"POST"})
  let data=await response.json()
  msg.textContent=response.ok?"Thành tiền "+data.total+" đ":data.detail
  await refresh()
}
async function list(){
  let products=await fetch("/api/products").then(r=>r.json())
  for(let p of products){
    let button=document.createElement("button")
    button.textContent=p.title+" · "+p.price+" đ"
    button.onclick=()=>add(p.id)
    books.append(button)
  }
}
buy.onclick=order
list()
refresh()
</script></html>''',
"requirements.txt":"fastapi\nuvicorn\n"}
    java={"src/main/java/app/LessonServlet.java":'''package app;
import java.io.IOException;
import jakarta.servlet.*;
import jakarta.servlet.annotation.WebServlet;
import jakarta.servlet.http.*;

@WebServlet("/lessons")
public class LessonServlet extends HttpServlet {
    protected void doGet(HttpServletRequest request, HttpServletResponse response)
        throws IOException, ServletException {
        request.setAttribute("lesson", "Chào hỏi");
        request.getRequestDispatcher("/WEB-INF/views/lesson.jsp").forward(request, response);
    }
}
''',"src/main/webapp/WEB-INF/views/lesson.jsp":'''<%@ page contentType="text/html;charset=UTF-8" %>
<!doctype html><html lang="vi">
<title>Bài học | Tiếng Hàn cơ bản</title>
<h1>Danh sách bài học</h1>
<p>${lesson}</p>
</html>'''}
    for path,files in [('Goc-sach.zip',shop),('Bai-hoc-Java.zip',java)]:
        with ZipFile(root/'mau'/path,'w',ZIP_DEFLATED) as z:
            for name,code in files.items():z.writestr(name,code)
    return json.dumps(shop,ensure_ascii=False).replace('<','\\u003c')
