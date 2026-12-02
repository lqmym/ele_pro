# 排队2+3／站位1+2统一二项模型验证

## 1. 站位第一项核对

当前问卷模型的站位第一项不是候选位置到门的直接欧氏距离。它是

$$
L_{\mathrm{via}}(c)
=d_{\mathrm E}(p_{\mathrm{door}},p_{\mathrm{button}})
+d_{\mathrm E}(p_{\mathrm{button}},p_c),
$$

即“门→按钮→候选站位”的两段欧氏距离之和，再除以同场景候选最大值。数据中的 `dist_to_door` 才是候选位置到门的直接欧氏距离。本实验同时测试二者。

## 2. 二项形式

$$
J_s(c)=w_A^s\phi_A^s(c)+(1-w_A^s)\phi_B^s(c).
$$

$\phi_A$ 表示空间接入／到达不利程度：排队侧对应电梯与候梯层的空间和方向关系，站位侧对应机器人从门／按钮到候选站位的移动距离。$\phi_B$ 沿用局部占用压力：排队为可见人数压力，站位为最近人员距离压力。

排队“楼层差除以总楼层”严格写为服务序号差除以总楼层间隔，而不是除以楼层标签：

$$
\delta_G(c)=\frac{|r(f_c)-r(f_{\mathrm{wait}})|}{|\mathcal F|-1}.
$$

类欧氏版本为

$$
\phi_{A,L2}^Q(c)
=\frac{\sqrt{\delta(c)^2+I(c)^2}}{\sqrt 2},
$$

其中 $I(c)$ 是方向／来车侧冲突。它与当前L1形式 $(\delta+I)/2$ 使用完全相同的信息，只改变组合几何。

## 3. 无泄漏选择结果

排队权重在180个开发场景拟合，公式版本在另180个选择场景比较；随后重新锁定权重并生成种子流 `20279911` 的201个全新确认场景。

| formula                                    |   development_spatial_weight |   development_time |   selection_time |   free_development_spatial_weight |   free_selection_time |   final_pooled_spatial_weight |
|:-------------------------------------------|-----------------------------:|-------------------:|-----------------:|----------------------------------:|----------------------:|------------------------------:|
| Current L1 context term                    |                        0.5   |             84.167 |           75.896 |                             1     |                76.653 |                         0.5   |
| L2: local floor gap + direction conflict   |                        0.45  |             84.851 |           76.639 |                             1     |                76.653 |                         0.45  |
| L2: global floor gap + direction conflict  |                        0.35  |             83.218 |           76.74  |                             0.35  |                76.74  |                         0.475 |
| L1: global floor gap + direction conflict  |                        0.375 |             83.744 |           76.762 |                             0.375 |                76.762 |                         0.675 |
| Floor gap / total building intervals       |                        0.5   |            104.562 |           94.706 |                             0     |                91.896 |                         0.125 |
| Floor gap / maximum gap from waiting floor |                        0.35  |            104.562 |           95.124 |                             0     |                91.896 |                         0.1   |

锁定的排队第一项为 **Current L1 context term**。

站位只使用31个开发几何组做五折GroupKFold比较距离定义；主模型按照预先指定的两段式对应关系固定使用“门→按钮→站位”，直接门距只作对照：

| formula                        |   group_cv_ndcg |   final_spatial_weight |   development_ndcg |   free_spatial_weight |   free_development_ndcg |
|:-------------------------------|----------------:|-----------------------:|-------------------:|----------------------:|------------------------:|
| Via-button route distance      |          0.88   |                  0.2   |             0.8922 |                 0.2   |                  0.8922 |
| Direct Euclidean door distance |          0.8094 |                  0.125 |             0.8224 |                 0.075 |                  0.8258 |

锁定的站位第一项为 **Via-button route distance**。原7个留出几何组只作诊断，不能用于反过来更换主模型。

![排队公式选择](figures/figure_1_queue_variant_selection.png)

## 4. 全新排队确认结果

