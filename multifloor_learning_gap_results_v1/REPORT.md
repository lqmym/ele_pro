# 多候梯楼层下公式与学习模型对比报告

## 结论

机器人候梯楼层不再固定为 6 楼，而是在 1--11 楼之间严格均衡。独立测试集共 220 个场景，每层 20 个；每个场景只含一个机器人并从相同物理状态分别测试三扇门。

多楼层训练得到的三项公式权重为

$$
\boldsymbol{w}_Q=(0.150,\,0.100,\,0.750).
$$

Ours 的平均总耗时为 **88.869 s**。仅使用三个公式项的验证集预选学习模型（Random Forest）为 **84.756 s**，相对 Ours 为 **-4.114 s**；使用完整可观察特征的预选学习模型（Random Forest）为 **83.787 s**，相对 Ours 为 **-5.082 s**。

作为描述性补充，全部预先声明的学习基线中，测试均值最低的是 **MLP (full observable features)：80.810 s**，比 Ours 少 **8.059 s**，逐场差值的 95% bootstrap 区间为 **[-12.696, -3.827] s**。这个“测试集最优”不替代验证集预选结果，以免用测试集反向挑模型。仅三项模型的测试集最低值为 **HistGradientBoosting (three formula terms only)：83.744 s**。

这里的“完整可观察特征”仍不读取电梯调度接口、轿厢载重、乘客目的方向、未来请求或真实 ETA。它只使用当前楼层、方向、机器人起终点、门距、可见队长和三个公式项。

## 实验设计

- 服务楼层仍为 `-1, 1, ..., 12`；机器人候梯起点采用内部楼层 `1--11`。端层不作为候梯起点，以免引入只能单侧接近的特殊初始化机制。
- 开发集 352 场（每层 32 场），验证集 88 场（每层 8 场），独立测试集 220 场（每层 20 场）。
- 开发集用于拟合候选学习模型，验证集只用于超参数和模型族选择；最终模型在 440 场开发+验证训练池上重训，测试集仅使用一次。
- 三个集合中的物理内容哈希交集均为 0；测试场景内容唯一数为 220/220。
- 学习曲线固定同一测试集，使用 440 场训练池的 10%、25%、50%、100%，即 44、110、220、440 场；每个比例在 11 个候梯楼层上等量抽样。10%、25%、50% 各做 10 次独立分层子采样，表中报告均值与子采样标准差；100% 只有一个唯一训练集。
- 学习曲线中的模型族与超参数先由完整开发/验证流程固定，曲线阶段只改变用于最终拟合的场景数；测试集从不参与模型或权重选择。
- “最佳学习模型”按验证集选择，不按测试集倒推。

## 独立测试结果

| method                                          |   mean_total_trip_time |   p95_total_trip_time |   mean_oracle_regret |   oracle_choice_accuracy |
|:------------------------------------------------|-----------------------:|----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle                |                 64.794 |               135.175 |                0     |                    1     |
| MLP (full observable features)                  |                 80.81  |               206.475 |               16.016 |                    0.555 |
| HistGradientBoosting (three formula terms only) |                 83.744 |               206.475 |               18.95  |                    0.555 |
| Random Forest (full observable features)        |                 83.787 |               210.137 |               18.993 |                    0.577 |
| Ridge (full observable features)                |                 83.95  |               208.237 |               19.156 |                    0.573 |
| HistGradientBoosting (full observable features) |                 84.019 |               210.137 |               19.225 |                    0.582 |
| MLP (three formula terms only)                  |                 84.133 |               208.237 |               19.339 |                    0.509 |
| Random Forest (three formula terms only)        |                 84.756 |               208.237 |               19.961 |                    0.55  |
| Pairwise linear LTR (full observable features)  |                 85.907 |               209.425 |               21.113 |                    0.573 |
| Ours: three-term formula w=(0.15, 0.1, 0.75)    |                 88.869 |               214.837 |               24.075 |                    0.568 |
| Pairwise linear LTR (three formula terms only)  |                 92.237 |               216.012 |               27.443 |                    0.555 |
| Ridge (three formula terms only)                |                 93.189 |               209.487 |               28.394 |                    0.523 |
| Random choice (50-seed mean)                    |                103.961 |               177.501 |               39.166 |                  nan     |

正的 `delta_seconds_vs_ours` 表示比 Ours 更慢；负值表示比 Ours 更快。

