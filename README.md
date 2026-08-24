# Wazuh AI Framework

Prototype Python 3.11+ đọc alert mới từ Wazuh 4.x, gửi alert đã chuẩn hóa tới FastAPI và ghi kết quả AI dưới dạng JSON Lines để Wazuh thu thập lại. Predictor mặc định là bộ chấm điểm giả lập; API không phải thay đổi khi chuyển sang model joblib.

Bản tổng hợp đầy đủ về Wazuh lab, dataset, EDA, quá trình train, biểu đồ, metrics, demo và mức độ hoàn thành đề tài có cả bản [Markdown](docs/BAO_CAO_THUC_NGHIEM_WAZUH_AI.md) và [Word](docs/BAO_CAO_THUC_NGHIEM_WAZUH_AI.docx).

Sau khi sửa Markdown, tạo lại bản Word bằng:

```bash
python -m training.markdown_to_docx
```

## Cấu trúc project

```text
wazuh-ai-framework/
├── ai_service/
│   ├── __init__.py
│   ├── main.py
│   ├── predictor.py
│   ├── schemas.py
│   └── static/
│       ├── app.js
│       ├── favicon.svg
│       ├── index.html
│       └── styles.css
├── alert_reader/
│   ├── __init__.py
│   ├── config.py
│   ├── reader.py
│   └── spool.py
├── systemd/
│   ├── wazuh-ai-api.service
│   └── wazuh-ai-reader.service
├── tests/
│   ├── test_api.py
│   └── test_reader.py
├── wazuh/
│   ├── local_rules.xml
│   └── ossec_localfile_snippet.xml
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

Luồng xử lý:

```text
alerts.json -> reader -> SQLite spool -> POST /api/v1/analyze/alert
                                      -> ai-results.json -> Wazuh localfile/rules
```

Nhánh Vulnerability Collector/Enrichment chạy độc lập với model:

```text
wazuh-states-vulnerabilities-* -> PIT/search_after collector -> SQLite reconcile
NVD + CISA KEV + FIRST EPSS + assets.csv                  -> enriched-vulnerabilities.jsonl
```

Hướng dẫn cấu hình, chạy dry-run và contract output nằm tại
[`docs/VULNERABILITY_COLLECTOR_ENRICHMENT.md`](docs/VULNERABILITY_COLLECTOR_ENRICHMENT.md).

Khi chưa có đủ endpoint để thu dữ liệu, generator v2 có thể tạo 40.000 scenario
đa nền tảng với OS lifecycle, patch latency, exposure và security controls. Xem
[`docs/HUONG_DAN_DATASET_AO_THUC_TE_V2.md`](docs/HUONG_DAN_DATASET_AO_THUC_TE_V2.md).
Dataset này chỉ dùng cho nghiên cứu/pipeline test và artifact synthetic luôn bị
chặn promotion lên production.

Để benchmark Logistic/RF/GBDT/CatBoost/LightGBM/XGBoost, ordinal, TabM-style,
FT-Transformer và anomaly models trên Kaggle với cùng split, xem
[`docs/HUONG_DAN_KAGGLE_BENCHMARK.md`](docs/HUONG_DAN_KAGGLE_BENCHMARK.md).

Reader bắt đầu ở cuối `alerts.json`, vì vậy không nạp lại lịch sử khi khởi động. Mỗi alert hợp lệ được ghi vào SQLite trước khi gửi. Khi API lỗi, reader retry với exponential backoff; khi file bị rotate hoặc truncate, reader tự mở lại. Hash của `timestamp + agent_id + rule_id + full_log` được dùng để loại alert trùng. Bản ghi dedup đã hoàn thành được giữ 7 ngày theo mặc định (`DEDUP_RETENTION_DAYS`) để database không tăng vô hạn.

## Cài đặt trên Ubuntu/WSL

```bash
cd /path/to/wazuh-ai-framework
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

Yêu cầu Python 3.11 trở lên. Các tiến trình không cần credential hard-code. Sửa `.env` nếu Wazuh hoặc API dùng đường dẫn/địa chỉ khác.

