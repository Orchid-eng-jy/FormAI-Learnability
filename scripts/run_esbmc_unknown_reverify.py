"""E1/E2: Re-run ESBMC on all FormAI-v1 UNKNOWN samples and compute subtype recall."""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

from esbmc_verify_core import ensure_esbmc_windows, run_esbmc_on_file, write_source_files
from experiment_core import load_dataset, save_json, stratified_split, train_eval_tfidf

UNK = "UNKNOWN (time out)"


def load_progress(path: Path) -> dict:
    if path.exists():
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_progress(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def distribution(progress: dict) -> List[dict]:
    counts = Counter(v["reason"] for v in progress.values())
    total = sum(counts.values())
    return [
        {"reason": k, "count": v, "ratio": v / total}
        for k, v in counts.most_common()
    ]


def recall_by_reason(
    df: pd.DataFrame,
    idx_test: pd.Index,
    y_test: pd.Series,
    y_pred: np.ndarray,
    progress: dict,
) -> List[dict]:
    rows = []
    test_df = df.loc[idx_test]
    y_pred_s = pd.Series(y_pred, index=idx_test)
    unk_mask = y_test == UNK
    for reason in sorted({v["reason"] for v in progress.values()}):
        fn_set = {fn for fn, v in progress.items() if v["reason"] == reason}
        mask = unk_mask & test_df["Filename"].isin(fn_set)
        support = int(mask.sum())
        if support == 0:
            continue
        tp = int((y_pred_s[mask] == UNK).sum())
        rows.append(
            {
                "reason": reason,
                "support_on_test": support,
                "unknown_recall": float(tp / support),
                "true_positives": tp,
            }
        )
    return rows


def render_md(dist: List[dict], recall_rows: List[dict], meta: dict) -> str:
    lines = [
        "# E1/E2：ESBMC 重验证结果",
        "",
        f"- ESBMC 版本/来源：{meta['esbmc_source']}",
        f"- 重验证样本数：**{meta['verified_count']}**",
        f"- 并行 workers：{meta['workers']}",
        f"- 总耗时：{meta['elapsed_seconds']:.0f}s",
        "",
        "## E1 UNKNOWN 内部原因分布（重验证 stderr/exit 分类）",
        "",
        "| 原因类别 | 样本数 | 占比 | 含义 |",
        "|----------|--------|------|------|",
    ]
    meanings = {
        "timeout": "验证器超时（与 FormAI UNKNOWN 语义一致）",
        "oom": "内存耗尽",
        "solver_abort": "SMT 求解器中断/失败",
        "resolved_vul": "重验证得到 VUL（原 UNKNOWN 标签可能因版本/资源差异）",
        "resolved_nvul": "重验证得到 NVUL",
        "compile_or_parse_error": "编译/解析失败",
        "nonzero_exit_other": "非零退出码，未匹配更细模式",
        "other": "其他",
    }
    for row in dist:
        lines.append(
            f"| {row['reason']} | {row['count']} | {row['ratio']:.1%} | "
            f"{meanings.get(row['reason'], '')} |"
        )
    lines.extend(
        [
            "",
            "## E2 测试集 UNKNOWN 按原因的召回率（TF-IDF+LogReg，full features）",
            "",
            f"- 测试集 UNKNOWN 总数：{meta['test_unknown_total']}",
            f"- 整体 UNKNOWN Recall：{meta['overall_unknown_recall']:.4f}",
            "",
            "| ESBMC 原因 | Test Support | UNKNOWN Recall | TP |",
            "|------------|--------------|----------------|-----|",
        ]
    )
    for row in recall_rows:
        lines.append(
            f"| {row['reason']} | {row['support_on_test']} | "
            f"{row['unknown_recall']:.4f} | {row['true_positives']} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result-dir", type=str, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--wall-timeout", type=int, default=35)
    parser.add_argument("--max-files", type=int, default=0, help="0=all UNKNOWN files")
    parser.add_argument("--split-seed", type=int, default=42)
    parser.add_argument("--skip-esbmc", action="store_true", help="Only recompute E2 from saved progress")
    args = parser.parse_args()

    result_dir = Path(args.result_dir).resolve()
    result_dir.mkdir(parents=True, exist_ok=True)
    c_dir = result_dir / "unknown_c_sources"
    progress_file = result_dir / "esbmc_progress.json"

    t0 = time.time()
    df = load_dataset(0)
    unk_df = df[df["Vulnerability type"] == UNK].copy()
    if args.max_files > 0:
        unk_df = unk_df.head(args.max_files)

    file_map = write_source_files(unk_df, c_dir)
    progress = load_progress(progress_file)

    if not args.skip_esbmc:
        esbmc_exe = ensure_esbmc_windows()
        pending = [fn for fn in file_map if fn not in progress]
        print(f"[esbmc] exe={esbmc_exe} pending={len(pending)}")

        def _one(fname: str):
            return fname, run_esbmc_on_file(esbmc_exe, file_map[fname], args.wall_timeout)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(_one, fn): fn for fn in pending}
            for i, fut in enumerate(as_completed(futures), 1):
                fname, res = fut.result()
                progress[fname] = res
                if i % 25 == 0:
                    save_progress(progress_file, progress)
                    print(f"  {i}/{len(pending)} last={fname} reason={res['reason']}")
        save_progress(progress_file, progress)

    dist = distribution(progress)
    idx_train, _, idx_test, _, _, y_test, labels = stratified_split(df, args.split_seed)
    out = train_eval_tfidf(df, idx_train, idx_test, y_test, labels, n_boot=0)
    recall_rows = recall_by_reason(df, idx_test, y_test, out["y_pred"], progress)

    meta = {
        "esbmc_source": "ESBMC v8.3 release-windows-latest.zip",
        "verified_count": len(progress),
        "workers": args.workers,
        "elapsed_seconds": time.time() - t0,
        "test_unknown_total": int((y_test == UNK).sum()),
        "overall_unknown_recall": out["test"]["per_class_recall"].get(UNK),
    }
    payload = {
        "meta": meta,
        "distribution": dist,
        "recall_by_reason_on_test": recall_rows,
        "protocol": {
            "esbmc_args": " ".join(
                ["esbmc FILE.c", "--overflow --memory-leak-check --timeout 30 --unwind 1 --multi-property --no-unwinding-assertions"]
            ),
            "note": "FormAI-v1 原协议近似；ESBMC 版本为 v8.3（公开 CSV 无子类型字段）",
        },
    }
    save_json(result_dir / "esbmc_unknown_analysis.json", payload)
    (result_dir / "E1_E2_esbmc_reverify.md").write_text(
        render_md(dist, recall_rows, meta), encoding="utf-8"
    )
    print(f"[done] verified={len(progress)} -> {result_dir / 'E1_E2_esbmc_reverify.md'}")


if __name__ == "__main__":
    main()
