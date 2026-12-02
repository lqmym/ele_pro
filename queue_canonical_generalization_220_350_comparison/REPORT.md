# 220场与350场排队泛化实验对比

## 1. 实验口径

两套实验都只用3部电梯、门中心距2.5 m的场景训练，并测试相同布局及8种未见的电梯数量—门距布局。两套规模分别为：

| 总物理场景 | 标准布局 | 每次训练池 | 同布局测试 | 未见布局测试 | 每种未见布局 | 训练量 | 重复次数 |
|---:|---:|---:|---:|---:|---:|---|---:|
| 220 | 100 | 80 | 20 | 120 | 15 | 8/16/40/80 | 10 |
| 350 | 150 | 120 | 30 | 200 | 25 | 12/24/60/120 | 10 |

两套场景库是按同一生成规则、同一分层目标**独立生成**的，并非嵌套样本。因此可以检验结论在两种实验规模下是否复现，但不能把两套均值之差直接解释为“新增130场造成的因果改善或退化”。每套实验内部的10%–100%曲线共享固定测试库，才是严格可比的数据量实验。

## 2. 完整训练量结果

|   study_scenarios | test_scope     | method                                    |   training_scenarios |   test_scenarios |   mean_total_trip_time_mean |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |   mean_social_exposure_mean |   mean_oracle_regret_mean |
|------------------:|:---------------|:------------------------------------------|---------------------:|-----------------:|----------------------------:|------------------------------:|-------------------------------:|----------------------------:|--------------------------:|
|               220 | same_layout    | Ours: unified three-term formula          |               80.000 |           20.000 |                      84.768 |                        76.043 |                         93.492 |                       6.688 |                    21.135 |
|               220 | same_layout    | Random Forest (three formula terms)       |               80.000 |           20.000 |                      83.946 |                        75.841 |                         92.052 |                       5.975 |                    20.314 |
|               220 | same_layout    | Random Forest (all one-frame observables) |               80.000 |           20.000 |                      78.589 |                        71.549 |                         85.629 |                       5.769 |                    14.956 |
|               220 | same_layout    | Random choice (50-seed mean)              |               80.000 |           20.000 |                     104.297 |                        99.478 |                        109.115 |                       9.271 |                    40.664 |
|               220 | same_layout    | Full-information one-step oracle          |               80.000 |           20.000 |                      63.633 |                        59.793 |                         67.472 |                       3.535 |                     0.000 |
|               220 | unseen_layouts | Ours: unified three-term formula          |               80.000 |          120.000 |                      79.856 |                        79.856 |                         79.856 |                       4.607 |                    18.181 |
|               220 | unseen_layouts | Random Forest (three formula terms)       |               80.000 |          120.000 |                      80.367 |                        79.038 |                         81.697 |                       5.329 |                    18.692 |
|               220 | unseen_layouts | Random Forest (all one-frame observables) |               80.000 |          120.000 |                      77.434 |                        76.308 |                         78.560 |                       4.953 |                    15.759 |
|               220 | unseen_layouts | Random choice (50-seed mean)              |               80.000 |          120.000 |                     101.629 |                       101.205 |                        102.052 |                       8.359 |                    39.954 |
|               220 | unseen_layouts | Full-information one-step oracle          |               80.000 |          120.000 |                      61.675 |                        61.675 |                         61.675 |                       2.937 |                     0.000 |
|               350 | same_layout    | Ours: unified three-term formula          |              120.000 |           30.000 |                      76.913 |                        69.474 |                         84.353 |                       4.741 |                    12.832 |
|               350 | same_layout    | Random Forest (three formula terms)       |              120.000 |           30.000 |                      77.223 |                        70.395 |                         84.052 |                       5.008 |                    13.142 |
|               350 | same_layout    | Random Forest (all one-frame observables) |              120.000 |           30.000 |                      76.912 |                        70.234 |                         83.589 |                       4.955 |                    12.830 |
|               350 | same_layout    | Random choice (50-seed mean)              |              120.000 |           30.000 |                     102.291 |                        98.820 |                        105.761 |                       9.244 |                    38.209 |
|               350 | same_layout    | Full-information one-step oracle          |              120.000 |           30.000 |                      64.082 |                        60.432 |                         67.731 |                       3.818 |                     0.000 |
|               350 | unseen_layouts | Ours: unified three-term formula          |              120.000 |          200.000 |                      88.527 |                        88.215 |                         88.838 |                       5.570 |                    23.594 |
|               350 | unseen_layouts | Random Forest (three formula terms)       |              120.000 |          200.000 |                      84.575 |                        83.905 |                         85.245 |                       5.821 |                    19.643 |
|               350 | unseen_layouts | Random Forest (all one-frame observables) |              120.000 |          200.000 |                      81.433 |                        80.260 |                         82.606 |                       5.539 |                    16.500 |
|               350 | unseen_layouts | Random choice (50-seed mean)              |              120.000 |          200.000 |                     103.812 |                       103.451 |                        104.172 |                       8.997 |                    38.879 |
|               350 | unseen_layouts | Full-information one-step oracle          |              120.000 |          200.000 |                      64.932 |                        64.932 |                         64.932 |                       3.572 |                     0.000 |

