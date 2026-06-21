"""Shared data loading, splits, metrics, and model factories for FormAI experiments."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "FormAI_dataset.csv"

LABEL_ORDER = [
    "NOT VULNERABLE up to bound k",
    "UNKNOWN (time out)",
    "VULNERABLE",
]


def combine_text(df: pd.DataFrame, feature_mode: str = "clean", variant: str = "full") -> pd.Series:
    source = df["Source code"].fillna("")
    error = df["Error type"].fillna("UNKNOWN_ERROR")
    func = df["Function name"].fillna("UNKNOWN_FUNC")
    line = df["Line"].fillna(-1).astype(str)

    if variant == "source_only":
        text = "SOURCE_CODE: " + source
    elif variant == "source_error":
        text = "SOURCE_CODE: " + source + " ERROR_TYPE: " + error
    elif variant == "source_func":
        text = "SOURCE_CODE: " + source + " FUNCTION: " + func + " LINE: " + line
    elif variant == "full":
        text = (
            "SOURCE_CODE: "
            + source
            + " FUNCTION: "
            + func
            + " ERROR_TYPE: "
            + error
            + " LINE: "
            + line
        )
    else:
        raise ValueError(f"Unknown variant: {variant}")

    if feature_mode == "leak":
        vuln = df["Vulnerability type"].fillna("UNKNOWN_VULN")
        text = text + " VULN_TYPE: " + vuln
    elif feature_mode != "clean":
        raise ValueError(f"Unknown feature_mode: {feature_mode}")
    return text


def load_dataset(max_samples: int = 0) -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH)
    df = df[["Filename", "Vulnerability type", "Source code", "Function name", "Line", "Error type"]]
    df = df.dropna(subset=["Vulnerability type", "Source code"]).reset_index(drop=True)
    if max_samples > 0 and max_samples < len(df):
        df, _ = train_test_split(
            df,
            train_size=max_samples,
            random_state=42,
            stratify=df["Vulnerability type"],
        )
        df = df.reset_index(drop=True)
    return df


def stratified_split(
    df: pd.DataFrame,
    split_seed: int,
) -> Tuple[pd.Series, pd.Series, pd.Series, pd.Series, pd.Series, pd.Series, List[str]]:
    labels = sorted(df["Vulnerability type"].unique().tolist())
    y = df["Vulnerability type"]
    idx_train, idx_temp, y_train, y_temp = train_test_split(
        df.index,
        y,
        test_size=0.30,
        random_state=split_seed,
        stratify=y,
    )
    idx_val, idx_test, y_val, y_test = train_test_split(
        idx_temp,
        y_temp,
        test_size=0.50,
        random_state=split_seed,
        stratify=y_temp,
    )
    return idx_train, idx_val, idx_test, y_train, y_val, y_test, labels


def make_tfidf_logreg(class_weight: Optional[object] = None) -> Pipeline:
    return Pipeline(
        steps=[
            (
                "vec",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    max_features=50000,
                    min_df=2,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=300,
                    random_state=42,
                    class_weight=class_weight,
                ),
            ),
        ]
    )


def make_hashing_sgd() -> Pipeline:
    return Pipeline(
        steps=[
            (
                "vec",
                HashingVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    n_features=2**16,
                    alternate_sign=False,
                ),
            ),
            (
                "clf",
                SGDClassifier(
                    loss="log_loss",
                    penalty="l2",
                    alpha=5e-5,
                    max_iter=15,
                    random_state=42,
                ),
            ),
        ]
    )


def metric_dict(y_true: pd.Series, y_pred: np.ndarray, labels: List[str]) -> Dict[str, object]:
    report = classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro")),
        "weighted_f1": float(f1_score(y_true, y_pred, average="weighted")),
        "per_class_f1": {label: float(report[label]["f1-score"]) for label in labels},
        "per_class_recall": {label: float(report[label]["recall"]) for label in labels},
        "classification_report": report,
        "confusion_matrix": {"labels": labels, "matrix": cm.tolist()},
    }


def bootstrap_test_metrics(
    y_true: pd.Series,
    y_pred: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> Dict[str, float]:
    rng = np.random.default_rng(seed)
    labels = sorted(pd.unique(y_true))
    label_to_idx = {label: i for i, label in enumerate(labels)}
    yt = np.array([label_to_idx[v] for v in y_true], dtype=np.int32)
    yp = np.array([label_to_idx[v] for v in y_pred], dtype=np.int32)
    n = len(yt)
    macro_scores = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        macro_scores[b] = f1_score(yt[idx], yp[idx], average="macro", zero_division=0)
    return {
        "n_bootstrap": n_boot,
        "seed": seed,
        "macro_f1_mean": float(macro_scores.mean()),
        "macro_f1_std": float(macro_scores.std()),
        "macro_f1_ci_low": float(np.percentile(macro_scores, 2.5)),
        "macro_f1_ci_high": float(np.percentile(macro_scores, 97.5)),
    }


def paired_bootstrap_macro_f1_diff(
    y_true: pd.Series,
    y_pred_a: np.ndarray,
    y_pred_b: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> Dict[str, float]:
    """Paired bootstrap on test set: distribution of macro_f1(A) - macro_f1(B)."""
    rng = np.random.default_rng(seed)
    labels = sorted(pd.unique(y_true))
    label_to_idx = {label: i for i, label in enumerate(labels)}
    yt = np.array([label_to_idx[v] for v in y_true], dtype=np.int32)
    ya = np.array([label_to_idx[v] for v in y_pred_a], dtype=np.int32)
    yb = np.array([label_to_idx[v] for v in y_pred_b], dtype=np.int32)
    n = len(yt)
    diffs = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        fa = f1_score(yt[idx], ya[idx], average="macro", zero_division=0)
        fb = f1_score(yt[idx], yb[idx], average="macro", zero_division=0)
        diffs[b] = fa - fb
    # two-sided p-value vs 0
    p_two_sided = float(2 * min((diffs <= 0).mean(), (diffs >= 0).mean()))
    p_two_sided = min(1.0, max(p_two_sided, 1.0 / (n_boot + 1)))
    mean_diff = float(diffs.mean())
    std_diff = float(diffs.std())
    cohens_d = mean_diff / std_diff if std_diff > 0 else float("inf")
    return {
        "n_bootstrap": n_boot,
        "seed": seed,
        "model_a_minus_b_mean": mean_diff,
        "model_a_minus_b_std": std_diff,
        "cohens_d": float(cohens_d),
        "cohens_d_magnitude": _cohens_d_label(cohens_d),
        "ci_low": float(np.percentile(diffs, 2.5)),
        "ci_high": float(np.percentile(diffs, 97.5)),
        "p_value_two_sided": p_two_sided,
        "significant_at_0_05": p_two_sided < 0.05,
    }


def _cohens_d_label(d: float) -> str:
    ad = abs(d)
    if ad >= 0.8:
        return "large"
    if ad >= 0.5:
        return "medium"
    if ad >= 0.2:
        return "small"
    return "negligible"


def cohens_d_from_paired_bootstrap(paired: Dict[str, float]) -> Dict[str, float]:
    """Cohen's d from paired bootstrap diff distribution: d = mean(diff) / std(diff)."""
    mean_diff = paired["model_a_minus_b_mean"]
    std_diff = paired["model_a_minus_b_std"]
    d = mean_diff / std_diff if std_diff > 0 else float("inf")
    return {
        "cohens_d": float(d),
        "cohens_d_magnitude": _cohens_d_label(d),
        "mean_diff": mean_diff,
        "std_diff": std_diff,
    }


def save_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def train_eval_tfidf(
    df: pd.DataFrame,
    idx_train: pd.Index,
    idx_test: pd.Index,
    y_test: pd.Series,
    labels: List[str],
    variant: str = "full",
    class_weight: Optional[object] = None,
    n_boot: int = 1000,
) -> Dict[str, object]:
    import time

    X_train = combine_text(df.loc[idx_train], variant=variant)
    X_test = combine_text(df.loc[idx_test], variant=variant)
    y_train = df.loc[idx_train, "Vulnerability type"]
    model = make_tfidf_logreg(class_weight=class_weight)
    t0 = time.time()
    model.fit(X_train, y_train)
    train_seconds = time.time() - t0
    y_pred = model.predict(X_test)
    test_metrics = metric_dict(y_test, y_pred, labels)
    if n_boot > 0:
        test_metrics["bootstrap"] = bootstrap_test_metrics(y_test, y_pred, n_boot=n_boot)
    return {
        "train_seconds": train_seconds,
        "test": test_metrics,
        "y_pred": y_pred,
    }
