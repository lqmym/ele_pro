# 两场景统一三项公式权重训练报告

## 1. 最终权重

统一成本为

$$
J_s(c)=w_1^s φ_1^s(c)+w_2^s φ_2^s(c)+w_3^s φ_3^s(c),
\quad w_k^s≥0,\quad Σ_k w_k^s=1.
$$

| 场景 | 移动 w1 | 当前拥挤 w2 | 未来事件 w3 | 最终处理 |
|---|---:|---:|---:|---|
| 排队选梯 | 0.333 | 0.333 | 0.333 | 训练候选未通过独立测试门槛 |
| 轿厢站位 | 0.333 | 0.333 | 0.333 | 训练候选未通过独立布局门槛 |

排队开发集候选为 (0.150, 0.650, 0.200)；允许零权重的纯耗时最优解为 (0.150, 0.650, 0.200)。站位开发集候选为 (0.275, 0.675, 0.050)。未通过预先规定的留出门槛时回退等权，不用测试集继续调小数。

## 2. 本次训练使用的最新 A/B 分项

排队：

$$
φ_1^Q(c)=d_{door}(c)/max_j(d_{door}(j)),\qquad
φ_2^Q(c)=min(N_Q(c),C)/C,\qquad
φ_3^Q(c)=τ_{arr}(c)/max_j(τ_{arr}(j)).
$$

第二项使用门外当前可见排队总人数，不因方向改变。第三项只由显示楼层、显示方向、当前候梯层和目标方向计算，不含队列、人员交换、机器人 3 秒登梯或到队尾步行时间。这些机制只进入真实仿真；“最小预计登梯完成时间”强基线会使用同向前方人数和转移时间。

站位：

$$
φ_1^S(c)=d_{path}(c)/max_j(d_{path}(j)),\qquad
φ_2^S(c)=[D_{diag}-min(d_{near}(c),D_{diag})]_+/D_{diag},\qquad
φ_3^S(c)=P_{block}(c)/1.
$$

站位第三项基于“后续会有进入或经过轿厢的人流”的明确假设，实现适用于任意 R×C 网格。

## 3. 数据划分与训练依据

- 排队使用 180 个开发场景搜索，201 个独立场景最终检验。每三个低、中、高负载场景共享同一随机条件，bootstrap 以匹配三元组聚类。
- 排队主目标是释放至目标层平均总耗时；三个部署权重均至少为 0.05，避免未经额外论证直接删除某一项。
- 排队候选需显著快于等权，且不能显著慢于“最小预计登梯完成时间”和“最小方向兼容到达时间”。社交暴露只是次级结果，不参与这一接受门槛。
- 站位项直接从 `training_dataset_merge_new_1102.csv` 的原始问卷重新计算。开发集含 31 个几何组，测试集留出 7 个几何组，覆盖 2×2、2×3、3×2、3×3。
- 站位主指标是 NDCG@3，辅以选择遗憾、Top-1 准确率和加权成对准确率；按几何布局分组可避免近重复布局跨训练/测试泄漏。

## 4. 排队独立测试

| method | weight_move | weight_social | weight_future | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Learned queue weights | 0.1500 | 0.6500 | 0.2000 | 94.7240 | 186.7250 | 3.3107 | 1.0000 |
| Unconstrained time-optimal weights | 0.1500 | 0.6500 | 0.2000 | 94.7240 | 186.7250 | 3.3107 | 1.0000 |
| Equal weights | 0.3333 | 0.3333 | 0.3333 | 95.5377 | 192.7250 | 3.5700 | 1.0000 |
| Minimum estimated time to board | 0.3333 | 0.3333 | 0.3333 | 77.3543 | 182.2250 | 3.4527 | 1.0000 |
| Minimum compatible elevator-arrival time | 0.3333 | 0.3333 | 0.3333 | 94.9257 | 187.2250 | 3.3909 | 1.0000 |

下表为“对比方法减训练候选”，耗时差为正表示训练候选更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure |
| --- | --- | --- | --- | --- |
| Equal weights | 0.8137 | -0.2102 | 1.8109 | 0.2594 |
| Minimum compatible elevator-arrival time | 0.2016 | -1.0944 | 1.4053 | 0.0802 |
| Minimum estimated time to board | -17.3697 | -19.7693 | -14.8845 | 0.1420 |
| Unconstrained time-optimal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

## 5. 站位独立测试

| method | weight_move | weight_social | weight_future | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Learned station weights | 0.2750 | 0.6750 | 0.0500 | 0.8853 | 0.0998 | 0.6429 | 0.8864 |
| Equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8966 | 0.0443 | 0.7143 | 0.8589 |

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret |
| --- | --- | --- | --- | --- |
| Equal weights | 0.0113 | -0.1173 | 0.1223 | -0.0556 |

## 6. 结论边界

权重是当前问卷样本和当前仿真机制下的经验折中，不是物理常数。某一项权重较小不等于该项在概念上无效，只说明它在当前候选分布和优化目标下较少改变排序。新建筑、观察点或人流分布需要外部验证。

![最终权重](figures/figure_1_learned_weights.png)

![排队搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