Nạp biến môi trường khi chạy trực tiếp:

```bash
set -a
source .env
set +a
```

## Chạy FastAPI và reader

Terminal thứ nhất:

```bash
source .venv/bin/activate
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Terminal thứ hai:

```bash
source .venv/bin/activate
set -a
source .env
set +a
python -m alert_reader.reader
```

Kiểm tra API:

```bash
curl -s http://127.0.0.1:8000/api/v1/health
curl -s http://127.0.0.1:8000/api/v1/info
curl -s -X POST http://127.0.0.1:8000/api/v1/analyze/alert \
  -H 'Content-Type: application/json' \
  -d '{
    "timestamp":"2026-01-01T00:00:00Z",
    "agent_id":"001",
    "agent_name":"ubuntu-agent",
    "agent_ip":"10.0.0.2",
    "rule_id":"5712",
    "rule_level":12,
    "rule_description":"sshd: brute force authentication failures",
    "rule_groups":["sshd","authentication_failed"],
    "source_ip":"192.0.2.10",
    "source_user":"tester",
    "full_log":"Failed password for invalid user",
    "raw_alert":{}
  }'
```

Mở `http://127.0.0.1:8000/` để dùng console thử inference. Trang `http://127.0.0.1:8000/alerts` đọc lịch sử từ `ai-results.json` hoặc raw `alerts.json`, hỗ trợ lọc theo agent/rule/source IP, thống kê classification, biểu đồ thời gian và cập nhật alert mới bằng SSE. Tài liệu tương tác Swagger nằm tại `http://127.0.0.1:8000/api/docs`, ReDoc tại `/api/redoc`, còn danh sách route tại `/api/v1`.

Các đường dẫn API chính:

| Chức năng | Method | Đường dẫn |
|---|---|---|
| Trạng thái dịch vụ | GET | `/api/v1/health` |
| Thông tin model | GET | `/api/v1/info` |
| Phân tích Wazuh alert | POST | `/api/v1/analyze/alert` |
| Phân tích Suricata EVE flow | POST | `/api/v1/analyze/suricata-flow` |
| Phân tích network features | POST | `/api/v1/analyze/network-flow` |
| Đọc alert gần nhất | GET | `/api/v1/events/recent` |
| Thống kê và timeline | GET | `/api/v1/events/stats` |
| Stream alert realtime | GET | `/api/v1/events/stream` |

Các endpoint event nhận `source=ai` để đọc `AI_RESULT_FILE`, hoặc `source=wazuh` để đọc `WAZUH_ALERT_FILE`. API process phải có quyền đọc cả hai file. SSE chỉ gửi các dòng mới sau khi kết nối; lịch sử ban đầu được tải qua `/events/recent`.

Các URL cũ như `/health`, `/info`, `/analyze` và `/analyze/*` vẫn được giữ làm alias tương thích, nhưng không còn hiển thị trong OpenAPI.

## Permission cho Wazuh logs

Trên Wazuh manager, tạo thư mục output cho user/group chạy reader. Unit systemd mẫu dùng `wazuh:wazuh`:

```bash
sudo install -d -o wazuh -g wazuh -m 0750 /var/ossec/logs/ai
sudo touch /var/ossec/logs/ai/ai-results.json
sudo chown wazuh:wazuh /var/ossec/logs/ai/ai-results.json
sudo chmod 0640 /var/ossec/logs/ai/ai-results.json
sudo -u wazuh test -r /var/ossec/logs/alerts/alerts.json
sudo -u wazuh test -w /var/ossec/logs/ai
```

Nếu chạy reader bằng user đăng nhập, thêm user đó vào group `wazuh`, đăng xuất/đăng nhập lại rồi kiểm tra quyền:

```bash
sudo usermod -aG wazuh "$USER"
id
test -r /var/ossec/logs/alerts/alerts.json
test -w /var/ossec/logs/ai
```

Không dùng `chmod 777`. Trên WSL, bảo đảm distro hỗ trợ systemd nếu muốn dùng service; nếu không, chạy hai tiến trình trực tiếp hoặc Docker Compose.

