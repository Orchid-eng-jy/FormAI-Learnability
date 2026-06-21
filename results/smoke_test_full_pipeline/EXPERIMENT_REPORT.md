# 实验全过程记录

生成时间: 2026-06-03 13:24:59

## 1. 实验目标
在 FormAI-v1 分类数据上完成漏洞类别三分类基线实验，给出可复现的训练、评测、分析与结论。

## 2. 数据记录
- 样本总数: 5000
- 标签集合: NOT VULNERABLE up to bound k, UNKNOWN (time out), VULNERABLE
- 类别分布: {'VULNERABLE': 4011, 'NOT VULNERABLE up to bound k': 918, 'UNKNOWN (time out)': 71}
- 划分: train=3500 (70.00%), val=750 (15.00%), test=750 (15.00%)

## 3. 模型与参数
- majority_baseline: DummyClassifier(strategy='most_frequent')
- tfidf_logreg: word(1,2) + max_features=50000 + LogisticRegression(max_iter=300)
- hashing_sgd: HashingVectorizer(word 1-2gram, 2^16) + SGDClassifier(log_loss, max_iter=15)

## 4. 结果记录
- hashing_sgd: Accuracy=0.9667, Macro-F1=0.7393, Weighted-F1=0.9622, TrainTime=0.83s
- tfidf_logreg: Accuracy=0.9267, Macro-F1=0.5899, Weighted-F1=0.9159, TrainTime=1.90s
- majority_baseline: Accuracy=0.8013, Macro-F1=0.2966, Weighted-F1=0.7130, TrainTime=0.00s

## 5. 运行环境与时长
- Python: 3.13.11 | packaged by Anaconda, Inc. | (main, Dec 10 2025, 21:21:58) [MSC v.1929 64 bit (AMD64)]
- Platform: Windows-11-10.0.26200-SP0
- Total runtime: 6.88s

## 6. 原始过程日志
- [2026-06-03T05:24:52.088311+00:00] setup | Python=3.13.11, Platform=Windows-11-10.0.26200-SP0
- [2026-06-03T05:24:52.088345+00:00] output | Writing artifacts to C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\experiments\results\smoke_test_full_pipeline
- [2026-06-03T05:24:52.088379+00:00] load_data | Reading dataset from C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\FormAI_dataset_classification-V1\FormAI_dataset.csv
- [2026-06-03T05:24:55.010025+00:00] sample | Applying stratified sample: max_samples=5000
- [2026-06-03T05:24:55.227428+00:00] data_profile | records=5000, labels=['NOT VULNERABLE up to bound k', 'UNKNOWN (time out)', 'VULNERABLE']
- [2026-06-03T05:24:55.235101+00:00] split | {"train_size": 3500, "val_size": 750, "test_size": 750, "train_ratio": 0.7, "val_ratio": 0.15, "test_ratio": 0.15}
- [2026-06-03T05:24:55.235223+00:00] train_start | majority_baseline
- [2026-06-03T05:24:55.236383+00:00] eval_start | majority_baseline
- [2026-06-03T05:24:55.261759+00:00] eval_done | majority_baseline test_acc=0.8013 macro_f1=0.2966
- [2026-06-03T05:24:55.261772+00:00] train_start | tfidf_logreg
- [2026-06-03T05:24:57.160352+00:00] eval_start | tfidf_logreg
- [2026-06-03T05:24:57.622429+00:00] eval_done | tfidf_logreg test_acc=0.9267 macro_f1=0.5899
- [2026-06-03T05:24:57.622445+00:00] train_start | hashing_sgd
- [2026-06-03T05:24:58.447631+00:00] eval_start | hashing_sgd
- [2026-06-03T05:24:58.923444+00:00] eval_done | hashing_sgd test_acc=0.9667 macro_f1=0.7393

## 7. 文件索引
- dataset_profile.json: 数据字段、样本量、标签分布
- data_split.json: 训练/验证/测试划分信息
- *_result.json: 每个模型的完整指标与混淆矩阵
- leaderboard.csv/json: 排序后的核心指标
- runtime_environment.json: 环境与整体运行时长
- run_events.json: 时间戳级过程日志