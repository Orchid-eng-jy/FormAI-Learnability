import argparse
import json
import platform
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "FormAI_dataset.csv"
DEFAULT_RESULT_DIR = ROOT / "results"
DEFAULT_RESULT_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class RunEvent:
    timestamp_utc: str
    stage: str
    detail: str


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(events: List[RunEvent], stage: str, detail: str) -> None:
    event = RunEvent(timestamp_utc=now_utc(), stage=stage, detail=detail)
    events.append(event)
    print(f"[{event.timestamp_utc}] {stage}: {detail}")


def combine_text(df: pd.DataFrame, feature_mode: str = "clean") -> pd.Series:
    source = df["Source code"].fillna("")
    error = df["Error type"].fillna("UNKNOWN_ERROR")
    func = df["Function name"].fillna("UNKNOWN_FUNC")
    line = df["Line"].fillna(-1).astype(str)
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
    if feature_mode == "leak":
        vuln = df["Vulnerability type"].fillna("UNKNOWN_VULN")
        text = text + " VULN_TYPE: " + vuln
    elif feature_mode != "clean":
        raise ValueError(f"Unknown feature_mode: {feature_mode}")
    return text


def bootstrap_test_metrics(
    y_true: pd.Series,
    y_pred: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> Dict[str, float]:
    """Non-parametric bootstrap on test predictions (Macro-F1 and Accuracy)."""
    rng = np.random.default_rng(seed)
    labels = sorted(pd.unique(y_true))
    label_to_idx = {label: i for i, label in enumerate(labels)}
    yt = np.array([label_to_idx[v] for v in y_true], dtype=np.int32)
    yp = np.array([label_to_idx[v] for v in y_pred], dtype=np.int32)
    n = len(yt)
    macro_scores = np.empty(n_boot)
    acc_scores = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        macro_scores[b] = f1_score(yt[idx], yp[idx], average="macro", zero_division=0)
        acc_scores[b] = accuracy_score(yt[idx], yp[idx])
    return {
        "n_bootstrap": n_boot,
        "seed": seed,
        "macro_f1_mean": float(macro_scores.mean()),
        "macro_f1_std": float(macro_scores.std()),
        "macro_f1_ci_low": float(np.percentile(macro_scores, 2.5)),
        "macro_f1_ci_high": float(np.percentile(macro_scores, 97.5)),
        "accuracy_mean": float(acc_scores.mean()),
        "accuracy_std": float(acc_scores.std()),
        "accuracy_ci_low": float(np.percentile(acc_scores, 2.5)),
        "accuracy_ci_high": float(np.percentile(acc_scores, 97.5)),
    }


def metric_dict(y_true: pd.Series, y_pred: np.ndarray, labels: List[str]) -> Dict[str, object]:
    report = classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(y_true, y_pred, average="macro"),
        "weighted_f1": f1_score(y_true, y_pred, average="weighted"),
        "per_class_f1": {label: report[label]["f1-score"] for label in labels},
        "classification_report": report,
        "confusion_matrix": {
            "labels": labels,
            "matrix": cm.tolist(),
        },
    }


