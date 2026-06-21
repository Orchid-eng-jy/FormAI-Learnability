"""E1/E2: UNKNOWN internal reason audit and proxy subtype recall analysis."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from experiment_core import load_dataset, save_json, stratified_split, train_eval_tfidf

UNK_LABEL = "UNKNOWN (time out)"

# ESBMC exit / stderr patterns for future re-verification (E1 full solution)
ESBMC_REASON_PATTERNS = {
    "timeout": re.compile(r"timeout|timed out|time.?out", re.I),
    "oom": re.compile(r"out of memory|OOM|memory exhausted|cannot allocate", re.I),
    "solver_abort": re.compile(r"solver.*abort|SAT solver|interrupted|giving up", re.I),
    "other_unknown": re.compile(r".*", re.I),
}


def audit_unknown_fields(df: pd.DataFrame) -> dict:
    unk = df[df["Vulnerability type"] == UNK_LABEL]
    err_na = int(unk["Error type"].isna().sum())
    return {
        "unknown_total": int(len(unk)),
        "error_type_na": err_na,
        "error_type_na_ratio": float(err_na / max(len(unk), 1)),
        "unique_error_types": int(unk["Error type"].nunique(dropna=False)),
        "data_limitation": (
            "FormAI-v1 classification CSV 中 UNKNOWN 样本的 Error type 字段全部为缺失值，"
            "无法直接从现有标注字段统计 Timeout/OOM/Solver abort 子类型分布。"
            "完整 E1 需对 UNKNOWN 对应 .c 文件重新运行 ESBMC 并解析 stderr/exit code。"
        ),
        "esbmc_reverification_hint": (
            "esbmc FILE.c --overflow --memory-leak-check --timeout 30 --unwind 1 "
            "--multi-property --no-unwinding-assertions"
        ),
    }


def proxy_subtype_by_code_length(df: pd.DataFrame, n_bins: int = 3) -> pd.Series:
    """Proxy subtypes when verifier reason is unavailable: code length tertiles."""
    lengths = df["Source code"].fillna("").str.len()
    unk_mask = df["Vulnerability type"] == UNK_LABEL
    unk_lengths = lengths[unk_mask]
    if len(unk_lengths) == 0:
        return pd.Series(dtype=str)
    quantiles = np.quantile(unk_lengths, np.linspace(0, 1, n_bins + 1))
    quantiles = np.unique(quantiles)
    if len(quantiles) <= 2:
        labels = ["short_code_proxy"]
        return pd.Series(labels[0], index=unk_lengths.index)

    bin_labels = []
    for i in range(len(quantiles) - 1):
        lo, hi = quantiles[i], quantiles[i + 1]
        if i == len(quantiles) - 2:
            name = f"code_len_Q{i + 1}_proxy[{int(lo)},{int(hi)}]"
        else:
            name = f"code_len_Q{i + 1}_proxy[{int(lo)},{int(hi)})"
        bin_labels.append(name)

    out = pd.Series(index=unk_lengths.index, dtype=str)
    for i in range(len(quantiles) - 1):
        lo, hi = quantiles[i], quantiles[i + 1]
        if i == len(quantiles) - 2:
            mask = (unk_lengths >= lo) & (unk_lengths <= hi)
        else:
            mask = (unk_lengths >= lo) & (unk_lengths < hi)
        out.loc[mask.index[mask]] = bin_labels[i]
    return out


def recall_by_subtype(
    y_true: pd.Series,
    y_pred: np.ndarray,
    subtypes: pd.Series,
    target_label: str = UNK_LABEL,
) -> List[dict]:
    rows = []
    aligned = subtypes.reindex(y_true.index)
    for subtype in sorted(aligned.dropna().unique()):
        mask = (y_true == target_label) & (aligned == subtype)
        support = int(mask.sum())
        if support == 0:
            continue
        tp = int(((y_pred == target_label) & mask).sum())
        rows.append(
            {
                "subtype": subtype,
                "subtype_kind": "proxy_code_length",
                "support": support,
                "recall": float(tp / support),
                "true_positives": tp,
            }
        )
    return rows


def distribution_table(subtypes: pd.Series) -> List[dict]:
    counts = subtypes.value_counts()
    total = int(counts.sum())
    return [
        {
            "subtype": str(k),
            "count": int(v),
            "ratio": float(v / total),
            "subtype_kind": "proxy_code_length",
        }
        for k, v in counts.items()
    ]


def render_md(audit: dict, dist: List[dict], recall_rows: List[dict], model: str) -> str:
    lines = [
        "# E1/E2：UNKNOWN 子类型分析",
        "",
        "## E1 数据可用性审计",
        "",
        f"- UNKNOWN 样本总数：**{audit['unknown_total']}**",
        f"- Error type 缺失：**{audit['error_type_na']}** ({audit['error_type_na_ratio']:.1%})",
        f"- 唯一 Error type 数：**{audit['unique_error_types']}**",
        "",
        f"**结论**：{audit['data_limitation']}",
        "",
        "### 建议的完整 E1 方案（需额外算力）",
        "",
        "1. 从 `Filename` 列提取 UNKNOWN 对应 `.c` 文件；",
        "2. 按 FormAI 原协议运行 ESBMC；",
        "3. 用 stderr/exit code 匹配以下模式并统计：",
        "",
        "| 子类型 | 匹配关键词 |",
        "|--------|------------|",
        "| Timeout | timeout, timed out |",
        "| OOM | out of memory, cannot allocate |",
        "| Solver abort | solver abort, interrupted |",
        "",
        f"命令示例：`{audit['esbmc_reverification_hint']}`",
        "",
        "## E1 代理分布（源码长度分位，**非** Timeout/OOM 真子类型）",
        "",
        "| 代理子类型 | 样本数 | 占比 |",
        "|------------|--------|------|",
    ]
    for row in dist:
        lines.append(f"| {row['subtype']} | {row['count']} | {row['ratio']:.1%} |")
    lines.extend(
        [
            "",
            f"## E2 按代理子类型的 UNKNOWN 召回率（模型：{model}）",
            "",
            "| 代理子类型 | Support | Recall | TP |",
            "|------------|---------|--------|-----|",
        ]
    )
    for row in recall_rows:
        lines.append(
            f"| {row['subtype']} | {row['support']} | {row['recall']:.4f} | {row['true_positives']} |"
        )
    lines.extend(
        [
            "",
            "**注意**：上表为探索性代理分析；正式 E2 应在 E1 获得真实 Timeout/OOM/Solver abort 标签后重跑。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--max-samples", type=int, default=0)
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--n-bins", type=int, default=3)
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    result_dir.mkdir(parents=True, exist_ok=True)

    df = load_dataset(args.max_samples)
    audit = audit_unknown_fields(df)
    subtypes_full = proxy_subtype_by_code_length(df, n_bins=args.n_bins)
    dist = distribution_table(subtypes_full)

    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)
    out = train_eval_tfidf(df, idx_train, idx_test, y_test, labels, n_boot=0)
    y_pred = out["y_pred"]

    test_df = df.loc[idx_test]
    test_subtypes = subtypes_full.reindex(test_df.index)
    recall_rows = recall_by_subtype(y_test, y_pred, test_subtypes)

    payload = {
        "experiment": "unknown_subtype_analysis",
        "audit": audit,
        "proxy_distribution_full_dataset": dist,
        "proxy_recall_on_test_set": recall_rows,
        "model": "tfidf_logreg_full_features",
        "split_seed": args.split_seed,
        "max_samples": args.max_samples,
        "overall_unknown_recall": out["test"]["per_class_recall"].get(UNK_LABEL),
        "esbmc_reason_patterns": list(ESBMC_REASON_PATTERNS.keys()),
    }
    save_json(result_dir / "unknown_analysis.json", payload)
    md = render_md(audit, dist, recall_rows, "TF-IDF+LogReg (full features)")
    (result_dir / "E1_E2_unknown_analysis.md").write_text(md, encoding="utf-8")

    print(f"[E1] UNKNOWN={audit['unknown_total']}, Error type NA={audit['error_type_na_ratio']:.1%}")
    print(f"[E2] proxy subtypes on test: {len(recall_rows)} bins -> {result_dir / 'E1_E2_unknown_analysis.md'}")


if __name__ == "__main__":
    main()
