# Tham khảo giao diện và tương tác

## 1. Hoàn thiện trước một luồng từ đầu đến cuối

Sau khi nhập dự án, người mới mở Tổng quan, chọn một chức năng, hiểu đầu vào và kết quả, mở đúng đoạn xử lý, bôi đen để hỏi Archie, xem tác động và lưu ghi chú. Làm luồng này trước khi hoàn thiện các công cụ phụ. Tái sử dụng trạng thái dự án, phiên bản và quyền truy cập trên mọi màn hình.

## 2. Nhận diện đúng chức năng của dự án được nhập

- Kiểm tra dữ liệu gốc từ parser qua lưu trữ, API đến giao diện và báo cáo. Mỗi kết luận cần có bằng chứng theo đúng phiên bản, gồm đường dẫn tương đối, khoảng dòng nếu biết, ký hiệu và lý do liên kết. Tách số tệp, tuyến HTTP, màn hình và nhóm nghiệp vụ. Không biến 44 API thành 44 chức năng.
- Lần theo liên kết thực tế từ thao tác giao diện, form hoặc lời gọi API đến tuyến, hàm xử lý, dịch vụ, truy vấn, dữ liệu và kết quả trả về. Xử lý cả trường hợp máy chủ trả HTML. Không bắt buộc mọi bước đều tồn tại. Xác minh phương thức, tiền tố, đường dẫn động, import, lời gọi hàm và phạm vi module. Tên tệp giống nhau chưa đủ căn cứ.
- Nhóm theo mục đích người dùng và đối tượng nghiệp vụ. Một nhóm chứa nhiều thao tác, mỗi thao tác có thể liên hệ nhiều tuyến. Một hàm dùng chung có thể thuộc nhiều nhóm. Tách thao tác người học và quản trị nếu có bằng chứng về vai trò. Ưu tiên nhóm có bằng chứng rõ và đại diện đúng sản phẩm. Để riêng các tuyến chưa xác minh. Dự án chỉ có API, thư viện hoặc chỉ có giao diện vẫn phải xem được những phần đã phân tích.
- LLM chỉ biên tập tên và mô tả dựa trên dữ kiện đã lấy. Kiểm tra lại từng dẫn chứng. Nếu thiếu dữ kiện, ghi rõ phần thiếu và vẫn cho mở mã. Khi đổi phiên bản, hủy yêu cầu cũ, tách bộ nhớ đệm theo quyền, kho và phiên bản. Hỗ trợ phân tích lại kho cũ mà vẫn giữ ghi chú và hội thoại.

## 3. Bố cục và thứ tự thông tin

- Giữ mẫu Tổng quan đã duyệt. Thanh đầu có tên dự án, đổi sáng/tối, Xuất báo cáo và Nhập dự án. Một thanh ngang duy nhất có Tổng quan, Chức năng, Mã nguồn, Sơ đồ, Tác động, Chất lượng mã, Ghi chú. Tìm toàn dự án bằng kính lúp hoặc Ctrl/Cmd + K. Mobile có menu mở đủ công cụ. Bỏ Tự kiểm tra khỏi điều hướng, bỏ nút hỏi lặp và thanh tab trùng. Giữ liên kết cũ bằng ánh xạ sang màn hình tương ứng.
- Trong Tổng quan, đặt tên thật và hai câu mô tả người dùng, việc chính, kết quả. Tiếp theo là Chức năng chính với tối đa bốn thẻ, mỗi thẻ có biểu tượng, tên dễ hiểu, một câu về kết quả và hành động mở chi tiết. Sau đó mới đến Frontend, Backend, Dữ liệu, Dùng chung rồi danh sách tuyến kỹ thuật.
- Phân biệt ngôn ngữ, framework, mẫu hiển thị, định dạng và nơi chạy. JSP trong backend vẫn là mẫu giao diện kết xuất phía máy chủ. Phân biệt Java Servlet với Spring và JavaScript trình duyệt với Node.js. Tách SQL khỏi hệ quản trị. Mỗi tệp đếm một lần theo vai trò chính. Mở được tệp làm căn cứ. Nêu số tệp bỏ qua và lý do.
- Nền sáng trắng, xám nhạt, nền tối xanh đen, xám than. Dùng xanh ngọc cho trạng thái chọn và nút chính. Chữ giao diện hỗ trợ tiếng Việt, monospace dành cho mã và đường dẫn. Form có nhãn phía trên, khoảng cách đều, không tràn ngang. Giữ focus bàn phím rõ. Tôn trọng giao diện và ngôn ngữ đã chọn.

