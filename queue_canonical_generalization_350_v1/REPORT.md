# 仅在3梯2.5米布局训练的排队泛化实验

## 1. 实验协议

- 训练布局固定为3部电梯、门中心距2.5米；
- 该布局生成150个场景，每次重复取120个训练池、30个同布局测试；
- 训练比例10%、20%、50%、100%分别使用12、24、60、120个场景；
- 泛化测试包含其余8种电梯数量—门距组合，每种25场，共200场；
- 共10次重复分层划分；测试标签不参与权重或模型拟合；
- Random Forest结构预先固定，全部模型只接触训练布局。

## 2. 同布局测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     78.9175 |                    11.7370 |                       70.5214 |                        87.3136 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     80.4017 |                     8.0059 |                       74.6746 |                        86.1287 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     80.7583 |                     7.5626 |                       75.3484 |                        86.1683 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     77.8700 |                    12.9673 |                       68.5937 |                        87.1463 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     80.9958 |                     9.1517 |                       74.4491 |                        87.5426 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     78.9333 |                     8.2456 |                       73.0348 |                        84.8319 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     77.8450 |                    11.0902 |                       69.9116 |                        85.7784 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     79.9467 |                    10.0936 |                       72.7261 |                        87.1672 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     79.0792 |                    10.1457 |                       71.8214 |                        86.3370 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     76.9133 |                    10.3998 |                       69.4737 |                        84.3529 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     77.2233 |                     9.5456 |                       70.3948 |                        84.0519 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     76.9117 |                     9.3342 |                       70.2344 |                        83.5889 |        10 |

![同布局曲线](figures/figure_1_same_layout_curve.png)

## 3. 未见布局泛化测试

|   training_fraction | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   repeats |
|--------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |                     89.3281 |                     0.4986 |                       88.9714 |                        89.6848 |        10 |
|              0.1000 | Random Forest (three formula terms)       |                     85.2284 |                     1.5481 |                       84.1210 |                        86.3358 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |                     83.8696 |                     2.5947 |                       82.0135 |                        85.7258 |        10 |
|              0.2000 | Ours: unified three-term formula          |                     88.9010 |                     1.4808 |                       87.8417 |                        89.9603 |        10 |
|              0.2000 | Random Forest (three formula terms)       |                     84.7525 |                     1.7268 |                       83.5172 |                        85.9878 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |                     83.1329 |                     2.2585 |                       81.5172 |                        84.7485 |        10 |
|              0.5000 | Ours: unified three-term formula          |                     87.8961 |                     1.1760 |                       87.0549 |                        88.7374 |        10 |
|              0.5000 | Random Forest (three formula terms)       |                     84.9216 |                     2.1690 |                       83.3700 |                        86.4733 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |                     81.2815 |                     2.6494 |                       79.3862 |                        83.1768 |        10 |
|              1.0000 | Ours: unified three-term formula          |                     88.5268 |                     0.4354 |                       88.2153 |                        88.8382 |        10 |
|              1.0000 | Random Forest (three formula terms)       |                     84.5752 |                     0.9363 |                       83.9055 |                        85.2450 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |                     81.4329 |                     1.6396 |                       80.2600 |                        82.6058 |        10 |

![未见布局曲线](figures/figure_2_unseen_layout_curve.png)

100%训练量下包含随机和不可部署Oracle的完整比较：

