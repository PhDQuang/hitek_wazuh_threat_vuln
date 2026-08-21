import numpy as np
import json
import os
import sys

# Paths
dataset_path = r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Dataset\dataset_sequences_N20.npz"
vocab_path = r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Github\Work\models\vocab.json"
test_seq_path = r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Github\Work\tests\test_sequences.json"

if not os.path.exists(dataset_path):
    print("Dataset not found!")
    sys.exit(1)

# Load vocab
with open(vocab_path, 'r', encoding='utf-8') as f:
    vocab = json.load(f)
    columns_order = vocab["columns_order"]
    mappings = vocab["mappings"]

# Reverse mapping dict
reverse_mappings = {}
for col, mapping in mappings.items():
    reverse_mappings[col] = {v: k for k, v in mapping.items()}

# Load dataset
data = np.load(dataset_path, allow_pickle=True)
X_test, y_test = data['X_test'], data['y_test']

# Find benign
benign_idx = np.where(y_test == 0)[0]
best_idx, best_diversity = None, -1

for i in benign_idx:
    seq = X_test[i] # shape (20, 35)
    # Count unique rows
    diversity = len(np.unique(seq, axis=0))
    if diversity > best_diversity:
        best_diversity = diversity
        best_idx = i

print(f"Chuỗi benign đa dạng nhất: {best_idx} - số dòng khác nhau: {best_diversity}/20")

# Reverse map the best sequence
best_seq = X_test[best_idx]
new_benign_payloads = []

import uuid
agent_id = str(uuid.uuid4())

for row in best_seq:
    raw_alert = {}
    for col_idx, col_name in enumerate(columns_order):
        val_code = row[col_idx]
        val_str = reverse_mappings[col_name].get(val_code, "UNKNOWN")
        if val_str != "UNKNOWN":
            parts = col_name.split(".")
            if parts[0] == "_source":
                parts = parts[1:]
            
            # Reconstruct nested dict
            current = raw_alert
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = val_str
            
    payload = {
        "timestamp": "2026-08-20T10:00:00.000+0000",
        "agent_id": "001",
        "agent_name": agent_id,
        "rule_level": 3,
        "raw_alert": raw_alert
    }
    new_benign_payloads.append(payload)

# Load existing test_sequences.json and replace benign
with open(test_seq_path, 'r', encoding='utf-8') as f:
    test_data = json.load(f)

test_data["benign"] = new_benign_payloads

with open(test_seq_path, 'w', encoding='utf-8') as f:
    json.dump(test_data, f, indent=4, ensure_ascii=False)

print(f"Updated {test_seq_path} with the new diverse benign sequence.")
