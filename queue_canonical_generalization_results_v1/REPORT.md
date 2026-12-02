# 仅在3梯2.5米布局训练的排队泛化实验

## 1. 实验协议

- 训练布局固定为3部电梯、门中心距2.5米；
- 该布局生成40个场景，每次重复取30个训练池、10个同布局测试；
- 训练比例10%、20%、50%、100%分别使用3、6、15、30个场景；
- 泛化测试包含其余8种电梯数量—门距组合，每种5场，共40场；
- 共10次重复分层划分；测试标签不参与权重或模型拟合；
- Random Forest结构预先固定，全部模型只接触训练布局。

## 2. 同布局测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     85.6750 |                     6.0559 |                       81.3429 |                        90.0071 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     88.2300 |                    13.0983 |                       78.8600 |                        97.6000 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     90.7975 |                    16.8384 |                       78.7520 |                       102.8430 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     81.4750 |                    11.9398 |                       72.9338 |                        90.0162 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     90.8775 |                    13.9137 |                       80.9242 |                       100.8308 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     94.3800 |                     6.4533 |                       89.7636 |                        98.9964 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     76.6325 |                    11.8303 |                       68.1696 |                        85.0954 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     82.2725 |                    12.3593 |                       73.4312 |                        91.1138 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     81.7975 |                    12.7396 |                       72.6841 |                        90.9109 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     76.2650 |                    12.2495 |                       67.5023 |                        85.0277 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     86.5425 |                    13.5408 |                       76.8560 |                        96.2290 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     81.3025 |                    14.7209 |                       70.7718 |                        91.8332 |        10 |

![同布局曲线](figures/figure_1_same_layout_curve.png)

## 3. 未见布局泛化测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     87.7906 |                     2.5927 |                       85.9359 |                        89.6453 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     89.1613 |                    10.0467 |                       81.9743 |                        96.3482 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     86.3706 |                     7.7321 |                       80.8394 |                        91.9018 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     87.7494 |                     2.6883 |                       85.8263 |                        89.6724 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     86.4150 |                     2.8798 |                       84.3549 |                        88.4751 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     88.8156 |                     8.8446 |                       82.4886 |                        95.1426 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     86.8944 |                     2.6035 |                       85.0320 |                        88.7568 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     85.5444 |                     4.6644 |                       82.2076 |                        88.8811 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     84.6431 |                     2.4642 |                       82.8803 |                        86.4059 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     85.7225 |                     2.0216 |                       84.2763 |                        87.1687 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     82.7350 |                     3.7719 |                       80.0367 |                        85.4333 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     79.3912 |                     3.3058 |                       77.0264 |                        81.7561 |        10 |

![未见布局曲线](figures/figure_2_unseen_layout_curve.png)

100%训练量下包含随机和不可部署Oracle的完整比较：

| test_scope     | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |
|:---------------|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|
| same_layout    | Ours: unified three-term formula          |                     76.2650 |                    12.2495 |                       67.5023 |                        85.0277 |
| same_layout    | Random Forest (three formula terms)       |                     86.5425 |                    13.5408 |                       76.8560 |                        96.2290 |
| same_layout    | Random Forest (all one-frame observables) |                     81.3025 |                    14.7209 |                       70.7718 |                        91.8332 |
| same_layout    | Random choice (50-seed mean)              |                    104.4533 |                     6.9889 |                       99.4537 |                       109.4529 |
| same_layout    | Full-information one-step oracle          |                     62.8025 |                     7.9464 |                       57.1180 |                        68.4870 |
| unseen_layouts | Ours: unified three-term formula          |                     85.7225 |                     2.0216 |                       84.2763 |                        87.1687 |
| unseen_layouts | Random Forest (three formula terms)       |                     82.7350 |                     3.7719 |                       80.0367 |                        85.4333 |
| unseen_layouts | Random Forest (all one-frame observables) |                     79.3912 |                     3.3058 |                       77.0264 |                        81.7561 |
| unseen_layouts | Random choice (50-seed mean)              |                    104.7884 |                     0.8092 |                      104.2095 |                       105.3673 |
| unseen_layouts | Full-information one-step oracle          |                     67.5500 |                     0.0000 |                       67.5500 |                        67.5500 |

## 4. 与学习模型的配对差异

正差值表示Ours耗时更短：