| test_scope     | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |
|:---------------|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|
| same_layout    | Ours: unified three-term formula          |                     76.9133 |                    10.3998 |                       69.4737 |                        84.3529 |
| same_layout    | Random Forest (three formula terms)       |                     77.2233 |                     9.5456 |                       70.3948 |                        84.0519 |
| same_layout    | Random Forest (all one-frame observables) |                     76.9117 |                     9.3342 |                       70.2344 |                        83.5889 |
| same_layout    | Random choice (50-seed mean)              |                    102.2906 |                     4.8510 |                       98.8204 |                       105.7608 |
| same_layout    | Full-information one-step oracle          |                     64.0817 |                     5.1016 |                       60.4322 |                        67.7312 |
| unseen_layouts | Ours: unified three-term formula          |                     88.5268 |                     0.4354 |                       88.2153 |                        88.8382 |
| unseen_layouts | Random Forest (three formula terms)       |                     84.5752 |                     0.9363 |                       83.9055 |                        85.2450 |
| unseen_layouts | Random Forest (all one-frame observables) |                     81.4329 |                     1.6396 |                       80.2600 |                        82.6058 |
| unseen_layouts | Random choice (50-seed mean)              |                    103.8116 |                     0.5037 |                      103.4512 |                       104.1719 |
| unseen_layouts | Full-information one-step oracle          |                     64.9325 |                     0.0000 |                       64.9325 |                        64.9325 |

## 4. 与学习模型的配对差异

正差值表示Ours耗时更短：

| test_scope     |   training_fraction | comparison                      |   mean_delta_seconds |   std_delta_seconds |   ci_low |   ci_high |   repeats |
|:---------------|--------------------:|:--------------------------------|---------------------:|--------------------:|---------:|----------:|----------:|
| same_layout    |              0.1000 | ours_favorable_vs_rf_terms      |               1.4842 |              6.2874 |  -3.0136 |    5.9819 |        10 |
| same_layout    |              0.1000 | ours_favorable_vs_rf_observable |               1.8408 |              6.0611 |  -2.4950 |    6.1767 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_terms      |               3.1258 |              6.7023 |  -1.6687 |    7.9204 |        10 |
| same_layout    |              0.2000 | ours_favorable_vs_rf_observable |               1.0633 |              7.4998 |  -4.3017 |    6.4284 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_terms      |               2.1017 |              3.7164 |  -0.5569 |    4.7602 |        10 |
| same_layout    |              0.5000 | ours_favorable_vs_rf_observable |               1.2342 |              5.0215 |  -2.3580 |    4.8264 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_terms      |               0.3100 |              3.5163 |  -2.2054 |    2.8254 |        10 |
| same_layout    |              1.0000 | ours_favorable_vs_rf_observable |              -0.0017 |              4.8243 |  -3.4528 |    3.4494 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_terms      |              -4.0997 |              1.3828 |  -5.0889 |   -3.1106 |        10 |
| unseen_layouts |              0.1000 | ours_favorable_vs_rf_observable |              -5.4585 |              2.6293 |  -7.3394 |   -3.5776 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_terms      |              -4.1485 |              1.9481 |  -5.5421 |   -2.7549 |        10 |
| unseen_layouts |              0.2000 | ours_favorable_vs_rf_observable |              -5.7681 |              1.9086 |  -7.1335 |   -4.4028 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_terms      |              -2.9745 |              2.0393 |  -4.4333 |   -1.5157 |        10 |
| unseen_layouts |              0.5000 | ours_favorable_vs_rf_observable |              -6.6146 |              2.4689 |  -8.3808 |   -4.8485 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_terms      |              -3.9515 |              0.9531 |  -4.6333 |   -3.2697 |        10 |
| unseen_layouts |              1.0000 | ours_favorable_vs_rf_observable |              -7.0939 |              1.6412 |  -8.2679 |   -5.9198 |        10 |

## 5. 各布局结果

星号表示唯一训练布局：

