import os
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, cast
import numpy as np

import torch
import torch.nn as nn

from ai_service.schemas import WazuhAlertRequest, Classification
from ai_service.predictor import PredictionResult, _action_for_classification, MockPredictor

logger = logging.getLogger(__name__)

class CNN_BiLSTM(nn.Module):
    def __init__(self, seq_len, num_features, hidden_dim=64, num_classes=38):
        super(CNN_BiLSTM, self).__init__()
        self.conv1d = nn.Conv1d(in_channels=num_features, out_channels=64, kernel_size=3, padding=1)
        self.relu = nn.ReLU()
        self.batchnorm = nn.BatchNorm1d(64)
        
        self.bilstm = nn.LSTM(input_size=64, hidden_size=hidden_dim, num_layers=1, batch_first=True, bidirectional=True)
        
        self.fc1 = nn.Linear(hidden_dim * 2, 32)
        self.fc2 = nn.Linear(32, num_classes)
        self.dropout = nn.Dropout(0.2)

    def forward(self, x):
        x = x.permute(0, 2, 1)
        x = self.conv1d(x)
        x = self.relu(x)
        x = self.batchnorm(x)
        
        x = x.permute(0, 2, 1)
        lstm_out, _ = self.bilstm(x)
        
        out = lstm_out[:, -1, :]
        out = self.fc1(out)
        out = self.relu(out)
        out = self.dropout(out)
        logits = self.fc2(out)
        return logits

