# 统一三项模型小数据实验

## 1. 实验目的

本实验不再使用720/360/360的大型数据划分，而是在固定的小型场景库上检验10%、20%、50%和100%训练数据量。每个比例均运行10次重复分层划分，并报告重复间均值、样本标准差和Student-$t$ 95%置信区间。

## 2. 排队场景规模

- 场景库：117个独立物理场景；
- 每次重复：90个训练池场景、27个完全不参与训练的测试场景；
- 四档训练量：9、18、45、90个场景；10%档仍保证9种布局各有1场；
- 布局：2/3/4部电梯 × 2.0/2.5/3.0米门中心距；
- 建筑：1–12层，候梯层2–11层；
- 低、中、高负荷以及均衡、上行高峰、下行高峰均有覆盖。

固定测试场景只用于最终评价。三项权重在当前训练子集上搜索；两种Random Forest使用预先固定的相同结构，不用测试集调参。

## 3. 排队数据量结果

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     82.2741 |                     9.1386 |                       75.7367 |                        88.8115 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     81.4389 |                     9.0619 |                       74.9564 |                        87.9214 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     82.2685 |                     8.4570 |                       76.2187 |                        88.3183 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     82.0296 |                     8.0538 |                       76.2683 |                        87.7909 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     82.1593 |                    10.7598 |                       74.4621 |                        89.8564 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     80.8296 |                     8.5907 |                       74.6842 |                        86.9751 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     82.4574 |                     8.5261 |                       76.3582 |                        88.5566 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     80.4806 |                     9.8455 |                       73.4375 |                        87.5236 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     77.8370 |                     9.8338 |                       70.8023 |                        84.8717 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     82.4796 |                     8.5386 |                       76.3715 |                        88.5878 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     78.5556 |                     9.1019 |                       72.0445 |                        85.0667 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     75.1583 |                     8.6964 |                       68.9373 |                        81.3793 |        10 |

![排队数据量曲线](figures/figure_1_queue_small_data_curve.png)

正差值表示Ours更好：

|   training_fraction | comparison                                 |   mean_delta |   std_delta |   ci_low |   ci_high |   repeats |
|--------------------:|:-------------------------------------------|-------------:|------------:|---------:|----------:|----------:|
|              0.1000 | ours_three_term_favorable_vs_rf_observable |      -0.0056 |      8.3258 |  -5.9615 |    5.9503 |        10 |
|              0.1000 | ours_three_term_favorable_vs_rf_terms      |      -0.8352 |      7.4620 |  -6.1732 |    4.5028 |        10 |
|              0.2000 | ours_three_term_favorable_vs_rf_observable |      -1.2000 |     11.2938 |  -9.2791 |    6.8791 |        10 |
|              0.2000 | ours_three_term_favorable_vs_rf_terms      |       0.1296 |      8.9097 |  -6.2440 |    6.5032 |        10 |
|              0.5000 | ours_three_term_favorable_vs_rf_observable |      -4.6204 |      8.2371 | -10.5128 |    1.2721 |        10 |
|              0.5000 | ours_three_term_favorable_vs_rf_terms      |      -1.9769 |      7.2517 |  -7.1644 |    3.2107 |        10 |
|              1.0000 | ours_three_term_favorable_vs_rf_observable |      -7.3213 |      4.8884 | -10.8182 |   -3.8244 |        10 |
|              1.0000 | ours_three_term_favorable_vs_rf_terms      |      -3.9241 |      6.9681 |  -8.9088 |    1.0606 |        10 |

## 4. 100%小训练池下的排队完整比较

| method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   mean_social_exposure_mean |
|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------------------------:|
| Full-information one-step oracle          |                     63.2380 |                     6.3287 |                       58.7107 |                        67.7653 |                      3.6897 |
| Random Forest (all one-frame observables) |                     75.1583 |                     8.6964 |                       68.9373 |                        81.3793 |                      5.0785 |
| Random Forest (three formula terms)       |                     78.5556 |                     9.1019 |                       72.0445 |                        85.0667 |                      5.4595 |
| Ours: unified three-term formula          |                     82.4796 |                     8.5386 |                       76.3715 |                        88.5878 |                      5.0884 |
| Random choice (50-seed mean)              |                    100.7015 |                     6.5379 |                       96.0246 |                       105.3784 |                      9.2847 |