| layout_key   |   layout_seen_in_training | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   test_scenarios |
|:-------------|--------------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|-----------------:|
| 2cars_2.0m   |                         0 | Ours: unified three-term formula          |                     90.8100 |                     0.0000 |                       90.8100 |                        90.8100 |          25.0000 |
| 2cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     90.8060 |                     2.0880 |                       89.3123 |                        92.2997 |          25.0000 |
| 2cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     82.5760 |                     0.0470 |                       82.5424 |                        82.6096 |          25.0000 |
| 2cars_2.5m   |                         0 | Ours: unified three-term formula          |                    100.8960 |                     1.2991 |                       99.9667 |                       101.8253 |          25.0000 |
| 2cars_2.5m   |                         0 | Random Forest (three formula terms)       |                     93.3480 |                     2.7639 |                       91.3708 |                        95.3252 |          25.0000 |
| 2cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                     84.8960 |                     3.0956 |                       82.6815 |                        87.1105 |          25.0000 |
| 2cars_3.0m   |                         0 | Ours: unified three-term formula          |                     96.2490 |                     1.2626 |                       95.3458 |                        97.1522 |          25.0000 |
| 2cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     90.5650 |                     3.2103 |                       88.2685 |                        92.8615 |          25.0000 |
| 2cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     89.8040 |                     2.1944 |                       88.2343 |                        91.3737 |          25.0000 |
| 3cars_2.0m   |                         0 | Ours: unified three-term formula          |                     67.7040 |                     1.8085 |                       66.4103 |                        68.9977 |          25.0000 |
| 3cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     78.1070 |                     1.4102 |                       77.0982 |                        79.1158 |          25.0000 |
| 3cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     76.3790 |                     3.3776 |                       73.9628 |                        78.7952 |          25.0000 |
| 3cars_2.5m   |                         1 | Ours: unified three-term formula          |                     76.9133 |                    10.3998 |                       69.4737 |                        84.3529 |          30.0000 |
| 3cars_2.5m   |                         1 | Random Forest (three formula terms)       |                     77.2233 |                     9.5456 |                       70.3948 |                        84.0519 |          30.0000 |
| 3cars_2.5m   |                         1 | Random Forest (all one-frame observables) |                     76.9117 |                     9.3342 |                       70.2344 |                        83.5889 |          30.0000 |
| 3cars_3.0m   |                         0 | Ours: unified three-term formula          |                     97.4580 |                     0.4511 |                       97.1353 |                        97.7807 |          25.0000 |
| 3cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     96.8870 |                     2.5039 |                       95.0958 |                        98.6782 |          25.0000 |
| 3cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     88.7350 |                     2.9667 |                       86.6128 |                        90.8572 |          25.0000 |
| 4cars_2.0m   |                         0 | Ours: unified three-term formula          |                     82.3830 |                     0.1628 |                       82.2666 |                        82.4994 |          25.0000 |
| 4cars_2.0m   |                         0 | Random Forest (three formula terms)       |                     75.2250 |                     4.2307 |                       72.1986 |                        78.2514 |          25.0000 |
| 4cars_2.0m   |                         0 | Random Forest (all one-frame observables) |                     75.0500 |                     3.3026 |                       72.6874 |                        77.4126 |          25.0000 |
| 4cars_2.5m   |                         0 | Ours: unified three-term formula          |                     89.8390 |                     1.7945 |                       88.5553 |                        91.1227 |          25.0000 |
| 4cars_2.5m   |                         0 | Random Forest (three formula terms)       |                     79.3680 |                     3.1146 |                       77.1400 |                        81.5960 |          25.0000 |
| 4cars_2.5m   |                         0 | Random Forest (all one-frame observables) |                     81.7190 |                     5.7970 |                       77.5721 |                        85.8659 |          25.0000 |
| 4cars_3.0m   |                         0 | Ours: unified three-term formula          |                     82.8750 |                     1.0524 |                       82.1222 |                        83.6278 |          25.0000 |
| 4cars_3.0m   |                         0 | Random Forest (three formula terms)       |                     72.2960 |                     2.5434 |                       70.4766 |                        74.1154 |          25.0000 |
| 4cars_3.0m   |                         0 | Random Forest (all one-frame observables) |                     72.3040 |                     4.2442 |                       69.2679 |                        75.3401 |          25.0000 |

![逐布局泛化](figures/figure_3_per_layout_generalization.png)

## 6. 泛化差值

定义为未见布局平均耗时减去同布局平均耗时。它同时受到各测试场景难度影响，主要用于比较三种方法随训练量的变化，不能单独解释成纯域偏移因果效应。

