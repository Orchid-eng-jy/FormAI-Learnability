"""Consolidate 90k TF-IDF vs CodeBERT comparison + paired bootstrap."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from experiment_core import paired_bootstrap_macro_f1_diff, save_json

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "results" / "ccf_b_20260604_173106"
CODEBERT_DIR = SUITE / "06_codebert"
LEGACY_TFIDF = ROOT / "results" / "tfidf_logreg_result.json"


def labels_and_pairs_from_cm(labels, matrix):
    y_true, y_pred = [], []
    for i, _ in enumerate(labels):
        for j, _ in enumerate(labels):
            count = matrix[i][j]
            if count:
                y_true.extend([labels[i]] * count)
                y_pred.extend([labels[j]] * count)
    return pd.Series(y_true), np.array(y_pred)


def extract_summary(data: dict, model_name: str) -> dict:
    test = data["test"]
    unk = "UNKNOWN (time out)"
    if "per_class_recall" in test:
        unknown_recall = test["per_class_recall"][unk]
        unknown_f1 = test["per_class_f1"][unk]
    else:
        report = test["classification_report"][unk]
        unknown_recall = report["recall"]
        unknown_f1 = report["f1-score"]
    return {
        "model_name": model_name,
        "max_samples": data.get("max_samples", 90000),
        "split_seed": data.get("split_seed", 42),
        "test_accuracy": test["accuracy"],
        "test_macro_f1": test["macro_f1"],
        "test_weighted_f1": test["weighted_f1"],
        "unknown_recall": unknown_recall,
        "unknown_f1": unknown_f1,
        "train_seconds": data.get("train_seconds"),
        "device": data.get("device"),
    }


def main() -> None:
    CODEBERT_DIR.mkdir(parents=True, exist_ok=True)
    codebert_path = CODEBERT_DIR / "codebert_result.json"
    codebert = json.loads(codebert_path.read_text(encoding="utf-8"))
    legacy = json.loads(LEGACY_TFIDF.read_text(encoding="utf-8"))

    tfidf_payload = {
        **legacy,
        "max_samples": 90000,
        "split_seed": 42,
        "source_run": str(LEGACY_TFIDF),
        "protocol_note": (
            "90k stratified subsample (random_state=42) + 70/15/15 split (random_state=42). "
            "Matches CodeBERT protocol; produced by run_experiment.py on 2026-06-03."
        ),
    }
    save_json(CODEBERT_DIR / "tfidf_90k_baseline.json", tfidf_payload)
    shutil.copy2(LEGACY_TFIDF, CODEBERT_DIR / "tfidf_90k_baseline_legacy.json")

    labels_cm = legacy["test"]["confusion_matrix"]["labels"]
    y_true, y_pred_tfidf = labels_and_pairs_from_cm(
        labels_cm, legacy["test"]["confusion_matrix"]["matrix"]
    )
    _, y_pred_codebert = labels_and_pairs_from_cm(
        labels_cm, codebert["test"]["confusion_matrix"]["matrix"]
    )

    paired = paired_bootstrap_macro_f1_diff(y_true, y_pred_tfidf, y_pred_codebert, n_boot=1000)
    comparison = {
        "experiment": "strong_baseline_90k_tfidf_vs_codebert",
        "protocol": {
            "max_samples": 90000,
            "split_seed": 42,
            "split_ratio": "70/15/15 stratified",
            "feature_mode": "clean (no Vulnerability type)",
            "codebert_pretrained": codebert.get("pretrained"),
            "codebert_epochs": codebert.get("epochs"),
            "codebert_max_length": codebert.get("max_length"),
        },
        "models": [
            extract_summary(tfidf_payload, "tfidf_logreg"),
            extract_summary(codebert, "codebert_finetune"),
        ],
        "macro_f1_delta_tfidf_minus_codebert": float(
            legacy["test"]["macro_f1"] - codebert["test"]["macro_f1"]
        ),
        "paired_bootstrap_tfidf_minus_codebert": paired,
        "interpretation": (
            "model_a=tfidf_logreg, model_b=codebert_finetune; "
            "paired bootstrap uses confusion-matrix-reconstructed predictions "
            "on the shared 90k test set (n=13500)."
        ),
    }
    save_json(CODEBERT_DIR / "strong_baseline_comparison.json", comparison)

    print(f"Wrote {CODEBERT_DIR / 'tfidf_90k_baseline.json'}")
    print(f"Wrote {CODEBERT_DIR / 'strong_baseline_comparison.json'}")
    print(
        f"TF-IDF Macro-F1={legacy['test']['macro_f1']:.4f}, "
        f"CodeBERT={codebert['test']['macro_f1']:.4f}, "
        f"paired Δmean={paired['model_a_minus_b_mean']:.4f}, "
        f"p={paired['p_value_two_sided']:.4f}"
    )


if __name__ == "__main__":
    main()
