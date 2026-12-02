# 统一二项模型实验报告

## 最终测试模型

统一总成本为

$$
J_s(c)=w_A^s\phi_A^s(c)+(1-w_A^s)\phi_B^s(c).
$$

排队场景：

$$
\phi_A^Q(c)=\frac{\delta_Q(c)+\rho_D I_Q(c)}{1+\rho_D},
\qquad
\phi_B^Q(c)=\frac{N_c}{N_c+N_{\mathrm{cap}}}.
$$

站位场景：

$$
\phi_A^P(c)=
\frac{d_{\mathrm E}(p_{\mathrm{door}},p_{\mathrm{button}})+d_{\mathrm E}(p_{\mathrm{button}},p_c)}
{\max_j L_P(j)},
$$

$$
\phi_B^P(c)=
\frac{d_{\mathrm{personal}}^\gamma}
{d_{\min}(c)^\gamma+d_{\mathrm{personal}}^\gamma}.
$$

两边都是“候选接入代价＋当前人际占用压力”，只使用一个场景权重 $w_A^s$。

## 排队场景

方向强度仅用开发/验证数据选择为

$$
\boxed{\rho_D=1.4}.
$$

开发+验证数据重新拟合得到

$$
\boxed{w_A^Q=0.350,\qquad 1-w_A^Q=0.650}.
$$

若取消“两项权重均至少0.10”的约束，自由最优为 $w_A^Q=0.350$。固定当前方向强度 $\rho_D=1$ 时，最优接入权重为 $w_A^Q=0.450$。

| method                                               |   mean_total_trip_time |   p95_total_trip_time |   mean_oracle_regret |   oracle_choice_accuracy |
|:-----------------------------------------------------|-----------------------:|----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle                     |                64.7943 |               135.175 |               0      |                   1      |
| Random Forest (full observable; validation-selected) |                83.7875 |               210.137 |              18.9932 |                   0.5773 |
| Current three-term formula                           |                88.8693 |               214.838 |              24.075  |                   0.5682 |
| Unified two-term ($\rho_D=1.4$)                      |                89.1102 |               208.2   |              24.3159 |                   0.5591 |
| Ablation: access term only                           |                89.1455 |               209.488 |              24.3511 |                   0.5773 |
| Unified two-term ($\rho_D=1$)                        |                90.1818 |               208.2   |              25.3875 |                   0.5545 |
| Ablation: occupancy term only                        |               101.763  |               196.412 |              36.9682 |                   0.3773 |
| Random choice (50-seed mean)                         |               103.961  |               177.501 |              39.1665 |                 nan      |

关键配对结果（前者减后者，单位秒）：

```json
{
  "two_term_minus_three_term": {
    "mean_delta": 0.2409090909090909,
    "ci_low": -3.1763636363636363,
    "ci_high": 3.7397727272727272
  },
  "two_term_minus_access_only": {
    "mean_delta": -0.035227272727272725,
    "ci_low": -3.426164772727273,
    "ci_high": 3.405710227272727
  },
  "two_term_minus_occupancy_only": {
    "mean_delta": -12.652272727272727,
    "ci_low": -19.102386363636363,
    "ci_high": -6.286250000000002
  },
  "two_term_minus_learning": {
    "mean_delta": 5.322727272727272,
    "ci_low": 0.7511363636363636,
    "ci_high": 10.194403409090906
  }
}
```

完整二项式为 **89.110 s**，仅接入项为 **89.145 s**；两者平均只差 **-0.035 s**。逐场选门一致率及胜负次数如下：

| comparison_method                                    |   same_choice_rate |   different_choice_scenarios |   two_term_faster_scenarios |   two_term_slower_scenarios |   mean_two_term_minus_comparison_seconds |
|:-----------------------------------------------------|-------------------:|-----------------------------:|----------------------------:|----------------------------:|-----------------------------------------:|
| Unified two-term ($\rho_D=1$)                        |             0.9273 |                           16 |                           8 |                           8 |                                  -1.0716 |
| Ablation: access term only                           |             0.8    |                           44 |                          19 |                          25 |                                  -0.0352 |
| Ablation: occupancy term only                        |             0.5364 |                          102 |                          72 |                          30 |                                 -12.6523 |
| Current three-term formula                           |             0.8    |                           44 |                          22 |                          22 |                                   0.2409 |
| Random Forest (full observable; validation-selected) |             0.7091 |                           64 |                          30 |                          34 |                                   5.3227 |
| Full-information one-step oracle                     |             0.5545 |                           98 |                           0 |                          97 |                                  24.3159 |
| Random choice (50-seed mean)                         |             0      |                          220 |                         159 |                          61 |                                 -14.8505 |

![排队方向强度搜索](figures/figure_1_queue_rho_search.png)

![排队二项消融](figures/figure_2_queue_two_term_ablation.png)

## 站位场景

开发几何组上得到

$$
\boxed{w_A^P=0.200,\qquad 1-w_A^P=0.800}.
$$

取消正权重约束后的最优值为 $w_A^P=0.200$。

| method                              |   ndcg_at_3 |   choice_regret |   top1_accuracy |   weighted_pairwise_accuracy |
|:------------------------------------|------------:|----------------:|----------------:|-----------------------------:|
| Pairwise learning-to-rank           |      0.9184 |          0.0562 |          0.7857 |                       0.9322 |
| Current unified three-term formula  |      0.9153 |          0.051  |          0.7857 |                       0.9151 |
| Unified two-term formula            |      0.8499 |          0.0946 |          0.6429 |                       0.8612 |
| Ablation: social-distance term only |      0.8048 |          0.1155 |          0.5714 |                       0.7205 |
| Ablation: access path only          |      0.6522 |          0.1529 |          0.4286 |                       0.5663 |

站位NDCG@3配对结果（前者减后者）：

```json
{
  "two_term_minus_three_term": {
    "mean_delta": -0.06538482530568422,
    "ci_low": -0.1454117917158773,
    "ci_high": 0.006501218043348284
  },
  "two_term_minus_access_only": {
    "mean_delta": 0.19764204397552776,
    "ci_low": 0.04215887239198975,
    "ci_high": 0.35306752504441863
  },
  "two_term_minus_social_only": {
    "mean_delta": 0.04507898377430942,
    "ci_low": -0.058624996501944436,
    "ci_high": 0.15986048537623473
  },
  "two_term_minus_learning_ltr": {
    "mean_delta": -0.06852003460310148,
    "ci_low": -0.11833884392449272,
    "ci_high": -0.02183199167373616
  }
}
```

![站位二项消融](figures/figure_3_station_two_term_ablation.png)

## 结论口径

- 排队主指标是独立场景下机器人到达目标楼层的总耗时，越低越好。
- 站位主指标是问卷偏好排序的NDCG@3，越高越好。
- 完整二项模型必须与两个单项消融分别比较；否则不能证明两项都有必要。
- 学习模型只作为同信息或相近信息条件下的性能参照，不属于统一公式的一部分。
- 排队二项式与仅接入项几乎相同，当前耗时实验不能证明队列项带来增益。
- 站位二项式的NDCG@3为 0.8499，低于原三项式的 0.9153；它优于仅路径项，但相对仅社交距离项的提升尚不显著。
- 因此这版二项式可以作为更简洁、跨场景形式更一致的模型，但现有结果不支持宣称其性能优于三项式或学习模型。
