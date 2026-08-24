"""Small PyTorch implementations for Kaggle benchmark experiments.

The implementations are intentionally compact and reproducible.  They are not
vendored copies of the official TabM or FT-Transformer repositories; benchmark
reports record their exact ``implementation`` label to avoid overstating a
paper-to-code equivalence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score


def torch_available() -> tuple[bool, str | None]:
    try:
        import torch  # noqa: F401
    except ImportError as error:
        return False, str(error)
    return True, None


@dataclass
class EncodedTabular:
    numeric: np.ndarray
    categorical: np.ndarray


class TabularEncoder:
    """Train-only imputing/scaling/category vocabulary for PyTorch models."""

    def __init__(self, numeric_features: Sequence[str], categorical_features: Sequence[str]):
        self.numeric_features = list(numeric_features)
        self.categorical_features = list(categorical_features)
        self.numeric_median: pd.Series | None = None
        self.numeric_mean: pd.Series | None = None
        self.numeric_std: pd.Series | None = None
        self.category_maps: dict[str, dict[str, int]] = {}

    @staticmethod
    def _cat(series: pd.Series) -> pd.Series:
        return series.astype("string").fillna("__MISSING__")

    def fit(self, frame: pd.DataFrame) -> "TabularEncoder":
        numeric = frame[self.numeric_features].apply(pd.to_numeric, errors="coerce")
        self.numeric_median = numeric.median().fillna(0.0)
        filled = numeric.fillna(self.numeric_median)
        self.numeric_mean = filled.mean()
        self.numeric_std = filled.std().replace(0, 1).fillna(1.0)
        for column in self.categorical_features:
            values = self._cat(frame[column])
            # index 0 is deliberately reserved for unknown categories at test time.
            self.category_maps[column] = {
                value: index + 1
                for index, value in enumerate(sorted(values.unique().tolist()))
            }
        return self

    @property
    def cardinalities(self) -> list[int]:
        return [len(self.category_maps[column]) + 1 for column in self.categorical_features]

    def transform(self, frame: pd.DataFrame) -> EncodedTabular:
        if self.numeric_median is None or self.numeric_mean is None or self.numeric_std is None:
            raise RuntimeError("TabularEncoder must be fitted before transform")
        numeric = frame[self.numeric_features].apply(pd.to_numeric, errors="coerce")
        numeric = numeric.fillna(self.numeric_median)
        numeric_values = ((numeric - self.numeric_mean) / self.numeric_std).to_numpy(np.float32)
        categorical = np.zeros((len(frame), len(self.categorical_features)), dtype=np.int64)
        for index, column in enumerate(self.categorical_features):
            categorical[:, index] = self._cat(frame[column]).map(
                self.category_maps[column]
            ).fillna(0).to_numpy(np.int64)
        return EncodedTabular(numeric=numeric_values, categorical=categorical)


def _embedding_dimension(cardinality: int) -> int:
    return int(min(32, max(4, round(1.6 * cardinality ** 0.45))))


def _device():
    import torch

    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


class _CategoricalBackbone:
    """Shared categorical embedding utilities for the two supervised networks."""

    def _init_embeddings(self, nn, cardinalities: Sequence[int]) -> None:
        self.embeddings = nn.ModuleList(
            [nn.Embedding(cardinality, _embedding_dimension(cardinality)) for cardinality in cardinalities]
        )
        self.embedding_dimension = sum(embedding.embedding_dim for embedding in self.embeddings)

    def _embed(self, categorical):
        if not self.embeddings:
            return categorical.new_zeros((len(categorical), 0), dtype=None).float()
        return __import__("torch").cat(
            [embedding(categorical[:, index]) for index, embedding in enumerate(self.embeddings)],
            dim=1,
        )


class FTTransformerNetwork:
    """Factory wrapper; the network class is defined lazily when torch is present."""

    @staticmethod
    def build(n_numeric: int, cardinalities: Sequence[int], classes: int, width: int, heads: int, layers: int, dropout: float):
        import torch
        from torch import nn

        class Network(nn.Module):
            def __init__(self):
                super().__init__()
                self.n_numeric = n_numeric
                self.numeric_weight = nn.Parameter(torch.empty(n_numeric, width))
                self.numeric_bias = nn.Parameter(torch.zeros(n_numeric, width))
                nn.init.normal_(self.numeric_weight, std=0.02)
                self.embeddings = nn.ModuleList(
                    [nn.Embedding(cardinality, width) for cardinality in cardinalities]
                )
                self.cls = nn.Parameter(torch.zeros(1, 1, width))
                encoder_layer = nn.TransformerEncoderLayer(
                    d_model=width,
                    nhead=heads,
                    dim_feedforward=width * 4,
                    dropout=dropout,
                    activation="gelu",
                    batch_first=True,
                    norm_first=True,
                )
                self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=layers)
                self.head = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, classes))

            def forward(self, numeric, categorical):
                tokens = []
                if self.n_numeric:
                    tokens.append(numeric.unsqueeze(-1) * self.numeric_weight + self.numeric_bias)
                if self.embeddings:
                    tokens.append(torch.stack(
                        [embedding(categorical[:, index]) for index, embedding in enumerate(self.embeddings)],
                        dim=1,
                    ))
                values = torch.cat(tokens, dim=1)
                cls = self.cls.expand(len(values), -1, -1)
                values = self.transformer(torch.cat([cls, values], dim=1))
                return self.head(values[:, 0])

        return Network()


class TabMStyleNetwork:
    """Compact parameter-efficient MLP ensemble inspired by TabM."""

    @staticmethod
    def build(n_numeric: int, cardinalities: Sequence[int], classes: int, width: int, members: int, dropout: float):
        import torch
        from torch import nn

        embedding_dims = [_embedding_dimension(cardinality) for cardinality in cardinalities]
        input_width = n_numeric + sum(embedding_dims)

        class Network(nn.Module):
            def __init__(self):
                super().__init__()
                self.embeddings = nn.ModuleList(
                    [nn.Embedding(cardinality, dimension)
                     for cardinality, dimension in zip(cardinalities, embedding_dims)]
                )
                self.shared = nn.Sequential(
                    nn.LayerNorm(input_width),
                    nn.Linear(input_width, width),
                    nn.ReLU(),
                    nn.Dropout(dropout),
                    nn.Linear(width, width),
                    nn.ReLU(),
                )
                self.member_scale = nn.Parameter(torch.ones(members, width))
                self.member_bias = nn.Parameter(torch.zeros(members, width))
                self.member_heads = nn.Parameter(torch.empty(members, width, classes))
                self.member_head_bias = nn.Parameter(torch.zeros(members, classes))
                nn.init.xavier_uniform_(self.member_heads)

            def forward(self, numeric, categorical):
                pieces = [numeric]
                pieces.extend(
                    embedding(categorical[:, index])
                    for index, embedding in enumerate(self.embeddings)
                )
                values = torch.cat(pieces, dim=1)
                shared = self.shared(values)
                member = shared[:, None, :] * self.member_scale[None, :, :] + self.member_bias[None, :, :]
                return torch.einsum("bmh,mhc->bmc", member, self.member_heads) + self.member_head_bias[None, :, :]

        return Network()


class TorchTabularClassifier:
    """Early-stopped PyTorch classifier with a sklearn-like prediction surface."""

    def __init__(
        self,
        architecture: str,
        numeric_features: Sequence[str],
        categorical_features: Sequence[str],
        classes: Sequence[str],
        random_state: int,
        epochs: int = 45,
        batch_size: int = 512,
        learning_rate: float = 1e-3,
        patience: int = 8,
    ):
        self.architecture = architecture
        self.encoder = TabularEncoder(numeric_features, categorical_features)
        self.classes = list(classes)
        self.class_to_index = {label: index for index, label in enumerate(self.classes)}
        self.random_state = random_state
        self.epochs = epochs
        self.batch_size = batch_size
        self.learning_rate = learning_rate
        self.patience = patience
        self.model = None
        self.device = None
        self.training_summary: dict[str, object] = {}

    def _build(self):
        cardinalities = self.encoder.cardinalities
        if self.architecture == "ft_transformer":
            return FTTransformerNetwork.build(
                len(self.encoder.numeric_features), cardinalities, len(self.classes),
                width=96, heads=4, layers=3, dropout=0.12,
            )
        if self.architecture == "tabm_style":
            return TabMStyleNetwork.build(
                len(self.encoder.numeric_features), cardinalities, len(self.classes),
                width=192, members=8, dropout=0.12,
            )
        raise ValueError(f"Unknown architecture: {self.architecture}")

    @staticmethod
    def _loader(encoded: EncodedTabular, target: np.ndarray | None, batch_size: int, shuffle: bool):
        import torch
        from torch.utils.data import DataLoader, TensorDataset

        items = [torch.from_numpy(encoded.numeric), torch.from_numpy(encoded.categorical)]
        if target is not None:
            items.append(torch.from_numpy(target.astype(np.int64)))
        return DataLoader(TensorDataset(*items), batch_size=batch_size, shuffle=shuffle, num_workers=0)

    def fit(self, train: pd.DataFrame, y_train: pd.Series, validation: pd.DataFrame, y_validation: pd.Series) -> "TorchTabularClassifier":
        import torch
        from torch import nn

        torch.manual_seed(self.random_state)
        np.random.seed(self.random_state)
        self.encoder.fit(train)
        encoded_train = self.encoder.transform(train)
        encoded_validation = self.encoder.transform(validation)
        target_train = y_train.map(self.class_to_index).to_numpy()
        target_validation = y_validation.map(self.class_to_index).to_numpy()
        self.device = _device()
        self.model = self._build().to(self.device)
        class_counts = np.bincount(target_train, minlength=len(self.classes))
        class_weight = class_counts.sum() / np.maximum(class_counts, 1) / len(self.classes)
        criterion = nn.CrossEntropyLoss(
            weight=torch.tensor(class_weight, dtype=torch.float32, device=self.device)
        )
        optimizer = torch.optim.AdamW(self.model.parameters(), lr=self.learning_rate, weight_decay=1e-4)
        loader = self._loader(encoded_train, target_train, self.batch_size, True)
        best_state = None
        best_score = -np.inf
        stale_epochs = 0
        history: list[dict[str, float]] = []
        for epoch in range(1, self.epochs + 1):
            self.model.train()
            losses = []
            for numeric, categorical, target in loader:
                numeric, categorical, target = numeric.to(self.device), categorical.to(self.device), target.to(self.device)
                optimizer.zero_grad(set_to_none=True)
                logits = self.model(numeric, categorical)
                if logits.ndim == 3:
                    loss = criterion(logits.reshape(-1, len(self.classes)), target[:, None].expand(-1, logits.shape[1]).reshape(-1))
                else:
                    loss = criterion(logits, target)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                optimizer.step()
                losses.append(float(loss.detach().cpu()))
            prediction = self.predict(validation)
            score = float(f1_score(y_validation, prediction, labels=self.classes, average="macro", zero_division=0))
            history.append({"epoch": float(epoch), "loss": float(np.mean(losses)), "validation_macro_f1": score})
            if score > best_score + 1e-6:
                best_score, stale_epochs = score, 0
                best_state = {key: value.detach().cpu().clone() for key, value in self.model.state_dict().items()}
            else:
                stale_epochs += 1
                if stale_epochs >= self.patience:
                    break
        if best_state is None:
            raise RuntimeError("PyTorch model did not produce a checkpoint")
        self.model.load_state_dict(best_state)
        self.training_summary = {
            "device": str(self.device), "epochs_completed": len(history),
            "best_validation_macro_f1": best_score, "history": history,
            "implementation": "compact_reproducible_" + self.architecture,
        }
        return self

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        import torch

        if self.model is None or self.device is None:
            raise RuntimeError("Model must be fitted before prediction")
        encoded = self.encoder.transform(frame)
        loader = self._loader(encoded, None, self.batch_size, False)
        self.model.eval()
        pieces = []
        with torch.no_grad():
            for numeric, categorical in loader:
                logits = self.model(numeric.to(self.device), categorical.to(self.device))
                if logits.ndim == 3:
                    probabilities = torch.softmax(logits, dim=-1).mean(dim=1)
                else:
                    probabilities = torch.softmax(logits, dim=-1)
                pieces.append(probabilities.cpu().numpy())
        return np.vstack(pieces)

    def predict(self, frame: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.classes)[self.predict_proba(frame).argmax(axis=1)]

    def save(self, path) -> None:
        import torch

        torch.save(
            {
                "architecture": self.architecture, "classes": self.classes,
                "encoder": self.encoder, "state_dict": self.model.state_dict(),
                "training_summary": self.training_summary,
            },
            path,
        )


class DeepSVDD:
    """Auxiliary anomaly experiment, trained only on P3/P4 in the train split."""

    def __init__(self, random_state: int, epochs: int = 35, batch_size: int = 512):
        self.random_state = random_state
        self.epochs = epochs
        self.batch_size = batch_size
        self.mean: np.ndarray | None = None
        self.std: np.ndarray | None = None
        self.model = None
        self.center = None
        self.device = None

    def fit(self, values: np.ndarray) -> "DeepSVDD":
        import torch
        from torch import nn
        from torch.utils.data import DataLoader, TensorDataset

        torch.manual_seed(self.random_state)
        self.mean = values.mean(axis=0)
        self.std = values.std(axis=0)
        self.std[self.std == 0] = 1.0
        scaled = ((values - self.mean) / self.std).astype(np.float32)
        self.device = _device()
        width = min(128, max(32, scaled.shape[1] * 2))
        self.model = nn.Sequential(nn.Linear(scaled.shape[1], width), nn.ReLU(), nn.Linear(width, 32)).to(self.device)
        with torch.no_grad():
            initial = self.model(torch.from_numpy(scaled[: min(len(scaled), 4096)]).to(self.device))
            self.center = initial.mean(dim=0).detach()
        optimizer = torch.optim.AdamW(self.model.parameters(), lr=1e-3, weight_decay=1e-5)
        loader = DataLoader(TensorDataset(torch.from_numpy(scaled)), batch_size=self.batch_size, shuffle=True)
        self.model.train()
        for _ in range(self.epochs):
            for (batch,) in loader:
                latent = self.model(batch.to(self.device))
                loss = ((latent - self.center) ** 2).sum(dim=1).mean()
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                optimizer.step()
        return self

    def score_samples(self, values: np.ndarray) -> np.ndarray:
        import torch

        if self.model is None or self.mean is None or self.std is None or self.center is None:
            raise RuntimeError("DeepSVDD must be fitted before scoring")
        scaled = ((values - self.mean) / self.std).astype(np.float32)
        self.model.eval()
        with torch.no_grad():
            latent = self.model(torch.from_numpy(scaled).to(self.device))
            return ((latent - self.center) ** 2).sum(dim=1).cpu().numpy()
