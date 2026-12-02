# 统一三项模型：数据量、验证比例与布局泛化实验

## 1. 固定模型

本实验使用已确认的三项成本：

$$
J_s(c)=w_1^s\phi_1^s(c)+w_2^s\phi_2^s(c)+w_3^s\phi_3^s(c),
\qquad \sum_{k=1}^3w_k^s=1,\quad w_k^s\geq0.10.
$$

排队三项为：

$$
\phi_1^Q(c)=\frac{d(p_{\mathrm{obs}},p_{\mathrm{door}}(c))}{\max_j d(p_{\mathrm{obs}},p_{\mathrm{door}}(j))},
\qquad
\phi_2^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},
$$

$$
\phi_3^Q(c)=\frac{\delta_Q(c)+I_Q(c)}{2},
\qquad
\delta_Q(c)=\frac{\left|r(f_c)-r(f_w)\right|}{\max\left(r(f_w)-r(f_{\min}),\,r(f_{\max})-r(f_w)\right)}.
$$

其中容量 $C=9$；$I_Q(c)=0$ 表示轿厢位于正确接近侧，且其显示方向为空闲或与机器人目标方向一致，否则为1。排队项只使用厅外一帧可观察信息。

站位三项为：

$$
\phi_1^P(c)=\frac{d_{\mathrm{path}}(e,c)}{\max_j d_{\mathrm{path}}(e,j)},
\qquad
\phi_2^P(c)=\frac{d_0}{d_{\mathrm{near}}(c)+d_0},
$$

$$
\phi_3^P(c)=\frac{\delta_P(c)+I_P(c)}{2}.
$$

其中 $d_0=1.2\,\mathrm{m}$；$\delta_P$ 是到最近角落距离相对该宫格最大值的归一化结果，$I_P=1$ 表示候选格位于假设的人流中心通道，否则为0。

## 2. 防止结果导向调整

- 电梯数量预先固定为2、3、4部，门中心距预先固定为2.0、2.5、3.0米，共9种布局。
- 排队开发、验证和测试场景分别独立生成，最终测试集不参与权重、Random Forest参数或场景分布选择。
- 数据量和验证比例的所有预设档位均完整报告，不根据哪一档更有利于Ours进行删选。
- 站位使用所有38个几何组进行逐组外部验证；每个问卷场景都在其所属组被留出时接受测试。

## 3. 排队数据设计

| 集合 | 场景数 | 唯一内容数 |
|---|---:|---:|
| 开发 | 720 | 720 |
| 验证 | 360 | 360 |
| 测试 | 360 | 360 |

每个布局 × 候梯楼层组合在测试集中包含4个独立场景。建筑楼层为1–12层，不含0层或地下层；双向候梯楼层覆盖2–11层，避开只能单向出行的端点层。每个场景对全部候选门运行相同物理状态下的反事实仿真。

测试负载分布：

| 负载   |   场景数 |
|:-------|---------:|
| high   |       69 |
| low    |      136 |
| medium |      155 |

测试客流分布：

| 客流      |   场景数 |
|:----------|---------:|
| balanced  |      180 |
| down_peak |       90 |
| up_peak   |       90 |

测试集上下行方向、兼容电梯数量和运动电梯数量均有覆盖；逐项统计见`validation_checks.json`。方向模式在2、3、4部电梯布局中分别覆盖4、8、16种。

## 4. 全数据训练得到的排队权重

在$w_k\geq0.10$、步长0.05的120组合法权重中，直接最小化开发集与验证集合并后的平均到达目标楼层耗时；验证集耗时、社交暴露和固定权重顺序只用于完全并列时的确定性破同分。锁定测试集不参与搜索。

$$
\boxed{\boldsymbol{w}_Q=(0.250,\;0.400,\;0.350)}.
$$

## 5. 排队最终锁定测试

