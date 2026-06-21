# 实验全过程记录

生成时间: 2026-06-04 13:32:49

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
- tfidf_logreg: Accuracy=0.9872, Macro-F1=0.8373, Macro-F1 95%CI=[0.8222,0.8509], Weighted-F1=0.9853, TrainTime=74.81s
- hashing_sgd: Accuracy=0.9786, Macro-F1=0.7279, Macro-F1 95%CI=[0.7128,0.7427], Weighted-F1=0.9739, TrainTime=48.66s
- majority_baseline: Accuracy=0.8023, Macro-F1=0.2968, Macro-F1 95%CI=[0.2959,0.2976], Weighted-F1=0.7142, TrainTime=0.06s

### 4.1 标签泄漏消融（同一划分，TF-IDF+LogReg）
- Clean: Accuracy=0.9872, Macro-F1=0.8373
- Leak: Accuracy=0.9932, Macro-F1=0.9323, ΔMacro-F1=0.0950

## 5. 运行环境与时长
- Python: 3.13.11 | packaged by Anaconda, Inc. | (main, Dec 10 2025, 21:21:58) [MSC v.1929 64 bit (AMD64)]
- Platform: Windows-11-10.0.26200-SP0
- Total runtime: 280.66s

## 6. 原始过程日志
- [2026-06-04T05:28:07.555372+00:00] setup | Python=3.13.11, Platform=Windows-11-10.0.26200-SP0
- [2026-06-04T05:28:07.555464+00:00] output | Writing artifacts to C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\experiments\results\full_20260604_132805
- [2026-06-04T05:28:07.555570+00:00] load_data | Reading dataset from C:\Users\Orchid\Desktop\InnovationProject\CLI-Agent\FormAI-dataset-main\FormAI_dataset_classification-V1\FormAI_dataset.csv
- [2026-06-04T05:28:12.646300+00:00] data_profile | records=246549, labels=['NOT VULNERABLE up to bound k', 'UNKNOWN (time out)', 'VULNERABLE']
- [2026-06-04T05:28:12.797192+00:00] split | {"train_size": 172584, "val_size": 36982, "test_size": 36983, "train_ratio": 0.6999987832033389, "val_ratio": 0.14999858040389538, "test_ratio": 0.15000263639276573}
- [2026-06-04T05:28:12.797392+00:00] train_start | majority_baseline
- [2026-06-04T05:28:12.853685+00:00] eval_start | majority_baseline
- [2026-06-04T05:28:16.565080+00:00] eval_done | majority_baseline test_acc=0.8023 macro_f1=0.2968
- [2026-06-04T05:28:16.565183+00:00] train_start | tfidf_logreg
- [2026-06-04T05:29:31.376634+00:00] eval_start | tfidf_logreg
- [2026-06-04T05:29:59.986969+00:00] eval_done | tfidf_logreg test_acc=0.9872 macro_f1=0.8373
- [2026-06-04T05:29:59.987077+00:00] train_start | hashing_sgd
- [2026-06-04T05:30:48.642702+00:00] eval_start | hashing_sgd
- [2026-06-04T05:31:13.909860+00:00] eval_done | hashing_sgd test_acc=0.9786 macro_f1=0.7279
- [2026-06-04T05:31:13.915971+00:00] leakage_ablation_start | tfidf_logreg leak vs clean on same split
- [2026-06-04T05:31:16.313676+00:00] leakage_ablation_train | tfidf_logreg + VULN_TYPE field
- [2026-06-04T05:32:48.168491+00:00] leakage_ablation_done | clean_macro_f1=0.8373 leak_macro_f1=0.9323 delta=0.0950

## 7. 文件索引
- dataset_profile.json: 数据字段、样本量、标签分布
- data_split.json: 训练/验证/测试划分信息
- *_result.json: 每个模型的完整指标与混淆矩阵
- leaderboard.csv/json: 排序后的核心指标
- runtime_environment.json: 环境与整体运行时长
- run_events.json: 时间戳级过程日志