# 仅在3梯2.5米布局训练的排队泛化实验

## 1. 实验协议

- 训练布局固定为3部电梯、门中心距2.5米；
- 该布局生成100个场景，每次重复取80个训练池、20个同布局测试；
- 训练比例10%、20%、50%、100%分别使用8、16、40、80个场景；
- 泛化测试包含其余8种电梯数量—门距组合，每种15场，共120场；
- 共10次重复分层划分；测试标签不参与权重或模型拟合；
- Random Forest结构预先固定，全部模型只接触训练布局。

## 2. 同布局测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     86.9950 |                    13.6501 |                       77.2303 |                        96.7597 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     85.5850 |                    11.0625 |                       77.6713 |                        93.4987 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     83.9975 |                    15.3521 |                       73.0153 |                        94.9797 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     86.3663 |                    14.6315 |                       75.8995 |                        96.8330 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     85.3838 |                    15.5894 |                       74.2318 |                        96.5357 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     81.9750 |                    11.5648 |                       73.7020 |                        90.2480 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     86.8525 |                    15.7632 |                       75.5762 |                        98.1288 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     85.8425 |                    11.4344 |                       77.6629 |                        94.0221 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     79.8363 |                    12.4780 |                       70.9100 |                        88.7625 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     84.7675 |                    12.1966 |                       76.0426 |                        93.4924 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     83.9463 |                    11.3304 |                       75.8410 |                        92.0515 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     78.5888 |                     9.8415 |                       71.5486 |                        85.6289 |        10 |

![同布局曲线](figures/figure_1_same_layout_curve.png)

## 3. 未见布局泛化测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     81.9321 |                     3.2395 |                       79.6147 |                        84.2495 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     83.4358 |                     3.6943 |                       80.7931 |                        86.0786 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     83.4567 |                     5.6678 |                       79.4022 |                        87.5111 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     81.1173 |                     2.1393 |                       79.5869 |                        82.6477 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     82.2596 |                     3.4545 |                       79.7884 |                        84.7308 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     78.3787 |                     2.6489 |                       76.4839 |                        80.2736 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     80.5048 |                     1.9489 |                       79.1107 |                        81.8989 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     81.0731 |                     4.1926 |                       78.0739 |                        84.0723 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     78.3594 |                     3.7073 |                       75.7073 |                        81.0114 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     79.8563 |                     0.0000 |                       79.8563 |                        79.8563 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     80.3675 |                     1.8583 |                       79.0382 |                        81.6968 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     77.4340 |                     1.5740 |                       76.3080 |                        78.5599 |        10 |

![未见布局曲线](figures/figure_2_unseen_layout_curve.png)

100%训练量下包含随机和不可部署Oracle的完整比较：

| test_scope     | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |
|:---------------|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|
| same_layout    | Ours: unified three-term formula          |                     84.7675 |                    12.1966 |                       76.0426 |                        93.4924 |
| same_layout    | Random Forest (three formula terms)       |                     83.9463 |                    11.3304 |                       75.8410 |                        92.0515 |
| same_layout    | Random Forest (all one-frame observables) |                     78.5888 |                     9.8415 |                       71.5486 |                        85.6289 |
| same_layout    | Random choice (50-seed mean)              |                    104.2968 |                     6.7358 |                       99.4783 |                       109.1153 |
| same_layout    | Full-information one-step oracle          |                     63.6325 |                     5.3671 |                       59.7931 |                        67.4719 |
| unseen_layouts | Ours: unified three-term formula          |                     79.8563 |                     0.0000 |                       79.8563 |                        79.8563 |
| unseen_layouts | Random Forest (three formula terms)       |                     80.3675 |                     1.8583 |                       79.0382 |                        81.6968 |
| unseen_layouts | Random Forest (all one-frame observables) |                     77.4340 |                     1.5740 |                       76.3080 |                        78.5599 |
| unseen_layouts | Random choice (50-seed mean)              |                    101.6289 |                     0.5920 |                      101.2055 |                       102.0524 |
| unseen_layouts | Full-information one-step oracle          |                     61.6750 |                     0.0000 |                       61.6750 |                        61.6750 |

## 4. 与学习模型的配对差异

正差值表示Ours耗时更短：