| method                                    |   mean_total_trip_time |   p95_total_trip_time |   mean_social_exposure |   mean_oracle_regret |   oracle_choice_accuracy |
|:------------------------------------------|-----------------------:|----------------------:|-----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle          |                62.1632 |              126.6875 |                 3.5360 |               0.0000 |                   1.0000 |
| Random Forest (all one-frame observables) |                72.0993 |              187.3000 |                 4.8235 |               9.9361 |                   0.7056 |
| Random Forest (three formula terms)       |                75.5160 |              190.1875 |                 5.2251 |              13.3528 |                   0.6500 |
| Ablation: terms 1 + 3                     |                79.6458 |              195.8750 |                 5.5401 |              17.4826 |                   0.6278 |
| Ablation: term 3 only                     |                81.6444 |              202.4000 |                 5.8984 |              19.4812 |                   0.6389 |
| Ours: trained unified three-term formula  |                81.9396 |              200.2125 |                 5.7863 |              19.7764 |                   0.5972 |
| Ablation: terms 2 + 3                     |                82.7181 |              201.1625 |                 5.8871 |              20.5549 |                   0.5917 |
| Ablation: terms 1 + 2                     |                99.3590 |              186.4375 |                 7.9907 |              37.1958 |                   0.4056 |
| Ablation: term 2 only                     |               101.8417 |              186.4375 |                 7.9942 |              39.6785 |                   0.3917 |
| Random choice (50-seed mean)              |               102.2889 |              168.8910 |                 9.5647 |              40.1257 |                 nan      |
| Ablation: term 1 only                     |               102.5312 |              193.5125 |                 9.5546 |              40.3681 |                   0.3528 |

配对差值为“对比方法减Ours”，正数表示Ours更快：

| method                                    |   delta_seconds_vs_ours |   ci_low |   ci_high |
|:------------------------------------------|------------------------:|---------:|----------:|
| Full-information one-step oracle          |                -19.7764 | -23.8505 |  -15.8451 |
| Random Forest (all one-frame observables) |                 -9.8403 | -13.6503 |   -6.2131 |
| Random Forest (three formula terms)       |                 -6.4236 | -10.0972 |   -2.7527 |
| Ablation: terms 1 + 3                     |                 -2.2938 |  -4.6195 |   -0.1409 |
| Ablation: term 3 only                     |                 -0.2951 |  -3.1689 |    2.5910 |
| Ablation: terms 2 + 3                     |                  0.7785 |  -2.2669 |    3.7792 |
| Ablation: terms 1 + 2                     |                 17.4194 |  12.5594 |   22.3820 |
| Ablation: term 2 only                     |                 19.9021 |  13.8500 |   25.7023 |
| Random choice (50-seed mean)              |                 20.3493 |  16.3635 |   24.1731 |
| Ablation: term 1 only                     |                 20.5917 |  15.1451 |   25.9914 |

![最终测试](figures/figure_4_queue_final_test.png)

## 6. 排队训练数据量曲线

| budget   | method_key      |   training_scenarios |   development_scenarios |   validation_scenarios |   mean_total_trip_time |   std_across_training_samples |
|:---------|:----------------|---------------------:|------------------------:|-----------------------:|-----------------------:|------------------------------:|
| small    | ours_three_term |             180.0000 |                 90.0000 |                90.0000 |                82.1861 |                        1.5744 |
| small    | rf_terms        |             180.0000 |                 90.0000 |                90.0000 |                78.9608 |                        0.6353 |
| small    | rf_observable   |             180.0000 |                 90.0000 |                90.0000 |                74.7431 |                        0.9902 |
| quarter  | ours_three_term |             270.0000 |                180.0000 |                90.0000 |                81.2172 |                        0.5793 |
| quarter  | rf_terms        |             270.0000 |                180.0000 |                90.0000 |                77.9368 |                        1.4127 |
| quarter  | rf_observable   |             270.0000 |                180.0000 |                90.0000 |                74.3151 |                        1.2204 |
| half     | ours_three_term |             540.0000 |                360.0000 |               180.0000 |                81.2186 |                        0.5708 |
| half     | rf_terms        |             540.0000 |                360.0000 |               180.0000 |                76.6771 |                        0.9555 |
| half     | rf_observable   |             540.0000 |                360.0000 |               180.0000 |                73.3060 |                        0.2702 |
| full     | ours_three_term |            1080.0000 |                720.0000 |               360.0000 |                81.9396 |                        0.0000 |
| full     | rf_terms        |            1080.0000 |                720.0000 |               360.0000 |                75.5160 |                        0.0000 |
| full     | rf_observable   |            1080.0000 |                720.0000 |               360.0000 |                72.0993 |                        0.0000 |

![数据量曲线](figures/figure_1_queue_data_scaling.png)

## 7. 排队验证集比例敏感性

