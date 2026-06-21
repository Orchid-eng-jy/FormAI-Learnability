"""Feature-field ablation: which metadata helps FV-label learnability."""

import argparse
from pathlib import Path

import pandas as pd

from experiment_core import load_dataset, save_json, stratified_split, train_eval_tfidf


VARIANTS = [
    ("source_only", "仅源码"),
    ("source_error", "源码 + Error type"),
    ("source_func", "源码 + Function + Line"),
    ("full", "源码 + 全部元信息（主设置）"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    df = load_dataset(args.max_samples)
    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)

    rows = []
    for variant, desc in VARIANTS:
        print(f"[feature_ablation] variant={variant}")
        out = train_eval_tfidf(
            df,
            idx_train,
            idx_test,
            y_test,
            labels,
            variant=variant,
            n_boot=args.bootstrap,
        )
        row = {
            "variant": variant,
            "description_zh": desc,
            "test_macro_f1": out["test"]["macro_f1"],
            "test_accuracy": out["test"]["accuracy"],
            "unknown_recall": out["test"]["per_class_recall"].get("UNKNOWN (time out)"),
            "train_seconds": out["train_seconds"],
        }
        boot = out["test"].get("bootstrap")
        if boot:
            row["macro_f1_ci_low"] = boot["macro_f1_ci_low"]
            row["macro_f1_ci_high"] = boot["macro_f1_ci_high"]
        rows.append(row)
        save_json(result_dir / f"{variant}.json", out["test"])

    full_f1 = next(r["test_macro_f1"] for r in rows if r["variant"] == "full")
    for r in rows:
        r["delta_vs_full"] = r["test_macro_f1"] - full_f1

    payload = {"variants": rows, "split_seed": args.split_seed, "max_samples": args.max_samples}
    save_json(result_dir / "feature_ablation_summary.json", payload)
    pd.DataFrame(rows).to_csv(result_dir / "feature_ablation_summary.csv", index=False)
    print(f"Wrote {result_dir}")


if __name__ == "__main__":
    main()
