# 占用压力—情境冲突统一二项模型：独立权重训练报告

## 1. 模型

两个场景统一使用旧三项模型的第2、3项：

$$
J_s(c)=w_{\mathrm{occ}}^s\,\phi_{\mathrm{occ}}^s(c)
+\left(1-w_{\mathrm{occ}}^s\right)\phi_{\mathrm{ctx}}^s(c),
\qquad s\in\{Q,P\}.
$$

排队的占用压力是可见队长饱和函数，情境冲突是归一化楼层差与方向冲突；站位的占用压力是最近人员距离饱和函数，情境冲突是角落距离与固定人流走廊冲突。所有项均为无量纲成本，越小越好。

## 2. 数据隔离

- 排队：352个开发场景和88个验证场景共同用于权重选择，220个测试场景只用于一次最终评价。候梯楼层均衡覆盖1–11层，每个场景保留三扇门的同一物理状态反事实结果。
- 站位：按几何布局组划分，31个开发组用于权重搜索，7个锁定组只用于最终评价；同一几何组不会跨集合。
- 权重网格步长为0.005。没有强制非零权重；若数据支持单项，最优解允许落在0或1。
- 配对置信区间使用10000次按独立场景／几何组聚类bootstrap。

## 3. 独立训练权重

排队：

$$
\boxed{w_{\mathrm{occ}}^Q=0.530,\qquad
w_{\mathrm{ctx}}^Q=0.470}.
$$

站位：

$$
\boxed{w_{\mathrm{occ}}^P=0.925,\qquad
w_{\mathrm{ctx}}^P=0.075}.
$$

排队最优点位于占用权重0.530；训练平均耗时相差0.01秒以内的权重区间为0.530–0.540。站位开发集的最高NDCG在占用权重0.925–0.995内完全相同，因此0.925不是精确可辨识的物理比例；少量情境权重主要起打破占用项并列的作用。

## 4. 排队独立测试

| method                                                  |   mean_total_trip_time |   p95_total_trip_time |   mean_social_exposure |   mean_oracle_regret |   oracle_choice_accuracy |
|:--------------------------------------------------------|-----------------------:|----------------------:|-----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle                        |                64.7943 |              135.1750 |                 4.3858 |               0.0000 |                   1.0000 |
| Random Forest (validation-selected observable baseline) |                83.7875 |              210.1375 |                 6.3437 |              18.9932 |                   0.5773 |
| Previous unified three-term formula                     |                88.8693 |              214.8375 |                 6.8453 |              24.0750 |                   0.5682 |
| Ablation: context conflict only                         |                89.1455 |              209.4875 |                 6.6432 |              24.3511 |                   0.5773 |
| Reference: equal two-term weights                       |                89.8648 |              209.4250 |                 6.4586 |              25.0705 |                   0.5545 |
| New occupancy + context two-term model                  |                90.5409 |              209.4250 |                 6.4953 |              25.7466 |                   0.5500 |
| Ablation: occupancy pressure only                       |               101.7625 |              196.4125 |                 7.8237 |              36.9682 |                   0.3773 |
| Random choice (50-seed mean)                            |               103.9608 |              177.5010 |                 9.5263 |              39.1665 |                 nan      |

配对差值定义为“对比方法减新二项模型”；耗时为正表示新二项模型更快：

| method                                                  |   delta_realized_total_trip_time |   ci_low |   ci_high |
|:--------------------------------------------------------|---------------------------------:|---------:|----------:|
| Full-information one-step oracle                        |                         -25.7466 | -31.8741 |  -20.0307 |
| Random Forest (validation-selected observable baseline) |                          -6.7534 | -11.5534 |   -2.2159 |
| Previous unified three-term formula                     |                          -1.6716 |  -5.2330 |    1.6330 |
| Ablation: context conflict only                         |                          -1.3955 |  -4.7674 |    1.8739 |
| Reference: equal two-term weights                       |                          -0.6761 |  -1.9874 |    0.0455 |
| Ablation: occupancy pressure only                       |                          11.2216 |   4.7397 |   17.6855 |
| Random choice (50-seed mean)                            |                          13.4199 |   7.9851 |   18.8075 |

![排队权重搜索](figures/figure_1_queue_weight_search.png)

![排队独立测试](figures/figure_2_queue_test_comparison.png)

## 5. 站位独立测试

| method                                 |   ndcg_at_3 |   choice_regret |   top1_accuracy |   weighted_pairwise_accuracy |
|:---------------------------------------|------------:|----------------:|----------------:|-----------------------------:|
| Pairwise learning-to-rank              |      0.9184 |          0.0562 |          0.7857 |                       0.9322 |
| Previous unified three-term formula    |      0.9153 |          0.0510 |          0.7857 |                       0.9151 |
| New occupancy + context two-term model |      0.8725 |          0.1155 |          0.5714 |                       0.7820 |
| Reference: equal two-term weights      |      0.8719 |          0.1046 |          0.6429 |                       0.8019 |
| Ablation: context conflict only        |      0.8057 |          0.1844 |          0.3929 |                       0.7180 |
| Ablation: occupancy pressure only      |      0.8048 |          0.1155 |          0.5714 |                       0.7205 |

配对差值定义为“对比方法减新二项模型”；NDCG为负表示新二项模型更高：

| method                              |   delta_ndcg_at_3 |   ci_low |   ci_high |
|:------------------------------------|------------------:|---------:|----------:|
| Ablation: occupancy pressure only   |           -0.0677 |  -0.1823 |    0.0097 |
| Ablation: context conflict only     |           -0.0668 |  -0.1397 |   -0.0030 |
| Reference: equal two-term weights   |           -0.0005 |  -0.0467 |    0.0372 |
| Previous unified three-term formula |            0.0428 |  -0.0489 |    0.1231 |
| Pairwise learning-to-rank           |            0.0459 |  -0.0035 |    0.1022 |

![站位权重搜索](figures/figure_3_station_weight_search.png)

![站位独立测试](figures/figure_4_station_test_comparison.png)

## 6. 解释边界

### 6.1 结果判断

- 排队新二项模型为90.541秒，仅情境项为89.145秒。仅情境项相对完整模型的差值为-1.395秒，95% CI [-4.767, 1.874]，不能证明加入占用压力缩短耗时。
- 排队仅占用项为101.763秒；完整模型显著快11.222秒，说明情境冲突是排队性能的核心信息。
- 站位新二项模型NDCG@3为0.8725，仅情境项为0.8057；完整模型显著更高，说明占用压力是站位性能的核心信息。
- 站位仅占用项为0.8048；其与完整模型的差值置信区间跨0，当前7个测试几何组尚不能证明情境项提供稳定增益。
- 因而两场景虽然可以写成相同二项形式，但两项的实证作用不对称：排队主要依赖情境冲突，站位主要依赖占用压力。现有结果不支持宣称“两项在两个场景都不可缺少”。

### 6.2 方法边界

- “仅占用”和“仅情境”是新二项模型的完整消融；旧三项与学习模型是外部参照。
- 权重选择不使用测试集，因此最终测试结果可能低于训练点估计，不能根据测试结果再次调整权重。
- 站位只有7个独立测试几何组，置信区间比排队宽；不显著不等于两种方法完全等价。
- 全信息Oracle读取每扇门的未来反事实耗时，只是不可部署下界。