## Cấu hình Wazuh localfile

Thêm nội dung sau vào bên trong thẻ `<ossec_config>` của `/var/ossec/etc/ossec.conf`:

```xml
<localfile>
  <location>/var/ossec/logs/ai/ai-results.json</location>
  <log_format>json</log_format>
</localfile>
```

Mẫu có sẵn tại `wazuh/ossec_localfile_snippet.xml`.

## Cài custom rules

Không sửa các rule mặc định trong `/var/ossec/ruleset/rules`. Hợp nhất nội dung `wazuh/local_rules.xml` vào `/var/ossec/etc/rules/local_rules.xml`. Nếu file đích chưa chứa custom rule khác, có thể sao lưu rồi cài mẫu:

```bash
sudo cp /var/ossec/etc/rules/local_rules.xml /var/ossec/etc/rules/local_rules.xml.bak
sudo cp wazuh/local_rules.xml /var/ossec/etc/rules/local_rules.xml
sudo chown root:wazuh /var/ossec/etc/rules/local_rules.xml
sudo chmod 0640 /var/ossec/etc/rules/local_rules.xml
```

Nếu file đích đã có rule riêng, không dùng lệnh `cp` thứ hai; mở file và chèn group `wazuh_ai` để không ghi đè cấu hình hiện tại.

Kiểm tra rule bằng logtest:

```bash
sudo /var/ossec/bin/wazuh-logtest
```

Sau đó dán một dòng JSON:

```json
{"integration":"wazuh_ai","event_type":"ai_alert_analysis","timestamp":"2026-01-01T00:00:00Z","agent":{"id":"001","name":"ubuntu","ip":"10.0.0.2"},"original_alert":{"rule_id":"5712","rule_level":12,"rule_description":"SSH brute force"},"ai":{"service":"wazuh_ai_threat_service","alert_id":"abc123","original_rule_id":"5712","agent_name":"ubuntu","classification":"malicious","risk_score":95,"confidence":0.92,"attack_type":"ssh_brute_force","explanation":["Repeated failures"],"recommended_action":"Investigate immediately","model_name":"prototype-rule-scorer","model_version":"1.0.0"}}
```

Kết quả phải match rule `100503`, level 12 và có groups `wazuh_ai,malicious`.

Kiểm tra cấu hình và restart manager:

```bash
sudo /var/ossec/bin/wazuh-analysisd -t
sudo systemctl restart wazuh-manager
sudo systemctl status wazuh-manager --no-pager
```

Trên Wazuh Dashboard tìm bằng truy vấn:

```text
rule.groups:wazuh_ai
```

## Cài dưới dạng systemd service

Các unit mẫu giả định project nằm tại `/opt/wazuh-ai-framework` và virtualenv nằm trong đó:

```bash
sudo cp -a . /opt/wazuh-ai-framework
sudo python3 -m venv /opt/wazuh-ai-framework/.venv
sudo /opt/wazuh-ai-framework/.venv/bin/pip install -r /opt/wazuh-ai-framework/requirements.txt
sudo cp .env.example /etc/wazuh-ai.env
sudo cp systemd/wazuh-ai-api.service systemd/wazuh-ai-reader.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wazuh-ai-api wazuh-ai-reader
```

Điều chỉnh `/etc/wazuh-ai.env` và quyền model nếu dùng joblib.

## Chạy bằng Docker Compose

Docker reader cần đọc log Wazuh của host và ghi thư mục AI. Sau khi tạo thư mục với quyền phù hợp:

```bash
cp .env.example .env
docker compose build
docker compose up -d
docker compose ps
```

`alert-reader` mặc định dùng UID/GID 0 trong Compose để tương thích volume Wazuh. Nên đặt `WAZUH_AI_UID` và `WAZUH_AI_GID` trong shell hoặc `.env` thành UID/GID có đúng quyền trên host.

## Chạy unit tests

```bash
source .venv/bin/activate
pytest -q
```

Tests kiểm tra endpoint/validation, scoring SSH và FIM, filter vòng lặp, schema chuẩn hóa, malformed JSON, dedup, spool khi API offline và JSON output.

