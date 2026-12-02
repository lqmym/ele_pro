# 统一交互约束接入模型实验报告

## 模型

两个场景使用相同决策规则：

$$
c_s^*=\arg\min_c A_s(c)
\quad\mathrm{s.t.}\quad
S_s(c)\leq 0.5,\qquad C_s(c)=0.
$$

当不存在同时满足两个约束的候选时，依次最小化：约束违反数量、归一化违反程度、接入代价。该回退规则在测试前固定。

排队使用

$$
A_Q=\frac{\Delta f}{\Delta f_{\max}},\qquad
S_Q=\frac{N_c}{N_c+N_0},\qquad
C_Q=I_Q.
$$

站位使用

$$
A_P=\frac{L_P}{\max_jL_P(j)},\qquad
S_P=\frac{d_0^\gamma}{d_{\min}^\gamma+d_0^\gamma},\qquad
C_P=I_{\mathrm{flow}}.
$$

## 排队独立测试

容量基线使用 $N_0=9$；舒适性敏感版本使用 $N_0=4$。由于 $S_Q\leq0.5\Leftrightarrow N_c\leq N_0$，两者含义明确。

| method                                               |   mean_total_trip_time |   p95_total_trip_time |   mean_visible_queue |   direction_conflict_rate |   social_violation_rate |   fallback_rate |   mean_oracle_regret |
|:-----------------------------------------------------|-----------------------:|----------------------:|---------------------:|--------------------------:|------------------------:|----------------:|---------------------:|
| Full-information one-step oracle                     |                64.7943 |               135.175 |               2.1364 |                    0.3227 |                  0      |        nan      |               0      |
| Random Forest (full observable; validation-selected) |                83.7875 |               210.137 |               2.1682 |                    0.1682 |                  0      |        nan      |              18.9932 |
| Current three-term formula                           |                88.8693 |               214.838 |               2.0955 |                    0.1545 |                  0      |        nan      |              24.075  |
| Constrained access (capacity anchor N0=9)            |                89.1455 |               209.488 |               2.1455 |                    0.15   |                  0      |          0.15   |              24.3511 |
| Ablation: context-constrained access                 |                89.1455 |               209.488 |               2.1455 |                    0.15   |                  0      |          0.15   |              24.3511 |
| Constrained access (comfort anchor N0=4)             |                89.1625 |               207.963 |               2.0682 |                    0.15   |                  0.0227 |          0.1727 |              24.3682 |
| Random choice (50-seed mean)                         |               103.961  |               177.501 |             nan      |                  nan      |                nan      |        nan      |              39.1665 |
| Ablation: access only                                |               105.204  |               203.925 |               2.1409 |                    0.5227 |                  0      |          0      |              40.4102 |

关键耗时配对结果（约束模型减比较方法，单位秒）：

```json
{
  "constraint_capacity_minus_current_three_term": {
    "mean_delta": 0.2761363636363636,
    "ci_low": -2.4865056818181817,
    "ci_high": 3.200028409090909
  },
  "constraint_capacity_minus_learning_observable": {
    "mean_delta": 5.357954545454546,
    "ci_low": 1.0260511363636364,
    "ci_high": 9.998948863636361
  },
  "constraint_capacity_minus_access_only": {
    "mean_delta": -16.05909090909091,
    "ci_low": -22.409176136363637,
    "ci_high": -9.801107954545454
  },
  "constraint_capacity_minus_context_access": {
    "mean_delta": 0.0,
    "ci_low": 0.0,
    "ci_high": 0.0
  },
  "constraint_comfort_minus_current_three_term": {
    "mean_delta": 0.29318181818181815,
    "ci_low": -3.0329829545454543,
    "ci_high": 3.828494318181817
  },
  "constraint_comfort_minus_learning_observable": {
    "mean_delta": 5.375,
    "ci_low": 0.899971590909091,
    "ci_high": 9.981846590909091
  },
  "constraint_comfort_minus_access_only": {
    "mean_delta": -16.042045454545455,
    "ci_low": -22.778465909090908,
    "ci_high": -9.397670454545455
  },
  "constraint_comfort_minus_context_access": {
    "mean_delta": 0.017045454545454513,
    "ci_low": -1.7795454545454545,
    "ci_high": 2.1286363636363603
  },
  "comfort_minus_capacity_social_exposure": {
    "mean_delta": -0.17568814550140238,
    "ci_low": -0.48064132851131547,
    "ci_high": 0.02493418407918118
  },
  "comfort_minus_capacity_visible_queue": {
    "mean_delta": -0.07727272727272727,
    "ci_low": -0.1318181818181818,
    "ci_high": -0.031818181818181815
  }
}
```

锚点敏感性：