| test_scope     |   training_fraction | comparison                      |   mean_delta_seconds |   std_delta_seconds |   ci_low |   ci_high |   repeats |
|:---------------|--------------------:|:--------------------------------|---------------------:|--------------------:|---------:|----------:|----------:|
| same_layout    |              0.1000 | ours_favorable_vs_rf_terms      |               2.5550 |             16.1431 |  -8.9930 |   14.1030 |        10 |
| same_layout    |              0.1000 | ours_favorable_vs_rf_observable |               5.1225 |             17.4122 |  -7.3335 |   17.5785 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_terms      |               9.4025 |             15.0172 |  -1.3401 |   20.1451 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_observable |              12.9050 |             11.5260 |   4.6598 |   21.1502 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_terms      |               5.6400 |             13.2005 |  -3.8031 |   15.0831 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_observable |               5.1650 |             13.0360 |  -4.1604 |   14.4904 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_terms      |              10.2775 |              9.6674 |   3.3619 |   17.1931 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_observable |               5.0375 |             12.2008 |  -3.6904 |   13.7654 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_terms      |               1.3706 |              9.7253 |  -5.5864 |    8.3277 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_observable |              -1.4200 |              8.5124 |  -7.5094 |    4.6694 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_terms      |              -1.3344 |              3.5869 |  -3.9003 |    1.2315 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_observable |               1.0662 |              8.1733 |  -4.7806 |    6.9131 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_terms      |              -1.3500 |              5.6905 |  -5.4207 |    2.7207 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_observable |              -2.2513 |              3.9800 |  -5.0984 |    0.5959 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_terms      |              -2.9875 |              4.2414 |  -6.0216 |    0.0466 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_observable |              -6.3312 |              3.1046 |  -8.5521 |   -4.1104 |        10 |

## 5. 各布局结果

星号表示唯一训练布局：

| layout_key   |   layout_seen_in_training | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   test_scenarios |
|:-------------|--------------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|-----------------:|
| 2cars_2.0m   |                         0 | Ours: unified three-term formula          |                    106.2500 |                     5.3759 |                      102.4043 |                       110.0957 |           5.0000 |
| 2cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     98.2000 |                     5.3323 |                       94.3855 |                       102.0145 |           5.0000 |
| 2cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     95.8500 |                     0.4830 |                       95.5044 |                        96.1956 |           5.0000 |
| 2cars_2.5m   |                         0 | Ours: unified three-term formula          |                     99.7500 |                     0.0000 |                       99.7500 |                        99.7500 |           5.0000 |
| 2cars_2.5m   |                         0 | Random Forest (three formula terms)       |                    103.2050 |                     1.8645 |                      101.8712 |                       104.5388 |           5.0000 |
| 2cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                    109.0100 |                    10.6163 |                      101.4156 |                       116.6044 |           5.0000 |
| 2cars_3.0m   |                         0 | Ours: unified three-term formula          |                     92.4700 |                     0.3584 |                       92.2136 |                        92.7264 |           5.0000 |
| 2cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     80.5300 |                     0.3584 |                       80.2736 |                        80.7864 |           5.0000 |
| 2cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     80.1900 |                     0.4389 |                       79.8760 |                        80.5040 |           5.0000 |
| 3cars_2.0m   |                         0 | Ours: unified three-term formula          |                     78.4800 |                     0.2741 |                       78.2839 |                        78.6761 |           5.0000 |
| 3cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     82.2700 |                     8.9646 |                       75.8571 |                        88.6829 |           5.0000 |
| 3cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     79.0500 |                     6.6372 |                       74.3020 |                        83.7980 |           5.0000 |
| 3cars_2.5m   |                         1 | Ours: unified three-term formula          |                     76.2650 |                    12.2495 |                       67.5023 |                        85.0277 |          10.0000 |
| 3cars_2.5m   |                         1 | Random Forest (three formula terms)       |                     86.5425 |                    13.5408 |                       76.8560 |                        96.2290 |          10.0000 |
| 3cars_2.5m   |                         1 | Random Forest (all one-frame observables) |                     81.3025 |                    14.7209 |                       70.7718 |                        91.8332 |          10.0000 |
| 3cars_3.0m   |                         0 | Ours: unified three-term formula          |                     92.1300 |                    10.1825 |                       84.8459 |                        99.4141 |           5.0000 |
| 3cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     76.5850 |                    12.8600 |                       67.3855 |                        85.7845 |           5.0000 |
| 3cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     68.6000 |                    21.6597 |                       53.1056 |                        84.0944 |           5.0000 |
| 4cars_2.0m   |                         0 | Ours: unified three-term formula          |                     49.6500 |                     0.0000 |                       49.6500 |                        49.6500 |           5.0000 |
| 4cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     53.2150 |                     6.5863 |                       48.5034 |                        57.9266 |           5.0000 |
| 4cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     53.5450 |                     3.0672 |                       51.3509 |                        55.7391 |           5.0000 |
| 4cars_2.5m   |                         0 | Ours: unified three-term formula          |                     89.2500 |                     2.8186 |                       87.2337 |                        91.2663 |           5.0000 |
| 4cars_2.5m   |                         0 | Random Forest (three formula terms)       |                     91.8000 |                    16.1223 |                       80.2668 |                       103.3332 |           5.0000 |
| 4cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                     70.5400 |                     9.6636 |                       63.6270 |                        77.4530 |           5.0000 |
| 4cars_3.0m   |                         0 | Ours: unified three-term formula          |                     77.8000 |                     0.0000 |                       77.8000 |                        77.8000 |           5.0000 |
| 4cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     76.0750 |                     6.3686 |                       71.5192 |                        80.6308 |           5.0000 |
| 4cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     78.3450 |                    11.2232 |                       70.3164 |                        86.3736 |           5.0000 |

