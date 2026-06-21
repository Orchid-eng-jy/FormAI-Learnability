# 实验全过程记录

生成时间: 2026-06-03 14:29:27

## 1. 实验目标
在 FormAI-v1 分类数据上完成漏洞类别三分类基线实验，给出可复现的训练、评测、分析与结论。

## 2. 数据记录
- 样本总数: 246549
- 标签集合: NOT VULNERABLE up to bound k, UNKNOWN (time out), VULNERABLE
- 类别分布: {'VULNERABLE': 197800, 'NOT VULNERABLE up to bound k': 45275, 'UNKNOWN (time out)': 3474}
- 划分: train=172584 (70.00%), val=36982 (15.00%), test=36983 (15.00%)

## 3. 模型与参数
- majority_baseline: DummyClassifier(strategy='most_frequent')
- tfidf_logreg: word(1,2) + max_features=50000 + LogisticRegression(max_iter=300)
- hashing_sgd: HashingVectorizer(word 1-2gram, 2^16) + SGDClassifier(log_loss, max_iter=15)

## 4. 结果记录
- tfidf_logreg: Accuracy=0.9872, Macro-F1=0.8373, Weighted-F1=0.9853, TrainTime=61.14s
- hashing_sgd: Accuracy=0.9786, Macro-F1=0.7279, Weighted-F1=0.9739, TrainTime=48.07s
- majority_baseline: Accuracy=0.8023, Macro-F1=0.2968, Weighted-F1=0.7142, TrainTime=0.06s

## 5. 运行环境与时长
- Python: 3.13.11 | packaged by Anaconda, Inc. | (main, Dec 10 2025, 21:21:58) [MSC v.1929 64 bit (AMD64)]
- Platform: Windows-11-10.0.26200-SP0
- Total runtime: 158.65s

## 6. 原始过程日志
- [2026-06-03T06:26:48.138298+00:00] setup | Python=3.13.11, Platform=Windows-11-10.0.26200-SP0
- [2026-06-03T06:26:48.138393+00:00] output | Writing artifacts to C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\experiments\results\full_20260603_142646
- [2026-06-03T06:26:48.138469+00:00] load_data | Reading dataset from C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\FormAI_dataset_classification-V1\FormAI_dataset.csv
- [2026-06-03T06:26:52.899599+00:00] data_profile | records=246549, labels=['NOT VULNERABLE up to bound k', 'UNKNOWN (time out)', 'VULNERABLE']
- [2026-06-03T06:26:53.057911+00:00] split | {"train_size": 172584, "val_size": 36982, "test_size": 36983, "train_ratio": 0.6999987832033389, "val_ratio": 0.14999858040389538, "test_ratio": 0.15000263639276573}
- [2026-06-03T06:26:53.058148+00:00] train_start | majority_baseline
- [2026-06-03T06:26:53.116238+00:00] eval_start | majority_baseline
- [2026-06-03T06:26:53.866559+00:00] eval_done | majority_baseline test_acc=0.8023 macro_f1=0.2968
- [2026-06-03T06:26:53.866658+00:00] train_start | tfidf_logreg
- [2026-06-03T06:27:55.004076+00:00] eval_start | tfidf_logreg
- [2026-06-03T06:28:19.078038+00:00] eval_done | tfidf_logreg test_acc=0.9872 macro_f1=0.8373
- [2026-06-03T06:28:19.078133+00:00] train_start | hashing_sgd
- [2026-06-03T06:29:07.150717+00:00] eval_start | hashing_sgd
- [2026-06-03T06:29:26.745706+00:00] eval_done | hashing_sgd test_acc=0.9786 macro_f1=0.7279

## 7. 文件索引
- dataset_profile.json: 数据字段、样本量、标签分布
- data_split.json: 训练/验证/测试划分信息
- *_result.json: 每个模型的完整指标与混淆矩阵
- leaderboard.csv/json: 排序后的核心指标
- runtime_environment.json: 环境与整体运行时长
- run_events.json: 时间戳级过程日志