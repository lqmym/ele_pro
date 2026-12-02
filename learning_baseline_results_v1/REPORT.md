# 相同可观察信息下的学习式基线实验

## 1. 实验目的

本实验检验统一三项公式是否只是因为缺少强学习基线而显得有效。所有可部署方法在决策时使用相同的一帧可观察信息；学习模型只在离线训练阶段看到结果标签。

排队输入只含门距、门外可见总排队人数、显示楼层与方向、机器人目标方向，以及由这些量计算的三个公式项。模型**不读取**乘客目的楼层、同方向排队人数、未来乘客、轿厢载重、内部按钮、调度计划或真实未来耗时。站位输入只含地图几何、已占位置、门／按钮位置和三个公式项。

## 2. 数据隔离与训练协议

- 排队：180 个开发场景训练，另 180 个独立场景选超参数，201 个锁定场景只作最终测试；每场三部电梯都离线运行一次，形成反事实耗时标签。
- 站位：31 个几何组用于 5 折 GroupKFold 选超参数，7 个完整留出几何组（14 个场景）只作最终测试。相同几何组不会跨训练与测试。
- Random Forest、梯度提升树、MLP 和 Ridge 直接预测候选结果；成对线性 LTR 学习两个候选谁更优。
- 梯度提升采用 scikit-learn HistGradientBoosting；它承担与 XGBoost 相同的树提升基线角色，但不引入额外软件依赖。
- 全信息 Oracle 仅是不可部署下界，不属于学习模型。

开发／选择阶段最终锁定的超参数见 `queue_model_selection.csv` 和 `station_model_selection.csv`。被选配置为：

```json
{
  "queue": {
    "ridge": {
      "alpha": 0.01
    },
    "random_forest": {
      "max_depth": null,
      "min_samples_leaf": 3
    },
    "hist_gradient_boosting": {
      "l2_regularization": 0.0,
      "learning_rate": 0.03,
      "max_leaf_nodes": 15
    },
    "mlp": {
      "alpha": 0.01,
      "hidden_layer_sizes": [
        32,
        16
      ]
    },
    "pairwise_ltr": {
      "C": 10.0
    }
  },
  "station": {
    "ridge": {
      "alpha": 100.0
    },
    "random_forest": {
      "max_depth": null,
      "min_samples_leaf": 3
    },
    "hist_gradient_boosting": {
      "l2_regularization": 1.0,
      "learning_rate": 0.08,
      "max_leaf_nodes": 15
    },
    "mlp": {
      "alpha": 0.01,
      "hidden_layer_sizes": [
        32,
        16
      ]
    },
    "pairwise_ltr": {
      "C": 0.1
    }
  }
}
```

## 3. 排队场景结果

主指标是机器人释放至抵达目标楼层的总耗时。Oracle regret 是相对于同一场景三候选真实最小耗时的差；Oracle choice accuracy 是实际选中最优门的比例。

| method                             |   mean_total_trip_time |   p95_total_trip_time |   mean_social_exposure |   mean_oracle_regret | oracle_choice_accuracy   |
|:-----------------------------------|-----------------------:|----------------------:|-----------------------:|---------------------:|:-------------------------|
| Full-information one-step oracle   |                 64.095 |               138.15  |                  3.825 |                0     | 1.000                    |
| Linear trip-time predictor (Ridge) |                 75.645 |               197.65  |                  5.222 |               11.55  | 0.706                    |
| Random Forest trip-time predictor  |                 77.218 |               197.65  |                  5.364 |               13.123 | 0.697                    |
| Pairwise linear learning-to-rank   |                 77.905 |               203.4   |                  5.332 |               13.81  | 0.726                    |
| Gradient-boosted tree predictor    |                 78.544 |               197.65  |                  5.365 |               14.449 | 0.687                    |
| MLP candidate predictor            |                 80.046 |               203.4   |                  5.619 |               15.95  | 0.657                    |
| Ours: unified three-term formula   |                 82.368 |               204.65  |                  5.829 |               18.272 | 0.677                    |
| Shortest queue                     |                101.467 |               183.65  |                  7.629 |               37.372 | 0.333                    |
| Random choice (20-seed mean)       |                104.331 |               178.262 |                  9.348 |               40.236 |                          |
| Nearest car floor                  |                106.043 |               200.9   |                  9.965 |               41.948 | 0.358                    |

