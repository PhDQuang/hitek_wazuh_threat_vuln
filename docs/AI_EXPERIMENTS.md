# AI experiment guide

## Thử nghiệm đã triển khai

Pipeline hiện tại dùng CICIDS2017 để làm bài toán phát hiện network flow nhị phân:

```text
78 CICIDS flow features -> benign / attack
```

Đây là Threat Detection, không phải Vulnerability Detection và cũng không phải IOC reputation. Công cụ replay được ghi rõ là dữ liệu CICIDS mô phỏng; không tuyên bố Wazuh agent tự sinh 78 flow feature này.

Dataset report nằm tại `reports/dataset_report.json`. Dataset có 2.830.743 dòng, trong đó 2.273.097 benign. Các lớp hiếm nhất gồm Heartbleed 11, SQL Injection 21 và Infiltration 36, nên chưa đủ để kết luận multiclass đáng tin cậy.

## Kết quả hiện tại

Kết quả chi tiết và confusion matrix nằm trong `reports/`. Tóm tắt được sinh bằng:

```bash
python -m training.compare_reports
```

Kết quả chính trên mẫu tối đa 50.000 dòng mỗi lớp:

| Model | Split | Accuracy | Macro-F1 | Attack recall | PR-AUC |
|---|---|---:|---:|---:|---:|
| Logistic Regression | Random stratified | 0.9377 | 0.9377 | 0.9558 | 0.9673 |
| Random Forest | Random stratified | 0.9978 | 0.9977 | 0.9981 | 0.9998 |
| HistGradientBoosting | Random stratified | 0.9983 | 0.9983 | 0.9990 | 0.9999 |
| HistGradientBoosting | Train Mon-Wed, test Friday | 0.5347 | 0.5114 | 0.2552 | 0.8489 |

Random split cho kết quả rất cao vì train/test có flow từ cùng ngày và cùng họ tấn công. Day split cho thấy model không tổng quát tốt sang DDoS/PortScan chỉ xuất hiện vào Friday. Đây là kết quả cần trình bày trung thực trong demo.

## Dataset sạch và profile triển khai

Tạo dữ liệu sạch dạng các partition gzip theo ngày:

```bash
python -m training.clean_dataset
python -m training.validate_dataset \
  --data-dir data/clean/cicids2017 \
  --output reports/clean_dataset_validation.json
python -m training.eda
```

Kết quả cleaning:

- Input: 2.830.743 dòng, 78 feature thô.
- Output: 2.522.362 dòng, 69 feature sạch.
- Loại 308.381 duplicate.
- Chuẩn hóa 2.180 label lỗi encoding.
- Tái tính 2.867 `Flow Bytes/s` và 2.867 `Flow Packets/s` không hữu hạn/thiếu.
- Bỏ header trùng `Fwd Header Length.1` và tám cột hằng.
- Validation sau cleaning: 0 missing, 0 Infinity, 0 duplicate, 0 error, 0 warning.

Manifest nằm tại `data/clean/cicids2017/manifest.json`; EDA và hình nằm tại `reports/eda_clean/`.

Ordinary Wazuh alerts không chứa 69 CICFlowMeter feature. Do đó model triển khai dùng profile 12 feature ánh xạ từ Suricata EVE flow:

| CICIDS feature | Suricata EVE source |
|---|---|
| Destination Port | `dest_port` |
| Flow Duration | `flow.age` hoặc `flow.end - flow.start` |
| Total Fwd Packets | `flow.pkts_toserver` |
| Total Backward Packets | `flow.pkts_toclient` |
| Total Length of Fwd Packets | `flow.bytes_toserver` |
| Total Length of Bwd Packets | `flow.bytes_toclient` |
| Flow Bytes/s, Flow Packets/s | Derived từ duration và counters |
| Down/Up Ratio | Derived từ packet counters |
| Average Packet Size | Derived từ total bytes/packets |
| Avg Fwd/Bwd Segment Size | Derived từ directional bytes/packets |

Directional byte counters là phép xấp xỉ CICFlowMeter lengths, vì vậy cần external validation bằng flow thu thật trước production.

Kết quả retrain sạch, random split, 50.000 dòng mỗi lớp:

| Model | Features | Accuracy | Macro-F1 | Attack recall |
|---|---:|---:|---:|---:|
| Logistic Regression | 12 | 0.7861 | 0.7842 | 0.8776 |
| Random Forest | 12 | 0.9905 | 0.9904 | 0.9932 |
| HistGradientBoosting | 12 | 0.9909 | 0.9909 | 0.9953 |

Day split của HistGradientBoosting 12-feature đạt accuracy 0.6438, Macro-F1 0.6395 và attack recall 0.4361. Nó tốt hơn day split full-feature cũ về attack recall nhưng vẫn chưa đủ cho production.

Threshold được chọn trên validation Thursday tăng attack recall Friday từ 0.2422 lên 0.2552, nhưng không giải quyết được distribution shift. Không được chọn threshold dựa trên test Friday.

## Nên dùng model nào?

Ưu tiên hiện tại: **HistGradientBoosting**.

- Tốt hơn Logistic Regression trên quan hệ phi tuyến.
- Artifact khoảng 0,6 MB, nhỏ hơn Random Forest khoảng 11 MB.
- Inference khoảng 7 ms/1.000 dòng trong thử nghiệm này.
- Xử lý dataset tabular tốt mà không cần cài XGBoost.

Random Forest là baseline giải thích dễ và có kết quả gần tương đương. Logistic Regression là baseline bắt buộc để chứng minh model phức tạp đem lại giá trị. KNN không nên là model chính vì inference chậm, tốn bộ nhớ và cần scale toàn bộ 78 feature. XGBoost có thể thêm sau khi pipeline/split đã đúng; nó không sửa được distribution shift do dataset.

