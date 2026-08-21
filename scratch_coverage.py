import numpy as np
import torch
import json
from pathlib import Path

device = torch.device('cpu')
models_dir = Path(r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Github\Work\models")
data_dir = Path(r"D:\3FIE\!TT\Hitek-Solution-AI\Project\My work") 

with open(models_dir / 'tier2_reliable_classes.json', encoding='utf-8-sig') as f:
    reliable_classes = json.load(f)
with open(models_dir / 'tier2_confidence_gate.json', encoding='utf-8-sig') as f:
    gate_config = json.load(f)
    threshold = gate_config.get("confidence_threshold", 0.4)

with open(models_dir / 'tier2_mitre_mapping.json', encoding='utf-8-sig') as f:
    mitre_mapping = json.load(f)
    reverse_mitre = {v: k for k, v in mitre_mapping.items()}

results = {}

import sys
sys.path.append(r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Github\Work")
from ai_service.pytorch_predictor import CNN_BiLSTM

for N in [5, 10, 15, 20]:
    model_path = models_dir / f"tier2_mitre_cnn_bilstm_N{N}.pt"
    data_path = data_dir / f"dataset_sequences_N{N}.npz"
    
    if not data_path.exists():
        data_path = Path(r"D:\3FIE\!TT\Hitek-Solution-AI\Project\Dataset") / f"dataset_sequences_N{N}.npz"
        
    data = np.load(data_path, allow_pickle=True)
    X_test, y_test = data['X_test'], data['y_test']
    
    mal_idx = np.where(y_test == 1)[0]
    X_mal = X_test[mal_idx]
    
    model = CNN_BiLSTM(seq_len=N, num_features=35, num_classes=38).to(device)
    model.load_state_dict(torch.load(model_path, map_location=device, weights_only=True))
    model.eval()
    
    batch_size = 1000
    covered = 0
    total = len(mal_idx)
    valid_classes = reliable_classes.get(str(N), [])
    
    for i in range(0, total, batch_size):
        X_batch = X_mal[i:i+batch_size]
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
            pred_mitre = reverse_mitre.get(pred_class_idx, "unknown")
            
            if pred_mitre in valid_classes and conf >= threshold:
                covered += 1
                
    coverage = (covered / total) * 100 if total > 0 else 0
    results[N] = {"total": int(total), "covered": int(covered), "coverage": float(coverage)}
    print(f"N={N}: Coverage = {coverage:.2f}% ({covered}/{total})")

with open(models_dir / "coverage_results.json", "w") as f:
    json.dump(results, f, indent=4)
