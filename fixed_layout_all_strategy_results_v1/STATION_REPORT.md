# 轿厢站位完整策略比较

- 问卷共76个站位场景、378个候选位置和38个独立空间布局；
- 当前锁定测试完整留出7个几何组，共14个场景；同一几何的短/长行程版本不跨集合；
- 比较包含完整三项模型、其余六个非空消融组合、等权公式、五个学习基线和随机排序精确期望；
- 置信区间以几何组为聚类单位进行20,000次bootstrap，不把同一布局的两个问卷场景当作独立样本。

## 指标依据

站位问卷给出的是每个候选位置的分级偏好，而不是物理耗时标签。因此NDCG@3作为主指标，评价机器人给出的前三个位置及其顺序与问卷得票排序的一致性；Top-1作为直观辅助指标，只检查首选是否命中最高票位置。选择遗憾进一步度量首选位置相对最高票位置损失的得票份额，避免把票数接近的首选错误视为与明显错误同样严重；加权成对准确率检查整个候选集合的相对排序。

## 全部策略

| method                        | category          |   ndcg_at_3 |   ndcg_at_3_ci_low |   ndcg_at_3_ci_high |   top1_accuracy |   choice_regret |   weighted_pairwise_accuracy |
|:------------------------------|:------------------|------------:|-------------------:|--------------------:|----------------:|----------------:|-----------------------------:|
| Pairwise linear LTR           | Learning baseline |      0.9184 |             0.8538 |              0.9746 |          0.7857 |          0.0562 |                       0.9322 |
| Ours: three terms             | Ours              |      0.9153 |             0.8589 |              0.9665 |          0.7857 |          0.0510 |                       0.9151 |
| Equal-weight formula          | Formula reference |      0.8890 |             0.7814 |              0.9735 |          0.5714 |          0.0736 |                       0.8099 |
| Gradient boosting             | Learning baseline |      0.8786 |             0.7996 |              0.9505 |          0.5714 |          0.0649 |                       0.8754 |
| Ablation: terms 2+3           | Ablation          |      0.8756 |             0.8314 |              0.9225 |          0.6429 |          0.1046 |                       0.8084 |
| Random forest                 | Learning baseline |      0.8727 |             0.7595 |              0.9621 |          0.5714 |          0.0884 |                       0.8728 |
| Ablation: terms 1+2           | Ablation          |      0.8493 |             0.7424 |              0.9280 |          0.6429 |          0.0946 |                       0.8578 |
| Term 3 only / flow context    | Ablation          |      0.8057 |             0.7495 |              0.8601 |          0.3929 |          0.1844 |                       0.7180 |
| Term 2 only / social distance | Ablation          |      0.8048 |             0.6517 |              0.9244 |          0.5714 |          0.1155 |                       0.7205 |
| MLP                           | Learning baseline |      0.7972 |             0.6781 |              0.9108 |          0.4286 |          0.1397 |                       0.7410 |
| Ablation: terms 1+3           | Ablation          |      0.7831 |             0.6218 |              0.9173 |          0.4286 |          0.1397 |                       0.7245 |
| Ridge                         | Learning baseline |      0.7612 |             0.6072 |              0.9027 |          0.4286 |          0.1397 |                       0.7049 |
| Term 1 only / movement        | Ablation          |      0.6522 |             0.4665 |              0.8423 |          0.4286 |          0.1529 |                       0.5663 |
| Random ranking (expected)     | Reference         |      0.6203 |             0.5167 |              0.7417 |          0.2238 |          0.2495 |                       0.5000 |

## 相对Ours的配对NDCG差异

正值表示Ours的NDCG@3更高。

| method                        |   ours_minus_comparator_ndcg |   ci_low |   ci_high |
|:------------------------------|-----------------------------:|---------:|----------:|
| Pairwise linear LTR           |                      -0.0031 |  -0.0694 |    0.0601 |
| Equal-weight formula          |                       0.0263 |  -0.0275 |    0.0885 |
| Gradient boosting             |                       0.0367 |  -0.0124 |    0.0964 |
| Ablation: terms 2+3           |                       0.0397 |  -0.0415 |    0.1115 |
| Random forest                 |                       0.0425 |  -0.0116 |    0.1066 |
| Ablation: terms 1+2           |                       0.0659 |  -0.0278 |    0.1719 |
| Term 3 only / flow context    |                       0.1095 |   0.0655 |    0.1521 |
| Term 2 only / social distance |                       0.1105 |  -0.0419 |    0.2677 |
| MLP                           |                       0.1180 |   0.0455 |    0.1904 |
| Ablation: terms 1+3           |                       0.1322 |   0.0404 |    0.2412 |
| Ridge                         |                       0.1541 |   0.0493 |    0.2767 |
| Term 1 only / movement        |                       0.2630 |   0.1016 |    0.4302 |
| Random ranking (expected)     |                       0.2950 |   0.1812 |    0.4006 |

## 图

![站位全部策略](figures/cabin_preference_agreement.png)

![站位配对差异](figures/cabin_paired_effects.png)