## 4. Hành vi từng màn hình

| Màn hình | Hành vi cần có |
|---|---|
| Chức năng | Bên trái tìm nhóm và thao tác. Bên phải nêu mục đích, đầu vào, điều kiện, các bước xử lý và kết quả. Mỗi bước mở đúng tệp và dòng. Có Mở mã xử lý, Xem sơ đồ, Tác động. Trên điện thoại cho đổi thao tác ngay tại chi tiết. |
| Mã nguồn | Cây tệp, lọc, tô cú pháp, số dòng. Bôi đen một phần hoặc nhiều dòng bằng chuột, cảm ứng hoặc bàn phím. Hiện Hỏi Archie, Ghi chú, Tác động sát vùng chọn, có thao tác thay thế trên thanh mã. |
| Archie | Mở khung bên phải, hiện đoạn chọn, tệp, dòng và cho bỏ đính kèm. Chờ người dùng gửi. Giữ đúng đoạn đã chọn khi chuyển focus. Dùng mô hình đã cấu hình, truy xuất trong đúng phiên bản, trả lời kèm liên kết kiểm chứng. Báo lỗi nếu mô hình mất kết nối. |
| Sơ đồ | Chuyển giữa luồng xử lý đang chọn và ERD. Chọn nút, cột hoặc khóa để mở nơi khai báo. Phân biệt quan hệ rõ ràng và quan hệ cần xác minh. |
| Tác động | So sánh đoạn chọn với toàn tệp. Đếm từng tuyến một lần trên cùng tập đã phân tích. Tách trùng dòng trực tiếp và phụ thuộc gián tiếp. Cho xem lý do, chức năng liên quan và tình huống nên kiểm thử. Thiếu dữ liệu không có nghĩa là an toàn. |
| Chất lượng mã | Mỗi cảnh báo có quy tắc, số đo, vị trí, hệ quả và cách kiểm tra. Mở đúng đoạn hoặc tệp nếu chỉ có số liệu cấp tệp. Tránh kết luận lỗi từ số phụ thuộc đơn thuần. |
| Ghi chú và báo cáo | Tạo, sửa, xóa, mở lại đúng đoạn đã lưu theo người dùng, dự án, phiên bản. Chọn nội dung xuất, mặc định PDF có tiếng Việt, giữ các định dạng hiện có. Ghi chú cá nhân cần chọn rõ trước khi đưa vào báo cáo. |

Giữ ngữ cảnh khi chuyển tab, quay lại bằng nút trình duyệt hoặc mở liên kết dẫn chứng. Có trạng thái đang đọc, thiếu dữ liệu, lỗi, thử lại và không đủ quyền. Không chạy mã của kho được nhập. Không đưa bí mật, dữ liệu khác kho hoặc mã ngoài quyền truy cập vào câu trả lời, log hay báo cáo.

## 5. Kiểm chứng và bàn giao

1. Kiểm tra dự án Java Servlet có JSP nằm dưới backend, dự án Python có SQL, ứng dụng JS/TS có cả client và server, kho thiếu một phía và hai tệp cùng tên khác đường dẫn. Đối chiếu nhóm nghiệp vụ với mã gốc. Thử chuyển dự án khi phân tích chưa xong.
2. Nếu có đúng mẫu Lớp học, kiểm chứng 8 tuyến trong 4 nhóm. Phép tính chỗ trống ở main.py dòng 58–60 có 1 tuyến liên quan, hàm render ở dòng 15–20 được 8 tuyến dùng. Đây là dữ liệu kiểm thử riêng. Không gắn các con số, kết quả hay bộ mô phỏng này vào dự án khác.
3. Thử bôi đen ngược, chọn một phần dòng và nhiều dòng, mở Archie, theo liên kết, quay lại, lưu ghi chú và tải PDF. Kiểm tra cả khi AI ngoại tuyến. Thử 390, 768, 1366 px, hai giao diện và hai ngôn ngữ. Chạy kiểm thử parser, API, kiểm tra kiểu, build và kiểm thử trình duyệt theo lệnh có trong kho.
4. Báo ngắn những tệp đã sửa, kết quả từng kiểm thử, cách mở luồng chính và phần chưa xác minh. Nếu sắp hết hạn mức, cập nhật CODEX_PROGRESS.md với trạng thái, lỗi còn lại và lệnh tiếp theo để phiên khác tiếp tục.