class PyTorchSequencePredictor:
    """Predictor using PyTorch CNN-BiLSTM models (Cascade 2-Tier: Binary -> MITRE)."""

    name = "pytorch-cnn-bilstm-2tier"

    def __init__(self, models_dir: Path, vocab_path: Path, mitre_map_path: Path, thresh_path: Path, reliable_path: Path, confidence_path: Path, version: str = "2.0.0") -> None:
        self.version = version
        self.device = torch.device("cpu")
        self.supported_N = [5, 10, 15, 20]
        
        # 1. Load Vocabulary
        if not vocab_path.exists():
            raise RuntimeError(f"Vocabulary file not found: {vocab_path}")
        with open(vocab_path, 'r', encoding='utf-8-sig') as f:
            vocab_data = json.load(f)
            self.columns_order = vocab_data["columns_order"]
            self.mappings = vocab_data["mappings"]
            
        num_features = len(self.columns_order)
            
        # 2. Load Configs (Thresholds & Mappings)
        with open(thresh_path, 'r', encoding='utf-8-sig') as f:
            self.tier1_thresholds = json.load(f)
            
        with open(mitre_map_path, 'r', encoding='utf-8-sig') as f:
            self.mitre_mapping = json.load(f)
            self.idx_to_mitre = {v: k for k, v in self.mitre_mapping.items()}
            
        with open(reliable_path, 'r', encoding='utf-8-sig') as f:
            self.reliable_classes = json.load(f)
            
        with open(confidence_path, 'r', encoding='utf-8-sig') as f:
            self.confidence_gate = json.load(f)
            
        num_mitre_classes = len(self.mitre_mapping)
        
        # 3. Load 8 PyTorch Models (4 Tier 1 + 4 Tier 2)
        self.tier1_models = {}
        self.tier2_models = {}
        
        for N in self.supported_N:
            # Load Tier 1 (Binary)
            t1_path = models_dir / f"tier1_binary_cnn_bilstm_N{N}.pt"
            if not t1_path.exists():
                logger.warning(f"Tier 1 PyTorch model N={N} not found: {t1_path}")
            else:
                model_t1 = CNN_BiLSTM(seq_len=N, num_features=num_features, num_classes=2).to(self.device)
                model_t1.load_state_dict(torch.load(t1_path, map_location=self.device, weights_only=True))
                model_t1.eval()
                self.tier1_models[N] = model_t1
                
            # Load Tier 2 (MITRE)
            t2_path = models_dir / f"tier2_mitre_cnn_bilstm_N{N}.pt"
            if not t2_path.exists():
                logger.warning(f"Tier 2 PyTorch model N={N} not found: {t2_path}")
            else:
                model_t2 = CNN_BiLSTM(seq_len=N, num_features=num_features, num_classes=num_mitre_classes).to(self.device)
                model_t2.load_state_dict(torch.load(t2_path, map_location=self.device, weights_only=True))
                model_t2.eval()
                self.tier2_models[N] = model_t2
            
        # 4. Setup Sliding Window Buffer & Fallback Predictor
        from ai_service.buffer_storage import SQLiteBufferStorage
        self.agent_buffers = SQLiteBufferStorage()
        self.mock_fallback = MockPredictor()
        
        logger.info(f"Loaded Cascade 2-Tier PyTorch Predictor. MITRE Classes: {num_mitre_classes}")

    def _extract_feature_vector(self, alert: WazuhAlertRequest) -> list[int]:
        raw = alert.raw_alert
        def get_nested(d: dict, keys: list, default="UNKNOWN"):
            for k in keys:
                if isinstance(d, dict):
                    d = d.get(k, default)
                else:
                    return default
            return d if d is not None else default

        vector = []
        unknown_count = 0
        for col in self.columns_order:
            parts = col.split(".")
            if parts[0] == "_source":
                parts = parts[1:]
            val = get_nested(raw, parts, default="UNKNOWN")
            val_str = str(val) if val != "UNKNOWN" else "UNKNOWN"
            
            mapping = self.mappings.get(col, {})
            unknown_code = mapping.get("UNKNOWN", 0)
            encoded_val = mapping.get(val_str, unknown_code)
            
            if encoded_val == unknown_code:
                unknown_count += 1
                
            vector.append(encoded_val)
            
        unknown_ratio = unknown_count / len(self.columns_order)
        if unknown_ratio > 0.99:
            logger.error(f"[SANITY CHECK FAILED] {unknown_ratio*100:.1f}% features mapped to UNKNOWN!")
            
        return vector

    def predict(self, alert: WazuhAlertRequest) -> PredictionResult:
        agent_name = alert.agent_name or "unknown_agent"
        feature_vector = self._extract_feature_vector(alert)
        
        # Buffer up to max N (20)
        agent_window = self.agent_buffers.append_and_get(agent_name, feature_vector, max(self.supported_N))
        current_len = len(agent_window)
        valid_N = [n for n in self.supported_N if current_len >= n]
        
        if not valid_N:
            # Not enough logs for smallest window (5)
            fallback_result = self.mock_fallback.predict(alert)
            fallback_result.explanation.append(f"[Buffering {current_len}/5] Chưa đủ logs, dùng Rule-based Engine.")
            return fallback_result
            
        active_N = valid_N[-1] # Highest available N
        
        # Guard against missing models
        if active_N not in self.tier1_models or active_N not in self.tier2_models:
            fallback_result = self.mock_fallback.predict(alert)
            fallback_result.explanation.append(f"[Error] Missing models for N={active_N}. Dùng Rule-based.")
            return fallback_result
            
        # Extract sequence for active_N
        sequence_data = [agent_window[-active_N:]]
        tensor_x = torch.tensor(sequence_data, dtype=torch.float32).to(self.device)
        
        # -------------------------------------------------------------
        # TIER 1: BINARY GATEKEEPER
        # -------------------------------------------------------------
        model_t1 = self.tier1_models[active_N]
        optimal_thresh = self.tier1_thresholds.get(f"N{active_N}", 0.5)
        
        with torch.no_grad():
            logits_t1 = model_t1(tensor_x)
            probs_t1 = torch.softmax(logits_t1, dim=1)[0].cpu().numpy()
            
        prob_malicious = float(probs_t1[1]) # Index 1 is Malicious
        
        if prob_malicious < optimal_thresh:
            # Benign -> Reset debounce and return
            self.agent_buffers.set_debounce(agent_name, 0)
            return PredictionResult(
                classification=cast(Classification, "benign"),
                risk_score=10,
                confidence=float(probs_t1[0]),
                attack_type="none",
                explanation=[
                    f"Tier 1 (N={active_N}) đánh giá chuỗi sự kiện là BÌNH THƯỜNG.",
                    f"Xác suất Malicious: {prob_malicious*100:.2f}% (Ngưỡng: {optimal_thresh*100:.2f}%)"
                ],
                recommended_action=_action_for_classification(cast(Classification, "benign")),
            )
            
        # Malicious detected by Tier 1 -> Increment debounce
        consecutive = self.agent_buffers.increment_debounce(agent_name)
        
        if consecutive < 2 and prob_malicious <= 0.99:
            # Suspicious (Debounce not met)
            return PredictionResult(
                classification=cast(Classification, "suspicious"),
                risk_score=65,
                confidence=prob_malicious,
                attack_type="none",
                explanation=[
                    f"Tier 1 (N={active_N}) nghi ngờ TẤN CÔNG.",
                    f"Xác suất Malicious: {prob_malicious*100:.2f}% (Ngưỡng: {optimal_thresh*100:.2f}%)",
                    f"Debounce count: {consecutive} (Cần >= 2 để xác nhận).",
                    "Đang theo dõi thêm hành vi..."
                ],
                recommended_action=_action_for_classification(cast(Classification, "suspicious")),
            )
            
        # -------------------------------------------------------------
        # TIER 2: MITRE CLASSIFIER (Malicious Confirmed)
        # -------------------------------------------------------------
        model_t2 = self.tier2_models[active_N]
        
        with torch.no_grad():
            logits_t2 = model_t2(tensor_x)
            probs_t2 = torch.softmax(logits_t2, dim=1)[0].cpu().numpy()
            
        best_idx = int(np.argmax(probs_t2))
        max_prob = float(probs_t2[best_idx])
        raw_attack_type = self.idx_to_mitre.get(best_idx, "unknown_technique")
        
        # Dual-Filter Logic
        reliable_for_N = self.reliable_classes.get(str(active_N), [])
        gate_threshold = self.confidence_gate.get("default_threshold", 0.40)
        
        attack_type = raw_attack_type
        filter_msg = ""
        
        if attack_type not in reliable_for_N:
            attack_type = "unknown_technique"
            filter_msg = f"[Lọc Kép] {raw_attack_type} bị ép về unknown_technique do không nằm trong danh sách uy tín (Precision < 0.5)."
        elif max_prob < gate_threshold:
            attack_type = "unknown_technique"
            filter_msg = f"[Lọc Kép] {raw_attack_type} bị ép về unknown_technique do tự tin thấp ({max_prob*100:.1f}% < {gate_threshold*100:.1f}%)."
        
        explanation = [
            f"Tier 1 (N={active_N}) xác nhận TẤN CÔNG.",
            f"Xác suất Malicious: {prob_malicious*100:.2f}%. Debounce count: {consecutive}.",
            f"Tier 2 nhận diện MITRE: {raw_attack_type} (Tự tin: {max_prob*100:.2f}%)."
        ]
        
        if filter_msg:
            explanation.append(filter_msg)
            
        return PredictionResult(
            classification=cast(Classification, "malicious"),
            risk_score=95,
            confidence=max_prob,
            attack_type=attack_type,
            explanation=explanation,
            recommended_action=_action_for_classification(cast(Classification, "malicious")),
        )
