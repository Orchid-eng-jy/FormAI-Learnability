"""Supplementary analyses E4 (Cohen's d) and E5 (confusion matrix appendix)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional

from experiment_core import cohens_d_from_paired_bootstrap, save_json


def _load_json(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def collect_paired_comparisons(suite_dir: Path) -> List[dict]:
    rows = []
    candidates = [
        (
            "TF-IDF vs Hashing (full test set)",
            suite_dir / "02_paired_significance" / "paired_significance.json",
            "paired_bootstrap",
        ),
        (
            "TF-IDF vs CodeBERT (90k test set)",
            suite_dir / "06_codebert" / "strong_baseline_comparison.json",
            "paired_bootstrap_tfidf_minus_codebert",
        ),
        (
            "TF-IDF vs CodeBERT (full test set)",
            suite_dir / "06_codebert" / "strong_baseline_comparison.json",
            "paired_bootstrap_tfidf_minus_codebert",
        ),
    ]
    seen = set()
    for label, path, key in candidates:
        data = _load_json(path)
        if not data or key not in data:
            continue
        sig = str(path)
        if sig in seen:
            continue
        seen.add(sig)
        paired = data[key]
        effect = cohens_d_from_paired_bootstrap(paired)
        rows.append(
            {
                "comparison": label,
                "source": str(path.relative_to(suite_dir.parent.parent) if suite_dir in path.parents else path),
                "mean_diff": effect["mean_diff"],
                "std_diff": effect["std_diff"],
                "ci_low": paired["ci_low"],
                "ci_high": paired["ci_high"],
                "p_value_two_sided": paired["p_value_two_sided"],
                "cohens_d": effect["cohens_d"],
                "cohens_d_magnitude": effect["cohens_d_magnitude"],
                "n_bootstrap": paired.get("n_bootstrap"),
            }
        )
    return rows


def _extract_test_metrics(data: dict) -> Optional[dict]:
    if "test" in data and "confusion_matrix" in data["test"]:
        return data["test"]
    if "confusion_matrix" in data:
        return data
    return None


def collect_confusion_sources(suite_dir: Path) -> List[dict]:
    patterns = [
        ("00_base_full", "majority_baseline_result.json", "Majority"),
        ("00_base_full", "hashing_sgd_result.json", "Hashing+SGD"),
        ("00_base_full", "tfidf_logreg_result.json", "TF-IDF+LogReg"),
        ("06_codebert", "codebert_result.json", "CodeBERT (90k)"),
        ("03_feature_ablation", "source_only.json", "TF-IDF source_only"),
        ("03_feature_ablation", "source_error.json", "TF-IDF source+error"),
        ("03_feature_ablation", "source_func.json", "TF-IDF source+func"),
        ("03_feature_ablation", "full.json", "TF-IDF full features"),
        ("04_class_weight", "default.json", "TF-IDF class_weight=default"),
        ("04_class_weight", "balanced.json", "TF-IDF class_weight=balanced"),
        ("04_class_weight", "balanced_unk_x5.0.json", "TF-IDF UNK×5"),
    ]
    rows = []
    for subdir, fname, label in patterns:
        path = suite_dir / subdir / fname
        data = _load_json(path)
        test = _extract_test_metrics(data) if data else None
        if not test:
            continue
        cm = test["confusion_matrix"]
        report = test.get("classification_report", {})
        rows.append(
            {
                "model": label,
                "file": str(path.relative_to(suite_dir.parent.parent)),
                "accuracy": test.get("accuracy"),
                "macro_f1": test.get("macro_f1"),
                "labels": cm["labels"],
                "matrix": cm["matrix"],
                "per_class_recall": {
                    k: report[k]["recall"]
                    for k in cm["labels"]
                    if k in report
                },
            }
        )
    return rows


def render_effect_size_md(rows: List[dict]) -> str:
    lines = [
        "# E4：Cohen's d 效应量（基于配对 Bootstrap 差值分布）",
        "",
        "定义：$d = \\bar{\\Delta} / s_{\\Delta}$，其中 $\\Delta$ 为配对 Bootstrap 中 Macro-F1(A)−Macro-F1(B) 的差值。",
        "",
        "| 对比 | Δmean | 95% CI | p (双侧) | Cohen's d | 效应量级 |",
        "|------|-------|--------|----------|-----------|----------|",
    ]
    for r in rows:
        lines.append(
            f"| {r['comparison']} | {r['mean_diff']:.4f} | "
            f"[{r['ci_low']:.4f}, {r['ci_high']:.4f}] | "
            f"{r['p_value_two_sided']:.4f} | {r['cohens_d']:.2f} | {r['cohens_d_magnitude']} |"
        )
    lines.extend(
        [
            "",
            "**解读**：p 值来自配对 Bootstrap；Cohen's d 补充报告差值分布的标准化幅度。",
            "注意 Macro-F1 差值本身已是 0–1 尺度，d 极大时说明差值在重采样下几乎恒定（效应稳定且大）。",
            "",
        ]
    )
    return "\n".join(lines)


def render_confusion_md(rows: List[dict]) -> str:
    lines = [
        "# E5：混淆矩阵附录",
        "",
        "行 = 真实标签，列 = 预测标签。",
        "",
    ]
    for item in rows:
        labels = item["labels"]
        matrix = item["matrix"]
        lines.append(f"## {item['model']}")
        lines.append("")
        lines.append(
            f"- Accuracy={item['accuracy']:.4f}, Macro-F1={item['macro_f1']:.4f}"
        )
        if item.get("per_class_recall"):
            unk = "UNKNOWN (time out)"
            if unk in item["per_class_recall"]:
                lines.append(f"- UNKNOWN Recall={item['per_class_recall'][unk]:.4f}")
        lines.append("")
        header = "| 真实 \\\\ 预测 | " + " | ".join(labels) + " |"
        sep = "|" + "---|" * (len(labels) + 1)
        lines.extend([header, sep])
        for i, row in enumerate(matrix):
            lines.append(f"| {labels[i]} | " + " | ".join(str(v) for v in row) + " |")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--suite-dir",
        type=str,
        default="results/ccf_b_20260604_173106",
        help="CCF-B suite result directory",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="",
        help="Defaults to <suite-dir>/07_supplementary",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    suite_dir = Path(args.suite_dir)
    if not suite_dir.is_absolute():
        suite_dir = (root / suite_dir).resolve()
    out_dir = Path(args.output_dir) if args.output_dir else suite_dir / "07_supplementary"
    if not out_dir.is_absolute():
        out_dir = (root / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    effect_rows = collect_paired_comparisons(suite_dir)
    cm_rows = collect_confusion_sources(suite_dir)

    payload = {
        "suite_dir": str(suite_dir),
        "effect_sizes": effect_rows,
        "confusion_matrices": cm_rows,
    }
    save_json(out_dir / "supplementary_analysis.json", payload)
    (out_dir / "E4_effect_sizes.md").write_text(render_effect_size_md(effect_rows), encoding="utf-8")
    (out_dir / "E5_confusion_appendix.md").write_text(render_confusion_md(cm_rows), encoding="utf-8")

    print(f"[E4] effect sizes: {len(effect_rows)} comparisons -> {out_dir / 'E4_effect_sizes.md'}")
    print(f"[E5] confusion matrices: {len(cm_rows)} models -> {out_dir / 'E5_confusion_appendix.md'}")


if __name__ == "__main__":
    main()