| test_scope     |   training_fraction | comparison                      |   mean_delta_seconds |   std_delta_seconds |   ci_low |   ci_high |   repeats |
|:---------------|--------------------:|:--------------------------------|---------------------:|--------------------:|---------:|----------:|----------:|
| same_layout    |              0.1000 | ours_favorable_vs_rf_terms      |              -1.4100 |              7.7202 |  -6.9327 |    4.1127 |        10 |
| same_layout    |              0.1000 | ours_favorable_vs_rf_observable |              -2.9975 |              8.8219 |  -9.3083 |    3.3133 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_terms      |              -0.9825 |              6.0499 |  -5.3103 |    3.3453 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_observable |              -4.3913 |              6.9535 |  -9.3655 |    0.5830 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_terms      |              -1.0100 |              7.4331 |  -6.3273 |    4.3073 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_observable |              -7.0163 |             11.4554 | -15.2110 |    1.1785 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_terms      |              -0.8213 |              5.8940 |  -5.0375 |    3.3950 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_observable |              -6.1788 |              6.3023 | -10.6871 |   -1.6704 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_terms      |               1.5038 |              4.3075 |  -1.5776 |    4.5851 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_observable |               1.5246 |              6.6089 |  -3.2032 |    6.2523 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_terms      |               1.1423 |              3.6348 |  -1.4579 |    3.7424 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_observable |              -2.7385 |              3.1678 |  -5.0046 |   -0.4725 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_terms      |               0.5683 |              4.5708 |  -2.7014 |    3.8381 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_observable |              -2.1454 |              4.0943 |  -5.0743 |    0.7835 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_terms      |               0.5112 |              1.8583 |  -0.8181 |    1.8406 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_observable |              -2.4223 |              1.5740 |  -3.5483 |   -1.2963 |        10 |

## 5. 各布局结果

星号表示唯一训练布局：

| layout_key   |   layout_seen_in_training | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   test_scenarios |
|:-------------|--------------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|-----------------:|
| 2cars_2.0m   |                         0 | Ours: unified three-term formula          |                     91.4167 |                     0.0000 |                       91.4167 |                        91.4167 |          15.0000 |
| 2cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     95.5950 |                     3.8865 |                       92.8148 |                        98.3752 |          15.0000 |
| 2cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     91.7533 |                     0.3703 |                       91.4884 |                        92.0183 |          15.0000 |
| 2cars_2.5m   |                         0 | Ours: unified three-term formula          |                     77.7833 |                     0.0000 |                       77.7833 |                        77.7833 |          15.0000 |
| 2cars_2.5m   |                         0 | Random Forest (three formula terms)       |                     82.9033 |                     1.7330 |                       81.6637 |                        84.1430 |          15.0000 |
| 2cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                     81.1533 |                     3.0125 |                       78.9983 |                        83.3084 |          15.0000 |
| 2cars_3.0m   |                         0 | Ours: unified three-term formula          |                     74.1333 |                     0.0000 |                       74.1333 |                        74.1333 |          15.0000 |
| 2cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     69.9000 |                     1.2049 |                       69.0380 |                        70.7620 |          15.0000 |
| 2cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     73.0333 |                     1.2999 |                       72.1034 |                        73.9632 |          15.0000 |
| 3cars_2.0m   |                         0 | Ours: unified three-term formula          |                     88.3167 |                     0.0000 |                       88.3167 |                        88.3167 |          15.0000 |
| 3cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     79.6100 |                     3.0376 |                       77.4371 |                        81.7829 |          15.0000 |
| 3cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     80.8917 |                     1.2919 |                       79.9675 |                        81.8158 |          15.0000 |
| 3cars_2.5m   |                         1 | Ours: unified three-term formula          |                     84.7675 |                    12.1966 |                       76.0426 |                        93.4924 |          20.0000 |
| 3cars_2.5m   |                         1 | Random Forest (three formula terms)       |                     83.9463 |                    11.3304 |                       75.8410 |                        92.0515 |          20.0000 |
| 3cars_2.5m   |                         1 | Random Forest (all one-frame observables) |                     78.5888 |                     9.8415 |                       71.5486 |                        85.6289 |          20.0000 |
| 3cars_3.0m   |                         0 | Ours: unified three-term formula          |                     80.3500 |                     0.0000 |                       80.3500 |                        80.3500 |          15.0000 |
| 3cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     90.2650 |                     5.6650 |                       86.2125 |                        94.3175 |          15.0000 |
| 3cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     76.8483 |                     6.2274 |                       72.3935 |                        81.3031 |          15.0000 |
| 4cars_2.0m   |                         0 | Ours: unified three-term formula          |                     65.4000 |                     0.0000 |                       65.4000 |                        65.4000 |          15.0000 |
| 4cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     62.1500 |                     1.9010 |                       60.7901 |                        63.5099 |          15.0000 |
| 4cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     58.3650 |                     4.2440 |                       55.3290 |                        61.4010 |          15.0000 |
| 4cars_2.5m   |                         0 | Ours: unified three-term formula          |                     72.7333 |                     0.0000 |                       72.7333 |                        72.7333 |          15.0000 |
| 4cars_2.5m   |                         0 | Random Forest (three formula terms)       |                     79.0350 |                     9.5155 |                       72.2280 |                        85.8420 |          15.0000 |
| 4cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                     75.3083 |                     5.8307 |                       71.1373 |                        79.4794 |          15.0000 |
| 4cars_3.0m   |                         0 | Ours: unified three-term formula          |                     88.7167 |                     0.0000 |                       88.7167 |                        88.7167 |          15.0000 |
| 4cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     83.4817 |                     5.4360 |                       79.5930 |                        87.3704 |          15.0000 |
| 4cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     82.1183 |                     4.5102 |                       78.8919 |                        85.3447 |          15.0000 |

