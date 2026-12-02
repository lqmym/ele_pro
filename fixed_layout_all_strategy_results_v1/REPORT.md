# 固定部署布局完整策略比较

- 仅使用3部电梯、2.5 m门中心距的150个物理场景；
- 每次120场训练、30场留出测试，共10次分层重复；
- 所有方法使用完全相同的测试场景和反事实候选结果；
- 不包含任何不同电梯数量或不同门距的泛化测试结果；
- Ridge、梯度提升、MLP和成对LTR使用全部18个单帧可观察/派生特征；其超参数在本次锁定测试前由既有开发实验确定。

## 指标依据

排队选梯会产生一个可完整执行的物理过程，因此主指标使用机器人释放至抵达目标楼层的总耗时，直接覆盖走向电梯、候梯、逐人登梯、容量拒载和乘梯过程。候梯阶段社交暴露作为次级人机交互指标，用于反映只比较耗时可能忽略的拥挤接触。全知单步下界只用于计算仍可缩短的耗时差距，不是现实可部署策略。十次重复的比较均在相同测试场景内配对后再构造95%置信区间。

## 全部策略

| method                               | category                |   mean_total_trip_time |   trip_time_ci_low |   trip_time_ci_high |   mean_social_exposure |
|:-------------------------------------|:------------------------|-----------------------:|-------------------:|--------------------:|-----------------------:|
| Full-information oracle              | Reference               |                64.0817 |            60.4322 |             67.7312 |                 3.8182 |
| Ablation: terms 1+3                  | Ablation                |                76.8475 |            69.3153 |             84.3797 |                 4.9459 |
| Random forest: all observables       | Learning baseline       |                76.9117 |            70.2344 |             83.5889 |                 4.9549 |
| Ours: three terms                    | Ours                    |                76.9133 |            69.4737 |             84.3529 |                 4.7407 |
| Random forest: three terms           | Learning baseline       |                77.2233 |            70.3948 |             84.0519 |                 5.0077 |
| Gradient boosting: all observables   | Learning baseline       |                77.3308 |            71.0873 |             83.5743 |                 5.0960 |
| Ridge: all observables               | Learning baseline       |                78.1492 |            70.2440 |             86.0543 |                 4.9612 |
| MLP: all observables                 | Learning baseline       |                78.4933 |            71.0447 |             85.9419 |                 4.9976 |
| Ablation: terms 2+3                  | Ablation                |                79.6533 |            72.0413 |             87.2653 |                 4.8838 |
| Pairwise linear LTR: all observables | Learning baseline       |                82.2867 |            76.7884 |             87.7849 |                 5.8880 |
| Term 3 only / min. context cost      | Single-term / heuristic |                82.8042 |            75.2676 |             90.3407 |                 5.8809 |
| Minimax of three terms               | Single-term / heuristic |                96.3425 |            89.6347 |            103.0503 |                 8.2726 |
| Ablation: terms 1+2                  | Ablation                |               100.1775 |            95.2243 |            105.1307 |                 7.7285 |
| Term 1 only / nearest door           | Single-term / heuristic |               102.0400 |            98.0569 |            106.0231 |                 8.9963 |
| Term 2 only / shortest queue         | Single-term / heuristic |               102.0417 |            96.1265 |            107.9568 |                 7.0220 |
| Random choice (50-seed mean)         | Reference               |               102.2906 |            98.8204 |            105.7608 |                 9.2436 |
| Nearest car floor                    | Single-term / heuristic |               107.3183 |           101.6272 |            113.0095 |                 9.7836 |

## 相对Ours的配对差异

正值表示Ours更快。

| method                               |   comparator_minus_ours |   ci_low |   ci_high |
|:-------------------------------------|------------------------:|---------:|----------:|
| Full-information oracle              |                -12.8317 | -17.1445 |   -8.5188 |
| Ablation: terms 1+3                  |                 -0.0658 |  -2.0002 |    1.8685 |
| Random forest: all observables       |                 -0.0017 |  -3.4528 |    3.4494 |
| Ours: three terms                    |                  0.0000 |   0.0000 |    0.0000 |
| Random forest: three terms           |                  0.3100 |  -2.2054 |    2.8254 |
| Gradient boosting: all observables   |                  0.4175 |  -3.7425 |    4.5775 |
| Ridge: all observables               |                  1.2358 |  -0.8310 |    3.3026 |
| MLP: all observables                 |                  1.5800 |  -1.5725 |    4.7325 |
| Ablation: terms 2+3                  |                  2.7400 |  -0.2172 |    5.6972 |
| Pairwise linear LTR: all observables |                  5.3733 |   1.0095 |    9.7371 |
| Term 3 only / min. context cost      |                  5.8908 |   3.2736 |    8.5081 |
| Minimax of three terms               |                 19.4292 |  14.4882 |   24.3701 |
| Ablation: terms 1+2                  |                 23.2642 |  17.5662 |   28.9621 |
| Term 1 only / nearest door           |                 25.1267 |  20.1800 |   30.0733 |
| Term 2 only / shortest queue         |                 25.1283 |  20.5432 |   29.7135 |
| Random choice (50-seed mean)         |                 25.3772 |  20.6692 |   30.0853 |
| Nearest car floor                    |                 30.4050 |  25.0837 |   35.7263 |

## 图

![全部策略](figures/lobby_task_performance.png)

![登梯前社交暴露](figures/social_exposure.png)

![配对差异](figures/lobby_paired_effects.png)


---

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