固定每个布局—楼层分层12个训练场景，比较16.7%、33.3%和50.0%验证比例：

| allocation          | method_key      |   development_scenarios |   validation_scenarios |   mean_total_trip_time |   std_across_training_samples |
|:--------------------|:----------------|------------------------:|-----------------------:|-----------------------:|------------------------------:|
| small_validation    | ours_three_term |                900.0000 |               180.0000 |                81.9396 |                        0.0000 |
| small_validation    | rf_terms        |                900.0000 |               180.0000 |                75.6719 |                        0.8286 |
| small_validation    | rf_observable   |                900.0000 |               180.0000 |                73.0564 |                        0.7313 |
| standard_validation | ours_three_term |                720.0000 |               360.0000 |                81.9396 |                        0.0000 |
| standard_validation | rf_terms        |                720.0000 |               360.0000 |                75.6843 |                        0.6512 |
| standard_validation | rf_observable   |                720.0000 |               360.0000 |                73.1049 |                        0.4712 |
| large_validation    | ours_three_term |                540.0000 |               540.0000 |                81.9396 |                        0.0000 |
| large_validation    | rf_terms        |                540.0000 |               540.0000 |                75.2729 |                        0.2467 |
| large_validation    | rf_observable   |                540.0000 |               540.0000 |                73.0039 |                        0.4285 |

![验证比例](figures/figure_2_queue_validation_allocation.png)

验证比例实验只能判断稳定性；不能选择其中最有利的一档作为新的正式结果。

## 8. 不同电梯数量和间距

| method                                    |   elevator_count |   door_spacing |   mean_total_trip_time |   mean_social_exposure |   scenarios |
|:------------------------------------------|-----------------:|---------------:|-----------------------:|-----------------------:|------------:|
| Full-information one-step oracle          |                2 |         2.0000 |                63.2500 |                 3.5423 |          40 |
| Full-information one-step oracle          |                2 |         2.5000 |                56.9375 |                 3.3835 |          40 |
| Full-information one-step oracle          |                2 |         3.0000 |                89.1312 |                 6.5876 |          40 |
| Full-information one-step oracle          |                3 |         2.0000 |                66.2313 |                 3.9254 |          40 |
| Full-information one-step oracle          |                3 |         2.5000 |                62.1375 |                 3.6492 |          40 |
| Full-information one-step oracle          |                3 |         3.0000 |                61.7125 |                 3.0860 |          40 |
| Full-information one-step oracle          |                4 |         2.0000 |                51.1437 |                 2.2966 |          40 |
| Full-information one-step oracle          |                4 |         2.5000 |                54.9813 |                 2.5300 |          40 |
| Full-information one-step oracle          |                4 |         3.0000 |                53.9438 |                 2.8234 |          40 |
| Ours: trained unified three-term formula  |                2 |         2.0000 |                74.9125 |                 5.0302 |          40 |
| Ours: trained unified three-term formula  |                2 |         2.5000 |                73.1188 |                 5.0082 |          40 |
| Ours: trained unified three-term formula  |                2 |         3.0000 |               112.0375 |                10.6579 |          40 |
| Ours: trained unified three-term formula  |                3 |         2.0000 |                87.4250 |                 6.5172 |          40 |
| Ours: trained unified three-term formula  |                3 |         2.5000 |                84.4000 |                 5.9985 |          40 |
| Ours: trained unified three-term formula  |                3 |         3.0000 |                77.2250 |                 4.7955 |          40 |
| Ours: trained unified three-term formula  |                4 |         2.0000 |                81.4875 |                 5.5928 |          40 |
| Ours: trained unified three-term formula  |                4 |         2.5000 |                68.9375 |                 3.2916 |          40 |
| Ours: trained unified three-term formula  |                4 |         3.0000 |                77.9125 |                 5.1848 |          40 |
| Random choice (50-seed mean)              |                2 |         2.0000 |                92.3464 |                 7.6555 |          40 |
| Random choice (50-seed mean)              |                2 |         2.5000 |                90.4190 |                 8.5320 |          40 |
| Random choice (50-seed mean)              |                2 |         3.0000 |               116.4536 |                12.1526 |          40 |
| Random choice (50-seed mean)              |                3 |         2.0000 |               104.9616 |                 9.7984 |          40 |
| Random choice (50-seed mean)              |                3 |         2.5000 |               109.3405 |                10.6241 |          40 |
| Random choice (50-seed mean)              |                3 |         3.0000 |               105.3298 |                 9.2756 |          40 |
| Random choice (50-seed mean)              |                4 |         2.0000 |               101.6860 |                 9.7492 |          40 |
| Random choice (50-seed mean)              |                4 |         2.5000 |                98.5000 |                 8.6749 |          40 |
| Random choice (50-seed mean)              |                4 |         3.0000 |               101.5631 |                 9.6196 |          40 |
| Random Forest (all one-frame observables) |                2 |         2.0000 |                65.7375 |                 3.9913 |          40 |
| Random Forest (all one-frame observables) |                2 |         2.5000 |                62.9500 |                 4.2536 |          40 |
| Random Forest (all one-frame observables) |                2 |         3.0000 |               102.2875 |                 8.4764 |          40 |
| Random Forest (all one-frame observables) |                3 |         2.0000 |                83.8312 |                 6.7854 |          40 |
| Random Forest (all one-frame observables) |                3 |         2.5000 |                70.7313 |                 5.3561 |          40 |
| Random Forest (all one-frame observables) |                3 |         3.0000 |                70.5000 |                 3.6897 |          40 |
| Random Forest (all one-frame observables) |                4 |         2.0000 |                59.0812 |                 2.8284 |          40 |
| Random Forest (all one-frame observables) |                4 |         2.5000 |                66.2875 |                 3.3688 |          40 |
| Random Forest (all one-frame observables) |                4 |         3.0000 |                67.4875 |                 4.6621 |          40 |
| Random Forest (three formula terms)       |                2 |         2.0000 |                68.3625 |                 3.8966 |          40 |
| Random Forest (three formula terms)       |                2 |         2.5000 |                67.6813 |                 4.5438 |          40 |
| Random Forest (three formula terms)       |                2 |         3.0000 |               103.1437 |                 8.7135 |          40 |
| Random Forest (three formula terms)       |                3 |         2.0000 |                84.8625 |                 6.8605 |          40 |
| Random Forest (three formula terms)       |                3 |         2.5000 |                74.4313 |                 5.3669 |          40 |
| Random Forest (three formula terms)       |                3 |         3.0000 |                78.6625 |                 5.1384 |          40 |
| Random Forest (three formula terms)       |                4 |         2.0000 |                65.6375 |                 4.0050 |          40 |
| Random Forest (three formula terms)       |                4 |         2.5000 |                67.2438 |                 3.4331 |          40 |
| Random Forest (three formula terms)       |                4 |         3.0000 |                69.6188 |                 5.0688 |          40 |

