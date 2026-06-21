"""RQ: split-seed stability — TF-IDF+LogReg on full data, 5 different stratified splits."""

import argparse
import time
from pathlib import Path

import pandas as pd

from experiment_core import (
    LABEL_ORDER,
    load_dataset,
    save_json,
    stratified_split,
    train_eval_tfidf,
)


DEFAULT_SEEDS = [42, 123, 456, 789, 2024]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--seeds", type=str, default=",".join(map(str, DEFAULT_SEEDS)))
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    seeds = [int(s.strip()) for s in args.seeds.split(",") if s.strip()]
    df = load_dataset(args.max_samples)

    rows = []
    for seed in seeds:
        print(f"[multi_seed] split_seed={seed}")
        idx_train, idx_val, idx_test, _, _, y_test, labels = stratified_split(df, seed)
        out = train_eval_tfidf(
            df, idx_train, idx_test, y_test, labels, n_boot=args.bootstrap
        )
        row = {
            "split_seed": seed,
            "test_macro_f1": out["test"]["macro_f1"],
            "test_accuracy": out["test"]["accuracy"],
            "unknown_recall": out["test"]["per_class_recall"].get(LABEL_ORDER[1]),
            "train_seconds": out["train_seconds"],
        }
        boot = out["test"].get("bootstrap")
        if boot:
            row["macro_f1_ci_low"] = boot["macro_f1_ci_low"]
            row["macro_f1_ci_high"] = boot["macro_f1_ci_high"]
        rows.append(row)
        save_json(result_dir / f"seed_{seed}.json", {"split_seed": seed, **out["test"]})

    summary = pd.DataFrame(rows)
    macro = summary["test_macro_f1"]
    payload = {
        "experiment": "multi_seed_tfidf_logreg",
        "max_samples": args.max_samples,
        "seeds": seeds,
        "per_seed": rows,
        "macro_f1_mean": float(macro.mean()),
        "macro_f1_std": float(macro.std()),
        "macro_f1_min": float(macro.min()),
        "macro_f1_max": float(macro.max()),
    }
    save_json(result_dir / "multi_seed_summary.json", payload)
    summary.to_csv(result_dir / "multi_seed_summary.csv", index=False)
    print(f"Macro-F1 across seeds: {payload['macro_f1_mean']:.4f} ± {payload['macro_f1_std']:.4f}")
    print(f"Wrote {result_dir}")


if __name__ == "__main__":
    main()