![排队最终比较](figures/figure_4_queue_small_data_final.png)

## 5. 排队权重稳定性

|   training_fraction |   w_movement_mean |   w_movement_std |   w_occupancy_mean |   w_occupancy_std |   w_context_mean |   w_context_std |
|--------------------:|------------------:|-----------------:|-------------------:|------------------:|-----------------:|----------------:|
|              0.1000 |            0.2550 |           0.0985 |             0.3900 |            0.1075 |           0.3550 |          0.1279 |
|              0.2000 |            0.2400 |           0.1449 |             0.3450 |            0.1691 |           0.4150 |          0.1132 |
|              0.5000 |            0.3000 |           0.1810 |             0.3200 |            0.1932 |           0.3800 |          0.1398 |
|              1.0000 |            0.2700 |           0.1798 |             0.2650 |            0.2015 |           0.4650 |          0.1599 |

## 6. 站位小数据协议

问卷共76个场景、38个独立几何组。每次重复按宫格尺寸分层留出8个几何组作为测试集，其余30组构成训练池。四档训练量为3、6、15和30个几何组；同一几何组不会同时进入训练与测试。

## 7. 站位数据量结果

|   training_fraction | method                           |   ndcg_at_3_mean |   ndcg_at_3_std |   ndcg_at_3_ci_low |   ndcg_at_3_ci_high |   top1_accuracy_mean |   top1_accuracy_std |   repeats |
|--------------------:|:---------------------------------|-----------------:|----------------:|-------------------:|--------------------:|---------------------:|--------------------:|----------:|
|              0.1000 | Ours: unified three-term formula |           0.8951 |          0.0554 |             0.8555 |              0.9347 |               0.7562 |              0.1457 |        10 |
|              0.1000 | Pairwise learning-to-rank        |           0.8881 |          0.0482 |             0.8536 |              0.9226 |               0.7000 |              0.1525 |        10 |
|              0.2000 | Ours: unified three-term formula |           0.9050 |          0.0306 |             0.8831 |              0.9269 |               0.7188 |              0.0988 |        10 |
|              0.2000 | Pairwise learning-to-rank        |           0.8978 |          0.0384 |             0.8703 |              0.9252 |               0.7000 |              0.1243 |        10 |
|              0.5000 | Ours: unified three-term formula |           0.9276 |          0.0182 |             0.9146 |              0.9407 |               0.8125 |              0.0659 |        10 |
|              0.5000 | Pairwise learning-to-rank        |           0.9181 |          0.0285 |             0.8977 |              0.9384 |               0.7750 |              0.1110 |        10 |
|              1.0000 | Ours: unified three-term formula |           0.9319 |          0.0191 |             0.9182 |              0.9456 |               0.8187 |              0.0748 |        10 |
|              1.0000 | Pairwise learning-to-rank        |           0.9220 |          0.0202 |             0.9076 |              0.9365 |               0.8000 |              0.0823 |        10 |

![站位NDCG](figures/figure_2_station_small_data_ndcg.png)

![站位Top-1](figures/figure_3_station_small_data_top1.png)

正差值表示Ours更好：