![布局分层](figures/figure_3_queue_layouts.png)

## 9. 站位全数据分组交叉验证

对每个几何组，使用其余37组训练，并只在当前留出组评价；数据量曲线中的较小比例从外层训练组按宫格尺寸分层抽取。

全部问卷数据拟合得到的最终部署权重为

$$
\boxed{\boldsymbol{w}_P=(0.200,\;0.700,\;0.100)}.
$$

该权重只供最终部署；下表各外部验证折均在排除留出组后重新训练，未把测试组标签泄漏给权重搜索。

|   training_fraction | method                                   |   ndcg_at_3 |   ndcg_std |   choice_regret |   top1_accuracy |   weighted_pairwise_accuracy |   test_groups |
|--------------------:|:-----------------------------------------|------------:|-----------:|----------------:|----------------:|-----------------------------:|--------------:|
|              0.2500 | Pairwise learning-to-rank                |      0.9039 |     0.0883 |          0.0668 |          0.7105 |                       0.8445 |            38 |
|              0.2500 | Ours: trained unified three-term formula |      0.9111 |     0.0865 |          0.0523 |          0.7474 |                       0.8575 |            38 |
|              0.5000 | Pairwise learning-to-rank                |      0.9152 |     0.0853 |          0.0459 |          0.7737 |                       0.8606 |            38 |
|              0.5000 | Ours: trained unified three-term formula |      0.9209 |     0.0811 |          0.0442 |          0.7763 |                       0.8666 |            38 |
|              0.7500 | Pairwise learning-to-rank                |      0.9258 |     0.0793 |          0.0382 |          0.7868 |                       0.8818 |            38 |
|              0.7500 | Ours: trained unified three-term formula |      0.9261 |     0.0763 |          0.0394 |          0.7921 |                       0.8740 |            38 |
|              1.0000 | Pairwise learning-to-rank                |      0.9219 |     0.0862 |          0.0370 |          0.7895 |                       0.8743 |            38 |
|              1.0000 | Ours: trained unified three-term formula |      0.9287 |     0.0778 |          0.0358 |          0.8026 |                       0.8767 |            38 |

