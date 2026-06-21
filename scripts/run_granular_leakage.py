"""Granular label-leakage ablation: inject each Level-3 field separately.

Outputs rows for Table 7 (Leakage) requested by CCF-B reviewer:
  - Error type (on source-only base)
  - Function + Line metadata
  - Vulnerability type (forbidden label field)
  - All Level-3 + Vulnerability type (full leak)
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from experiment_core import (
    bootstrap_test_metrics,
    combine_text,
    load_dataset,
    metric_dict,
    save_json,
    stratified_split,
)


def combine_with_extra_fields(
    df: pd.DataFrame,
    base_variant: str,
    extra_fields: List[str],
) -> pd.Series:
    """Build text from base variant, optionally append extra field tokens."""
    text = combine_text(df, feature_mode="clean", variant=base_variant)
    if not extra_fields:
        return text
    extras = []
    if "error_type" in extra_fields:
        err = df["Error type"].fillna("UNKNOWN_ERROR")
        extras.append("EXTRA_ERROR_TYPE: " + err.astype(str))
    if "func_line" in extra_fields:
        func = df["Function name"].fillna("UNKNOWN_FUNC")
        line = df["Line"].fillna(-1).astype(str)
        extras.append("EXTRA_FUNC: " + func.astype(str) + " EXTRA_LINE: " + line)
    if "vuln_type" in extra_fields:
        vuln = df["Vulnerability type"].fillna("UNKNOWN_VULN")
        extras.append("VULN_TYPE: " + vuln.astype(str))
    suffix = extras[0]
    for part in extras[1:]:
        suffix = suffix + " " + part
    return text + " " + suffix


def train_eval(
    df: pd.DataFrame,
    idx_train: pd.Index,
    idx_test: pd.Index,
    y_train: pd.Series,
    y_test: pd.Series,
    labels: List[str],
    base_variant: str,
    extra_fields: List[str],
    n_boot: int,
) -> Dict[str, object]:
    X_train = combine_with_extra_fields(df.loc[idx_train], base_variant, extra_fields)
    X_test = combine_with_extra_fields(df.loc[idx_test], base_variant, extra_fields)
    model = Pipeline(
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
            ("clf", LogisticRegression(max_iter=300, random_state=42)),
        ]
    )
    t0 = time.time()
    model.fit(X_train, y_train)
    train_seconds = time.time() - t0
    y_pred = model.predict(X_test)
    test_metrics = metric_dict(y_test, y_pred, labels)
    if n_boot > 0:
        test_metrics["bootstrap"] = bootstrap_test_metrics(y_test, y_pred, n_boot=n_boot)
    unk = test_metrics["classification_report"]["UNKNOWN (time out)"]
    return {
        "base_variant": base_variant,
        "extra_fields": extra_fields,
        "train_seconds": train_seconds,
        "test_accuracy": test_metrics["accuracy"],
        "test_macro_f1": test_metrics["macro_f1"],
        "unknown_recall": float(unk["recall"]),
        "unknown_f1": float(unk["f1-score"]),
        "test": test_metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--bootstrap", type=int, default=1000)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    result_dir.mkdir(parents=True, exist_ok=True)

    df = load_dataset(max_samples=args.max_samples)
    idx_train, idx_val, idx_test, y_train, y_val, y_test, labels = stratified_split(
        df, args.split_seed
    )

    configs = [
        {
            "id": "clean_full",
            "label_zh": "合规主设置（无 Vulnerability type）",
            "base_variant": "full",
            "extra_fields": [],
        },
        {
            "id": "leak_error_on_source",
            "label_zh": "仅源码 + Error type",
            "base_variant": "source_only",
            "extra_fields": ["error_type"],
        },
        {
            "id": "leak_func_line_on_source",
            "label_zh": "仅源码 + Function + Line",
            "base_variant": "source_only",
            "extra_fields": ["func_line"],
        },
        {
            "id": "leak_vuln_on_source",
            "label_zh": "仅源码 + Vulnerability type（禁止字段）",
            "base_variant": "source_only",
            "extra_fields": ["vuln_type"],
        },
        {
            "id": "leak_vuln_on_full",
            "label_zh": "合规特征 + Vulnerability type（主泄漏对照）",
            "base_variant": "full",
            "extra_fields": ["vuln_type"],
        },
        {
            "id": "leak_all_l3_vuln",
            "label_zh": "全部 Level-3 元信息 + Vulnerability type",
            "base_variant": "full",
            "extra_fields": ["vuln_type"],
        },
    ]

    rows = []
    clean_macro = None
    for cfg in configs:
        print(f"Running {cfg['id']} ...")
        result = train_eval(
            df,
            idx_train,
            idx_test,
            y_train.loc[idx_train],
            y_test,
            labels,
            cfg["base_variant"],
            cfg["extra_fields"],
            args.bootstrap,
        )
        save_json(result_dir / f"{cfg['id']}.json", result)
        if cfg["id"] == "clean_full":
            clean_macro = result["test_macro_f1"]
        delta = (
            result["test_macro_f1"] - clean_macro
            if clean_macro is not None and cfg["id"] != "clean_full"
            else 0.0
        )
        rows.append(
            {
                "id": cfg["id"],
                "feature_zh": cfg["label_zh"],
                "base_variant": cfg["base_variant"],
                "extra_fields": cfg["extra_fields"],
                "macro_f1": result["test_macro_f1"],
                "unknown_recall": result["unknown_recall"],
                "unknown_f1": result["unknown_f1"],
                "accuracy": result["test_accuracy"],
                "delta_macro_f1_vs_clean": delta if cfg["id"] != "clean_full" else None,
                "train_seconds": result["train_seconds"],
            }
        )

    # FormAI-v1 has no solver-state column; document as N/A row.
    rows.insert(
        3,
        {
            "id": "solver_status_na",
            "feature_zh": "Solver status / 验证器内部状态",
            "base_variant": None,
            "extra_fields": [],
            "macro_f1": None,
            "unknown_recall": None,
            "unknown_f1": None,
            "accuracy": None,
            "delta_macro_f1_vs_clean": None,
            "train_seconds": None,
            "note_zh": "FormAI-v1 CSV 未提供该字段，无法实验",
        },
    )

    summary = {
        "experiment": "granular_leakage_ablation",
        "split_seed": args.split_seed,
        "max_samples": args.max_samples,
        "clean_macro_f1": clean_macro,
        "rows": rows,
    }
    save_json(result_dir / "granular_leakage_summary.json", summary)
    print(f"Wrote {result_dir / 'granular_leakage_summary.json'}")


if __name__ == "__main__":
    main()
