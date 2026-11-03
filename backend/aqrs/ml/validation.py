"""Validation chronologique : walk-forward avec purge et embargo (Lopez de Prado, ch. 7).

* Jamais de melange aleatoire (KFold classique interdit sur des series temporelles).
* Purge : on retire de l'entrainement les observations dont le label chevauche la periode de test.
* Embargo : on laisse un trou apres le test (utile en CV combinatoire ; ici avant le test).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pandas as pd


@dataclass
class Fold:
    train_idx: pd.DatetimeIndex
    test_idx: pd.DatetimeIndex


def walk_forward_splits(index: pd.DatetimeIndex, n_splits: int = 5, min_train: int = 756, label_horizon: int = 5,
                        embargo: int = 5, expanding: bool = True, train_window: int | None = None) -> Iterator[Fold]:
    n = len(index)
    test_size = (n - min_train) // n_splits
    if test_size < 20:
        raise ValueError("Pas assez de donnees pour ce nombre de plis")
    for k in range(n_splits):
        test_start = min_train + k * test_size
        test_end = n if k == n_splits - 1 else test_start + test_size
        train_end = test_start - label_horizon - embargo  # purge des labels qui chevauchent + embargo
        train_start = 0 if expanding else max(0, train_end - (train_window or min_train))
        if train_end - train_start < 100:
            continue
        yield Fold(index[train_start:train_end], index[test_start:test_end])
