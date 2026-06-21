"""Training-set scale curve (stratified subsample of train), TF-IDF+LogReg."""

import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from experiment_core import load_dataset, save_json, stratified_split, train_eval_tfidf


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument(
        "--fractions",
        type=str,
        default="0.1,0.25,0.5,1.0",
        help="Fractions of training set size",
    )
    parser.add_argument("--bootstrap", type=int, default=500)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    fractions = [float(x.strip()) for x in args.fractions.split(",")]
    df = load_dataset(args.max_samples)
    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)

    rows = []
    for frac in fractions:
        if frac >= 1.0:
            idx_sub = idx_train
        else:
            y_tr = df.loc[idx_train, "Vulnerability type"]
            idx_sub, _ = train_test_split(
                idx_train,
                train_size=frac,
                random_state=args.split_seed,
                stratify=y_tr,
            )
        print(f"[train_scale] fraction={frac}, n_train={len(idx_sub)}")
        out = train_eval_tfidf(
            df, idx_sub, idx_test, y_test, labels, n_boot=args.bootstrap
        )
        row = {
            "train_fraction": frac,
            "train_size": int(len(idx_sub)),
            "test_macro_f1": out["test"]["macro_f1"],
            "unknown_recall": out["test"]["per_class_recall"].get("UNKNOWN (time out)"),
            "train_seconds": out["train_seconds"],
        }
        rows.append(row)
        save_json(result_dir / f"frac_{frac:.2f}.json", out["test"])

    save_json(result_dir / "train_scale_summary.json", {"rows": rows})
    pd.DataFrame(rows).to_csv(result_dir / "train_scale_summary.csv", index=False)
    print(f"Wrote {result_dir}")


if __name__ == "__main__":
    main()
