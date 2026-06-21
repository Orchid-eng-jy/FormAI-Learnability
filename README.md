# FormAI-Learnability
本仓库研究 AI 生成 C 代码在 FormAI-v1 数据集上的三类 FV 标签——`VULNERABLE`、`NOT VULNERABLE up to bound k`、`UNKNOWN (time out)`——能否在**无标签泄漏**协议下，仅依据源码及静态元信息被机器学习模型稳定预测。

## 主要结论


| 指标                | TF-IDF + Logistic Regression（全量 246,549 条） |
| ----------------- | ------------------------------------------ |
| Macro-F1          | 0.8373（Bootstrap 95% CI: [0.8222, 0.8509]） |
| Accuracy          | 0.9872                                     |
| VULNERABLE F1     | 0.9955                                     |
| NOT VULNERABLE F1 | 0.9748                                     |
| UNKNOWN F1        | 0.5417（召回 0.3800，存在稳定识别缺口）                 |


完整实验套件还包含：特征消融、标签泄漏分析、多随机种子稳定性、类别权重敏感性、训练规模曲线、CodeBERT 基线、ESBMC 重验证等。

## 目录结构

```
FormAI-Learnability/
├── README.md                 # 本文件
├── LICENSE                   # MIT License（FormAI 数据集）
├── requirements.txt          # Python 依赖
├── CITATION.bib              # 引用信息
├── data/                     # 实验输入数据
│   ├── FormAI_dataset.csv              # 主数据集（246,549 条，含源码）
│   └── FormAI_dataset_human_readable-V1.csv  # 人类可读摘要版
├── scripts/              # 实验与报告脚本
├── results/              # 全部实验原始输出（JSON/CSV/MD/C 源码）
├── tools/                # ESBMC 工具说明与许可证
```

> **说明**：本发布包**不包含**论文图表（PNG 等）。如需重新生成，可运行 `scripts/generate_paper_figures.py`（需安装 matplotlib / seaborn）。

## 环境要求

- Python ≥ 3.10
- 内存 ≥ 16 GB（全量实验）
- 可选 GPU：CodeBERT 微调（`torch` + `transformers`）

## 快速开始

```bash
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 运行全量基线实验（约 150-180 分钟）
python scripts/run_experiment.py \
  --max-samples 0 \
  --result-dir results/my_run \
  --bootstrap 1000 \
  --leakage-ablation
```

## 数据集

实验使用 FormAI-v1 分类 CSV（`data/FormAI_dataset.csv`），字段包括：


| 字段                   | 说明         |
| -------------------- | ---------- |
| `Filename`           | C 源文件名     |
| `Vulnerability type` | FV 标签（三分类） |
| `Source code`        | 完整 C 源码    |
| `Function name`      | 漏洞所在函数     |
| `Line`               | 漏洞行号       |
| `Error type`         | ESBMC 错误类型 |


原始 FormAI 数据集及 C 源文件压缩包见：[FormAI-Dataset/FormAI-dataset](https://github.com/FormAI-Dataset/FormAI-dataset)

## 实验结果索引


| 目录                                         | 内容                    |
| -------------------------------------------- | ----------------------- |
| `results/full_20260604_132805/`              | 全量 246k 基线实验      |
| `results/ccf_b_20260604_173106/`             | CCF-B 完整实验套件      |
| `results/ablation_30k_20260604_132523/`      | 30k 消融实验            |
| `results/codebert_tuning_20260619/`          | CodeBERT 超参网格       |
| `results/esbmc_unknown_reverify/`            | UNKNOWN 类 ESBMC 重验证 |
| `results/class_weight_sensitivity_20260619/` | 类别权重敏感性          |
|                                              |                         |


每个结果目录均含 `*_result.json`（完整指标与混淆矩阵）、`leaderboard.csv/json`、`runtime_environment.json`、`run_events.json` 等。

## 复现注意事项

1. **无泄漏协议**：默认特征不包含 `Vulnerability type` 字段；泄漏消融实验单独报告虚高幅度。
2. **分层划分**：train/val/test = 70%/15%/15%，`random_state=42`。
3. **主指标**：Macro-F1（三分类均衡评估）；辅以 per-class F1、Bootstrap CI、配对显著性检验。
4. **`--max-samples 0`** 表示全量模式；大于 0 为分层采样子集。

## 引用

如使用本仓库代码或实验结果，请引用 FormAI 数据集及本研究：

```bibtex
@inproceedings{10.1145/3617555.3617874,
  author    = {Tihanyi, Norbert and Bisztray, Tam{\'a}s and Jain, Ridhi and
               Ferrag, Mohamed Amine and Cordeiro, Lucas C. and Mavroeidis, Vasileios},
  title     = {The {FormAI} Dataset: Generative {AI} in Software Security through
               the Lens of Formal Verification},
  booktitle = {PROMISE 2023},
  year      = {2023},
  doi       = {10.1145/3617555.3617874}
}
```

详见 `CITATION.bib`。

## 许可证

- 代码与实验脚本：MIT License（见 `LICENSE`）
- FormAI 数据集：遵循 [FormAI-Dataset](https://github.com/FormAI-Dataset/FormAI-dataset) 原始许可

## 免责声明

FormAI 数据集中的 C 程序可能连接网络、扫描本地网络或删除文件。**运行编译后的二进制文件前请务必审查源码。** 本仓库仅用于学术研究与安全分析。