![逐布局泛化](figures/figure_3_per_layout_generalization.png)

## 6. 泛化差值

定义为未见布局平均耗时减去同布局平均耗时。它同时受到各测试场景难度影响，主要用于比较三种方法随训练量的变化，不能单独解释成纯域偏移因果效应。

|   training_fraction | method                                    |   gap_mean |   gap_std |   gap_ci_low |   gap_ci_high |   repeats |
|--------------------:|:------------------------------------------|-----------:|----------:|-------------:|--------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |     2.1156 |    5.8142 |      -2.0436 |        6.2748 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |    -4.4269 |   15.2255 |     -15.3185 |        6.4648 |        10 |
|              0.1000 | Random Forest (three formula terms)       |     0.9312 |    9.7854 |      -6.0688 |        7.9313 |        10 |
|              0.2000 | Ours: unified three-term formula          |     6.2744 |   11.3774 |      -1.8645 |       14.4132 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |    -5.5644 |    7.0415 |     -10.6015 |       -0.5272 |        10 |
|              0.2000 | Random Forest (three formula terms)       |    -4.4625 |   12.9760 |     -13.7450 |        4.8200 |        10 |
|              0.5000 | Ours: unified three-term formula          |    10.2619 |   12.6374 |       1.2216 |       19.3021 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |     2.8456 |   13.9233 |      -7.1145 |       12.8058 |        10 |
|              0.5000 | Random Forest (three formula terms)       |     3.2719 |   12.6634 |      -5.7870 |       12.3308 |        10 |
|              1.0000 | Ours: unified three-term formula          |     9.4575 |   12.3951 |       0.5906 |       18.3244 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |    -1.9112 |   13.2301 |     -11.3755 |        7.5530 |        10 |
|              1.0000 | Random Forest (three formula terms)       |    -3.8075 |   14.2612 |     -14.0094 |        6.3944 |        10 |

![泛化差值](figures/figure_4_generalization_gap.png)

## 7. 权重稳定性

|   training_fraction |   w_movement_mean |   w_movement_std |   w_occupancy_mean |   w_occupancy_std |   w_context_mean |   w_context_std |
|--------------------:|------------------:|-----------------:|-------------------:|------------------:|-----------------:|----------------:|
|              0.1000 |            0.2650 |           0.0530 |             0.4050 |            0.1117 |           0.3300 |          0.1358 |
|              0.2000 |            0.2150 |           0.0580 |             0.4050 |            0.1012 |           0.3800 |          0.1111 |
|              0.5000 |            0.1450 |           0.0599 |             0.4800 |            0.1494 |           0.3750 |          0.1379 |
|              1.0000 |            0.1350 |           0.0242 |             0.4450 |            0.1092 |           0.4200 |          0.0949 |

## 8. 审计

- 总物理场景：80；内容哈希唯一：80；
- 训练布局场景：40；泛化测试场景：40；
- 所有训练子集均只包含3梯2.5米布局：True；
- 同布局训练/测试交集始终为0：True；
- 泛化测试与任何训练场景交集为0：True；
- 训练量严格为3/6/15/30：True；
- 候选门仿真完成率：100.0%。

十次重复共享同一组40场未见布局物理测试，置信区间主要反映训练抽样和模型随机性；逐布局只有5个物理场景，应作为探索性分层结果，主要结论以40场未见布局总体为准。

## 9. 结果解释

- 在已见的3梯2.5米布局上，100%训练量时Ours为76.27秒，三项RF为86.54秒。配对差值为10.28秒，95%置信区间[3.36, 17.19]，说明Ours显著优于三项RF；与全特征RF的区间跨0。
- 在40个未见布局场景上，3场和6场训练时，Ours与两种RF的配对置信区间都跨0，说明极小数据下没有可证明差异。
- 30场训练时，未见布局上的Ours为85.72秒，全特征RF为79.39秒；Ours慢6.33秒，对应95%置信区间[4.11, 8.55]秒，不跨0。
- 因而，当前结果支持“Ours在目标布局内低数据、可解释且有效”，但不支持“Ours比学习模型更能跨电梯数量和门距泛化”。其未见布局平均耗时仍明显低于随机策略，但落后充分训练后的全特征RF。
- 排队权重随数据增加逐渐从平均$(0.265,0.405,0.330)$变为$(0.135,0.445,0.420)$；第一项权重接近下限，再次表明门距项在固定观察点和单一训练布局中作用有限。
