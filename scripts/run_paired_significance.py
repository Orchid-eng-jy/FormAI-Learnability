"""Paired bootstrap: TF-IDF vs Hashing on the same test set (split seed 42)."""

import argparse
import time
from pathlib import Path

from sklearn.metrics import f1_score

from experiment_core import (
    combine_text,
    load_dataset,
    make_hashing_sgd,
    paired_bootstrap_macro_f1_diff,
    save_json,
    stratified_split,
    train_eval_tfidf,
)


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

    print("[paired] training tfidf_logreg ...")
    tfidf_out = train_eval_tfidf(df, idx_train, idx_test, y_test, labels, n_boot=0)
    y_pred_tfidf = tfidf_out["y_pred"]

    print("[paired] training hashing_sgd ...")
    X_train = combine_text(df.loc[idx_train])
    X_test = combine_text(df.loc[idx_test])
    y_train = df.loc[idx_train, "Vulnerability type"]
    model = make_hashing_sgd()
    t0 = time.time()
    model.fit(X_train, y_train)
    hash_seconds = time.time() - t0
    y_pred_hash = model.predict(X_test)

    paired = paired_bootstrap_macro_f1_diff(
        y_test,
        y_pred_tfidf,
        y_pred_hash,
        n_boot=args.bootstrap,
    )
    payload = {
        "experiment": "paired_bootstrap_tfidf_minus_hashing",
        "split_seed": args.split_seed,
        "max_samples": args.max_samples,
        "tfidf_macro_f1": tfidf_out["test"]["macro_f1"],
        "hashing_macro_f1": float(f1_score(y_test, y_pred_hash, average="macro")),
        "hashing_train_seconds": hash_seconds,
        "paired_bootstrap": paired,
        "interpretation": (
            "model_a=tfidf_logreg, model_b=hashing_sgd; "
            "positive diff mean => TF-IDF better on resampled test sets"
        ),
    }
    save_json(result_dir / "paired_significance.json", payload)
    print(
        f"TF-IDF - Hashing mean diff = {paired['model_a_minus_b_mean']:.4f}, "
        f"p(two-sided)={paired['p_value_two_sided']:.4f}, "
        f"significant={paired['significant_at_0_05']}"
    )


if __name__ == "__main__":
    main()