![完整训练量对比](figures/figure_2_full_training_comparison.png)

## 3. 10%、20%、50%、100%数据量曲线

横轴改用绝对训练场景数，避免“同为100%但80场与120场并不相同”的歧义。

|   study_scenarios | test_scope     |   training_fraction |   absolute_training_scenarios | method                                    |   mean_total_trip_time_mean |   mean_total_trip_time_std |   mean_total_trip_time_ci_low |   mean_total_trip_time_ci_high |
|------------------:|:---------------|--------------------:|------------------------------:|:------------------------------------------|----------------------------:|---------------------------:|------------------------------:|-------------------------------:|
|               220 | same_layout    |               0.100 |                             8 | Ours: unified three-term formula          |                      86.995 |                     13.650 |                        77.230 |                         96.760 |
|               220 | same_layout    |               0.100 |                             8 | Random Forest (three formula terms)       |                      85.585 |                     11.063 |                        77.671 |                         93.499 |
|               220 | same_layout    |               0.100 |                             8 | Random Forest (all one-frame observables) |                      83.998 |                     15.352 |                        73.015 |                         94.980 |
|               220 | unseen_layouts |               0.100 |                             8 | Ours: unified three-term formula          |                      81.932 |                      3.240 |                        79.615 |                         84.250 |
|               220 | unseen_layouts |               0.100 |                             8 | Random Forest (three formula terms)       |                      83.436 |                      3.694 |                        80.793 |                         86.079 |
|               220 | unseen_layouts |               0.100 |                             8 | Random Forest (all one-frame observables) |                      83.457 |                      5.668 |                        79.402 |                         87.511 |
|               220 | same_layout    |               0.200 |                            16 | Ours: unified three-term formula          |                      86.366 |                     14.631 |                        75.900 |                         96.833 |
|               220 | same_layout    |               0.200 |                            16 | Random Forest (three formula terms)       |                      85.384 |                     15.589 |                        74.232 |                         96.536 |
|               220 | same_layout    |               0.200 |                            16 | Random Forest (all one-frame observables) |                      81.975 |                     11.565 |                        73.702 |                         90.248 |
|               220 | unseen_layouts |               0.200 |                            16 | Ours: unified three-term formula          |                      81.117 |                      2.139 |                        79.587 |                         82.648 |
|               220 | unseen_layouts |               0.200 |                            16 | Random Forest (three formula terms)       |                      82.260 |                      3.454 |                        79.788 |                         84.731 |
|               220 | unseen_layouts |               0.200 |                            16 | Random Forest (all one-frame observables) |                      78.379 |                      2.649 |                        76.484 |                         80.274 |
|               220 | same_layout    |               0.500 |                            40 | Ours: unified three-term formula          |                      86.853 |                     15.763 |                        75.576 |                         98.129 |
|               220 | same_layout    |               0.500 |                            40 | Random Forest (three formula terms)       |                      85.843 |                     11.434 |                        77.663 |                         94.022 |
|               220 | same_layout    |               0.500 |                            40 | Random Forest (all one-frame observables) |                      79.836 |                     12.478 |                        70.910 |                         88.762 |
|               220 | unseen_layouts |               0.500 |                            40 | Ours: unified three-term formula          |                      80.505 |                      1.949 |                        79.111 |                         81.899 |
|               220 | unseen_layouts |               0.500 |                            40 | Random Forest (three formula terms)       |                      81.073 |                      4.193 |                        78.074 |                         84.072 |
|               220 | unseen_layouts |               0.500 |                            40 | Random Forest (all one-frame observables) |                      78.359 |                      3.707 |                        75.707 |                         81.011 |
|               220 | same_layout    |               1.000 |                            80 | Ours: unified three-term formula          |                      84.768 |                     12.197 |                        76.043 |                         93.492 |
|               220 | same_layout    |               1.000 |                            80 | Random Forest (three formula terms)       |                      83.946 |                     11.330 |                        75.841 |                         92.052 |
|               220 | same_layout    |               1.000 |                            80 | Random Forest (all one-frame observables) |                      78.589 |                      9.841 |                        71.549 |                         85.629 |
|               220 | unseen_layouts |               1.000 |                            80 | Ours: unified three-term formula          |                      79.856 |                      0.000 |                        79.856 |                         79.856 |
|               220 | unseen_layouts |               1.000 |                            80 | Random Forest (three formula terms)       |                      80.367 |                      1.858 |                        79.038 |                         81.697 |
|               220 | unseen_layouts |               1.000 |                            80 | Random Forest (all one-frame observables) |                      77.434 |                      1.574 |                        76.308 |                         78.560 |
|               350 | same_layout    |               0.100 |                            12 | Ours: unified three-term formula          |                      78.918 |                     11.737 |                        70.521 |                         87.314 |
|               350 | same_layout    |               0.100 |                            12 | Random Forest (three formula terms)       |                      80.402 |                      8.006 |                        74.675 |                         86.129 |
|               350 | same_layout    |               0.100 |                            12 | Random Forest (all one-frame observables) |                      80.758 |                      7.563 |                        75.348 |                         86.168 |
|               350 | unseen_layouts |               0.100 |                            12 | Ours: unified three-term formula          |                      89.328 |                      0.499 |                        88.971 |                         89.685 |
|               350 | unseen_layouts |               0.100 |                            12 | Random Forest (three formula terms)       |                      85.228 |                      1.548 |                        84.121 |                         86.336 |
|               350 | unseen_layouts |               0.100 |                            12 | Random Forest (all one-frame observables) |                      83.870 |                      2.595 |                        82.013 |                         85.726 |
|               350 | same_layout    |               0.200 |                            24 | Ours: unified three-term formula          |                      77.870 |                     12.967 |                        68.594 |                         87.146 |
|               350 | same_layout    |               0.200 |                            24 | Random Forest (three formula terms)       |                      80.996 |                      9.152 |                        74.449 |                         87.543 |
|               350 | same_layout    |               0.200 |                            24 | Random Forest (all one-frame observables) |                      78.933 |                      8.246 |                        73.035 |                         84.832 |
|               350 | unseen_layouts |               0.200 |                            24 | Ours: unified three-term formula          |                      88.901 |                      1.481 |                        87.842 |                         89.960 |
|               350 | unseen_layouts |               0.200 |                            24 | Random Forest (three formula terms)       |                      84.753 |                      1.727 |                        83.517 |                         85.988 |
|               350 | unseen_layouts |               0.200 |                            24 | Random Forest (all one-frame observables) |                      83.133 |                      2.259 |                        81.517 |                         84.749 |
|               350 | same_layout    |               0.500 |                            60 | Ours: unified three-term formula          |                      77.845 |                     11.090 |                        69.912 |                         85.778 |
|               350 | same_layout    |               0.500 |                            60 | Random Forest (three formula terms)       |                      79.947 |                     10.094 |                        72.726 |                         87.167 |
|               350 | same_layout    |               0.500 |                            60 | Random Forest (all one-frame observables) |                      79.079 |                     10.146 |                        71.821 |                         86.337 |
|               350 | unseen_layouts |               0.500 |                            60 | Ours: unified three-term formula          |                      87.896 |                      1.176 |                        87.055 |                         88.737 |
|               350 | unseen_layouts |               0.500 |                            60 | Random Forest (three formula terms)       |                      84.922 |                      2.169 |                        83.370 |                         86.473 |
|               350 | unseen_layouts |               0.500 |                            60 | Random Forest (all one-frame observables) |                      81.282 |                      2.649 |                        79.386 |                         83.177 |
|               350 | same_layout    |               1.000 |                           120 | Ours: unified three-term formula          |                      76.913 |                     10.400 |                        69.474 |                         84.353 |
|               350 | same_layout    |               1.000 |                           120 | Random Forest (three formula terms)       |                      77.223 |                      9.546 |                        70.395 |                         84.052 |
|               350 | same_layout    |               1.000 |                           120 | Random Forest (all one-frame observables) |                      76.912 |                      9.334 |                        70.234 |                         83.589 |
|               350 | unseen_layouts |               1.000 |                           120 | Ours: unified three-term formula          |                      88.527 |                      0.435 |                        88.215 |                         88.838 |
|               350 | unseen_layouts |               1.000 |                           120 | Random Forest (three formula terms)       |                      84.575 |                      0.936 |                        83.905 |                         85.245 |
|               350 | unseen_layouts |               1.000 |                           120 | Random Forest (all one-frame observables) |                      81.433 |                      1.640 |                        80.260 |                         82.606 |

