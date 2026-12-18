"""Bộ hạt giống để kiểm tra luồng LoRA. Chỉ đọc 3 dự án mẫu trong gói."""
from pathlib import Path
from zipfile import ZipFile
import json
HERE=Path(__file__).resolve().parent
def collect(key,rows):
    out=[]
    with ZipFile(HERE.parent/'mau'/(key+'.zip')) as z:
        for question,answer,*items in rows:
            evidence=[]
            for i,(p,a,b) in enumerate(items,1):
                ls=z.read(p).decode('utf8').splitlines()
                assert 1<=a<=b<=len(ls)
                evidence.append(dict(path=p,lo=a,hi=b,text='\n'.join(ls[a-1:b])))
            out.append(dict(project=key,question=question,answer=answer,evidence=evidence))
    return out
M='main.py';H='static/index.html';J='src/main/java/app/LessonServlet.java';P='src/main/webapp/WEB-INF/views/lesson.jsp';A='backend/main.py';S='backend/schema.sql'
train=collect('Goc-sach',[
 ('Trang này phục vụ việc gì?','Người dùng chọn sách và xem giỏ hàng [E1]. Khi đặt hàng, máy chủ tính tổng tiền và lưu đơn [E2].',(H,3,13),(M,34,42)),
 ('Tại sao không tạo được đơn rỗng?','Khi phép tính tổng không có giá trị, hàm trả HTTP 400 với thông báo giỏ hàng trống trước khi ghi đơn [E1].',(M,34,42)),
 ('Bấm đặt hàng đi tới đoạn nào?','Nút gọi order(), gửi POST đến /api/orders [E1]. Máy chủ tính tổng, tạo đơn rồi xóa dữ liệu trong giỏ [E2].',(H,19,34),(M,34,42)),
 ('Thêm sách không tồn tại có làm thay đổi giỏ?','Hàm kiểm tra sản phẩm trước rồi trả HTTP 404 khi không thấy. Nhánh này kết thúc trước lệnh INSERT [E1].',(M,20,27)),
 ('Tệp HTML này thuộc phần nào?','Đây là giao diện trình duyệt. JavaScript gọi fetch rồi cập nhật nội dung hiển thị [E1].',(H,8,16)),
 ('Dữ liệu có được lưu qua lần khởi động mới không?','Đoạn khởi tạo mở SQLite trong bộ nhớ và nạp schema.sql. Chưa có bằng chứng lưu đơn lâu dài [E1].',(M,1,10)),
 ('Tổng tiền lấy từ đâu?','Hàm nối cart với products theo mã sách rồi tính SUM(price) [E1].',(M,34,42)),
 ('Hai phương thức của /api/cart khác gì?','POST kiểm tra và thêm mã sách vào giỏ [E1]. GET lấy tên và giá sách trong giỏ [E2].',(M,20,27),(M,29,32)),
 ('Đã có thanh toán ngân hàng chưa?','Chưa đủ căn cứ. Mã chỉ thể hiện việc ghi đơn và xóa giỏ, chưa thấy lệnh gọi cổng thanh toán [E1].',(M,34,42)),
 ('Nếu thay giá sản phẩm thì cần thử gì?','Kiểm tra giá trả về ở danh sách sách [E1] và tổng tiền khi tạo đơn [E2].',(M,16,18),(M,34,42)),
 ('Vì sao giao diện cần trường total?','Trang đọc total từ kết quả và hiển thị thành tiền [E1]. Hàm tạo đơn trả về id và total [E2].',(H,19,24),(M,34,42)),
 ('Quan hệ giỏ và sản phẩm được khai báo thế nào?','Cột cart.product_id tham chiếu products.id [E1].',('schema.sql',1,9))
])+collect('Bai-hoc-Java',[
 ('Tuyến nào hiển thị bài học?','GET /lessons được xử lý bởi LessonServlet rồi chuyển tiếp tới lesson.jsp [E1].',(J,7,13)),
 ('JSP nằm trong webapp là frontend hay backend?','JSP định nghĩa nội dung giao diện [E1]. Servlet chạy phía máy chủ và chuyển dữ liệu sang mẫu này [E2].',(P,1,6),(J,7,13)),
 ('Có sử dụng Spring Boot không?','Chưa đủ dữ liệu để kết luận. Tệp hiện có dùng HttpServlet và @WebServlet [E1].',(J,1,10)),
 ('Đổi tên thuộc tính lesson cần sửa ở đâu?','Cần đối chiếu tên đặt trong request của servlet [E1] với biểu thức đọc thuộc tính trong JSP [E2].',(J,9,12),(P,3,6)),
 ('Dự án lưu bài học bằng MySQL phải không?','Không đủ bằng chứng. Giá trị được gắn trực tiếp vào request, chưa thấy truy vấn cơ sở dữ liệu [E1].',(J,9,13)),
 ('Người dùng nhìn thấy nội dung nào?','Servlet gán giá trị Chào hỏi [E1]. Trang hiển thị dưới tiêu đề Danh sách bài học [E2].',(J,11,12),(P,3,5))])
valid=collect('Lop-hoc',[
 ('Vì sao lớp Lập trình web còn 35 chỗ?','Sức chứa 37 và có hai học viên của lớp [E1]. Hàm lấy sức chứa trừ số học viên, nên còn 35 chỗ [E2].',(S,14,17),(A,58,60)),
 ('Cột nào liên kết học viên với lớp?','students.class_id tham chiếu classes.id [E1].',(S,1,13)),
 ('Dự án làm gì?','Ứng dụng hỗ trợ tra cứu lớp, học viên và phòng [E1], đồng thời hiển thị lịch học và số chỗ còn lại [E2].',(A,23,40),(A,43,60)),
 ('Thay đổi hàm render thì kiểm thử gì?','Kiểm tra việc đọc dữ liệu và chèn danh sách vào giao diện [E1], chẳng hạn khi mở trang danh sách lớp [E2].',(A,15,20),(A,28,30)),
 ('Lớp chưa có ai có được tính không?','LEFT JOIN giữ lớp chưa có học viên và COUNT(s.id) trả 0 [E1].',(A,53,55)),
 ('Có phân quyền giảng viên chưa?','Chưa đủ căn cứ. Đoạn này chỉ đọc tên giảng viên và bỏ các tên trùng [E1].',(A,48,50))])
if __name__=='__main__':
    for filename,rows in [('seed-train.jsonl',train),('seed-valid.jsonl',valid)]:
        (HERE/filename).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf8')
        print(filename,len(rows))
