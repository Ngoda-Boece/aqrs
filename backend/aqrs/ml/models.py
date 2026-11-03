"""Modeles de Machine Learning : arbres (RF, GBM, XGBoost, LightGBM), logistique, reseau dense et LSTM (PyTorch).

Tous suivent l'interface fit(X, y) / predict_proba(X)[:, 1]. Les reseaux standardisent leurs entrees
avec les statistiques de l'ENTRAINEMENT uniquement (sinon fuite d'information du test).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


class TorchMLP(BaseEstimator, ClassifierMixin):
    def __init__(self, hidden: int = 32, epochs: int = 30, lr: float = 1e-3, dropout: float = 0.2,
                 weight_decay: float = 1e-4, seed: int = 0):
        self.hidden, self.epochs, self.lr, self.dropout, self.weight_decay, self.seed = hidden, epochs, lr, dropout, weight_decay, seed

    def fit(self, X, y):
        import torch
        from torch import nn

        torch.manual_seed(self.seed)
        torch.set_num_threads(4)
        X = np.asarray(X, dtype=np.float32)
        self.mu_, self.sd_ = X.mean(0), X.std(0) + 1e-8
        Xt = torch.tensor((X - self.mu_) / self.sd_)
        yt = torch.tensor(np.asarray(y, dtype=np.float32)).unsqueeze(1)
        self.net_ = nn.Sequential(nn.Linear(X.shape[1], self.hidden), nn.ReLU(), nn.Dropout(self.dropout),
                                  nn.Linear(self.hidden, self.hidden // 2), nn.ReLU(), nn.Linear(self.hidden // 2, 1))
        opt = torch.optim.Adam(self.net_.parameters(), lr=self.lr, weight_decay=self.weight_decay)
        loss_fn = nn.BCEWithLogitsLoss()
        g = torch.Generator().manual_seed(self.seed)
        for _ in range(self.epochs):
            perm = torch.randperm(len(Xt), generator=g)
            for i in range(0, len(Xt), 128):
                b = perm[i: i + 128]
                opt.zero_grad()
                loss_fn(self.net_(Xt[b]), yt[b]).backward()
                opt.step()
        self.classes_ = np.array([0.0, 1.0])
        return self

    def predict_proba(self, X):
        import torch

        self.net_.eval()
        with torch.no_grad():
            p = torch.sigmoid(self.net_(torch.tensor((np.asarray(X, dtype=np.float32) - self.mu_) / self.sd_))).numpy().ravel()
        return np.column_stack([1 - p, p])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] > 0.5).astype(float)


class TorchLSTM(BaseEstimator, ClassifierMixin):
    """LSTM sur des sequences de `seq_len` vecteurs de features. La sequence pour la date t contient
    les features de t-seq_len+1 a t (causal). Les premieres seq_len-1 dates recoivent une proba de 0,5."""

    def __init__(self, seq_len: int = 20, hidden: int = 16, epochs: int = 8, lr: float = 2e-3, seed: int = 0):
        self.seq_len, self.hidden, self.epochs, self.lr, self.seed = seq_len, hidden, epochs, lr, seed

    def _seq(self, Z: np.ndarray) -> np.ndarray:
        L = self.seq_len
        if len(Z) < L:
            return np.zeros((0, L, Z.shape[1]), dtype=np.float32)
        idx = np.arange(L)[None, :] + np.arange(len(Z) - L + 1)[:, None]
        return Z[idx]

    def fit(self, X, y):
        import torch
        from torch import nn

        torch.manual_seed(self.seed)
        torch.set_num_threads(4)
        X = np.asarray(X, dtype=np.float32)
        self.mu_, self.sd_ = X.mean(0), X.std(0) + 1e-8
        S = torch.tensor(self._seq((X - self.mu_) / self.sd_))
        yt = torch.tensor(np.asarray(y, dtype=np.float32)[self.seq_len - 1:]).unsqueeze(1)

        class Net(nn.Module):
            def __init__(s, d, h):
                super().__init__()
                s.lstm = nn.LSTM(d, h, batch_first=True)
                s.head = nn.Linear(h, 1)

            def forward(s, x):
                out, _ = s.lstm(x)
                return s.head(out[:, -1])

        self.net_ = Net(X.shape[1], self.hidden)
        opt = torch.optim.Adam(self.net_.parameters(), lr=self.lr)
        loss_fn = nn.BCEWithLogitsLoss()
        g = torch.Generator().manual_seed(self.seed)
        for _ in range(self.epochs):
            perm = torch.randperm(len(S), generator=g)
            for i in range(0, len(S), 64):
                b = perm[i: i + 64]
                opt.zero_grad()
                loss_fn(self.net_(S[b]), yt[b]).backward()
                opt.step()
        self.classes_ = np.array([0.0, 1.0])
        self.tail_ = ((X - self.mu_) / self.sd_)[-(self.seq_len - 1):]  # contexte pour predire juste apres le train
        return self

    def predict_proba(self, X, context: np.ndarray | None = None):
        import torch

        Z = (np.asarray(X, dtype=np.float32) - self.mu_) / self.sd_
        ctx = self.tail_ if context is None else context
        full = np.vstack([ctx, Z]) if len(ctx) else Z
        S = torch.tensor(self._seq(full).astype(np.float32))
        self.net_.eval()
        with torch.no_grad():
            p = torch.sigmoid(self.net_(S)).numpy().ravel()
        p = p[-len(Z):] if len(p) >= len(Z) else np.concatenate([np.full(len(Z) - len(p), 0.5), p])
        return np.column_stack([1 - p, p])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] > 0.5).astype(float)


def make_model(name: str, seed: int = 0, **params):
    if name == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(C=params.get("C", 0.1), max_iter=1000))
    if name == "random_forest":
        return RandomForestClassifier(n_estimators=params.get("n_estimators", 200), max_depth=params.get("max_depth", 4),
                                      min_samples_leaf=params.get("min_samples_leaf", 50), n_jobs=4, random_state=seed)
    if name == "gradient_boosting":
        return HistGradientBoostingClassifier(max_depth=params.get("max_depth", 3), learning_rate=params.get("lr", 0.05),
                                              max_iter=params.get("n_estimators", 150), min_samples_leaf=50, random_state=seed)
    if name == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(n_estimators=params.get("n_estimators", 200), max_depth=params.get("max_depth", 3),
                             learning_rate=params.get("lr", 0.05), subsample=0.8, colsample_bytree=0.8,
                             min_child_weight=20, reg_lambda=1.0, n_jobs=4, random_state=seed, verbosity=0)
    if name == "lightgbm":
        from lightgbm import LGBMClassifier

        return LGBMClassifier(n_estimators=params.get("n_estimators", 200), max_depth=params.get("max_depth", 3),
                              num_leaves=7, learning_rate=params.get("lr", 0.05), subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.8, min_child_samples=50, n_jobs=4, random_state=seed, verbose=-1)
    if name == "mlp":
        return TorchMLP(seed=seed, **params)
    if name == "lstm":
        return TorchLSTM(seed=seed, **params)
    raise KeyError(f"Modele inconnu : {name}")


MODELS = ["logistic", "random_forest", "gradient_boosting", "xgboost", "lightgbm", "mlp", "lstm"]


def kmeans_clusters(features: pd.DataFrame, k: int = 4, seed: int = 0) -> dict:
    """Clustering d'etats de marche (KMeans sur features standardisees)."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    X = features.dropna()
    Z = StandardScaler().fit_transform(X)
    km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(Z)
    labels = pd.Series(km.labels_, index=X.index, name="cluster")
    sample = np.random.default_rng(seed).choice(len(Z), min(2000, len(Z)), replace=False)
    centers = pd.DataFrame(km.cluster_centers_, columns=X.columns)
    return {"labels": labels, "centers_z": centers, "silhouette": float(silhouette_score(Z[sample], km.labels_[sample])),
            "sizes": labels.value_counts().sort_index().to_dict()}
