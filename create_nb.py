import nbformat as nbf
import io

nb = nbf.v4.new_notebook()

markdown_cell = """# Đánh Giá Chỉ Số Risk-Coverage (Dual-Filter Tier 2)
Notebook này thực thi quá trình đánh giá hiệu suất của Bộ Lọc Kép (Tier 2).
- **Coverage Rate:** Tỷ lệ cảnh báo vượt qua được bộ lọc.
- **Accuracy-in-Covered:** Tỷ lệ đoán đúng MITRE trong số những cảnh báo đã vượt qua bộ lọc."""

code_cell = """import os
import sys
import json
import torch
import numpy as np
from pathlib import Path

# Tìm thư mục gốc tự động
current_dir = Path(os.path.abspath(""))
if (current_dir / "models").exists():
    BASE_DIR = current_dir
else:
    BASE_DIR = current_dir.parent
    
MODELS_DIR = BASE_DIR / "models"

DATASET_DIRS = [
    BASE_DIR.parent.parent / "My work",
    BASE_DIR.parent.parent / "Dataset"
]

sys.path.append(str(BASE_DIR))
from ai_service.pytorch_predictor import CNN_BiLSTM

print("="*70)
print("🚀 ĐÁNH GIÁ CHỈ SỐ RISK-COVERAGE (DUAL-FILTER TIER 2)")
print("="*70)

device = torch.device('cpu')

with open(MODELS_DIR / 'tier2_reliable_classes.json', encoding='utf-8-sig') as f:
    reliable_classes = json.load(f)
    
with open(MODELS_DIR / 'tier2_confidence_gate.json', encoding='utf-8-sig') as f:
    gate_config = json.load(f)
    threshold = gate_config.get("confidence_threshold", 0.4)
    
with open(MODELS_DIR / 'tier2_mitre_mapping.json', encoding='utf-8-sig') as f:
    mitre_mapping = json.load(f)
    reverse_mitre = {v: k for k, v in mitre_mapping.items()}

for N in [5, 10, 15, 20]:
    print(f"\\n[+] Đang phân tích Window N = {N}...")
    model_path = MODELS_DIR / f"tier2_mitre_cnn_bilstm_N{N}.pt"
    
    data_path = None
    for d in DATASET_DIRS:
        p = d / f"dataset_sequences_N{N}.npz"
        if p.exists():
            data_path = p
            break
            
    if not data_path:
        print(f"  -> LỖI: Không tìm thấy file dataset_sequences_N{N}.npz")
        continue
        
    data = np.load(data_path, allow_pickle=True)
    X_test, y_test, y_mitre_test = data['X_test'], data['y_test'], data['y_mitre_test']
    
    mal_idx = np.where(y_test == 1)[0]
    X_mal = X_test[mal_idx]
    y_mitre_mal = y_mitre_test[mal_idx]
    total_malicious = len(mal_idx)
    
    model = CNN_BiLSTM(seq_len=N, num_features=35, num_classes=38).to(device)
    model.load_state_dict(torch.load(model_path, map_location=device, weights_only=True))
    model.eval()
    
    batch_size = 1000
    covered_count = 0
    correct_in_covered = 0
    valid_classes = reliable_classes.get(str(N), [])
    
    for i in range(0, total_malicious, batch_size):
        X_batch = X_mal[i:i+batch_size]
        y_mitre_batch = y_mitre_mal[i:i+batch_size]
        
        with torch.no_grad():
            tensor_X = torch.tensor(X_batch, dtype=torch.float32)
            outputs = model(tensor_X)
            probs = torch.softmax(outputs, dim=1)
            max_probs, preds = torch.max(probs, dim=1)
            
        preds_np = preds.numpy()
        max_probs_np = max_probs.numpy()
        
        for j in range(len(preds_np)):
            pred_class_idx = preds_np[j]
            conf = max_probs_np[j]
            true_class_idx = int(y_mitre_batch[j]) - 1 
            pred_mitre = reverse_mitre.get(pred_class_idx, "unknown")
            
            if pred_mitre in valid_classes and conf >= threshold:
                covered_count += 1
                if pred_class_idx == true_class_idx:
                    correct_in_covered += 1
                    
    coverage = (covered_count / total_malicious) * 100 if total_malicious > 0 else 0
    accuracy = (correct_in_covered / covered_count) * 100 if covered_count > 0 else 0
    
    print(f"  -> Coverage Rate:       {coverage:.2f}% ({covered_count:,} / {total_malicious:,} logs)")
    print(f"  -> Accuracy-in-Covered: {accuracy:.2f}% ({correct_in_covered:,} / {covered_count:,} logs)")
    
print("\\n" + "="*70)
print("✅ ĐÁNH GIÁ HOÀN TẤT!")"""

nb.cells.extend([
    nbf.v4.new_markdown_cell(markdown_cell),
    nbf.v4.new_code_cell(code_cell)
])

# Save notebook
output_path = r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Github\Work\tests\evaluate_risk_coverage.ipynb"
with io.open(output_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)

print("Notebook generated successfully.")