![逐布局泛化](figures/figure_3_per_layout_generalization.png)

## 6. 泛化差值

定义为未见布局平均耗时减去同布局平均耗时。它同时受到各测试场景难度影响，主要用于比较三种方法随训练量的变化，不能单独解释成纯域偏移因果效应。

|   training_fraction | method                                    |   gap_mean |   gap_std |   gap_ci_low |   gap_ci_high |   repeats |
|--------------------:|:------------------------------------------|-----------:|----------:|-------------:|--------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |    -5.0629 |   12.7084 |     -14.1540 |        4.0281 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |    -0.5408 |   14.5031 |     -10.9157 |        9.8341 |        10 |
|              0.1000 | Random Forest (three formula terms)       |    -2.1492 |    9.9289 |      -9.2519 |        4.9535 |        10 |
|              0.2000 | Ours: unified three-term formula          |    -5.2490 |   13.7947 |     -15.1171 |        4.6192 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |    -3.5963 |   11.4110 |     -11.7592 |        4.5667 |        10 |
|              0.2000 | Random Forest (three formula terms)       |    -3.1242 |   16.2816 |     -14.7713 |        8.5230 |        10 |
|              0.5000 | Ours: unified three-term formula          |    -6.3477 |   14.5609 |     -16.7639 |        4.0685 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |    -1.4769 |   12.2191 |     -10.2179 |        7.2642 |        10 |
|              0.5000 | Random Forest (three formula terms)       |    -4.7694 |   10.6758 |     -12.4064 |        2.8676 |        10 |
|              1.0000 | Ours: unified three-term formula          |    -4.9113 |   12.1966 |     -13.6362 |        3.8137 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |    -1.1548 |   10.3236 |      -8.5399 |        6.2303 |        10 |
|              1.0000 | Random Forest (three formula terms)       |    -3.5788 |   10.5324 |     -11.1132 |        3.9557 |        10 |

![泛化差值](figures/figure_4_generalization_gap.png)

## 7. 权重稳定性

|   training_fraction |   w_movement_mean |   w_movement_std |   w_occupancy_mean |   w_occupancy_std |   w_context_mean |   w_context_std |
|--------------------:|------------------:|-----------------:|-------------------:|------------------:|-----------------:|----------------:|
|              0.1000 |            0.2250 |           0.0890 |             0.3850 |            0.1564 |           0.3900 |          0.1926 |
|              0.2000 |            0.2150 |           0.0944 |             0.3800 |            0.1183 |           0.4050 |          0.1235 |
|              0.5000 |            0.1500 |           0.0471 |             0.3300 |            0.1619 |           0.5200 |          0.1602 |
|              1.0000 |            0.2000 |           0.0000 |             0.2500 |            0.0000 |           0.5500 |          0.0000 |

## 8. 审计

- 总物理场景：220；内容哈希唯一：220；
- 训练布局场景：100；泛化测试场景：120；
- 所有训练子集均只包含3梯2.5米布局：True；
- 同布局训练/测试交集始终为0：True；
- 泛化测试与任何训练场景交集为0：True；
- 训练量严格为8/16/40/80：True；
- 候选门仿真完成率：100.0%。

十次重复共享同一组120场未见布局物理测试，置信区间主要反映训练抽样和模型随机性；逐布局有15个物理场景，分层结果与120场未见布局总体结果应结合解释。

## 9. 结果解释

- 100%训练量时，同布局Ours平均耗时为84.77秒，未见布局为79.86秒。
- 同布局100%训练量：Ours相对三项RF的有利差值为-0.82秒，95%置信区间[-5.04, 3.40]秒，差异不显著。
- 同布局100%训练量：Ours相对全特征RF的有利差值为-6.18秒，95%置信区间[-10.69, -1.67]秒，Ours显著更慢。
- 未见布局100%训练量：Ours相对三项RF的有利差值为0.51秒，95%置信区间[-0.82, 1.84]秒，差异不显著。
- 未见布局100%训练量：Ours相对全特征RF的有利差值为-2.42秒，95%置信区间[-3.55, -1.30]秒，Ours显著更慢。
- 平均权重从8场训练时的$(0.225, 0.385, 0.390)$变为80场训练时的$(0.200, 0.250, 0.550)$。权重变化反映不同样本量下开发集排序风险的最优折中，不能把单次最优值解释为普适常数。
- 该实验的核心问题是：结构化公式在目标布局内是否具有低样本优势，以及只在3梯2.5米训练后能否迁移到电梯数量和门距均变化的布局。最终结论应以配对置信区间为准，而不是只比较均值名次。