![训练数据量曲线](figures/figure_1_training_size_curves.png)

## 4. 与学习模型的配对检验

差值定义为“学习基线耗时减去Ours耗时”，正值对Ours有利。

|   study_scenarios | test_scope     | comparison                      |   mean_delta_seconds |   std_delta_seconds |   ci_low |   ci_high |   repeats |
|------------------:|:---------------|:--------------------------------|---------------------:|--------------------:|---------:|----------:|----------:|
|               220 | same_layout    | ours_favorable_vs_rf_terms      |               -0.821 |               5.894 |   -5.038 |     3.395 |        10 |
|               220 | same_layout    | ours_favorable_vs_rf_observable |               -6.179 |               6.302 |  -10.687 |    -1.670 |        10 |
|               220 | unseen_layouts | ours_favorable_vs_rf_terms      |                0.511 |               1.858 |   -0.818 |     1.841 |        10 |
|               220 | unseen_layouts | ours_favorable_vs_rf_observable |               -2.422 |               1.574 |   -3.548 |    -1.296 |        10 |
|               350 | same_layout    | ours_favorable_vs_rf_terms      |                0.310 |               3.516 |   -2.205 |     2.825 |        10 |
|               350 | same_layout    | ours_favorable_vs_rf_observable |               -0.002 |               4.824 |   -3.453 |     3.449 |        10 |
|               350 | unseen_layouts | ours_favorable_vs_rf_terms      |               -3.951 |               0.953 |   -4.633 |    -3.270 |        10 |
|               350 | unseen_layouts | ours_favorable_vs_rf_observable |               -7.094 |               1.641 |   -8.268 |    -5.920 |        10 |