## AI network-flow experiment

Project có pipeline CICIDS2017 hoàn chỉnh để khảo sát dữ liệu, train Logistic Regression/Random Forest/HistGradientBoosting, so sánh random split với day split, xuất joblib và replay kết quả vào Wazuh:

```bash
python -m training.inspect_dataset
python -m training.validate_dataset
python -m training.clean_dataset
python -m training.validate_dataset --data-dir data/clean/cicids2017 --output reports/clean_dataset_validation.json
python -m training.eda
python -m training.train --feature-profile suricata --model histgb --task binary --split random --max-rows-per-class 50000 --promote
python -m training.compare_reports
export NETWORK_MODEL_PATH="$PWD/models/network_flow_model.joblib"
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Hướng dẫn, kết quả hiện tại, hạn chế dataset và kế hoạch Vulnerability AI nằm tại `docs/AI_EXPERIMENTS.md`.

`training.validate_dataset` trả exit code `1` khi phát hiện lỗi ảnh hưởng huấn luyện và ghi chi tiết vào `reports/dataset_validation.json`. Dùng thêm `--fail-on-warning` nếu muốn duplicate/cột hằng cũng làm pipeline CI thất bại.

Model được promote dùng 12 feature có thể xây từ Suricata EVE flow thay vì 69 CICFlowMeter feature offline. Để thử live flow:

```bash
export NETWORK_MODEL_PATH="$PWD/models/network_flow_model.joblib"
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
python -m demo.tail_suricata --eve-file /var/log/suricata/eve.json
```

## Thay mock predictor bằng model joblib

`ai_service.predictor.Predictor` là interface chung. `JoblibPredictor` đã cung cấp adapter cho model scikit-learn tương thích `predict()` và tùy chọn `predict_proba()`.

Model phải nhận sáu feature theo đúng thứ tự:

```text
rule_level, has_sudo, has_account_creation, has_ssh_failure, has_brute_force, has_fim
```

Nhãn trả về phải là `benign`, `suspicious` hoặc `malicious`. Export model:

```python
import joblib

joblib.dump(model, "models/model.joblib")
```

Chọn model mà không sửa API:

```bash
export PREDICTOR_BACKEND=joblib
export MODEL_PATH=/absolute/path/to/models/model.joblib
export MODEL_VERSION=2026.07.1
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Nếu pipeline dùng feature khác, tạo class mới triển khai `Predictor.predict()` và chọn nó trong `build_predictor()`; contract `/api/v1/analyze/alert` vẫn giữ nguyên.

## Kiểm tra log và xử lý lỗi

```bash
journalctl -u wazuh-ai-api -f
journalctl -u wazuh-ai-reader -f
sudo tail -f /var/ossec/logs/ossec.log
sudo tail -f /var/ossec/logs/ai/ai-results.json
curl -v http://127.0.0.1:8000/api/v1/health
sqlite3 /var/ossec/logs/ai/ai-spool.db 'select count(*) from pending_alerts;'
```

Các lỗi thường gặp:

- `Permission denied`: kiểm tra quyền đọc `alerts.json`, quyền ghi thư mục `ai`, UID/GID của container hoặc user trong unit systemd.
- API offline: alert vẫn nằm trong `pending_alerts`; reader tự retry, không cần xóa database.
- Không thấy alert AI: kiểm tra JSON mỗi dòng, localfile trong `ossec.conf`, `wazuh-analysisd -t`, logtest và trạng thái manager.
- Reader không thấy file mới sau rotation: tìm log `Alert file rotation detected; reconnecting`; kiểm tra đường dẫn `WAZUH_ALERT_FILE`.
- API trả 422: payload không đúng schema, đặc biệt `rule_level` phải từ 0 đến 16.
- Joblib không khởi động: kiểm tra `MODEL_PATH`, quyền đọc model, feature order và ba nhãn classification.

Không xóa `ai-spool.db` khi còn item chờ, vì thao tác đó làm mất alert chưa phân tích.
