import requests
import time
import sys
import json
import os
import uuid

URL = "http://127.0.0.1:8000/api/v1/analyze/alert"

agent_id = str(uuid.uuid4())

if len(sys.argv) < 2 or sys.argv[1] not in ["benign", "malicious"]:
    print("Sử dụng: python test_burst.py [benign | malicious]")
    sys.exit(1)

seq_type = sys.argv[1]
# Path is now relative to the current file location
script_dir = os.path.dirname(os.path.abspath(__file__))
seq_file = os.path.join(script_dir, "test_sequences.json")

if not os.path.exists(seq_file):
    print(f"❌ Không tìm thấy file {seq_file}.")
    sys.exit(1)

with open(seq_file, 'r', encoding='utf-8') as f:
    all_sequences = json.load(f)

# Lấy 20 payloads thật từ dataset
payloads = all_sequences[seq_type]

print("==========================================================")
print(f"🚀 BẮT ĐẦU BƠM 20 LOG LIÊN TIẾP ({seq_type.upper()}) VÀO AI SERVICE...")
print("==========================================================")

for i, payload in enumerate(payloads, 1):
    payload["agent_name"] = agent_id
    start_time = time.time()
    try:
        resp = requests.post(URL, json=payload, timeout=5)
        latency = (time.time() - start_time) * 1000 # đổi ra milliseconds
        
        if resp.status_code == 200:
            data = resp.json()
            print(f"\n[Log {i:02d}] Latency: {latency:.1f}ms | Risk: {data['risk_score']} | Class: {data['classification']}")
            print(f"   => MITRE: {data.get('attack_type', 'none')}")
            print(f"   => Explanations:")
            for exp in data['explanation']:
                print(f"      - {exp}")
        else:
            print(f"\n[Log {i:02d}] Lỗi API: {resp.status_code} - {resp.text}")
            
        time.sleep(0.1) # delay nhỏ để dễ nhìn log
    except requests.exceptions.ConnectionError:
        print("\n❌ LỖI KẾT NỐI: Không thể gọi đến API. Bạn đã chạy uvicorn ở Terminal kia chưa?")
        break

print("\n✅ HOÀN TẤT BƠM LOG!")
