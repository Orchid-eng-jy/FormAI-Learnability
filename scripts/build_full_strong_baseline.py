"""Consolidate full-dataset TF-IDF vs CodeBERT comparison + paired bootstrap."""



import argparse

import json

from pathlib import Path



import numpy as np

import pandas as pd



from experiment_core import paired_bootstrap_macro_f1_diff, save_json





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

        "max_samples": data.get("max_samples", 0),

        "record_count": data.get("record_count"),

        "full_dataset_mode": data.get("full_dataset_mode", data.get("max_samples", 1) <= 0),

        "split_seed": data.get("split_seed", 42),

        "test_accuracy": test["accuracy"],

        "test_macro_f1": test["macro_f1"],

        "test_weighted_f1": test["weighted_f1"],

        "unknown_recall": unknown_recall,

        "unknown_f1": unknown_f1,

        "train_seconds": data.get("train_seconds"),

        "device": data.get("device"),

        "gpu_name": data.get("gpu_name"),

    }





def main() -> None:

    parser = argparse.ArgumentParser()

    parser.add_argument("--codebert-dir", type=str, required=True)

    parser.add_argument(

        "--tfidf-dir",

        type=str,

        default="results/full_20260604_132805",

        help="Directory containing tfidf_logreg_result.json from full run",

    )

    args = parser.parse_args()



    codebert_dir = Path(args.codebert_dir).resolve()

    tfidf_path = Path(args.tfidf_dir).resolve() / "tfidf_logreg_result.json"

    codebert_path = codebert_dir / "codebert_result.json"



    codebert = json.loads(codebert_path.read_text(encoding="utf-8"))

    tfidf = json.loads(tfidf_path.read_text(encoding="utf-8"))



    labels_cm = tfidf["test"]["confusion_matrix"]["labels"]

    y_true, y_pred_tfidf = labels_and_pairs_from_cm(

        labels_cm, tfidf["test"]["confusion_matrix"]["matrix"]

    )

    _, y_pred_codebert = labels_and_pairs_from_cm(

        labels_cm, codebert["test"]["confusion_matrix"]["matrix"]

    )



    paired = paired_bootstrap_macro_f1_diff(y_true, y_pred_tfidf, y_pred_codebert, n_boot=1000)

    comparison = {

        "experiment": "strong_baseline_full_tfidf_vs_codebert",

        "protocol": {

            "max_samples": 0,

            "record_count": codebert.get("record_count", tfidf.get("record_count")),

            "split_seed": 42,

            "split_ratio": "70/15/15 stratified",

            "feature_mode": "clean (no Vulnerability type)",

            "codebert_pretrained": codebert.get("pretrained"),

            "codebert_epochs": codebert.get("epochs"),

            "codebert_max_length": codebert.get("max_length"),

            "codebert_effective_batch_size": codebert.get("effective_batch_size"),

            "codebert_fp16": codebert.get("fp16"),

            "tfidf_source": str(tfidf_path),

        },

        "models": [

            extract_summary(tfidf, "tfidf_logreg"),

            extract_summary(codebert, "codebert_finetune"),

        ],

        "macro_f1_delta_tfidf_minus_codebert": float(

            tfidf["test"]["macro_f1"] - codebert["test"]["macro_f1"]

        ),

        "paired_bootstrap_tfidf_minus_codebert": paired,

        "interpretation": (

            "model_a=tfidf_logreg (full 246k), model_b=codebert_finetune (full 246k); "

            "paired bootstrap uses confusion-matrix-reconstructed predictions "

            f"on the shared full test set (n={len(y_true)})."

        ),

    }

    save_json(codebert_dir / "strong_baseline_comparison.json", comparison)

    save_json(codebert_dir / "tfidf_full_baseline.json", tfidf)



    print(f"Wrote {codebert_dir / 'strong_baseline_comparison.json'}")

    print(

        f"TF-IDF full Macro-F1={tfidf['test']['macro_f1']:.4f}, "

        f"CodeBERT full={codebert['test']['macro_f1']:.4f}, "

        f"paired Δmean={paired['model_a_minus_b_mean']:.4f}, "

        f"p={paired['p_value_two_sided']:.4f}"

    )





if __name__ == "__main__":

    main()


