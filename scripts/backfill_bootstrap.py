"""Add bootstrap CIs to existing *_result.json without retraining."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

from run_experiment import bootstrap_test_metrics, save_json


def labels_and_pairs_from_cm(labels, matrix):
    y_true, y_pred = [], []
    for i, _ in enumerate(labels):
        for j, _ in enumerate(labels):
            count = matrix[i][j]
            if count:
                y_true.extend([labels[i]] * count)
                y_pred.extend([labels[j]] * count)
    return pd.Series(y_true), np.array(y_pred)


def backfill_result(path: Path, n_boot: int, seed: int) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    labels = data["test"]["confusion_matrix"]["labels"]
    matrix = data["test"]["confusion_matrix"]["matrix"]
    y_true, y_pred = labels_and_pairs_from_cm(labels, matrix)
    data["test"]["bootstrap"] = bootstrap_test_metrics(y_true, y_pred, n_boot=n_boot, seed=seed)
    save_json(path, data)
    b = data["test"]["bootstrap"]
    print(
        f"{path.name}: macro_f1={data['test']['macro_f1']:.4f} "
        f"CI=[{b['macro_f1_ci_low']:.4f},{b['macro_f1_ci_high']:.4f}]"
    )


def rebuild_leaderboard(result_dir: Path) -> None:
    rows = []
    for path in sorted(result_dir.glob("*_result.json")):
        if path.name == "leakage_ablation.json":
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        row = {
            "model": data["model_name"],
            "test_accuracy": data["test"]["accuracy"],
            "test_macro_f1": data["test"]["macro_f1"],
            "test_weighted_f1": data["test"]["weighted_f1"],
            "train_seconds": data["train_seconds"],
        }
        boot = data["test"].get("bootstrap")
        if boot:
            row["macro_f1_ci_low"] = boot["macro_f1_ci_low"]
            row["macro_f1_ci_high"] = boot["macro_f1_ci_high"]
            row["macro_f1_bootstrap_std"] = boot["macro_f1_std"]
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(by=["test_macro_f1", "test_accuracy"], ascending=False)
    df.to_csv(result_dir / "leaderboard.csv", index=False, encoding="utf-8")
    save_json(result_dir / "leaderboard.json", {"rows": df.to_dict(orient="records")})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--bootstrap-seed", type=int, default=42)
    args = parser.parse_args()
    result_dir = Path(args.result_dir).resolve()
    for path in result_dir.glob("*_result.json"):
        backfill_result(path, args.bootstrap, args.bootstrap_seed)
    rebuild_leaderboard(result_dir)
    print(f"Updated leaderboard in {result_dir}")


if __name__ == "__main__":
    main()
