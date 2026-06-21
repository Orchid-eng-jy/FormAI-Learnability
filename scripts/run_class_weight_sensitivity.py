"""Class-weight sensitivity: boost UNKNOWN weight w in {2,5,10}, others fixed at 1."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from experiment_core import LABEL_ORDER, load_dataset, save_json, stratified_split, train_eval_tfidf

UNK = "UNKNOWN (time out)"
NVUL = "NOT VULNERABLE up to bound k"
VUL = "VULNERABLE"


def make_unk_upweight(w: float) -> Dict[str, float]:
    return {NVUL: 1.0, UNK: float(w), VUL: 1.0}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--bootstrap", type=int, default=1000)
    parser.add_argument(
        "--unknown-weights",
        type=str,
        default="2,5,10",
        help="Comma-separated UNKNOWN multipliers; VUL/NVUL fixed at 1",
    )
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    unknown_weights = [float(x.strip()) for x in args.unknown_weights.split(",") if x.strip()]

    df = load_dataset(args.max_samples)
    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)

    configs: List[tuple[str, Optional[object]]] = [("default", None)]
    for w in unknown_weights:
        configs.append((f"unk_w{w:g}", make_unk_upweight(w)))

    rows = []
    for name, cw in configs:
        print(f"[class_weight_sensitivity] {name} class_weight={cw}")
        out = train_eval_tfidf(
            df,
            idx_train,
            idx_test,
            y_test,
            labels,
            class_weight=cw,
            n_boot=args.bootstrap,
        )
        test = out["test"]
        row = {
            "config": name,
            "class_weight": cw if cw is not None else "default (all 1)",
            "test_macro_f1": test["macro_f1"],
            "test_accuracy": test["accuracy"],
            "vul_recall": test["per_class_recall"].get(VUL),
            "nvul_recall": test["per_class_recall"].get(NVUL),
            "unknown_recall": test["per_class_recall"].get(UNK),
            "vul_f1": test["per_class_f1"].get(VUL),
            "nvul_f1": test["per_class_f1"].get(NVUL),
            "unknown_f1": test["per_class_f1"].get(UNK),
            "train_seconds": out["train_seconds"],
        }
        rows.append(row)
        save_json(result_dir / f"{name}.json", test)

    default = next(r for r in rows if r["config"] == "default")
    payload = {
        "experiment": "class_weight_sensitivity_unk_upweight",
        "description": "UNKNOWN weight w in {2,5,10}; VUL and NVUL fixed at 1",
        "split_seed": args.split_seed,
        "max_samples": args.max_samples,
        "label_order": LABEL_ORDER,
        "default_baseline": {
            "test_macro_f1": default["test_macro_f1"],
            "vul_recall": default["vul_recall"],
            "nvul_recall": default["nvul_recall"],
            "unknown_recall": default["unknown_recall"],
        },
        "configs": rows,
    }
    save_json(result_dir / "class_weight_sensitivity_summary.json", payload)
    pd.DataFrame(rows).to_csv(result_dir / "class_weight_sensitivity_summary.csv", index=False)
    print(f"Wrote {result_dir}")


if __name__ == "__main__":
    main()
