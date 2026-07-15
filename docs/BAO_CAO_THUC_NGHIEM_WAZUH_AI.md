# BÁO CÁO THỰC NGHIỆM

## Nghiên cứu hệ sinh thái Wazuh và xây dựng prototype tích hợp dịch vụ AI

**Đề tài:** Tìm hiểu bộ giải pháp trong hệ sinh thái Wazuh; nghiên cứu cơ chế rule-based của threat intelligence và vulnerability detection; thiết kế các web-service AI tích hợp ngược vào Wazuh.

**Sinh viên:** ........................................................  
**Giảng viên hướng dẫn:** ........................................................  
**Đơn vị thực tập:** ........................................................  
**Thời điểm tổng hợp kết quả:** 14/07/2026  
**Môi trường:** Ubuntu/WSL2, Python 3.11+, Wazuh 4.x

---

## Tóm tắt

Báo cáo trình bày quá trình nghiên cứu SIEM/SOC và hệ sinh thái Wazuh, triển khai Wazuh Server–Agent trong môi trường lab, thực hiện các kịch bản File Integrity Monitoring (FIM) và giám sát hành vi dùng `sudo`, sau đó xây dựng một prototype Python tích hợp AI với Wazuh. Prototype gồm alert reader đọc thời gian thực từ `alerts.json`, hàng đợi SQLite chống mất sự kiện, API FastAPI, interface predictor có thể thay mock bằng model joblib, network threat model huấn luyện từ CICIDS2017, bộ chuyển đổi Suricata EVE flow thành 12 feature, custom Wazuh rules và dashboard thử nghiệm.

Dataset CICIDS2017 thô có **2.830.743 dòng**. Quá trình làm sạch tạo **2.522.362 dòng**, loại **308.381 dòng trùng (10,894%)**, sửa các giá trị tốc độ không hợp lệ, bỏ header/cột hằng và đưa validation về **0 missing, 0 Infinity, 0 duplicate, 0 error, 0 warning**. Ba model được so sánh trên cùng profile 12 feature có thể ánh xạ từ Suricata: Logistic Regression, Random Forest và HistGradientBoosting. HistGradientBoosting được chọn, đạt **accuracy 0,9909**, **macro-F1 0,9909**, **attack recall 0,9953**, **PR-AUC 0,9995** trên random test split 20.000 dòng. Tuy nhiên, day split cho accuracy **0,6438**, macro-F1 **0,6395** và attack recall **0,4361**, cho thấy distribution shift lớn. Vì vậy kết quả random split chỉ phù hợp để chứng minh pipeline hoạt động, chưa đủ để tuyên bố model sẵn sàng production.

Một kết luận quan trọng là model CICIDS hiện tại giải bài toán **network threat detection**, không phải trực tiếp thay thế Wazuh CTI hay Vulnerability Detection. Thiết kế hợp lý hơn là giữ cơ chế đối sánh package–CVE của Wazuh để bảo đảm tính đúng đắn, đồng thời bổ sung một dịch vụ AI để ưu tiên lỗ hổng dựa trên CVSS, EPSS, CISA KEV và ngữ cảnh tài sản. Báo cáo phân biệt rõ phần đã chạy thật, phần mới dừng ở prototype và phần cần tiếp tục.

---

## Mục lục

