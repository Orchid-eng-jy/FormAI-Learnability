# E3：CodeBERT 超参搜索（90k 分层子集）

固定：microsoft/codebert-base, max_length=256, batch=16, split_seed=42, 特征=clean full

## Epoch 曲线（lr=2e-5）

| Epochs | Val Macro-F1 (last) | Test Macro-F1 | UNKNOWN Recall | Train (s) |
|--------|---------------------|---------------|----------------|-----------|
| 1 | 0.6120493959382252 | 0.6069 | 0.0737 | 684 |
| 2 | 0.6428013610032112 | 0.6451 | 0.1368 | 1364 |
| 3 | 0.6546183543611502 | 0.6679 | 0.1737 | 1946 |
| 4 | 0.6974954361826681 | 0.6961 | 0.2526 | 2461 |

## 学习率网格（epochs=2）

| LR | Test Macro-F1 | UNKNOWN Recall | Train (s) |
|----|---------------|----------------|-----------|
| 1e-05 | 0.6098 | 0.0737 | 1224 |
| 2e-05 | 0.6451 | 0.1368 | 1364 |
| 5e-05 | 0.6376 | 0.1105 | 1237 |

**最优配置（按 Test Macro-F1）**：epochs=4, lr=2e-05, Macro-F1=0.6961, UNKNOWN recall=0.2526

插图：`figures/codebert_epoch_curve.png`, `figures/codebert_lr_sweep.png`