| method                                          |   delta_seconds_vs_ours |   ci_low |   ci_high |
|:------------------------------------------------|------------------------:|---------:|----------:|
| Full-information one-step oracle                |                 -24.075 |  -30.078 |   -18.597 |
| MLP (full observable features)                  |                  -8.059 |  -12.696 |    -3.827 |
| HistGradientBoosting (three formula terms only) |                  -5.125 |   -9.443 |    -1.08  |
| Random Forest (full observable features)        |                  -5.082 |   -9.253 |    -1.136 |
| Ridge (full observable features)                |                  -4.919 |   -8.705 |    -1.379 |
| HistGradientBoosting (full observable features) |                  -4.85  |   -9.424 |    -0.418 |
| MLP (three formula terms only)                  |                  -4.736 |   -8.653 |    -1.203 |
| Random Forest (three formula terms only)        |                  -4.114 |   -8.827 |     0.468 |
| Pairwise linear LTR (full observable features)  |                  -2.962 |   -6.166 |     0.063 |
| Pairwise linear LTR (three formula terms only)  |                   3.368 |   -0.679 |     7.858 |
| Ridge (three formula terms only)                |                   4.319 |    0.268 |     8.701 |
| Random choice (50-seed mean)                    |                  15.091 |    9.501 |    20.627 |

![主要差距](figures/figure_1_main_learning_gap.png)

## 分楼层结果

图中每个点包含 20 个独立测试场景。它用于检查固定 6 楼是否掩盖了楼层位置效应。

![分楼层表现](figures/figure_2_per_floor_performance.png)

分楼层原始均值见 `performance_by_origin_floor.csv`。

## 数据量曲线

|   training_fraction |   training_scenarios | method_group   | family        |   mean_total_trip_time |   std_total_trip_time |   mean_oracle_regret |   subset_replicates |
|--------------------:|---------------------:|:---------------|:--------------|-----------------------:|----------------------:|---------------------:|--------------------:|
|                0.1  |                   44 | observable     | random_forest |                 83.639 |                 1.378 |               18.845 |                  10 |
|                0.1  |                   44 | ours           | formula       |                 91.273 |                 2.241 |               26.479 |                  10 |
|                0.1  |                   44 | terms          | random_forest |                 86.788 |                 1.907 |               21.994 |                  10 |
|                0.25 |                  110 | observable     | random_forest |                 83.798 |                 1.55  |               19.004 |                  10 |
|                0.25 |                  110 | ours           | formula       |                 90.081 |                 0.891 |               25.287 |                  10 |
|                0.25 |                  110 | terms          | random_forest |                 85.435 |                 1.284 |               20.64  |                  10 |
|                0.5  |                  220 | observable     | random_forest |                 83.713 |                 1.131 |               18.919 |                  10 |
|                0.5  |                  220 | ours           | formula       |                 89.772 |                 1.297 |               24.977 |                  10 |
|                0.5  |                  220 | terms          | random_forest |                 85.363 |                 1.505 |               20.569 |                  10 |
|                1    |                  440 | observable     | random_forest |                 83.787 |                 0     |               18.993 |                   1 |
|                1    |                  440 | ours           | formula       |                 88.869 |                 0     |               24.075 |                   1 |
|                1    |                  440 | terms          | random_forest |                 84.756 |                 0     |               19.961 |                   1 |

![训练数据量曲线](figures/figure_3_training_data_curve.png)

这条曲线回答两个不同问题：仅三项学习模型若优于 Ours，差距来自非线性组合；完整可观察特征模型进一步优于仅三项模型时，差距还来自三个公式项的信息压缩。

## 未见候梯楼层检查

额外把 2、6、10 楼从全部 440 场训练池中删除，只在测试集对应的 60 场上评估。这不是主结果，而是检查模型能否插值到训练时未出现的候梯楼层。

| method                                       |   mean_total_trip_time |   mean_oracle_regret |   oracle_choice_accuracy |   training_scenarios |   test_scenarios |
|:---------------------------------------------|-----------------------:|---------------------:|-------------------------:|---------------------:|-----------------:|
| Random Forest (three formula terms only)     |                 96.487 |               20.85  |                    0.533 |                  320 |               60 |
| Random Forest (full observable features)     |                 96.612 |               20.975 |                    0.517 |                  320 |               60 |
| Ours: three-term formula w=(0.15, 0.1, 0.75) |                101.7   |               26.062 |                    0.45  |                  320 |               60 |

## 可复核文件

- `queue_counterfactuals.csv`：每个场景三扇门的反事实结果。
- `model_tuning.csv`：开发/验证阶段的全部超参数结果。
- `formula_weight_search.csv`：三项权重网格搜索结果。
- `test_selected_rows.csv`：各方法在测试集逐场选择。
- `test_summary.csv`：总体指标。
- `paired_comparisons_vs_ours.csv`：与 Ours 的配对 bootstrap 区间。
- `training_data_curve.csv`：10%、25%、50%、100% 数据量曲线汇总。
- `training_data_curve_replicates.csv`：各训练比例的逐次子采样结果。
- `heldout_floor_generalization.csv`：未见候梯楼层结果。
- `scenario_distribution.csv` 与 `scenario_audit.json`：场景分布及泄漏检查。