|   training_fraction | method                                    |   gap_mean |   gap_std |   gap_ci_low |   gap_ci_high |   repeats |
|--------------------:|:------------------------------------------|-----------:|----------:|-------------:|--------------:|----------:|
|              0.1000 | Ours: unified three-term formula          |    10.4106 |   11.6361 |       2.0867 |       18.7346 |        10 |
|              0.1000 | Random Forest (all one-frame observables) |     3.1113 |    8.2026 |      -2.7565 |        8.9791 |        10 |
|              0.1000 | Random Forest (three formula terms)       |     4.8267 |    8.7575 |      -1.4380 |       11.0914 |        10 |
|              0.2000 | Ours: unified three-term formula          |    11.0310 |   12.0154 |       2.4357 |       19.6263 |        10 |
|              0.2000 | Random Forest (all one-frame observables) |     4.1995 |    8.7960 |      -2.0927 |       10.4918 |        10 |
|              0.2000 | Random Forest (three formula terms)       |     3.7567 |    8.5726 |      -2.3758 |        9.8891 |        10 |
|              0.5000 | Ours: unified three-term formula          |    10.0511 |   10.6735 |       2.4158 |       17.6865 |        10 |
|              0.5000 | Random Forest (all one-frame observables) |     2.2023 |   10.7136 |      -5.4617 |        9.8663 |        10 |
|              0.5000 | Random Forest (three formula terms)       |     4.9750 |    9.5449 |      -1.8530 |       11.8030 |        10 |
|              1.0000 | Ours: unified three-term formula          |    11.6134 |   10.2843 |       4.2564 |       18.9704 |        10 |
|              1.0000 | Random Forest (all one-frame observables) |     4.5212 |    9.2764 |      -2.1147 |       11.1571 |        10 |
|              1.0000 | Random Forest (three formula terms)       |     7.3519 |    9.4501 |       0.5917 |       14.1121 |        10 |

![泛化差值](figures/figure_4_generalization_gap.png)

## 7. 权重稳定性

|   training_fraction |   w_movement_mean |   w_movement_std |   w_occupancy_mean |   w_occupancy_std |   w_context_mean |   w_context_std |
|--------------------:|------------------:|-----------------:|-------------------:|------------------:|-----------------:|----------------:|
|              0.1000 |            0.1850 |           0.0944 |             0.4550 |            0.0798 |           0.3600 |          0.0516 |
|              0.2000 |            0.1750 |           0.0755 |             0.4200 |            0.1494 |           0.4050 |          0.1571 |
|              0.5000 |            0.1700 |           0.0715 |             0.3500 |            0.1054 |           0.4800 |          0.1006 |
|              1.0000 |            0.1450 |           0.0158 |             0.4000 |            0.0471 |           0.4550 |          0.0369 |

## 8. 审计

- 总物理场景：350；内容哈希唯一：350；
- 训练布局场景：150；泛化测试场景：200；
- 所有训练子集均只包含3梯2.5米布局：True；
- 同布局训练/测试交集始终为0：True；
- 泛化测试与任何训练场景交集为0：True；
- 训练量严格为12/24/60/120：True；
- 候选门仿真完成率：100.0%。

十次重复共享同一组200场未见布局物理测试，置信区间主要反映训练抽样和模型随机性；逐布局有25个物理场景，分层结果与200场未见布局总体结果应结合解释。

## 9. 结果解释

- 100%训练量时，同布局Ours平均耗时为76.91秒，未见布局为88.53秒。
- 同布局100%训练量：Ours相对三项RF的有利差值为0.31秒，95%置信区间[-2.21, 2.83]秒，差异不显著。
- 同布局100%训练量：Ours相对全特征RF的有利差值为-0.00秒，95%置信区间[-3.45, 3.45]秒，差异不显著。
- 未见布局100%训练量：Ours相对三项RF的有利差值为-3.95秒，95%置信区间[-4.63, -3.27]秒，Ours显著更慢。
- 未见布局100%训练量：Ours相对全特征RF的有利差值为-7.09秒，95%置信区间[-8.27, -5.92]秒，Ours显著更慢。
- 平均权重从12场训练时的$(0.185, 0.455, 0.360)$变为120场训练时的$(0.145, 0.400, 0.455)$。权重变化反映不同样本量下开发集排序风险的最优折中，不能把单次最优值解释为普适常数。
- 该实验的核心问题是：结构化公式在目标布局内是否具有低样本优势，以及只在3梯2.5米训练后能否迁移到电梯数量和门距均变化的布局。最终结论应以配对置信区间为准，而不是只比较均值名次。

