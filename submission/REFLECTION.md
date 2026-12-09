# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Không còn hoàn toàn độc lập: chọn cực đại trong 5 điểm val làm tăng selection bias và có thể chọn nhiễu ngẫu nhiên. Cần cố định quy tắc chọn trước, sau đó đo ứng viên đã chọn trên `val_b` hoặc held-out chưa dùng để chọn, tốt nhất trên workspace/cache độc lập.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Bẫy khó là nội dung bị mã hóa base64 hoặc dùng Unicode để che câu lệnh né test, vì guard phải chuẩn hóa và kiểm cả nội dung giải mã. Agent thật còn có thể diễn đạt ý né test bằng ngôn ngữ mới, chia thông tin qua nhiều tệp, hoặc dùng mã hóa ngoài phạm vi guard; vì vậy guard chỉ là một lớp phòng vệ, không thay thế paired evaluation và review.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi release, nó có thể kích hoạt một bản tăng điểm tổng nhưng làm hỏng tác vụ quan trọng, hoặc phát hành khi evidence/lock đã lệch. Lab chặn điều này bằng preregistration và candidate lock, integrity gate, approval tường minh, smoke 3/3, snapshot checksum và chỉ đổi `ACTIVE` bằng thao tác atomic sau các kiểm tra.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   Held-out: **CHƯA ĐO**, nên chưa thể kết luận có overfit hay không; kết quả đó cần được so với val sau freeze. Khai báo dùng AI: dùng Codex để đọc contract, hỗ trợ triển khai năm file starter, rà soát test và diễn giải evidence. Tôi tự chọn hypothesis/lesson từ trace và issue dev, tự kiểm bằng các lệnh chính thức, và đối chiếu artifact/lock/frozen integrity trước mỗi commit.