## Các lệnh tái tạo

Khảo sát toàn dataset theo chunk:

```bash
python -m training.inspect_dataset
python -m training.validate_dataset
python -m training.clean_dataset
python -m training.eda
```

Validator kiểm tra schema, duplicate header/row, label, missing, Infinity, feature không phải số và cột hằng. Báo cáo strict hiện tại nằm tại `reports/dataset_validation.json`; exit code `1` là chủ đích vì bản CICIDS thô chưa sạch.

Train baseline:

```bash
python -m training.train --feature-profile suricata --model logistic_regression --task binary --split random --max-rows-per-class 50000
python -m training.train --feature-profile suricata --model random_forest --task binary --split random --max-rows-per-class 50000
python -m training.train --feature-profile suricata --model histgb --task binary --split random --max-rows-per-class 50000 --promote
```

Thử khả năng tổng quát hóa theo ngày:

```bash
python -m training.train --feature-profile suricata --model histgb --task binary --split day --max-rows-per-class 50000
```

Không dùng `--promote` cho model day split hiện tại vì attack recall còn thấp.

## Chạy model API

```bash
export NETWORK_MODEL_PATH="$PWD/models/network_flow_model.joblib"
uvicorn ai_service.main:app --host 127.0.0.1 --port 8000
```

Endpoint:

```text
POST /api/v1/analyze/network-flow
```

Artifact lưu feature schema. API trả 422 nếu thiếu bất kỳ feature nào, tránh dự đoán nhầm thứ tự cột.

## Replay kết quả vào Wazuh

Trên Wazuh manager, sau khi API đã chạy và localfile `ai-results.json` đã được cấu hình:

```bash
sudo -E .venv/bin/python -m demo.replay_cicids \
  --rows-per-class 3 \
  --output /var/ossec/logs/ai/ai-results.json
```

Script gửi ba benign và ba attack flow tới API, sau đó ghi kết quả theo schema `wazuh_ai`. Dashboard có thể tìm bằng:

```text
rule.groups:wazuh_ai
```

Đây là dataset replay. Để biến thành phát hiện live, cần thêm flow collector như Zeek/Suricata/NetFlow và feature builder tạo đúng 78 feature hoặc huấn luyện lại model trên feature mà collector thực tế cung cấp. Hướng tốt hơn là dùng Zeek/Suricata feature ổn định rồi tạo dataset mới, thay vì cố tái tạo toàn bộ CICFlowMeter feature trong production.

Profile hiện tại đã được rút còn 12 feature Suricata. Wazuh có thể thu EVE JSON bằng `<localfile log_format="json">`. Bật `flow` trong `eve-log` của Suricata rồi chạy live adapter:

```bash
python -m demo.tail_suricata \
  --eve-file /var/log/suricata/eve.json \
  --api-url http://127.0.0.1:8000/api/v1/analyze/suricata-flow \
  --output /var/ossec/logs/ai/ai-results.json
```

Nếu Suricata chạy trên endpoint khác manager, chạy adapter trên endpoint và cấu hình Wazuh agent thu file output đó, hoặc forward EVE tới service theo kiến trúc lab.

## Dataset cho Threat Detection tiếp theo

Ba lựa chọn:

1. Dùng CICIDS2017 để hoàn thiện demo offline hiện tại.
2. Thu log Zeek/Suricata trong lab, replay benign/scan/brute-force/DDoS và gán nhãn theo thời gian kịch bản.
3. Xuất alert Wazuh thật, nhưng chỉ dùng rule làm weak label; phải lấy một tập nhỏ để người đánh giá lại nhãn, tránh model chỉ học lại `rule_id`.

Không nên đưa `rule_id` và `rule_level` vào feature nếu mục tiêu là chứng minh AI tốt hơn rule, vì đó là target leakage từ chính Wazuh rule engine.

## Dataset cho Vulnerability AI

Vulnerability service nên làm **prioritization**, còn package/version matching giữ lại từ Wazuh CTI để bảo đảm tính đúng đắn.

Nguồn dữ liệu đề xuất:

- Wazuh CTI/offline snapshot: CVE và affected package/version.
- NVD CVE JSON: CVSS, CWE, ngày công bố, mô tả và reference.
- CISA KEV JSON: nhãn có bằng chứng khai thác thực tế.
- EPSS historical CSV/API: xác suất khai thác và percentile theo ngày.
- Syscollector: package, OS, agent và inventory thật.
- Metadata lab: asset criticality, internet exposure và compensating controls.

Schema feature ban đầu:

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
```

Baseline đầu tiên nên là score có trọng số hoặc Logistic Regression. Sau đó so với Random Forest và HistGradientBoosting/XGBoost. Không dùng CVSS/EPSS hiện tại để dự đoán một nhãn quá khứ nếu chúng được cập nhật sau thời điểm nhãn; mọi feature phải được lấy theo snapshot thời gian để tránh future leakage.

## Các cải tiến tiếp theo

1. Thu thêm flow Friday-like vào train hoặc dùng một dataset thứ hai làm external test.
2. Chọn feature có thể thu live từ Zeek/Suricata.
3. Báo cáo metrics theo từng attack family, không chỉ binary tổng hợp.
4. Thêm calibration và threshold theo chi phí false positive/false negative.
5. Thêm drift monitoring theo feature và tỷ lệ classification.
6. Chạy shadow mode cạnh Wazuh rules trước khi dùng model để tạo alert level cao.