|   training_fraction | comparison                                | metric        |   mean_delta |   std_delta |   ci_low |   ci_high |   repeats |
|--------------------:|:------------------------------------------|:--------------|-------------:|------------:|---------:|----------:|----------:|
|              0.1000 | ours_three_term_favorable_vs_learning_ltr | ndcg_at_3     |       0.0069 |      0.0679 |  -0.0416 |    0.0555 |        10 |
|              0.2000 | ours_three_term_favorable_vs_learning_ltr | ndcg_at_3     |       0.0073 |      0.0278 |  -0.0126 |    0.0272 |        10 |
|              0.5000 | ours_three_term_favorable_vs_learning_ltr | ndcg_at_3     |       0.0096 |      0.0233 |  -0.0071 |    0.0262 |        10 |
|              1.0000 | ours_three_term_favorable_vs_learning_ltr | ndcg_at_3     |       0.0099 |      0.0224 |  -0.0061 |    0.0259 |        10 |
|              0.1000 | ours_three_term_favorable_vs_learning_ltr | top1_accuracy |       0.0563 |      0.2455 |  -0.1194 |    0.2319 |        10 |
|              0.2000 | ours_three_term_favorable_vs_learning_ltr | top1_accuracy |       0.0187 |      0.1143 |  -0.0630 |    0.1005 |        10 |
|              0.5000 | ours_three_term_favorable_vs_learning_ltr | top1_accuracy |       0.0375 |      0.0894 |  -0.0264 |    0.1014 |        10 |
|              1.0000 | ours_three_term_favorable_vs_learning_ltr | top1_accuracy |       0.0187 |      0.0934 |  -0.0481 |    0.0856 |        10 |
|              0.1000 | ours_three_term_favorable_vs_learning_ltr | choice_regret |       0.0001 |      0.0698 |  -0.0498 |    0.0501 |        10 |
|              0.2000 | ours_three_term_favorable_vs_learning_ltr | choice_regret |       0.0171 |      0.0398 |  -0.0113 |    0.0456 |        10 |
|              0.5000 | ours_three_term_favorable_vs_learning_ltr | choice_regret |       0.0062 |      0.0243 |  -0.0112 |    0.0235 |        10 |
|              1.0000 | ours_three_term_favorable_vs_learning_ltr | choice_regret |       0.0034 |      0.0218 |  -0.0122 |    0.0190 |        10 |

## 8. 站位权重稳定性

|   training_fraction |   w_movement_mean |   w_movement_std |   w_occupancy_mean |   w_occupancy_std |   w_context_mean |   w_context_std |
|--------------------:|------------------:|-----------------:|-------------------:|------------------:|-----------------:|----------------:|
|              0.1000 |            0.2650 |           0.0883 |             0.5550 |            0.1165 |           0.1800 |          0.1111 |
|              0.2000 |            0.2050 |           0.0725 |             0.6250 |            0.0979 |           0.1700 |          0.0978 |
|              0.5000 |            0.2000 |           0.0236 |             0.7000 |            0.0236 |           0.1000 |          0.0000 |
|              1.0000 |            0.2000 |           0.0000 |             0.7000 |            0.0000 |           0.1000 |          0.0000 |

## 9. 审计

- 排队场景内容哈希唯一数：117/117；
- 所有候选门仿真完成率：100.0%；
- 每次排队训练/测试交集均为0：True；
- 四档排队训练场景数均严格为9/18/45/90：True；
- 每次站位训练/测试几何组交集均为0：True；
- 四档站位训练组数均严格为3/6/15/30：True。

这些置信区间反映十次重复划分造成的变化，不应解释为真实建筑总体的完整不确定性。

## 10. 结果解释

- 排队10%训练量只有9个场景。此时Ours与全可观察RF的耗时差为-0.006秒，95%置信区间为[-5.961, 5.950]；与三项RF的置信区间同样跨0。因此小数据条件下三种方法没有可证明的耗时差异。
- 20%和50%时，Ours与两种RF的配对置信区间仍均跨0。到100%训练量时，全可观察RF相对Ours快7.32秒，其95%置信区间换算为[3.82, 10.82]秒，不跨0；三项RF与Ours的区间仍跨0。
- Ours在四档数据量中的平均耗时基本保持在82秒附近，而RF随数据增加明显改善。可支持的说法是“Ours在极少训练数据下即可达到稳定水平，并与学习模型相当”，不能说“Ours在充分数据下优于学习模型”。
- 站位Ours在四档数据量上的NDCG@3均值都高于排序学习；100%时优势为0.0099，但95%置信区间为[-0.0061, 0.0259]，仍跨0。因此应表述为性能相当、Ours更容易解释。
- 排队权重在小样本重复间波动较大；站位权重在50%后稳定为约$(0.2,0.7,0.1)$。这说明站位公式的参数识别比排队公式稳定。
