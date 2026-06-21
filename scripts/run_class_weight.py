"""Class-weight sensitivity: default vs balanced vs UNKNOWN-upweighted LogReg."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.utils.class_weight import compute_class_weight

from experiment_core import load_dataset, save_json, stratified_split, train_eval_tfidf


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument("--unknown-multiplier", type=float, default=5.0)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    df = load_dataset(args.max_samples)
    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)
    y_train = df.loc[idx_train, "Vulnerability type"]

    configs = [
        ("default", None),
        ("balanced", "balanced"),
    ]
    classes = np.array(sorted(y_train.unique()))
    weights = compute_class_weight("balanced", classes=classes, y=y_train.to_numpy())
    custom = {c: float(w) for c, w in zip(classes, weights)}
    unk = "UNKNOWN (time out)"
    if unk in custom:
        custom[unk] = custom[unk] * args.unknown_multiplier
    configs.append((f"balanced_unk_x{args.unknown_multiplier}", custom))

    rows = []
    for name, cw in configs:
        print(f"[class_weight] {name}")
        out = train_eval_tfidf(
            df,
            idx_train,
            idx_test,
            y_test,
            labels,
            class_weight=cw,
            n_boot=args.bootstrap,
        )
        row = {
            "config": name,
            "class_weight": str(cw) if cw != custom else "custom_dict",
            "test_macro_f1": out["test"]["macro_f1"],
            "test_accuracy": out["test"]["accuracy"],
            "unknown_recall": out["test"]["per_class_recall"].get(unk),
            "unknown_f1": out["test"]["per_class_f1"].get(unk),
            "train_seconds": out["train_seconds"],
        }
        rows.append(row)
        save_json(result_dir / f"{name}.json", out["test"])

    payload = {
        "configs": rows,
        "split_seed": args.split_seed,
        "unknown_multiplier": args.unknown_multiplier,
    }
    save_json(result_dir / "class_weight_summary.json", payload)
    pd.DataFrame(rows).to_csv(result_dir / "class_weight_summary.csv", index=False)
    print(f"Wrote {result_dir}")


if __name__ == "__main__":
    main()