| method                                               |   mean_total_trip_time |   p95_total_trip_time |   mean_social_exposure |   mean_oracle_regret |   oracle_choice_accuracy |
|:-----------------------------------------------------|-----------------------:|----------------------:|-----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle                     |                 63.84  |                132.15 |                  3.889 |                0     |                    1     |
| Two-term: L2: global floor gap + direction conflict  |                 81.564 |                192.65 |                  5.236 |               17.724 |                    0.592 |
| Two-term: Current L1 context term                    |                 82.028 |                192.65 |                  5.628 |               18.188 |                    0.622 |
| Two-term: L1: global floor gap + direction conflict  |                 82.266 |                192.65 |                  5.715 |               18.425 |                    0.622 |
| Two-term: L2: local floor gap + direction conflict   |                 82.721 |                192.65 |                  5.658 |               18.881 |                    0.607 |
| Ablation: spatial term only                          |                 83.309 |                193.65 |                  6.073 |               19.469 |                    0.602 |
| Current unified three-term Ours                      |                 83.601 |                193.65 |                  5.97  |               19.761 |                    0.607 |
| Ablation: occupancy term only                        |                 98.218 |                190.4  |                  7.001 |               34.378 |                    0.398 |
| Two-term: Floor gap / total building intervals       |                 99.997 |                190.4  |                  7.11  |               36.157 |                    0.383 |
| Two-term: Floor gap / maximum gap from waiting floor |                100.068 |                190.4  |                  7.049 |               36.228 |                    0.383 |

配对差值为“其他方法减锁定的二项模型”；正值表示二项模型更快：

| method                                               |   delta_time_vs_proposed |   ci_low |   ci_high |
|:-----------------------------------------------------|-------------------------:|---------:|----------:|
| Full-information one-step oracle                     |                  -18.188 |  -23.57  |   -13.276 |
| Two-term: L2: global floor gap + direction conflict  |                   -0.464 |   -2.82  |     1.53  |
| Two-term: L1: global floor gap + direction conflict  |                    0.238 |   -0.507 |     1.22  |
| Two-term: L2: local floor gap + direction conflict   |                    0.693 |   -0.789 |     2.33  |
| Ablation: spatial term only                          |                    1.281 |   -0.785 |     3.669 |
| Current unified three-term Ours                      |                    1.573 |   -0.428 |     3.99  |
| Ablation: occupancy term only                        |                   16.19  |    9.157 |    23.07  |
| Two-term: Floor gap / total building intervals       |                   17.969 |   11.228 |    24.976 |
| Two-term: Floor gap / maximum gap from waiting floor |                   18.04  |   11.204 |    24.756 |

![排队确认与消融](figures/figure_2_queue_confirmation_ablation.png)

## 5. 站位诊断结果

| method                                   |   ndcg_at_3 |   choice_regret |   top1_accuracy |   weighted_pairwise_accuracy |
|:-----------------------------------------|------------:|----------------:|----------------:|-----------------------------:|
| Current unified three-term Ours          |      0.9153 |          0.051  |          0.7857 |                       0.9151 |
| Two-term: Via-button route distance      |      0.8499 |          0.0946 |          0.6429 |                       0.8612 |
| Two-term: Direct Euclidean door distance |      0.8061 |          0.1576 |          0.4286 |                       0.7406 |
| Ablation: station occupancy term only    |      0.8048 |          0.1155 |          0.5714 |                       0.7205 |
| Ablation: station spatial term only      |      0.6522 |          0.1529 |          0.4286 |                       0.5663 |

![站位距离与消融](figures/figure_3_station_distance_ablation.png)

## 6. 结论边界

纯楼层差版本约为100 s，说明方向信息不能删除。锁定的L1二项排队模型为 82.028 s，当前三项模型为 83.601 s；“当前三项减二项”的配对差为 1.573 s，95% CI [-0.428, 3.990]，区间跨0。L2全局归一化版本为 81.564 s，但它相对锁定L1模型的差异同样不显著，因此不能在看到确认集后改选L2。

站位两段路径二项模型的NDCG@3为 0.8499，明显高于直接门距的 0.8061，证明“门→按钮→站位”比直接欧氏门距更符合现有问卷；但它仍低于当前三项模型的 0.9153。因此方向＋楼层差／门＋按钮路径的两段结构具有可解释对应关系，却没有同时保持两个场景的性能。

本轮结果不支持用“排队2、3／站位1、2”替换正式三项模型，也不修改现有正式文档。它支持两个局部结论：排队空间项必须包含方向，站位移动项应使用经按钮路径而非直接门距。