配对差值定义为“基线减 Ours”，小于 0 表示基线更快；置信区间以 201 个独立物理场景为重采样单位：

| method                             |   delta_trip_time_vs_ours |   ci_low |   ci_high |
|:-----------------------------------|--------------------------:|---------:|----------:|
| Full-information one-step oracle   |                   -18.272 |  -23.857 |   -12.993 |
| Linear trip-time predictor (Ridge) |                    -6.723 |  -12.184 |    -1.652 |
| Random Forest trip-time predictor  |                    -5.149 |  -10.264 |    -0.279 |
| Pairwise linear learning-to-rank   |                    -4.463 |   -8.096 |    -0.95  |
| Gradient-boosted tree predictor    |                    -3.823 |   -7.626 |    -0.205 |
| MLP candidate predictor            |                    -2.322 |   -6.913 |     2.266 |
| Shortest queue                     |                    19.1   |   10.961 |    27.01  |
| Random choice (20-seed mean)       |                    21.963 |   16.432 |    27.427 |
| Nearest car floor                  |                    23.675 |   17.34  |    30.085 |

![排队平均耗时](figures/figure_1_queue_mean_trip_time.png)

![排队配对区间](figures/figure_2_queue_paired_intervals.png)

![最佳树模型预测](figures/figure_3_queue_prediction_scatter.png)

![可观察特征重要性](figures/figure_4_queue_feature_importance.png)

## 4. 站位场景结果

NDCG@3 衡量整条候选排序与问卷偏好的符合度，Top-1 accuracy 衡量首选位置是否命中问卷最受欢迎位置，choice regret 衡量所选位置损失的问卷选择份额。

| method                                |   ndcg_at_3 |   choice_regret |   top1_accuracy |   weighted_pairwise_accuracy |
|:--------------------------------------|------------:|----------------:|----------------:|-----------------------------:|
| Pairwise linear learning-to-rank      |      0.9184 |          0.0562 |          0.7857 |                       0.9322 |
| Ours: unified three-term formula      |      0.9153 |          0.051  |          0.7857 |                       0.9151 |
| Gradient-boosted preference predictor |      0.8786 |          0.0649 |          0.5714 |                       0.8754 |
| Random Forest preference predictor    |      0.8727 |          0.0884 |          0.5714 |                       0.8728 |
| MLP preference predictor              |      0.7972 |          0.1397 |          0.4286 |                       0.741  |
| Linear preference predictor (Ridge)   |      0.7612 |          0.1397 |          0.4286 |                       0.7049 |

配对 NDCG 差值定义为“学习基线减 Ours”。由于只有 7 个独立测试几何组，区间采用几何组聚类重采样，统计功效有限：

| method                                |   delta_ndcg_at_3_vs_ours |   ci_low |   ci_high |
|:--------------------------------------|--------------------------:|---------:|----------:|
| Pairwise linear learning-to-rank      |                    0.0031 |  -0.0598 |    0.0694 |
| Gradient-boosted preference predictor |                   -0.0367 |  -0.0973 |    0.0125 |
| Random Forest preference predictor    |                   -0.0425 |  -0.1061 |    0.0116 |
| MLP preference predictor              |                   -0.118  |  -0.1914 |   -0.0467 |
| Linear preference predictor (Ridge)   |                   -0.1541 |  -0.2761 |   -0.0493 |

![站位NDCG](figures/figure_5_station_ndcg.png)

![站位Top-1](figures/figure_6_station_top1.png)

## 5. 解释边界

学习模型的优势是能拟合非线性条件组合；其代价是需要反事实仿真或标注数据、可解释性较弱，并且可能学习当前仿真器的机制偏差。统一公式无需离线大数据、计算量小、每项有明确人机交互含义，因而即使某个学习模型在仿真耗时上更好，也不能直接替代真实机器人部署验证。

若学习基线优于公式，应将结论写成“统一公式提供可解释、无需调度接口的轻量策略，但不是当前仿真中的耗时最优预测器”；若公式持平或更好，则可主张其以更低模型复杂度达到相当性能。站位测试仅有 7 个独立几何组，不能据此宣称深度模型的一般优势或劣势。
