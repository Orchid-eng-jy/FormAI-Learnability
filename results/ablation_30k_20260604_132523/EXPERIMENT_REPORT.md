# 实验全过程记录

生成时间: 2026-06-04 13:25:56

## 1. 实验目标
在 FormAI-v1 分类数据上完成漏洞类别三分类基线实验，给出可复现的训练、评测、分析与结论。

## 2. 数据记录
- 样本总数: 30000
- 标签集合: NOT VULNERABLE up to bound k, UNKNOWN (time out), VULNERABLE
- 类别分布: {'VULNERABLE': 24068, 'NOT VULNERABLE up to bound k': 5509, 'UNKNOWN (time out)': 423}
- 划分: train=21000 (70.00%), val=4500 (15.00%), test=4500 (15.00%)

## 3. 模型与参数
- majority_baseline: DummyClassifier(strategy='most_frequent')
- tfidf_logreg: word(1,2) + max_features=50000 + LogisticRegression(max_iter=300)
- hashing_sgd: HashingVectorizer(word 1-2gram, 2^16) + SGDClassifier(log_loss, max_iter=15)

## 4. 结果记录
- tfidf_logreg: Accuracy=0.9747, Macro-F1=0.7670, Macro-F1 95%CI=[0.7178,0.8097], Weighted-F1=0.9711, TrainTime=8.05s
- hashing_sgd: Accuracy=0.9798, Macro-F1=0.7349, Macro-F1 95%CI=[0.6906,0.7778], Weighted-F1=0.9753, TrainTime=3.52s
- majority_baseline: Accuracy=0.8022, Macro-F1=0.2968, Macro-F1 95%CI=[0.2945,0.2990], Weighted-F1=0.7142, TrainTime=0.01s

### 4.1 标签泄漏消融（同一划分，TF-IDF+LogReg）
- Clean: Accuracy=0.9747, Macro-F1=0.7670
- Leak: Accuracy=0.9827, Macro-F1=0.7971, ΔMacro-F1=0.0301

## 5. 运行环境与时长
- Python: 3.13.11 | packaged by Anaconda, Inc. | (main, Dec 10 2025, 21:21:58) [MSC v.1929 64 bit (AMD64)]
- Platform: Windows-11-10.0.26200-SP0
- Total runtime: 31.05s

## 6. 原始过程日志
- [2026-06-04T05:25:24.460834+00:00] setup | Python=3.13.11, Platform=Windows-11-10.0.26200-SP0
- [2026-06-04T05:25:24.461366+00:00] output | Writing artifacts to C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\experiments\results\ablation_30k_20260604_132523
- [2026-06-04T05:25:24.461424+00:00] load_data | Reading dataset from C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\FormAI_dataset_classification-V1\FormAI_dataset.csv
- [2026-06-04T05:25:27.412065+00:00] sample | Applying stratified sample: max_samples=30000
- [2026-06-04T05:25:27.772390+00:00] data_profile | records=30000, labels=['NOT VULNERABLE up to bound k', 'UNKNOWN (time out)', 'VULNERABLE']
- [2026-06-04T05:25:27.793472+00:00] split | {"train_size": 21000, "val_size": 4500, "test_size": 4500, "train_ratio": 0.7, "val_ratio": 0.15, "test_ratio": 0.15}
- [2026-06-04T05:25:27.793545+00:00] train_start | majority_baseline
- [2026-06-04T05:25:27.799144+00:00] eval_start | majority_baseline
- [2026-06-04T05:25:28.898123+00:00] eval_done | majority_baseline test_acc=0.8022 macro_f1=0.2968
- [2026-06-04T05:25:28.898143+00:00] train_start | tfidf_logreg
- [2026-06-04T05:25:36.950666+00:00] eval_start | tfidf_logreg
- [2026-06-04T05:25:39.833641+00:00] eval_done | tfidf_logreg test_acc=0.9747 macro_f1=0.7670
- [2026-06-04T05:25:39.833664+00:00] train_start | hashing_sgd
- [2026-06-04T05:25:43.358096+00:00] eval_start | hashing_sgd
- [2026-06-04T05:25:45.847311+00:00] eval_done | hashing_sgd test_acc=0.9798 macro_f1=0.7349
- [2026-06-04T05:25:45.851237+00:00] leakage_ablation_start | tfidf_logreg leak vs clean on same split
- [2026-06-04T05:25:46.050432+00:00] leakage_ablation_train | tfidf_logreg + VULN_TYPE field
- [2026-06-04T05:25:55.469627+00:00] leakage_ablation_done | clean_macro_f1=0.7670 leak_macro_f1=0.7971 delta=0.0301

## 7. 文件索引
- dataset_profile.json: 数据字段、样本量、标签分布
- data_split.json: 训练/验证/测试划分信息
- *_result.json: 每个模型的完整指标与混淆矩阵
- leaderboard.csv/json: 排序后的核心指标
- runtime_environment.json: 环境与整体运行时长
- run_events.json: 时间戳级过程日志