- 220场、同布局：相对三项RF的Ours有利差值为-0.82 s，95% CI [-5.04, 3.40]，差异不显著；相对全特征RF的Ours有利差值为-6.18 s，95% CI [-10.69, -1.67]，Ours显著更慢。
- 220场、未见布局：相对三项RF的Ours有利差值为0.51 s，95% CI [-0.82, 1.84]，差异不显著；相对全特征RF的Ours有利差值为-2.42 s，95% CI [-3.55, -1.30]，Ours显著更慢。
- 350场、同布局：相对三项RF的Ours有利差值为0.31 s，95% CI [-2.21, 2.83]，差异不显著；相对全特征RF的Ours有利差值为-0.00 s，95% CI [-3.45, 3.45]，差异不显著。
- 350场、未见布局：相对三项RF的Ours有利差值为-3.95 s，95% CI [-4.63, -3.27]，Ours显著更慢；相对全特征RF的Ours有利差值为-7.09 s，95% CI [-8.27, -5.92]，Ours显著更慢。

## 5. 论文主线：固定部署布局

论文主结果聚焦于350场总体实验中的同布局子实验。需要准确表述为：总体实验包含350个物理场景，其中标准3梯、2.5 m门中心距布局共有150场；每次重复使用120场训练、30场独立测试，共进行10次分层重复。不能写成“350个同布局场景”。

### 5.1 与学习模型相当的决策性能

在与实际部署环境一致的3部电梯、2.5 m门中心距布局中，本文提出的统一三项成本模型取得了与学习模型相当的决策性能。Ours的平均到达目标楼层耗时为76.913 s，使用相同三个公式项的随机森林为77.223 s，使用全部单帧可观察特征的随机森林为76.912 s。Ours与全特征随机森林仅相差0.002 s，配对差异的95%置信区间为$[-3.45,3.45]$ s，不存在统计显著差异；与三项随机森林相比，Ours平均快0.31 s，其95%置信区间为$[-2.21,2.83]$ s，同样不存在显著差异。这表明，在目标部署布局内，引入复杂非线性学习模型没有获得稳定的通行效率提升。

### 5.2 人机交互角度的时间—社交成本折中

在通行耗时基本相同的情况下，Ours的平均社交暴露为4.741，低于三项随机森林的5.008和全特征随机森林的4.955，分别降低约5.3%和4.3%。这说明统一成本模型不仅能够维持与学习模型相当的任务效率，还呈现出减少排队接触和社会干扰的趋势。由于目前尚未对社交暴露进行独立的配对显著性检验，该结果应解释为时间—社交成本折中的改善趋势，而非已经证实的显著优势。

### 5.3 创新价值与适用边界

相较于由300棵决策树组成的随机森林，Ours仅包含三个具有明确物理和社会含义的成本项及三个非负权重。每次选梯结果都可以追溯到移动成本、队列成本和电梯状态成本，因而具有更低的计算复杂度、更好的可解释性和更容易验证的单调决策关系。更重要的是，相同的成本结构还可以扩展到轿厢站位选择，而学习基线仅针对排队选梯任务进行拟合。因此，本文的贡献并非宣称在所有未知布局上超越学习模型，而是在固定部署布局中，以显著更简单、可解释且可跨任务复用的结构，达到与复杂学习模型相当的效率。

建议论文主张为：

> **Comparable task efficiency with substantially improved interpretability and cross-task reusability under the target deployment layout.**

不应表述为“Ours显著优于学习模型”。跨布局结果作为补充压力测试如实报告，用于说明固定权重模型的适用边界；220场结果作为样本规模稳健性实验放入补充材料。Oracle仅为使用完整反事实结果的不可部署下界，不能用于宣称Ours接近理论最优。
