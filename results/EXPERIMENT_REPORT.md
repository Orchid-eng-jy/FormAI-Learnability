# 实验全过程记录

生成时间: 2026-06-03 12:49:27

## 1. 实验目标
在 FormAI-v1 分类数据上完成漏洞类别三分类基线实验，给出可复现的训练、评测、分析与结论。

## 2. 数据记录
- 样本总数: 90000
- 标签集合: NOT VULNERABLE up to bound k, UNKNOWN (time out), VULNERABLE
- 类别分布: {'VULNERABLE': 72205, 'NOT VULNERABLE up to bound k': 16527, 'UNKNOWN (time out)': 1268}
- 划分: train=63000 (70.00%), val=13500 (15.00%), test=13500 (15.00%)

## 3. 模型与参数
- majority_baseline: DummyClassifier(strategy='most_frequent')
- tfidf_logreg: word(1,2) + max_features=50000 + LogisticRegression(max_iter=300)
- hashing_sgd: HashingVectorizer(word 1-2gram, 2^16) + SGDClassifier(log_loss, max_iter=15)

## 4. 结果记录
- tfidf_logreg: Accuracy=0.9875, Macro-F1=0.8723, Weighted-F1=0.9862, TrainTime=25.49s
- hashing_sgd: Accuracy=0.9827, Macro-F1=0.7640, Weighted-F1=0.9789, TrainTime=17.61s
- majority_baseline: Accuracy=0.8023, Macro-F1=0.2968, Weighted-F1=0.7143, TrainTime=0.03s

## 5. 运行环境与时长
- Python: 3.13.11 | packaged by Anaconda, Inc. | (main, Dec 10 2025, 21:21:58) [MSC v.1929 64 bit (AMD64)]
- Platform: Windows-11-10.0.26200-SP0
- Total runtime: 63.03s

## 6. 原始过程日志
- [2026-06-03T04:47:51.202179+00:00] setup | Python=3.13.11, Platform=Windows-11-10.0.26200-SP0
- [2026-06-03T04:47:51.202229+00:00] load_data | Reading dataset from C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\FormAI_dataset_classification-V1\FormAI_dataset.csv
- [2026-06-03T04:47:54.154543+00:00] sample | Applying stratified sample: max_samples=90000
- [2026-06-03T04:47:55.539395+00:00] data_profile | records=90000, labels=['NOT VULNERABLE up to bound k', 'UNKNOWN (time out)', 'VULNERABLE']
- [2026-06-03T04:47:55.613365+00:00] split | {"train_size": 63000, "val_size": 13500, "test_size": 13500, "train_ratio": 0.7, "val_ratio": 0.15, "test_ratio": 0.15}
- [2026-06-03T04:47:55.613460+00:00] train_start | majority_baseline
- [2026-06-03T04:47:55.645338+00:00] eval_start | majority_baseline
- [2026-06-03T04:47:56.055559+00:00] eval_done | majority_baseline test_acc=0.8023 macro_f1=0.2968
- [2026-06-03T04:47:56.055580+00:00] train_start | tfidf_logreg
- [2026-06-03T04:48:21.541584+00:00] eval_start | tfidf_logreg
- [2026-06-03T04:48:28.950257+00:00] eval_done | tfidf_logreg test_acc=0.9875 macro_f1=0.8723
- [2026-06-03T04:48:28.950290+00:00] train_start | hashing_sgd
- [2026-06-03T04:48:46.564670+00:00] eval_start | hashing_sgd
- [2026-06-03T04:48:54.185318+00:00] eval_done | hashing_sgd test_acc=0.9827 macro_f1=0.7640

## 7. 文件索引
- dataset_profile.json: 数据字段、样本量、标签分布
- data_split.json: 训练/验证/测试划分信息
- *_result.json: 每个模型的完整指标与混淆矩阵
- leaderboard.csv/json: 排序后的核心指标
- runtime_environment.json: 环境与整体运行时长
- run_events.json: 时间戳级过程日志