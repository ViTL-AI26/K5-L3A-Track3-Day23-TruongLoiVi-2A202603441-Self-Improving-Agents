# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock`, model `qwen/qwen3-coder-30b-a3b-instruct`; preflight ghi `network_calls: 0`. |
| Lý do chọn ngưỡng trước val | Chốt trước val theo ngưỡng mẫu trong BENCHMARK: cần tăng ròng ít nhất 4 cặp trên 40, cho phép tối đa 2 hồi quy nhưng không hồi quy protected hay lỗi critical, và giới hạn tăng token 20 %. Không bắt buộc significance; p và CI vẫn được báo cáo. Các ngưỡng này không dùng kết quả val. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. `used_example: false`, `edited_by_human: false`; candidate được tạo bằng `run.py propose`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 216cd13317f64c4b848afff14a7c282ebacd8800036703efd66a4f671ae75ca8 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 10 pp |
| Dự đoán Δtoken | 5 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 19 / 8 / 1 / 12 |
| Hồi quy protected | 1 |
| Δpass | 17,50 pp |
| McNemar exact p | 0,0391 |
| Khoảng tin cậy 90 % | 5,00 đến 30,00 pp |
| Δtoken | 5,62 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Cụm `chunk:edge_empty` có ba task `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`: cả ba qua visible test nhưng evaluator báo `edge_empty`. Issue của cả ba yêu cầu reject empty input/nonpositive size và giữ final partial batch; đó là nguồn của hai câu lesson. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT**. Tăng ròng là `b-c = 8-1 = 7`, đạt `min_net_gain=4`; `c=1` đạt `max_broken=2`; critical=0 và Δtoken=5,62 % đạt ngưỡng. Tuy nhiên `c_protected=1` vượt `max_protected_broken=0`, nên gate phải từ chối release. Registry giữ `ACTIVE=v0`. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán Δpass là +10 pp, đo được +17,50 pp (thấp hơn thực tế 7,50 pp). Dự đoán Δtoken là +5 %, đo được +5,62 % (thấp hơn thực tế 0,62 điểm phần trăm). |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Có 8 cải thiện b: 4 `chunk`, 1 `merge_config`, 1 `paginate`, 1 `parse_ts`, 1 `round_money`. Có 1 hồi quy c: `val-round-money-1df8f3af68`, họ `round_money`, là protected; đây là lý do REJECT. Danh sách flip lấy từ `results/gate_report.json`. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Val chỉ có 40 cặp và candidate được xây từ cụm dev đã quan sát; vì vậy kết quả có thể không đại diện cho tác vụ mới. Mock là xác định, nên không phản ánh biến thiên của model live. Khoảng tin cậy 90 % [5,00; 30,00] pp mô tả bất định của mẫu này, không loại bỏ selection bias. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO**. Held-out được giảng viên đo sau freeze; chưa có kết quả để so overfit với val. |
| Bước tiếp theo và cách kiểm chứng | Giữ v0 đang active. Không sửa candidate đã đo; nếu mở vòng mới, tạo workspace/candidate mới từ evidence dev, khóa lại trước đo, rồi chạy paired evaluation với ràng buộc protected regression bằng 0. So sánh thêm với held-out sau freeze. |
