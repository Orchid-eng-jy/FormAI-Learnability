"""E3: CodeBERT epoch / learning-rate tuning grid on 90k stratified subset."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def run_one(
    python: str,
    result_dir: Path,
    epochs: int,
    lr: float,
    fp16: bool,
) -> dict:
    result_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        python,
        str(SCRIPTS / "run_codebert_baseline.py"),
        "--result-dir",
        str(result_dir),
        "--max-samples",
        "90000",
        "--epochs",
        str(epochs),
        "--lr",
        str(lr),
        "--batch-size",
        "16",
        "--save-epoch-history",
    ]
    if fp16:
        cmd.append("--fp16")
    print(f"[grid] {' '.join(cmd)}")
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(ROOT))
    if proc.returncode != 0:
        raise RuntimeError(f"CodeBERT run failed: {result_dir}")
    out_path = result_dir / "codebert_result.json"
    with out_path.open(encoding="utf-8") as f:
        data = json.load(f)
    data["grid_elapsed_seconds"] = time.time() - t0
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def summarize(rows: list) -> None:
    fig_dir = ROOT / "results" / "codebert_tuning_latest" / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    epoch_rows = sorted(
        [r for r in rows if r.get("grid_tag") == "epoch_sweep"],
        key=lambda x: x["epochs"],
    )
    lr_rows = sorted(
        [r for r in rows if r.get("grid_tag") == "lr_sweep"],
        key=lambda x: x["lr"],
    )

    if epoch_rows:
        fig, ax = plt.subplots(figsize=(6, 4))
        xs = [r["epochs"] for r in epoch_rows]
        ax.plot(xs, [r["test"]["macro_f1"] for r in epoch_rows], "o-", label="Test Macro-F1")
        ax.plot(xs, [r["test"]["per_class_recall"]["UNKNOWN (time out)"] for r in epoch_rows], "s--", label="UNKNOWN Recall")
        if epoch_rows[0].get("epoch_history"):
            ax.plot(xs, [h["val_macro_f1"] for h in [r["epoch_history"][-1] if r.get("epoch_history") else {} for r in epoch_rows]], "^:", alpha=0.5)
        ax.set_xlabel("Epochs")
        ax.set_ylabel("Score")
        ax.set_title("CodeBERT epoch sweep (lr=2e-5, 90k)")
        ax.legend()
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(fig_dir / "codebert_epoch_curve.png", dpi=150)
        plt.close(fig)

    if lr_rows:
        fig, ax = plt.subplots(figsize=(6, 4))
        labels = [f"{r['lr']:.0e}" for r in lr_rows]
        ax.bar(labels, [r["test"]["macro_f1"] for r in lr_rows])
        ax.set_xlabel("Learning rate")
        ax.set_ylabel("Test Macro-F1")
        ax.set_title("CodeBERT LR sweep (epochs=2, 90k)")
        fig.tight_layout()
        fig.savefig(fig_dir / "codebert_lr_sweep.png", dpi=150)
        plt.close(fig)


def render_md(rows: list, out_dir: Path) -> str:
    epoch_rows = [r for r in rows if r.get("grid_tag") == "epoch_sweep"]
    lr_rows = [r for r in rows if r.get("grid_tag") == "lr_sweep"]
    lines = [
        "# E3：CodeBERT 超参搜索（90k 分层子集）",
        "",
        "固定：microsoft/codebert-base, max_length=256, batch=16, split_seed=42, 特征=clean full",
        "",
        "## Epoch 曲线（lr=2e-5）",
        "",
        "| Epochs | Val Macro-F1 (last) | Test Macro-F1 | UNKNOWN Recall | Train (s) |",
        "|--------|---------------------|---------------|----------------|-----------|",
    ]
    for r in sorted(epoch_rows, key=lambda x: x["epochs"]):
        val_f1 = r["epoch_history"][-1]["val_macro_f1"] if r.get("epoch_history") else "—"
        lines.append(
            f"| {r['epochs']} | {val_f1} | {r['test']['macro_f1']:.4f} | "
            f"{r['test']['per_class_recall']['UNKNOWN (time out)']:.4f} | {r['train_seconds']:.0f} |"
        )
    lines.extend(["", "## 学习率网格（epochs=2）", "", "| LR | Test Macro-F1 | UNKNOWN Recall | Train (s) |", "|----|---------------|----------------|-----------|"])
    for r in sorted(lr_rows, key=lambda x: x["lr"]):
        lines.append(
            f"| {r['lr']:.0e} | {r['test']['macro_f1']:.4f} | "
            f"{r['test']['per_class_recall']['UNKNOWN (time out)']:.4f} | {r['train_seconds']:.0f} |"
        )
    best = max(rows, key=lambda x: x["test"]["macro_f1"])
    lines.extend(
        [
            "",
            f"**最优配置（按 Test Macro-F1）**：epochs={best['epochs']}, lr={best['lr']:.0e}, "
            f"Macro-F1={best['test']['macro_f1']:.4f}, UNKNOWN recall={best['test']['per_class_recall']['UNKNOWN (time out)']:.4f}",
            "",
            "插图：`figures/codebert_epoch_curve.png`, `figures/codebert_lr_sweep.png`",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=str, default="results/codebert_tuning_latest")
    parser.add_argument("--python", type=str, default=sys.executable)
    parser.add_argument("--fp16", action="store_true", default=True)
    parser.add_argument("--skip-epoch-sweep", action="store_true")
    parser.add_argument("--skip-lr-sweep", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    if not out_dir.is_absolute():
        out_dir = (ROOT / out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    if not args.skip_epoch_sweep:
        for ep in (1, 2, 3, 4):
            run_dir = out_dir / f"epoch_{ep}"
            data = run_one(args.python, run_dir, epochs=ep, lr=2e-5, fp16=args.fp16)
            data["grid_tag"] = "epoch_sweep"
            data["lr"] = 2e-5
            rows.append(data)

    if not args.skip_lr_sweep:
        for lr in (1e-5, 5e-5):
            run_dir = out_dir / f"lr_{lr:.0e}".replace("-0", "-")
            data = run_one(args.python, run_dir, epochs=2, lr=lr, fp16=args.fp16)
            data["grid_tag"] = "lr_sweep"
            rows.append(data)
        # include epoch_2 from sweep if present
        ep2 = out_dir / "epoch_2" / "codebert_result.json"
        if ep2.exists():
            with ep2.open(encoding="utf-8") as f:
                d = json.load(f)
            d["grid_tag"] = "lr_sweep"
            if not any(r.get("grid_tag") == "lr_sweep" and r.get("lr") == 2e-5 for r in rows):
                rows.append(d)

    summary_path = out_dir / "codebert_tuning_summary.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump({"runs": rows}, f, ensure_ascii=False, indent=2)
    md = render_md(rows, out_dir)
    (out_dir / "E3_codebert_tuning.md").write_text(md, encoding="utf-8")
    summarize(rows)
    print(f"[E3] {len(rows)} runs -> {out_dir / 'E3_codebert_tuning.md'}")


if __name__ == "__main__":
    main()