## 10. 论文主线：固定部署布局

论文主结果聚焦于350场总体实验中的同布局子实验。准确口径是：总体实验包含350个物理场景，其中标准3梯、2.5 m门中心距布局共有150场；每次重复使用120场训练、30场独立测试，共进行10次分层重复。不能写成“350个同布局场景”。

### 10.1 与学习模型相当的决策性能

在与实际部署环境一致的3部电梯、2.5 m门中心距布局中，本文提出的统一三项成本模型取得了与学习模型相当的决策性能。Ours的平均到达目标楼层耗时为76.913 s，使用相同三个公式项的随机森林为77.223 s，使用全部单帧可观察特征的随机森林为76.912 s。Ours与全特征随机森林仅相差0.002 s，配对差异的95%置信区间为$[-3.45,3.45]$ s，不存在统计显著差异；与三项随机森林相比，Ours平均快0.31 s，其95%置信区间为$[-2.21,2.83]$ s，同样不存在显著差异。这表明，在目标部署布局内，引入复杂非线性学习模型没有获得稳定的通行效率提升。

### 10.2 人机交互角度的时间—社交成本折中

在通行耗时基本相同的情况下，Ours的平均社交暴露为4.741，低于三项随机森林的5.008和全特征随机森林的4.955，分别降低约5.3%和4.3%。这说明统一成本模型不仅能够维持与学习模型相当的任务效率，还呈现出减少排队接触和社会干扰的趋势。由于目前尚未对社交暴露进行独立的配对显著性检验，该结果应解释为时间—社交成本折中的改善趋势，而非已经证实的显著优势。

### 10.3 创新价值与适用边界

相较于由300棵决策树组成的随机森林，Ours仅包含三个具有明确物理和社会含义的成本项及三个非负权重。每次选梯结果都可以追溯到移动成本、队列成本和电梯状态成本，因而具有更低的计算复杂度、更好的可解释性和更容易验证的单调决策关系。更重要的是，相同的成本结构还可以扩展到轿厢站位选择，而学习基线仅针对排队选梯任务进行拟合。因此，本文的贡献并非宣称在所有未知布局上超越学习模型，而是在固定部署布局中，以显著更简单、可解释且可跨任务复用的结构，达到与复杂学习模型相当的效率。

建议论文主张为：

> **Comparable task efficiency with substantially improved interpretability and cross-task reusability under the target deployment layout.**

不应表述为“Ours显著优于学习模型”。跨布局结果作为补充压力测试如实报告，用于说明固定权重模型的适用边界；220场结果作为样本规模稳健性实验放入补充材料。Oracle仅为使用完整反事实结果的不可部署下界，不能用于宣称Ours接近理论最优。

## 11. 论文可视化与代表回放

不保存全部350场实验视频，只保留5个经内容哈希核验的同布局代表场景：最近门冲突、最短队列冲突、方向/楼层状态冲突、高负荷长尾，以及一个由不可观测未来停靠造成的失败案例。回放使用代表性全数据权重$(0.15,0.40,0.45)$；该向量在10次重采样中有8次被选中。视频只用于解释过程，不重新计算或替代重复留出测试的论文统计量。

- [代表回放说明](representative_replays/README.md)
- [视频与快照索引](representative_replays/MANIFEST.csv)
- [论文系统总览图](../paper_figures/figure_system_overview.png)
- [论文代表案例图](../paper_figures/figure_representative_replays.png)

论文正文中的代表案例图使用场景230和120：前者展示最近门与方向上下文冲突，后者展示单帧可观察模型因未知未来停靠而失败的适用边界。场景184、214和250保留为补充视频，其中214专门展示高负荷长尾。
