# E1/E2：ESBMC 重验证结果

- ESBMC 版本/来源：ESBMC v8.3 release-windows-latest.zip
- 重验证样本数：**3474**
- 并行 workers：4
- 总耗时：94s

## E1 UNKNOWN 内部原因分布（重验证 stderr/exit 分类）

| 原因类别 | 样本数 | 占比 | 含义 |
|----------|--------|------|------|
| timeout | 3474 | 100.0% | 验证器超时（与 FormAI UNKNOWN 语义一致） |

## E2 测试集 UNKNOWN 按原因的召回率（TF-IDF+LogReg，full features）

- 测试集 UNKNOWN 总数：521
- 整体 UNKNOWN Recall：0.3800

| ESBMC 原因 | Test Support | UNKNOWN Recall | TP |
|------------|--------------|----------------|-----|
| timeout | 521 | 0.3800 | 198 |