def save_json(path: Path, payload: Dict[str, object]) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def run_leakage_ablation(
    y_train: pd.Series,
    y_test: pd.Series,
    df: pd.DataFrame,
    train_idx: pd.Index,
    test_idx: pd.Index,
    labels: List[str],
    n_boot: int,
    boot_seed: int,
    events: List[RunEvent],
) -> Dict[str, object]:
    """Train TF-IDF+LogReg with leak features on the same row indices as the clean split."""
    leak_train = combine_text(df.loc[train_idx], feature_mode="leak")
    leak_test = combine_text(df.loc[test_idx], feature_mode="leak")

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
    log(events, "leakage_ablation_train", "tfidf_logreg + VULN_TYPE field")
    t0 = time.time()
    model.fit(leak_train, y_train)
    train_seconds = time.time() - t0
    y_test_pred = model.predict(leak_test)
    test_metrics = metric_dict(y_test, y_test_pred, labels)
    if n_boot > 0:
        test_metrics["bootstrap"] = bootstrap_test_metrics(
            y_test, y_test_pred, n_boot=n_boot, seed=boot_seed
        )
    return {
        "model": "tfidf_logreg",
        "feature_mode": "leak",
        "train_seconds": train_seconds,
        "test": test_metrics,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max-samples",
        type=int,
        default=0,
        help="0 means use full dataset; positive value means stratified subsample",
    )
    parser.add_argument(
        "--result-dir",
        type=str,
        default=str(DEFAULT_RESULT_DIR),
        help="Output directory for all artifacts",
    )
    parser.add_argument(
        "--run-tag",
        type=str,
        default="",
        help="Optional run tag used in metadata for traceability",
    )
    parser.add_argument(
        "--feature-mode",
        choices=["clean", "leak"],
        default="clean",
        help="clean: no label fields in features; leak: append Vulnerability type (ablation only)",
    )
    parser.add_argument(
        "--bootstrap",
        type=int,
        default=1000,
        help="Bootstrap resamples for test Macro-F1 CI; 0 disables",
    )
    parser.add_argument(
        "--bootstrap-seed",
        type=int,
        default=42,
        help="Random seed for bootstrap resampling",
    )
    parser.add_argument(
        "--leakage-ablation",
        action="store_true",
        help="After main run (clean), train tfidf_logreg with leak features on same split",
    )
    args = parser.parse_args()
    result_dir = Path(args.result_dir).resolve()
    result_dir.mkdir(parents=True, exist_ok=True)

    events: List[RunEvent] = []
    started = time.time()

    log(events, "setup", f"Python={sys.version.split()[0]}, Platform={platform.platform()}")
    log(events, "output", f"Writing artifacts to {result_dir}")
    log(events, "load_data", f"Reading dataset from {DATA_PATH}")

    df = pd.read_csv(DATA_PATH)
    df = df[["Filename", "Vulnerability type", "Source code", "Function name", "Line", "Error type"]]
    df = df.dropna(subset=["Vulnerability type", "Source code"]).reset_index(drop=True)

    if args.max_samples > 0 and args.max_samples < len(df):
        log(events, "sample", f"Applying stratified sample: max_samples={args.max_samples}")
        df, _ = train_test_split(
            df,
            train_size=args.max_samples,
            random_state=42,
            stratify=df["Vulnerability type"],
        )
        df = df.reset_index(drop=True)

    df["combined_text"] = combine_text(df, feature_mode=args.feature_mode)

    labels = sorted(df["Vulnerability type"].unique().tolist())
    class_dist = df["Vulnerability type"].value_counts().to_dict()
    feature_columns = ["Source code", "Function name", "Line", "Error type"]
    if args.feature_mode == "leak":
        feature_columns = feature_columns + ["Vulnerability type (leakage)"]
    save_json(
        result_dir / "dataset_profile.json",
        {
            "record_count": int(df.shape[0]),
            "max_samples_arg": args.max_samples,
            "full_dataset_mode": args.max_samples <= 0,
            "run_tag": args.run_tag,
            "feature_mode": args.feature_mode,
            "feature_columns": feature_columns,
            "label_column": "Vulnerability type",
            "labels": labels,
            "class_distribution": class_dist,
        },
    )
    log(events, "data_profile", f"records={df.shape[0]}, labels={labels}")

    X = df["combined_text"]
    y = df["Vulnerability type"]

    X_train, X_temp, y_train, y_temp = train_test_split(
        X, y, test_size=0.30, random_state=42, stratify=y
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp
    )
    split_payload = {
        "train_size": int(X_train.shape[0]),
        "val_size": int(X_val.shape[0]),
        "test_size": int(X_test.shape[0]),
        "train_ratio": float(X_train.shape[0] / df.shape[0]),
        "val_ratio": float(X_val.shape[0] / df.shape[0]),
        "test_ratio": float(X_test.shape[0] / df.shape[0]),
    }
    save_json(result_dir / "data_split.json", split_payload)
    log(events, "split", json.dumps(split_payload, ensure_ascii=False))

    models = {
        "majority_baseline": DummyClassifier(strategy="most_frequent"),
        "tfidf_logreg": Pipeline(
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
        ),
        "hashing_sgd": Pipeline(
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
        ),
    }

    all_results: Dict[str, Dict[str, object]] = {}

    for model_name, model in models.items():
        log(events, "train_start", model_name)
        t0 = time.time()
        model.fit(X_train, y_train)
        train_elapsed = time.time() - t0

        log(events, "eval_start", model_name)
        y_val_pred = model.predict(X_val)
        y_test_pred = model.predict(X_test)
        val_metrics = metric_dict(y_val, y_val_pred, labels)
        test_metrics = metric_dict(y_test, y_test_pred, labels)
        if args.bootstrap > 0:
            test_metrics["bootstrap"] = bootstrap_test_metrics(
                y_test, y_test_pred, n_boot=args.bootstrap, seed=args.bootstrap_seed
            )

        result = {
            "model_name": model_name,
            "feature_mode": args.feature_mode,
            "train_seconds": train_elapsed,
            "val": val_metrics,
            "test": test_metrics,
        }
        all_results[model_name] = result
        save_json(result_dir / f"{model_name}_result.json", result)
        log(
            events,
            "eval_done",
            f"{model_name} test_acc={test_metrics['accuracy']:.4f} macro_f1={test_metrics['macro_f1']:.4f}",
        )

    leaderboard = []
    for name, item in all_results.items():
        row = {
            "model": name,
            "test_accuracy": item["test"]["accuracy"],
            "test_macro_f1": item["test"]["macro_f1"],
            "test_weighted_f1": item["test"]["weighted_f1"],
            "train_seconds": item["train_seconds"],
        }
        boot = item["test"].get("bootstrap")
        if boot:
            row["macro_f1_ci_low"] = boot["macro_f1_ci_low"]
            row["macro_f1_ci_high"] = boot["macro_f1_ci_high"]
            row["macro_f1_bootstrap_std"] = boot["macro_f1_std"]
        leaderboard.append(row)
    leaderboard_df = pd.DataFrame(leaderboard).sort_values(
        by=["test_macro_f1", "test_accuracy"], ascending=False
    )
    leaderboard_df.to_csv(result_dir / "leaderboard.csv", index=False, encoding="utf-8")
    save_json(
        result_dir / "leaderboard.json",
        {"rows": leaderboard_df.to_dict(orient="records")},
    )

    runtime_payload = {
        "started_at_utc": events[0].timestamp_utc if events else now_utc(),
        "ended_at_utc": now_utc(),
        "total_runtime_seconds": time.time() - started,
        "python_version": sys.version,
        "platform": platform.platform(),
        "numpy_version": np.__version__,
        "pandas_version": pd.__version__,
    }
    if args.leakage_ablation and args.feature_mode == "clean":
        log(events, "leakage_ablation_start", "tfidf_logreg leak vs clean on same split")
        leak_result = run_leakage_ablation(
            y_train,
            y_test,
            df,
            X_train.index,
            X_test.index,
            labels,
            args.bootstrap,
            args.bootstrap_seed,
            events,
        )
        clean_test = all_results["tfidf_logreg"]["test"]
        ablation_payload = {
            "clean": {
                "feature_mode": "clean",
                "accuracy": clean_test["accuracy"],
                "macro_f1": clean_test["macro_f1"],
                "bootstrap": clean_test.get("bootstrap"),
            },
            "leak": leak_result,
            "macro_f1_delta": leak_result["test"]["macro_f1"] - clean_test["macro_f1"],
        }
        save_json(result_dir / "leakage_ablation.json", ablation_payload)
        log(
            events,
            "leakage_ablation_done",
            f"clean_macro_f1={clean_test['macro_f1']:.4f} "
            f"leak_macro_f1={leak_result['test']['macro_f1']:.4f} "
            f"delta={ablation_payload['macro_f1_delta']:.4f}",
        )
        runtime_payload["total_runtime_seconds"] = time.time() - started

    save_json(result_dir / "runtime_environment.json", runtime_payload)
    save_json(
        result_dir / "run_events.json",
        {"events": [asdict(e) for e in events]},
    )

    log(events, "complete", f"Total runtime {runtime_payload['total_runtime_seconds']:.2f}s")


if __name__ == "__main__":
    main()