1. [Mục tiêu, phạm vi và kết quả chính](#1-mục-tiêu-phạm-vi-và-kết-quả-chính)  
2. [Tổng quan SIEM và SOC](#2-tổng-quan-siem-và-soc)  
3. [Hệ sinh thái và kiến trúc Wazuh](#3-hệ-sinh-thái-và-kiến-trúc-wazuh)  
4. [Cơ chế rule-based trong Wazuh](#4-cơ-chế-rule-based-trong-wazuh)  
5. [Thực nghiệm Wazuh trong môi trường lab](#5-thực-nghiệm-wazuh-trong-môi-trường-lab)  
6. [Kiến trúc prototype Wazuh AI](#6-kiến-trúc-prototype-wazuh-ai)  
7. [Dataset và quy trình kiểm tra chất lượng](#7-dataset-và-quy-trình-kiểm-tra-chất-lượng)  
8. [EDA và đánh giá độ tương thích với Wazuh](#8-eda-và-đánh-giá-độ-tương-thích-với-wazuh)  
9. [Thiết kế thí nghiệm huấn luyện](#9-thiết-kế-thí-nghiệm-huấn-luyện)  
10. [Kết quả huấn luyện và đánh giá](#10-kết-quả-huấn-luyện-và-đánh-giá)  
11. [Kết quả demo tích hợp](#11-kết-quả-demo-tích-hợp)  
12. [Thiết kế hai dịch vụ AI theo mục tiêu đề tài](#12-thiết-kế-hai-dịch-vụ-ai-theo-mục-tiêu-đề-tài)  
13. [Đánh giá mức độ hoàn thành](#13-đánh-giá-mức-độ-hoàn-thành)  
14. [Hạn chế, rủi ro và hướng phát triển](#14-hạn-chế-rủi-ro-và-hướng-phát-triển)  
15. [Hướng dẫn tái tạo thực nghiệm](#15-hướng-dẫn-tái-tạo-thực-nghiệm)  

---

## 1. Mục tiêu, phạm vi và kết quả chính

### 1.1. Mục tiêu đề tài

Đề tài có ba nhóm mục tiêu:

1. Tìm hiểu SIEM/SOC và hệ sinh thái Wazuh: vai trò, thành phần, kiến trúc, tài liệu và các kịch bản giám sát nhỏ có thể demo.
2. Tìm hiểu cơ chế rule-based liên quan tới threat intelligence và vulnerability detection của Wazuh.
3. Thiết kế hai web-service AI có thể tích hợp với Wazuh, thử nghiệm các model ML truyền thống, đánh giá định lượng và cải thiện dần.

### 1.2. Phạm vi thực nghiệm hiện tại

Phạm vi hiện tại là prototype nghiên cứu, không phải hệ thống SOC production. Các kết quả gồm:

- Wazuh Server chạy trên Ubuntu/WSL2 và Wazuh Agent `TEST1` kết nối thành công.
- Demo FIM: tạo, sửa, xóa file trong thư mục được theo dõi theo thời gian thực.
- Demo đặc quyền: sử dụng `sudo`, truy cập file nhạy cảm và quan sát log/dashboard.
- Alert reader theo dõi `/var/ossec/logs/alerts/alerts.json` theo thời gian thực.
- SQLite spool, retry exponential backoff, deduplication và xử lý rotation.
- FastAPI service có schema Pydantic và predictor interface.
- Mock alert scorer phục vụ kiểm tra toàn pipeline.
- Model network threat detection đã huấn luyện và đóng gói joblib.
- Suricata feature adapter giúp chuyển EVE flow thành 12 feature gần với CICIDS.
- Kết quả AI được ghi lại dưới dạng JSON Lines và được Wazuh đọc lại bằng custom rules.
- Dashboard web phục vụ kiểm tra API trực quan.
- Bộ test tự động hiện có **24 test đều pass**.

### 1.3. Những nội dung chưa được xem là hoàn thành

- Chưa có bằng chứng ảnh thực nghiệm USB và Bluetooth trong tài liệu tuần 1.
- Alert service vẫn dùng `prototype-rule-scorer`; chưa có dataset Wazuh alert được chuyên gia gán nhãn để train model thật.
- CICIDS model là network IDS, không phải IOC reputation/threat-intelligence model.
- Chưa triển khai dataset, training pipeline và endpoint inference cho Vulnerability AI.
- Chưa external-test model bằng traffic Suricata thu trực tiếp từ chính môi trường lab.
- Chưa có benchmark tải, drift monitoring, authentication/TLS và kiểm thử production.

Việc ghi rõ các giới hạn này giúp tránh đồng nhất “API trả kết quả” với “AI đã thay thế được module Wazuh”.

---

## 2. Tổng quan SIEM và SOC

### 2.1. SIEM là gì?

SIEM (Security Information and Event Management) là hệ thống tập trung dùng để thu thập, chuẩn hóa, lưu trữ, tìm kiếm, tương quan và cảnh báo từ log/sự kiện bảo mật của nhiều nguồn. Xét theo nguồn gốc thuật ngữ, SIEM có thể chia thành hai khối chức năng chính:

| Khối | Vai trò | Ví dụ chức năng |
|---|---|---|
| **SIM – Security Information Management** | Quản lý thông tin bảo mật theo thời gian dài | Thu thập log, chuẩn hóa, lập chỉ mục, lưu trữ, tìm kiếm, báo cáo, audit và compliance |
| **SEM – Security Event Management** | Quản lý sự kiện theo thời gian gần thực | Correlation, rule matching, phát hiện bất thường, cảnh báo, triage và kích hoạt response |

Trong Wazuh, Wazuh Agent/Logcollector, Filebeat và Indexer thể hiện rõ khối thu thập–lưu trữ; Decoder, Rule engine, Active Response và Dashboard phục vụ khối phân tích–phản ứng. Hai khối không tách rời về triển khai nhưng là cách phân chia hữu ích để hiểu chức năng SIEM.

### 2.2. SOC là gì?

SOC (Security Operations Center) là năng lực vận hành an toàn thông tin gồm **con người, quy trình và công nghệ**. SIEM là một công cụ trung tâm của SOC nhưng không đồng nghĩa với SOC. Quy trình điển hình:

```text
Nguồn log → Thu thập → Chuẩn hóa → Phát hiện → Cảnh báo
         → Triage → Điều tra → Cô lập/khắc phục → Lessons learned
```

Các vai trò thường gặp gồm:

- Tier 1: giám sát, xác nhận alert và loại false positive rõ ràng.
- Tier 2: điều tra tương quan nhiều nguồn, xác định phạm vi và mức độ ảnh hưởng.
- Tier 3/Threat Hunter: săn tìm hành vi mới, xây use case và cải thiện detection.
- Incident Responder: containment, eradication và recovery.
- Detection Engineer: xây decoder, rule, truy vấn, dashboard và kiểm thử detection.

NIST tổ chức hoạt động an ninh theo các chức năng Identify, Protect, Detect, Respond và Recover. Wazuh tập trung mạnh ở Identify/Detect, đồng thời hỗ trợ Response qua tích hợp và Active Response [17].

### 2.3. Giá trị của AI trong SOC

AI không nên xóa bỏ toàn bộ rule. Rule có ưu điểm xác định, dễ audit, phù hợp IOC exact match và policy. AI hữu ích hơn ở các điểm:

- Xếp hạng alert theo rủi ro và ngữ cảnh.
- Phát hiện quan hệ phi tuyến trong network flow.
- Gom nhóm sự kiện tương tự và giảm khối lượng triage.
- Tạo explanation/recommended action cho analyst.
- Ưu tiên vulnerability theo khả năng khai thác và độ quan trọng tài sản.

Kiến trúc an toàn là **hybrid rule + AI** và chạy AI ở shadow mode trước khi dùng kết quả để kích hoạt hành động tự động.

---

## 3. Hệ sinh thái và kiến trúc Wazuh

Wazuh là nền tảng mã nguồn mở kết hợp XDR và SIEM [1]. Kiến trúc chuẩn gồm Wazuh Agent và ba thành phần trung tâm: Wazuh Server, Wazuh Indexer, Wazuh Dashboard [2].

### 3.1. Các thành phần chính

| Thành phần | Chức năng |
|---|---|
| Wazuh Agent | Thu thập log, FIM, inventory, configuration assessment và telemetry từ endpoint |
| Wazuh Server | Nhận dữ liệu agent, decode, rule matching, sinh alert, quản lý agent/API và active response |
| Wazuh Indexer | Lập chỉ mục, lưu trữ và tìm kiếm alert/trạng thái |
| Wazuh Dashboard | Giao diện truy vấn, visualization, quản lý và điều tra |
| Filebeat | Chuyển alert từ server sang indexer |
| Syscollector | Thu thập OS, package, process, port, network và inventory hệ thống |
| Vulnerability Detection | Đối sánh inventory với nội dung CVE từ Wazuh CTI |

Agent kết nối dịch vụ agent connection của server qua TCP 1514 mặc định. Server dùng Filebeat chuyển dữ liệu sang Indexer qua TLS; Dashboard truy vấn dữ liệu đã lập chỉ mục [2]. Analysis Engine là lõi phát hiện, gồm decoder và rule matching [3].

### 3.2. Luồng dữ liệu

```text
Endpoint/Agent
  └─ log, FIM, Auditd, Syscollector
       └─ Wazuh Server
            ├─ pre-decoding
            ├─ decoding
            ├─ rule matching
            ├─ alerts.json
            └─ Filebeat → Indexer → Dashboard
```

Wazuh cũng hỗ trợ nguồn agentless và thiết bị mạng gửi Syslog/SSH khi không thể cài agent [2]. Lab hiện tại dùng mô hình all-in-one, phù hợp thử nghiệm và quy mô nhỏ.

### 3.3. Nhóm tài liệu cần nghiên cứu

- Getting Started và Architecture: hiểu tổng thể thành phần/luồng dữ liệu [1], [2].
- User Manual/Ruleset: decoder, rule, CDB list, MITRE ATT&CK và `wazuh-logtest` [4].
- Capabilities: FIM, system inventory, vulnerability detection, malware detection.
- Proof of Concept guides: kịch bản thực hành có thể tái tạo.
- API documentation: Wazuh Server API và Indexer API.
- Integration: custom integration và external API.

---

## 4. Cơ chế rule-based trong Wazuh

### 4.1. Pipeline decoder–rule

Wazuh thu log từ agent, Syslog, API và các nguồn khác. Mỗi log đi qua:

1. **Pre-decoding:** lấy timestamp, hostname và program name nếu có header kiểu Syslog.
2. **Decoding:** decoder nhận dạng loại log và trích field như user, IP, event ID, action.
3. **Rule matching:** ruleset so sánh field/pattern, điều kiện cha–con, tần suất và ngữ cảnh.
4. **Alert generation:** alert được ghi vào `alerts.log`/`alerts.json`, chuyển sang Indexer và hiển thị trên Dashboard [4], [5], [6].

Wazuh có decoder JSON sẵn nên output AI được thiết kế dưới dạng JSON Lines. Custom rule được đặt trong `/var/ossec/etc/rules/local_rules.xml`, không sửa thư mục rule mặc định `/var/ossec/ruleset/` vì thư mục mặc định có thể bị ghi đè khi nâng cấp [4].

### 4.2. Threat intelligence theo cách Wazuh đang làm

“Threat intelligence” trong Wazuh không chỉ là một module duy nhất có thể tháo ra và thay bằng một model. Các cơ chế liên quan gồm:

- Mapping rule sang MITRE ATT&CK để bổ sung tactic/technique và hỗ trợ threat hunting [7].
- CDB list dùng exact matching cho hash, IP, domain hoặc các indicator đã biết [8].
- External API integration như VirusTotal/Maltiverse để làm giàu IOC và sinh alert mới [9].
- Decoder/rule nhận dữ liệu đã enrichment và quyết định level/group.

Do đó web-service AI cho threat intelligence nên là lớp enrichment/prioritization, không nên loại bỏ exact IOC matching. Một hash nằm trong deny list hoặc CVE/package match là bằng chứng xác định; model xác suất phù hợp để bổ sung score, context và xếp hạng.

### 4.3. Vulnerability Detection hiện tại

Luồng chuẩn:

```text
Wazuh Agent/Syscollector
  → OS + package/application inventory
  → Wazuh Server
  → Vulnerability Detection
  → tương quan package/version với Wazuh CTI
  → vulnerability inventory + alert + dashboard
```

Wazuh Agent dùng Syscollector thu inventory. Vulnerability Detection trên server đối sánh inventory với dữ liệu từ Wazuh CTI; package được đánh dấu vulnerable khi version nằm trong affected range của CVE [10], [11]. CTI tổng hợp dữ liệu vendor và các nguồn như NVD, OSV, CISA, sau đó chuẩn hóa/sanitization/merging [10].

Đây là bài toán đối sánh tri thức có điều kiện phiên bản, không nên thay hoàn toàn bằng classifier. AI phù hợp cho bước sau:

```text
Verified finding → Vulnerability AI → priority score + explanation + SLA
```

### 4.4. Custom rules của prototype

Prototype dùng dải ID riêng:

| Rule | Điều kiện | Level | Group |
|---:|---|---:|---|
| 100500 | `integration=wazuh_ai` | 0 | base grouping |
| 100501 | `ai.classification=benign` | 5 | `wazuh_ai,benign` |
| 100502 | `ai.classification=suspicious` | 8 | `wazuh_ai,suspicious` |
| 100503 | `ai.classification=malicious` | 12 | `wazuh_ai,malicious` |

Description hiển thị `risk_score`, `attack_type` và original rule ID. Reader bỏ qua group `wazuh_ai` và rule 100500–100599 để tránh vòng lặp AI → Wazuh → AI.

---

## 5. Thực nghiệm Wazuh trong môi trường lab

### 5.1. Triển khai server

Ảnh từ `BaoCaoThucTapTuan1.docx` cho thấy Wazuh Server được triển khai trên WSL2/Ubuntu và kiểm tra thông tin hệ điều hành, network interface.

![Thông tin Wazuh Server trên WSL2](report_assets/wazuh_demo/01-wazuh-server-wsl.png)

**Hình 1.** Thông tin hệ điều hành và địa chỉ IP của Wazuh Server trên WSL2.

![Phiên bản thành phần Wazuh](report_assets/wazuh_demo/02-wazuh-component-versions.png)

**Hình 2.** Kiểm tra phiên bản Wazuh Manager, Indexer và Dashboard trong lab.

### 5.2. Trạng thái service và Agent

![Trạng thái service và agent](report_assets/wazuh_demo/03-services-and-agents.png)

**Hình 3.** Các service trung tâm ở trạng thái active và danh sách agent gồm server local cùng agent `TEST1`.

![Kiểm tra cổng agent](report_assets/wazuh_demo/04-agent-port-connectivity.png)

**Hình 4.** Agent kiểm tra kết nối TCP đến cổng 1514 và 1515 của server thành công.

![Thông tin agent TEST1](report_assets/wazuh_demo/05-agent-test1-status.png)

**Hình 5.** `agent_control` hiển thị trạng thái Active và thông tin hệ điều hành của `TEST1`.

Kết quả này xác nhận đường truyền Agent–Manager hoạt động trước khi thực hiện các use case bảo mật.

### 5.3. Demo File Integrity Monitoring

FIM của Wazuh theo dõi việc tạo, sửa và xóa file; có thể dùng who-data để bổ sung user/process gây thay đổi [12]. Trong lab, thư mục `/home/wazuh-demo` được cấu hình realtime, sau đó tạo, sửa và xóa `test.txt`.

![Cấu hình và test FIM](report_assets/wazuh_demo/06-fim-configuration-test.png)

**Hình 6.** Cấu hình FIM realtime và thao tác tạo/sửa/xóa file thử nghiệm.

![FIM trên Dashboard](report_assets/wazuh_demo/07-fim-dashboard-events.png)

**Hình 7.** Dashboard ghi nhận File added, Integrity checksum changed và File deleted; các rule FIM quan sát được gồm 554, 550 và 553.

Kịch bản này chứng minh chuỗi hoàn chỉnh: cấu hình Agent → thay đổi file → gửi sự kiện → decoder/rule → Dashboard.

### 5.4. Demo truy cập đặc quyền sudo

Lab thực hiện `sudo whoami`, truy cập `/etc/shadow`, tạo/chỉnh sửa user và theo dõi `/var/log/auth.log`.

![Thử nghiệm sudo](report_assets/wazuh_demo/08-sudo-shadow-test.png)

**Hình 8.** Tài khoản người dùng sử dụng `sudo` để chuyển ngữ cảnh root và đọc file nhạy cảm.

![Log sudo](report_assets/wazuh_demo/09-sudo-auth-log.png)

**Hình 9.** `auth.log` chứa session sudo, lệnh thực thi và các thao tác user/group phục vụ điều tra.

![Sự kiện sudo trên Dashboard](report_assets/wazuh_demo/10-sudo-dashboard-events.png)

**Hình 10.** Các sự kiện PAM/sudo được Wazuh decode và hiển thị theo rule ID/level trên Dashboard.

Wazuh cũng có thể kết hợp Auditd, CDB list và custom rule để cảnh báo lệnh nguy hiểm chạy trong ngữ cảnh root [13].

### 5.5. USB và Bluetooth

Hai use case này thuộc yêu cầu mở rộng nhưng chưa có ảnh chứng minh trong tài liệu nguồn. Kế hoạch thực nghiệm:

- **USB:** thu kernel/udev event hoặc biến động `lsusb`, chuẩn hóa vendor/product/serial, tạo custom rule cho device add/remove và thiết bị không nằm trong allowlist.
- **Bluetooth:** thu `bluetoothd`/journald event, theo dõi adapter bật/tắt, discovery, pairing và connection; tạo rule cho pairing trái phép hoặc thiết bị lạ.
- Với cả hai, cần lưu timestamp, agent, device ID, user/process liên quan và chụp kết quả trên Dashboard.

Không đánh dấu hai use case là “đã hoàn thành” cho tới khi có cấu hình, raw log, kết quả `wazuh-logtest` và Dashboard screenshot.

---

## 6. Kiến trúc prototype Wazuh AI

![Kiến trúc Wazuh AI](report_assets/generated/wazuh_ai_architecture.png)

**Hình 11.** Kiến trúc hiện tại và nhánh Vulnerability AI đề xuất.

### 6.1. Alert reader

Reader xử lý `/var/ossec/logs/alerts/alerts.json` theo các nguyên tắc:

- Lần mở đầu tiên seek tới cuối file, không đọc lại lịch sử.
- Chỉ xử lý dòng đầy đủ kết thúc bằng newline.
- Bỏ qua JSON lỗi mà tiến trình không dừng.
- Bỏ qua group `wazuh_ai`, custom rule 100500–100599 và alert dưới `MIN_RULE_LEVEL`.
- Chuẩn hóa thành 12 trường: timestamp, agent, rule, source và raw alert.
- Hash `timestamp + agent_id + rule_id + full_log` để deduplicate.
- Ghi alert vào SQLite trước khi gọi API.
- Retry theo exponential backoff nếu API lỗi.
- Dùng SQLite WAL và `synchronous=FULL` cho queue bền vững.
- Sau khi nhận kết quả, append một JSON object trên mỗi dòng vào `ai-results.json` và `fsync`.
- So sánh inode/device để phát hiện rotation; phát hiện truncate qua file size.

### 6.2. FastAPI và predictor interface

Các endpoint chính:

| Method | Path | Vai trò |
|---|---|---|
| GET | `/api/v1/health` | Health check |
| GET | `/api/v1/info` | Thông tin service/model |
| POST | `/api/v1/analyze/alert` | Phân tích Wazuh alert đã chuẩn hóa |
| POST | `/api/v1/analyze/suricata-flow` | Nhận Suricata EVE event và build feature |
| POST | `/api/v1/analyze/network-flow` | Nhận trực tiếp feature dict |
| GET | `/` | Dashboard test inference |
| GET | `/api/docs` | Swagger UI |

`Predictor` là Protocol chung. `MockPredictor` và `JoblibPredictor` cùng trả `PredictionResult`, nên có thể thay backend mà không đổi API contract. Model network có adapter riêng, kiểm tra artifact version, feature schema, class và decision threshold.

### 6.3. Output quay lại Wazuh

```json
{
  "integration": "wazuh_ai",
  "event_type": "ai_alert_analysis",
  "timestamp": "...",
  "agent": {"id": "001", "name": "TEST1", "ip": "..."},
  "original_alert": {
    "rule_id": "5712",
    "rule_level": 12,
    "rule_description": "..."
  },
  "ai": {
    "classification": "malicious",
    "risk_score": 100,
    "confidence": 0.92,
    "attack_type": "ssh_brute_force"
  }
}
```

Wazuh đọc `/var/ossec/logs/ai/ai-results.json` với `log_format=json`; JSON decoder trích field và custom rules phân loại lại thành alert Wazuh. Analyst tìm bằng `rule.groups:wazuh_ai`.

---

## 7. Dataset và quy trình kiểm tra chất lượng

### 7.1. Dataset CICIDS2017

CICIDS2017 do Canadian Institute for Cybersecurity, University of New Brunswick công bố. Dataset gồm benign traffic và nhiều loại tấn công, thu trong 5 ngày; CSV được tạo từ CICFlowMeter với labeled flows [14]. Dataset phù hợp xây baseline network IDS nhưng có ba hạn chế quan trọng:

- Dữ liệu được thu năm 2017, không đại diện đầy đủ traffic hiện tại.
- Attack family gắn chặt với từng ngày, dễ gây leakage khi random split.
- CICFlowMeter feature không tồn tại trực tiếp trong Wazuh alert thông thường.

### 7.2. Trạng thái dataset thô

| Thuộc tính | Kết quả |
|---|---:|
| Số file CSV | 8 |
| Tổng số dòng | 2.830.743 |
| Số cột schema thô | 79 |
| Missing feature values | 1.358 |
| Infinite values | 4.376 |
| Duplicate rows | 308.381 |
| Label có ký tự encoding thay thế | 2.180 |
| Cột hằng | 8 |
| Duplicate header | `Fwd Header Length` trong 8 file |
| Kết luận validator | `dirty` |

Validator đếm **5.742 error** và **310.569 warning**. Train trực tiếp trên bản thô có nguy cơ lỗi số học, bias từ duplicate và không tái lập đúng schema.

### 7.3. Quy trình làm sạch

1. Đọc theo chunk để không nạp 2,8 triệu dòng cùng lúc.
2. Strip header và chuẩn hóa label bị lỗi encoding.
3. Chuyển feature sang numeric.
4. Thay `Inf/-Inf` bằng missing tạm thời.
5. Tái tính `Flow Bytes/s` và `Flow Packets/s` từ duration/counters.
6. Bỏ `Fwd Header Length.1` và tám cột hằng.
7. Loại exact duplicate toàn dataset bằng hash dòng.
8. Ghi từng partition theo ngày dạng `.csv.gz`.
9. Chạy validator lại trên dữ liệu đã lưu.

![Tóm tắt cleaning](report_assets/generated/dataset_cleaning_summary.png)

**Hình 12.** Từ 2.830.743 dòng thô còn 2.522.362 dòng sạch; 308.381 dòng trùng bị loại.

### 7.4. Kết quả dữ liệu sạch

| Thuộc tính | Kết quả |
|---|---:|
| Số partition | 8 |
| Số dòng | 2.522.362 |
| Số feature còn lại | 69 |
| Duplicate còn lại | 0 |
| Missing còn lại | 0 |
| Infinity còn lại | 0 |
| Cột hằng còn lại | 0 |
| Error/Warning | 0/0 |
| Validator status | `clean` |

Giá trị đã sửa: 2.867 `Flow Bytes/s` và 2.867 `Flow Packets/s`. `rows_dropped_missing=0`, nghĩa là có thể sửa toàn bộ các giá trị rate không hợp lệ mà không cần loại thêm dòng ngoài duplicate.

### 7.5. Phân bố lớp sau cleaning

| Label | Số dòng | Tỷ lệ |
|---|---:|---:|
| BENIGN | 2.096.484 | 83,1159% |
| DoS Hulk | 172.849 | 6,8527% |
| DDoS | 128.016 | 5,0752% |
| PortScan | 90.819 | 3,6006% |
| DoS GoldenEye | 10.286 | 0,4078% |
| FTP-Patator | 5.933 | 0,2352% |
| DoS slowloris | 5.385 | 0,2135% |
| DoS Slowhttptest | 5.228 | 0,2073% |
| SSH-Patator | 3.219 | 0,1276% |
| Bot | 1.953 | 0,0774% |
| Web Attack - Brute Force | 1.470 | 0,0583% |
| Web Attack - XSS | 652 | 0,0258% |
| Infiltration | 36 | 0,0014% |
| Web Attack - SQL Injection | 21 | 0,0008% |
| Heartbleed | 11 | 0,0004% |

Tổng binary attack là **425.878 dòng (16,8841%)**. Các lớp Heartbleed, SQL Injection và Infiltration quá ít để đánh giá multiclass đáng tin cậy. Do đó bài toán chính hiện tại là binary `benign/attack`.

---

## 8. EDA và đánh giá độ tương thích với Wazuh

### 8.1. EDA

EDA dùng sample 93.412 dòng từ dữ liệu sạch; sample có 0 missing và 0 Infinity.

![Phân bố lớp](../reports/eda_clean/class_distribution.png)

**Hình 13.** Phân bố label thể hiện mất cân bằng lớn giữa benign, DoS/DDoS và các attack hiếm.

![Phân bố feature Suricata](../reports/eda_clean/suricata_feature_distributions.png)

**Hình 14.** Phân bố các feature có thể ánh xạ từ Suricata; nhiều feature lệch phải và có outlier lớn.

![Correlation heatmap](../reports/eda_clean/correlation_heatmap.png)

**Hình 15.** Heatmap tương quan giúp nhận biết các biến derived/counter có quan hệ mạnh; không được diễn giải tương quan là quan hệ nhân quả.

Các feature có phương sai cao gồm `Flow Duration`, `Fwd IAT Total`, `Bwd IAT Total`, `Flow Bytes/s`, các biến IAT và Idle. Đây cũng là nhóm feature khó thu trực tiếp từ alert Wazuh thông thường.

### 8.2. Vì sao 69 CICIDS feature không phù hợp alert Wazuh thông thường?

Schema alert đã chuẩn hóa chủ yếu có:

```text
timestamp, agent, rule, groups, source_ip, source_user, full_log
```

Trong khi CICIDS cần packet/flow statistics như IAT, packet length, TCP flags, window size, active/idle. Báo cáo compatibility cho kết quả:

- ordinary Wazuh alert: **0/69 feature có sẵn**;
- CICIDS full profile: chỉ phù hợp offline;
- Suricata EVE flow: có thể ánh xạ có điều kiện 12 feature.

Nếu đưa `rule_id`/`rule_level` vào model rồi dùng chính Wazuh rule làm label, model có thể chỉ học lại rule engine. Đây là target leakage và không chứng minh AI tốt hơn rule.

### 8.3. Profile 12 feature Suricata

| CICIDS feature | Nguồn Suricata EVE |
|---|---|
| Destination Port | `dest_port` |
| Flow Duration | `flow.age` hoặc `flow.end - flow.start` |
| Total Fwd Packets | `flow.pkts_toserver` |
| Total Backward Packets | `flow.pkts_toclient` |
| Total Length of Fwd Packets | `flow.bytes_toserver` |
| Total Length of Bwd Packets | `flow.bytes_toclient` |
| Flow Bytes/s | tổng byte / duration |
| Flow Packets/s | tổng packet / duration |
| Down/Up Ratio | client packet / server packet |
| Average Packet Size | tổng byte / tổng packet |
| Avg Fwd Segment Size | server byte / server packet |
| Avg Bwd Segment Size | client byte / client packet |

Directional byte counters chỉ là xấp xỉ CICFlowMeter directional lengths. Đây là lý do bắt buộc external validation trên EVE flow thật trước production.

---

## 9. Thiết kế thí nghiệm huấn luyện

### 9.1. Bài toán

- Input: network flow feature.
- Output: `benign` hoặc `attack`.
- Random state: 42.
- Sample chính: tối đa 50.000 dòng mỗi lớp, tổng 100.000 dòng cân bằng.
- Random split: train 64.000, validation 16.000, test 20.000.
- Threshold: chọn trên validation bằng cách tối đa F1 của lớp attack; không chọn trên test.

### 9.2. Hai chiến lược split

**Random stratified split:** các lớp cân bằng và giữ tỷ lệ giữa train/validation/test. Ưu điểm là so sánh model ổn định; nhược điểm là flow cùng ngày/họ tấn công có thể xuất hiện ở cả train và test.

**Day split:** train trên Monday–Wednesday, validation trên Thursday, test trên Friday. Đây là bài kiểm tra khó hơn vì DDoS/PortScan Friday có distribution khác train. Với profile 12 feature, số dòng là train 54.669, validation 10.148, test 35.183.

### 9.3. Model và hyperparameter

| Model | Cấu hình chính | Mục đích |
|---|---|---|
| Logistic Regression | median imputer, StandardScaler, `max_iter=500`, class balanced | Baseline tuyến tính, nhanh và dễ giải thích |
| Random Forest | 160 trees, `max_depth=24`, `min_samples_leaf=2`, balanced subsample | Baseline cây mạnh, quan hệ phi tuyến |
| HistGradientBoosting | learning rate 0,1; 180 iterations; 31 leaf nodes; L2=1; balanced | Model chính gọn, nhanh, phù hợp tabular |

KNN không được chọn làm model chính vì inference/memory tăng theo dữ liệu huấn luyện và cần scaling. XGBoost có thể là thí nghiệm kế tiếp nhưng không tự giải quyết distribution shift.

### 9.4. Chỉ số đánh giá

- **Accuracy:** tỷ lệ dự đoán đúng trên toàn bộ test set.
- **Balanced accuracy:** trung bình recall của các lớp, hữu ích khi mất cân bằng.
- **Precision attack:** trong các flow bị báo attack, tỷ lệ thật sự là attack.
- **Recall attack:** trong các attack thật, tỷ lệ model phát hiện được.
- **F1:** trung bình điều hòa precision và recall.
- **Macro-F1:** F1 trung bình không trọng số giữa các lớp.
- **ROC-AUC:** khả năng xếp hạng positive cao hơn negative trên nhiều threshold.
- **PR-AUC:** phù hợp hơn khi positive hiếm, tập trung precision–recall.
- **Confusion matrix:** số/tỷ lệ true attack, false negative, false positive và true benign.
- **Latency:** thời gian inference quy đổi trên 1.000 dòng trong môi trường thử nghiệm.

Không có biểu đồ loss theo epoch vì Logistic Regression/Random Forest/HistGradientBoosting trong pipeline không được huấn luyện theo epoch như neural network. Thay vào đó báo cáo dùng validation/test metrics, confusion matrix, threshold và biểu đồ so sánh model.

---

## 10. Kết quả huấn luyện và đánh giá

### 10.1. Thí nghiệm ban đầu trên full feature

| Dataset | Model | Split | Accuracy | Macro-F1 | Attack precision | Attack recall | PR-AUC |
|---|---|---|---:|---:|---:|---:|---:|
| Raw/full | Logistic Regression | Random | 0,9377 | 0,9377 | 0,9224 | 0,9558 | 0,9673 |
| Raw/full | Random Forest | Random | 0,9978 | 0,9977 | 0,9974 | 0,9981 | 0,9998 |
| Raw/full | HistGradientBoosting | Random | 0,9983 | 0,9983 | 0,9977 | 0,9990 | 0,9999 |
| Raw/full | HistGradientBoosting | Day | 0,5347 | 0,5114 | 0,9773 | 0,2552 | 0,8489 |

Kết quả random rất cao nhưng day split sụt mạnh. Đây là dấu hiệu random split đánh giá quá lạc quan do cùng nguồn/ngày/tấn công giữa train và test.

### 10.2. Retrain trên dữ liệu sạch và 12 feature

| Model | Split | Accuracy | Balanced accuracy | Macro-F1 | Attack precision | Attack recall | Attack F1 | PR-AUC | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | Random | 0,7861 | 0,7861 | 0,7842 | 0,7418 | 0,8776 | 0,8040 | 0,8464 | 0,8262 |
| Random Forest | Random | 0,9905 | 0,9905 | 0,9904 | 0,9878 | 0,9932 | 0,9905 | 0,9995 | 0,9995 |
| HistGradientBoosting | Random | **0,9909** | **0,9909** | **0,9909** | 0,9866 | **0,9953** | **0,9909** | 0,9995 | 0,9995 |
| HistGradientBoosting | Day | 0,6438 | 0,7038 | 0,6395 | **0,9602** | 0,4361 | 0,5998 | 0,8089 | 0,6631 |

![So sánh model](report_assets/generated/clean_model_comparison.png)

**Hình 16.** Random Forest và HistGradientBoosting tốt hơn rõ rệt Logistic Regression trên random split.

### 10.3. Validation và test của model được chọn

| Phase | Rows | Accuracy | Macro-F1 | Attack precision | Attack recall | PR-AUC | Threshold |
|---|---:|---:|---:|---:|---:|---:|---:|
| Validation | 16.000 | 0,9914 | 0,9914 | 0,9874 | 0,9956 | 0,9995 | 0,528437 |
| Test | 20.000 | 0,9909 | 0,9909 | 0,9866 | 0,9953 | 0,9995 | 0,528437 |

Hai phase gần nhau trên random split, không có dấu hiệu overfit lớn trong cùng distribution. Tuy nhiên điều này không thay thế day/external split.

### 10.4. Confusion matrix

![Confusion matrix random split](../reports/confusion_clean_suricata_binary_histgb_random_20260714T125100Z.png)

**Hình 17.** Confusion matrix chuẩn hóa của HistGradientBoosting trên random test split.

Confusion matrix dạng số, thứ tự `[attack, benign]`:

```text
                 Pred attack    Pred benign
True attack          9.953            47
True benign            135         9.865
```

Model bỏ sót 47/10.000 attack và báo nhầm 135/10.000 benign trong random test set.

![Confusion matrix day split](../reports/confusion_clean_suricata_binary_histgb_day_20260714T125148Z.png)

**Hình 18.** Day split cho thấy 12.142/21.531 attack bị dự đoán benign, dù precision attack vẫn cao.

```text
                 Pred attack    Pred benign
True attack          9.389        12.142
True benign            389        13.263
```

Day split có false negative rất lớn. Nếu triển khai production theo threshold hiện tại, model có thể bỏ sót phần lớn attack thuộc distribution mới.

### 10.5. Khoảng cách tổng quát hóa

![Generalization gap](report_assets/generated/histgb_generalization_gap.png)

**Hình 19.** Random split và day split khác nhau mạnh; attack recall giảm từ 0,9953 xuống 0,4361.

Kết luận khoa học quan trọng nhất không phải “accuracy 99%” mà là:

> Model học tốt các pattern xuất hiện trong cùng distribution, nhưng chưa tổng quát tốt sang ngày và họ tấn công mới.

### 10.6. Hiệu quả triển khai

![Model efficiency](report_assets/generated/model_efficiency.png)

**Hình 20.** Kích thước artifact và latency inference của ba model 12-feature.

| Model | Fit time | Test latency/1.000 dòng | Artifact xấp xỉ |
|---|---:|---:|---:|
| Logistic Regression | 2,99 s | 0,44 ms | 0,004 MB |
| Random Forest | 5,78 s | 7,11 ms | 12,46 MB |
| HistGradientBoosting | 5,64 s | 5,27 ms | 0,64 MB |

HistGradientBoosting được promote thành `models/network_flow_model.joblib` vì recall cao hơn nhẹ, artifact nhỏ hơn Random Forest nhiều và inference nhanh hơn Random Forest trong phép đo hiện tại.

---

## 11. Kết quả demo tích hợp

### 11.1. Demo alert API

Payload SSH brute force giả lập được gửi tới `/api/v1/analyze/alert`. Kết quả thật từ service:

```json
{
  "service": "wazuh_ai_threat_service",
  "alert_id": "df65ce10d5b9f697677a",
  "original_rule_id": "5712",
  "agent_name": "ubuntu-endpoint",
  "classification": "malicious",
  "risk_score": 100,
  "confidence": 0.92,
  "attack_type": "ssh_brute_force",
  "model_name": "prototype-rule-scorer",
  "model_version": "1.0.0"
}
```

Kết quả chứng minh schema/API/routing hoạt động. Đây vẫn là deterministic mock scorer dựa trên rule level, sudo, account creation, SSH failure, brute force và FIM; không được dùng như bằng chứng hiệu năng ML.

### 11.2. Demo model network với dòng CICIDS sạch

Hai dòng thật được lấy từ partition Friday DDoS và gửi qua artifact đã promote:

| True label | Prediction | Confidence | Kết quả |
|---|---|---:|---|
| BENIGN | benign | 0,999866 | Đúng |
| DDoS | attack | 0,999886 | Đúng |

Đây là smoke test inference cho hai bản ghi, không thay thế metrics trên toàn test set.

### 11.3. Demo network API với feature tổng hợp

Request 12 feature tổng hợp nhận HTTP 200 và kết quả:

```json
{
  "service": "wazuh_ai_network_threat_service",
  "classification": "benign",
  "is_attack": false,
  "confidence": 0.9998215877,
  "probabilities": {
    "attack": 0.0001784123,
    "benign": 0.9998215877
  },
  "model_name": "histgb",
  "model_version": "20260714T125100Z"
}
```

### 11.4. Replay và live adapter

- `demo/replay_cicids.py`: lấy dữ liệu CICIDS, gọi API, ghi kết quả vào `ai-results.json`; dùng để demo offline trên Wazuh Dashboard.
- `demo/tail_suricata.py`: tail `eve.json`, chỉ xử lý flow mới, gọi `/api/v1/analyze/suricata-flow` và ghi output Wazuh AI.
- `ai_service/suricata_features.py`: ánh xạ/derive 12 feature và xử lý duration/counter.

### 11.5. Unit tests

Lệnh `pytest -q` cho kết quả:

```text
........................  [100%]
24 passed
```

Test bao phủ API contract, validation, dashboard routes, backward-compatible routes, alert normalization/filtering, malformed JSON, spool retry, dedup, output JSON, rotation detection, dataset validation, Suricata feature mapping và network artifact inference.

---

## 12. Thiết kế hai dịch vụ AI theo mục tiêu đề tài

### 12.1. Dịch vụ 1 – Threat Analysis/Intelligence

#### Trạng thái hiện tại

- Framework alert enrichment: đã có.
- Network flow model: đã huấn luyện.
- IOC reputation model/service: chưa có.
- Alert-native ML model: chưa có dataset gán nhãn.

#### Thiết kế đề xuất

Input nên hỗ trợ hai nhánh:

1. **Alert behavioral analysis:** Wazuh alert/context, chuỗi event theo agent/user/IP.
2. **IOC enrichment:** IP, domain, URL, file hash cùng dữ liệu reputation/first seen/last seen/source count.

Feature không nên chỉ gồm `rule_id` và `rule_level`. Nên dùng:

- Số alert theo agent/source IP trong cửa sổ 1/5/30 phút.
- Số user/port/host đích khác nhau.
- Chuỗi authentication failure → success → sudo.
- Novelty của process/path/domain trên chính agent.
- IOC source count, recency, reputation, ASN, country và category.
- Asset criticality và user privilege.

Model baseline: Logistic Regression; model chính có thể là HistGradientBoosting/XGBoost. Nếu dùng language model, chỉ dùng để tóm tắt/explanation hoặc embedding text sau khi đã có benchmark ML và cơ chế chống prompt injection từ log.

#### Dataset

- Xuất Wazuh alert JSON từ lab.
- Chạy các kịch bản benign và attack theo timeline có ground truth.
- Dùng rule làm weak label ban đầu nhưng phải có tập audit do người đánh giá lại.
- Split theo thời gian/host, không random từng alert độc lập.
- External test bằng agent hoặc giai đoạn thu khác.

### 12.2. Dịch vụ 2 – Vulnerability Prioritization AI

#### Nguyên tắc

Giữ Wazuh Vulnerability Detection để đối sánh package/version–CVE. Dịch vụ AI nhận các finding đã xác minh và tính priority. Cách này an toàn, giải thích được và đúng mục tiêu giảm tải remediation.

#### Nguồn dữ liệu

- Wazuh CTI finding và Syscollector inventory.
- CVSS vector/base score, CWE, publish/modified time.
- EPSS historical snapshot. EPSS ước lượng xác suất quan sát khai thác trong 30 ngày tới và chỉ là thành phần threat, không phải risk đầy đủ [15].
- CISA KEV làm bằng chứng lỗ hổng đã bị khai thác thực tế [16].
- Asset criticality, internet exposure, business owner, compensating controls.
- Public exploit và exploit maturity nếu có nguồn hợp lệ.

#### Schema feature ban đầu

```text
cvss_base_score
cvss_attack_vector
cvss_privileges_required
epss
epss_percentile
is_kev
cve_age_days
has_public_exploit
asset_criticality
internet_exposed
package_prevalence
compensating_control_score
```

#### Nhãn và tránh future leakage

Nhãn có thể là “observed exploitation trong N ngày”, “incident liên quan CVE”, hoặc “khắc phục trong SLA do analyst xác nhận”. Mọi feature phải lấy theo snapshot tại thời điểm dự đoán. Không được dùng EPSS/CISA KEV cập nhật sau thời điểm nhãn quá khứ, vì đó là future leakage.

#### Model và metrics

- Baseline score có trọng số và Logistic Regression.
- So sánh Random Forest, HistGradientBoosting/XGBoost.
- Metrics: PR-AUC, recall@K, precision@K, NDCG, Brier score/calibration và số finding phải xử lý để bắt được 80–90% positive.
- Split theo thời gian; test trên tháng/quý tương lai.

Endpoint đề xuất:

```text
POST /api/v1/vulnerabilities/prioritize
GET  /api/v1/vulnerabilities/model-info
```

Output:

```json
{
  "cve": "CVE-YYYY-NNNN",
  "agent_id": "001",
  "priority": "critical",
  "risk_score": 92,
  "exploit_probability": 0.71,
  "explanation": ["CISA KEV", "internet exposed", "critical asset"],
  "recommended_sla_hours": 24,
  "model_version": "..."
}
```

---

## 13. Đánh giá mức độ hoàn thành

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Tìm hiểu SIEM/SOC và hai khối chức năng | Hoàn thành phần nền tảng | Chương 2 |
| Tìm hiểu kiến trúc Wazuh | Hoàn thành | Lab + Chương 3 |
| Triển khai Server/Agent | Hoàn thành | Hình 1–5 |
| Demo FIM | Hoàn thành | Hình 6–7 |
| Demo sudo/privilege | Hoàn thành | Hình 8–10 |
| Demo USB | Chưa có bằng chứng | Kế hoạch tại 5.5 |
| Demo Bluetooth | Chưa có bằng chứng | Kế hoạch tại 5.5 |
| Nghiên cứu rule/decoder | Hoàn thành | Custom rules + logtest workflow |
| Alert reader realtime | Hoàn thành | Source + unit test |
| Spool, retry, dedup, rotation | Hoàn thành | SQLite + unit test |
| FastAPI/predictor interface | Hoàn thành | API + Swagger + test |
| Mock alert scorer | Hoàn thành ở mức framework | Không phải trained AI |
| Cleaning/validation CICIDS | Hoàn thành | 2.522.362 dòng clean |
| EDA | Hoàn thành | Hình 13–15 |
| Train 3 baseline model | Hoàn thành | Metrics + artifact |
| Network threat model API | Hoàn thành prototype | HistGB artifact + smoke test |
| Live Suricata adapter | Có mã nguồn | Cần external lab validation |
| Threat-intelligence IOC service | Chưa hoàn thành | Mới thiết kế |
| Vulnerability AI service | Chưa hoàn thành | Mới thiết kế/dataset proposal |
| Wazuh AI custom rules | Hoàn thành | Rules 100500–100503 |
| Unit tests | Hoàn thành | 24 passed |
| Production readiness | Chưa đạt | Day-split recall 0,4361 |

Đánh giá tổng quát: phần nền tảng Wazuh, framework tích hợp và thí nghiệm network ML đã tạo được demo định lượng. Để đạt trọn mục tiêu đề tài, ưu tiên tiếp theo là Vulnerability AI có dataset thật và một threat-intelligence/alert-native service đúng nghĩa, sau đó external validation trên log/flow lab.

---

## 14. Hạn chế, rủi ro và hướng phát triển

### 14.1. Hạn chế dữ liệu/model

- CICIDS2017 cũ và gắn attack family với ngày.
- Random split có thể leakage theo scenario.
- 12 feature Suricata là phép ánh xạ xấp xỉ CICFlowMeter.
- Binary model không chỉ ra attack family.
- Class hiếm không đủ để kết luận multiclass.
- Chưa có calibration/reliability diagram và external dataset.

### 14.2. Hạn chế tích hợp

- Alert predictor hiện tại là mock scorer.
- API chưa authentication, rate limit và TLS ở tầng ứng dụng.
- SQLite spool phù hợp prototype nhỏ, chưa phải queue phân tán.
- Chưa đo throughput/backpressure với lưu lượng alert lớn.
- Chưa có dashboard drift và model rollback policy.

### 14.3. Kế hoạch cải thiện theo giai đoạn

**Giai đoạn 1 – Hoàn thiện demo có kiểm soát**

1. Chạy Suricata trong lab, bật EVE flow.
2. Tạo benign, port scan, SSH brute force và DoS theo timeline.
3. Lưu ground truth, replay và đối chiếu Wazuh/AI.
4. Chụp Dashboard với `rule.groups:wazuh_ai`.
5. Hoàn thành USB/Bluetooth và lưu raw log + logtest.

**Giai đoạn 2 – Cải thiện model threat**

1. Train trên feature thu thật thay vì chỉ CICIDS.
2. Split theo thời gian/host/scenario.
3. Báo cáo theo attack family.
4. Thêm calibration, threshold theo chi phí false negative.
5. Test thêm một dataset độc lập.

**Giai đoạn 3 – Vulnerability AI**

1. Xuất vulnerability inventory từ Wazuh.
2. Join CVSS, EPSS historical, KEV và asset context.
3. Xây baseline rule/Logistic Regression.
4. So sánh HistGB/XGBoost bằng time split.
5. Triển khai endpoint prioritization và ghi kết quả về Wazuh.

**Giai đoạn 4 – Vận hành an toàn**

1. Shadow mode song song với rule-based ít nhất một chu kỳ đủ dài.
2. Theo dõi drift, false positive, false negative và analyst feedback.
3. Version model/schema/dataset; hỗ trợ rollback.
4. Chỉ cho phép active response khi có policy và human approval phù hợp.

---

## 15. Hướng dẫn tái tạo thực nghiệm

### 15.1. Chuẩn bị môi trường

```bash
cd ~/wazuh-ai-framework
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 15.2. Kiểm tra và làm sạch dataset

```bash
python -m training.inspect_dataset
python -m training.validate_dataset
python -m training.clean_dataset
python -m training.validate_dataset \
  --data-dir data/clean/cicids2017 \
  --output reports/clean_dataset_validation.json
python -m training.eda
python -m training.check_wazuh_compatibility
```

Validator raw trả exit code khác 0 là có chủ đích vì dataset thô dirty.

### 15.3. Train model

```bash
python -m training.train \
  --feature-profile suricata \
  --model logistic_regression \
  --task binary --split random \
  --max-rows-per-class 50000

python -m training.train \
  --feature-profile suricata \
  --model random_forest \
  --task binary --split random \
  --max-rows-per-class 50000

python -m training.train \
  --feature-profile suricata \
  --model histgb \
  --task binary --split random \
  --max-rows-per-class 50000 \
  --promote

python -m training.train \
  --feature-profile suricata \
  --model histgb \
  --task binary --split day \
  --max-rows-per-class 50000

python -m training.compare_reports
python -m training.generate_report_figures
```

### 15.4. Chạy API và dashboard

```bash
export NETWORK_MODEL_PATH="$PWD/models/network_flow_model.joblib"
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Mở:

```text
Dashboard: http://127.0.0.1:8000/
Swagger:   http://127.0.0.1:8000/api/docs
Health:    http://127.0.0.1:8000/api/v1/health
```

### 15.5. Chạy reader

```bash
set -a
source .env
set +a
python -m alert_reader.reader
```

### 15.6. Replay CICIDS vào Wazuh

```bash
sudo -E .venv/bin/python -m demo.replay_cicids \
  --rows-per-class 3 \
  --output /var/ossec/logs/ai/ai-results.json
```

### 15.7. Live Suricata adapter

```bash
python -m demo.tail_suricata \
  --eve-file /var/log/suricata/eve.json \
  --api-url http://127.0.0.1:8000/api/v1/analyze/suricata-flow \
  --output /var/ossec/logs/ai/ai-results.json
```

### 15.8. Kiểm tra custom rule và test source

```bash
sudo /var/ossec/bin/wazuh-logtest
sudo systemctl restart wazuh-manager
pytest -q
```

Dashboard filter:

```text
rule.groups:wazuh_ai
```

---

## Kết luận

Đề tài đã xây dựng được một nền tảng thực nghiệm có thể chạy và đo lường: Wazuh lab hoạt động, các use case FIM/sudo có bằng chứng, alert reader bền vững, API có contract ổn định, kết quả AI quay lại Wazuh, dataset được kiểm tra/làm sạch, ba model được so sánh và artifact HistGradientBoosting được triển khai.

Kết quả random split 0,9909 chứng minh model có thể học tốt pattern CICIDS với 12 feature; day split 0,6438 chứng minh model chưa đủ tổng quát. Đây là căn cứ để không tuyên bố quá mức và chuyển trọng tâm sang thu flow Suricata thật, split theo thời gian và external validation.

Về mục tiêu “thay hai module bằng hai web-service AI”, hướng phù hợp là hybrid: Threat AI enrichment hỗ trợ triage và phát hiện hành vi; Vulnerability AI ưu tiên các finding đã được Wazuh CTI xác minh. Exact matching, rule-based detection và package/version correlation vẫn cần được giữ như lớp kiểm soát xác định. Cách tiếp cận này vừa có giá trị AI, vừa giữ khả năng giải thích, audit và an toàn vận hành trong SOC.

---

## Tài liệu tham khảo

1. Wazuh, [Getting started with Wazuh](https://documentation.wazuh.com/current/getting-started/index.html).
2. Wazuh, [Architecture](https://documentation.wazuh.com/current/getting-started/architecture.html).
3. Wazuh, [Wazuh server components](https://documentation.wazuh.com/current/getting-started/components/wazuh-server.html).
4. Wazuh, [Data analysis and ruleset](https://documentation.wazuh.com/current/user-manual/ruleset/index.html).
5. Wazuh, [Decoders](https://documentation.wazuh.com/current/user-manual/ruleset/decoders/index.html).
6. Wazuh, [Rules syntax](https://documentation.wazuh.com/current/user-manual/ruleset/ruleset-xml-syntax/rules.html).
7. Wazuh, [Threat intelligence and MITRE ATT&CK](https://documentation.wazuh.com/current/compliance/nist/threat-intelligence.html).
8. Wazuh, [CDB lists and threat intelligence](https://documentation.wazuh.com/current/user-manual/capabilities/malware-detection/cdb-lists-threat-intelligence.html).
9. Wazuh, [External API integration](https://documentation.wazuh.com/current/user-manual/manager/integration-with-external-apis.html).
10. Wazuh, [Vulnerability Detection – How it works](https://documentation.wazuh.com/current/user-manual/capabilities/vulnerability-detection/how-it-works.html).
11. Wazuh, [System inventory – How it works](https://documentation.wazuh.com/current/user-manual/capabilities/system-inventory/how-it-works.html).
12. Wazuh, [File Integrity Monitoring proof of concept](https://documentation.wazuh.com/current/proof-of-concept-guide/poc-file-integrity-monitoring.html).
13. Wazuh, [Monitoring execution of malicious commands](https://documentation.wazuh.com/current/proof-of-concept-guide/audit-commands-run-by-user.html).
14. Canadian Institute for Cybersecurity, University of New Brunswick, [CICIDS2017](https://www.unb.ca/cic/datasets/ids-2017.html).
15. FIRST, [The EPSS Model](https://www.first.org/epss/model) và [EPSS FAQ](https://www.first.org/epss/faq).
16. CISA, [Known Exploited Vulnerabilities Catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog).
17. NIST, [Cybersecurity Framework Functions](https://www.nist.gov/cyberframework/csf-11-five-functions).

### Artifact nội bộ dùng để lập báo cáo

- `docs/BaoCaoThucTapTuan1.docx`: ảnh triển khai và use case Wazuh.
- `reports/dataset_validation.json`: validation dữ liệu thô.
- `data/clean/cicids2017/manifest.json`: cleaning manifest.
- `reports/clean_dataset_validation.json`: validation dữ liệu sạch.
- `reports/eda_clean/eda_report.json`: thống kê EDA.
- `reports/experiment_summary.csv`: bảng tổng hợp thí nghiệm.
- `reports/latest_metrics.json`: metrics model được promote.
- `reports/wazuh_feature_compatibility.json`: đánh giá feature compatibility.
- `models/network_flow_model.joblib`: artifact inference hiện tại.

