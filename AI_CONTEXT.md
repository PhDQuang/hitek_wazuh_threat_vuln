# Hướng dẫn dành cho AI Agent tiếp theo (AI Context)

File này chứa thông tin ngữ cảnh quan trọng về dự án `wazuh-ai-framework` (đặc biệt là module Vulnerability Prioritizer) để các AI Agent khác có thể hiểu được dự án khi pull code về một máy mới, ngay cả khi các file dữ liệu (dataset) và mô hình (model) đã bị `.gitignore` chặn.

## 1. Kiến trúc chung của Dự án
Dự án không bắt mô hình AI chạy trực tiếp trên định dạng cảnh báo (alert) gốc của Wazuh vì Wazuh alert bị thiếu các ngữ cảnh nghiệp vụ quan trọng. Thay vào đó, luồng hoạt động (được định nghĩa trong AI Service / Sync Worker) là:
- Đọc lỗ hổng (vulnerability) từ Wazuh Indexer.
- **Ghép (Enrich)** với các dữ liệu tình báo đe dọa bên ngoài: NVD (để lấy CVSS, Attack Vector), CISA KEV (để biết lỗi có đang bị khai thác thực tế không), FIRST EPSS (điểm xác suất khai thác).
- **Ghép (Enrich)** với bối cảnh tài sản (Asset context): Độ quan trọng của server (`asset_criticality`), có mở Internet không (`internet_exposed`),...
- **Chạy Inference (Suy luận):** Đưa vector đã được ghép đầy đủ (hơn 50 features) vào mô hình ML.
- Lưu lại mức độ ưu tiên (Priority từ P1 đến P4) vào Index mới của Wazuh.

## 2. Vì sao nhiều thư mục bị ignore?
Các thư mục sau bị cấu hình `.gitignore` chặn không đưa lên Git để bảo mật dữ liệu và tiết kiệm dung lượng:
- `data/raw/`, `data/interim/`, `data/processed/`: Chứa snapshot dữ liệu thật từ Wazuh, NVD, KEV, EPSS. Dữ liệu thật chứa các lỗ hổng hệ thống (sensitive data) nên KHÔNG ĐƯỢC push lên public repository.
- `models/vulnerability/`, `models/vulnerability-synthetic/`: Chứa các file model (`.joblib`) lớn và có thể tái tạo (reproducible) bằng cách chạy lại pipeline train.
- Bạn có thể xem các schema/mapping trong code ở `training/vulnerability_dataset.py`.

## 3. Tình trạng huấn luyện mô hình (Tính đến tháng 08/2026)
Hiện dự án đã xây dựng xong Pipeline train chuẩn hóa dữ liệu, tuy nhiên chưa có mô hình ML nào được Promote (đưa vào dùng thực tế):
- **Dataset Thật (Snapshot: `20260717T154018Z`):** Pipeline chạy trơn tru, ghép nối 100% dữ liệu. Tuy nhiên model ML không được train vì toàn bộ 1.085 lỗ hổng mẫu đều rơi vào class `P4` (môi trường test, độ ưu tiên thấp). Model bị ngắt vì lỗi `insufficient_classes`. Cần thu thập thêm dữ liệu thật từ môi trường Production để AI học cách phân biệt các class P1-P4.
- **Dataset Ảo / Synthetic (Snapshot: `20260727T101957Z`):** Để chứng minh PoC (Proof of Concept), một bộ dữ liệu ảo (6.510 dòng) đã được dùng để train. Mô hình tốt nhất là `logistic_regression` với độ chính xác trên tập Test đạt khoảng `83.13%`. Top 5 features quan trọng nhất quyết định lỗi gồm: `epss_percentile`, `cvss_score`, `known_exploited`, `asset_criticality`, và `internet_exposed`. 

## 4. Hành động tiếp theo (Next Steps)
Nếu bạn là AI Agent tiếp theo được yêu cầu phát triển tiếp, hãy:
- **Tập trung vào phần Feature Engineering (Enrichment Worker):** Thiết kế API/Worker đọc dữ liệu từ Wazuh và gọi API NVD/CISA/CMDB để ghép nối dữ liệu theo thời gian thực (real-time) hoặc chạy batch trước khi ném vào Inference.
- **Tạo Dataset đa dạng hơn:** Hỗ trợ User thu thập thêm dữ liệu (nếu họ cung cấp) từ các server đa dạng (có `internet_exposed`, `production`) hoặc dùng rubric để xin Analyst đánh nhãn tay cho các lỗi P1, P2 để làm ground-truth.
- Không cần sửa file `training/vulnerability_dataset.py` hay cắt gọt feature đi, chỉ cần xây dựng luồng để đưa raw alert qua Enrichment pipeline là model sẽ chạy được.