全量训练时，正差值均表示Ours更好；置信区间按38个几何组做配对簇bootstrap：

| metric                     |   favorable_delta_ours_vs_ltr |   ci_low |   ci_high |   geometry_groups |
|:---------------------------|------------------------------:|---------:|----------:|------------------:|
| NDCG@3                     |                        0.0067 |  -0.0141 |    0.0270 |                38 |
| Top-1 accuracy             |                        0.0132 |  -0.0658 |    0.0921 |                38 |
| Weighted pairwise accuracy |                        0.0024 |  -0.0426 |    0.0479 |                38 |
| Choice regret reduction    |                        0.0012 |  -0.0176 |    0.0196 |                38 |

![站位数据量](figures/figure_5_station_data_scaling.png)

## 10. 完全未见宫格尺寸泛化

| heldout_grid   | method                                   |   ndcg_at_3 |   choice_regret |   top1_accuracy |   test_scenarios |   training_groups |   w_movement |   w_occupancy |   w_context |
|:---------------|:-----------------------------------------|------------:|----------------:|----------------:|-----------------:|------------------:|-------------:|--------------:|------------:|
| 2x2            | Pairwise learning-to-rank                |      0.9841 |          0.0058 |          0.9167 |               12 |                32 |     nan      |      nan      |    nan      |
| 2x2            | Ours: trained unified three-term formula |      0.9841 |          0.0058 |          0.9167 |               12 |                32 |       0.2000 |        0.7000 |      0.1000 |
| 2x3            | Pairwise learning-to-rank                |      0.9114 |          0.1048 |          0.6667 |               18 |                29 |     nan      |      nan      |    nan      |
| 2x3            | Ours: trained unified three-term formula |      0.9342 |          0.0717 |          0.7778 |               18 |                29 |       0.2000 |        0.7000 |      0.1000 |
| 3x2            | Pairwise learning-to-rank                |      0.9288 |          0.0249 |          0.8571 |               14 |                31 |     nan      |      nan      |    nan      |
| 3x2            | Ours: trained unified three-term formula |      0.9020 |          0.0249 |          0.8571 |               14 |                31 |       0.2000 |        0.7000 |      0.1000 |
| 3x3            | Pairwise learning-to-rank                |      0.8378 |          0.0801 |          0.5938 |               32 |                22 |     nan      |      nan      |    nan      |
| 3x3            | Ours: trained unified three-term formula |      0.8848 |          0.0597 |          0.6250 |               32 |                22 |       0.1500 |        0.7500 |      0.1000 |

![跨宫格尺寸](figures/figure_6_station_cross_grid.png)

## 11. 结论边界

- 排队Ours比50随机种子均值快20.35秒，95%置信区间为[16.36, 24.17]秒，因此已排除“比随机还差”的旧结论。
- 但是三项输入RF仍比Ours快6.42秒，全一帧可观察特征RF快9.84秒；两者置信区间均不跨0。数据量曲线也没有显示Ours在小数据档反超。
- 删除排队第二项后的“一项+三项”比完整式快2.29秒，其比较置信区间不跨0；仅第三项与完整式的差异置信区间跨0。因此，本实验不能证明排队三项全部必要，反而提示当前队列压力项及其线性加权方式需要修改。
- 站位全量分组验证中，Ours的NDCG@3比排序学习高0.0067，但95%置信区间为[-0.0141, 0.0270]，跨0；应表述为“性能相当且更可解释”，不能表述为显著优于学习模型。
- Random Forest只使用机器人在厅外能够获得的一帧信息；全可观察模型额外知道电梯数量与门距，因为这些是部署时可直接测量的静态布局参数。全信息Oracle读取未来真实反事实结果，只作为不可部署下界。
- 因此，当前可支持的创新点是两个场景共享的可解释成本结构及跨宫格迁移，而不是排队耗时达到最优。若论文要求三项均有正贡献，当前旧三项排队模型尚不满足该证据要求。