|   queue_anchor |   mean_total_trip_time |   mean_visible_queue |   direction_conflict_rate |   social_violation_rate |   fallback_rate |
|---------------:|-----------------------:|---------------------:|--------------------------:|------------------------:|----------------:|
|              2 |                89.3034 |               1.9318 |                      0.15 |                  0.3    |          0.4318 |
|              3 |                89.683  |               2.0227 |                      0.15 |                  0.0909 |          0.2409 |
|              4 |                89.1625 |               2.0682 |                      0.15 |                  0.0227 |          0.1727 |
|              5 |                89.1455 |               2.1455 |                      0.15 |                  0      |          0.15   |
|              6 |                89.1455 |               2.1455 |                      0.15 |                  0      |          0.15   |
|              7 |                89.1455 |               2.1455 |                      0.15 |                  0      |          0.15   |
|              8 |                89.1455 |               2.1455 |                      0.15 |                  0      |          0.15   |
|              9 |                89.1455 |               2.1455 |                      0.15 |                  0      |          0.15   |

![排队比较](figures/figure_1_queue_constrained_comparison.png)

![排队锚点敏感性](figures/figure_2_queue_anchor_sensitivity.png)

## 站位留出问卷测试

| method                                 |   ndcg_at_3 |   choice_regret |   top1_accuracy |   selected_social_cost |   flow_conflict_rate |   social_violation_rate |   fallback_rate |
|:---------------------------------------|------------:|----------------:|----------------:|-----------------------:|---------------------:|------------------------:|----------------:|
| Pairwise learning-to-rank              |      0.9184 |          0.0562 |          0.7857 |               nan      |             nan      |                nan      |        nan      |
| Current unified three-term formula     |      0.9153 |          0.051  |          0.7857 |                 0.4698 |               0.2857 |                  0.2857 |          0.4286 |
| Unified social+flow constrained access |      0.8902 |          0.0904 |          0.6429 |                 0.4737 |               0.2857 |                  0.2857 |          0.4286 |
| Ablation: social-constrained access    |      0.8503 |          0.1341 |          0.5    |                 0.4615 |               0.4286 |                  0.2857 |          0.2857 |
| Current weighted two-term formula      |      0.8499 |          0.0946 |          0.6429 |                 0.4576 |               0.4286 |                  0.2857 |          0.4286 |
| Ablation: flow-constrained access      |      0.8022 |          0.1397 |          0.4286 |                 0.5755 |               0.2857 |                  0.8571 |          0.2857 |
| Ablation: access only                  |      0.6522 |          0.1529 |          0.4286 |                 0.5755 |               0.5714 |                  0.8571 |          0      |

关键NDCG@3配对结果（完整约束模型减比较方法）：

```json
{
  "constraint_full_minus_current_three_term": {
    "mean_delta": -0.025064462376334924,
    "ci_low": -0.0666343412061769,
    "ci_high": 0.011398368243425012
  },
  "constraint_full_minus_current_two_term": {
    "mean_delta": 0.040320362929349304,
    "ci_low": -0.018235757589562127,
    "ci_high": 0.09441011429137457
  },
  "constraint_full_minus_constraint_social_only": {
    "mean_delta": 0.03986947741191741,
    "ci_low": 0.0077272774372257325,
    "ci_high": 0.07541860601066343
  },
  "constraint_full_minus_constraint_flow_only": {
    "mean_delta": 0.08799262184620095,
    "ci_low": 0.028994652941366935,
    "ci_high": 0.15574963668345343
  },
  "constraint_full_minus_access_only": {
    "mean_delta": 0.23796240690487705,
    "ci_low": 0.11129585380024033,
    "ci_high": 0.36959041350910643
  },
  "constraint_full_minus_learning_ltr": {
    "mean_delta": -0.028199671673752178,
    "ci_low": -0.07784413819158616,
    "ci_high": 0.024290317631921767
  }
}
```

![站位比较](figures/figure_3_station_constrained_comparison.png)

## 解释

- 约束模型是否值得采用，不能只看总耗时或NDCG，还必须检查它是否确实降低方向、人流和社交边界违规。
- $N_0=9$ 是容量锚点；$N_0=4$ 只是依据当前常态3--5人队列设置的敏感性版本，不应在没有现场调查时宣称为通用舒适阈值。
- 学习模型仍只作为性能参照，不读取调度接口的条件与多楼层实验保持一致。

## 结论

- 容量锚点 $N_0=9$ 与“只约束方向后最小化楼层差”逐场完全相同，说明当前测试分布中容量社交约束没有被激活。
- 舒适锚点 $N_0=4$ 只带来很小的队列人数和社交暴露变化，耗时与容量版本基本一致，尚不足以构成独立优势。
- 站位完整约束模型显著优于单独社交约束、单独人流约束和仅接入路径，说明社交距离与人流信息都有作用。
- 但站位完整约束模型仍低于旧三项式，而且两者选择后的社交违规率和人流冲突率相同，因此没有形成“更低违规且相近准确率”的Pareto改进。
- 该实验支持保留方向和人流信息，但不支持用当前硬约束规则替代旧三项式。
