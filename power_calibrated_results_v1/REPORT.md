# 统一三项模型的幂函数校准验证

## 1. 待验证模型

$$
J_s(c)=\sum_{k=1}^3 w_k^s\left[\phi_k^s(c)\right]^{\alpha_k},
\qquad \alpha_k>0.
$$

排队与站位共享同一个 $\boldsymbol\alpha$，仅场景权重不同。$\alpha_k=1$ 时严格退化为原线性模型。所有权重非负、和为 1，且每项不低于 0.10。

## 2. 无测试泄漏协议

- 指数候选预先固定为 `(0.5, 0.75, 1.0, 1.25, 1.5, 2.0)`，共 216 个三指数组合。
- 排队权重只在 180 个开发场景拟合；指数在另一组 180 个选择场景评价。
- 站位只使用 31 个开发几何组做五折 GroupKFold。
- 双任务共享指数采用等任务权重的 minimax 排名：同时尽量降低排队选择集耗时并提高站位分组交叉验证 NDCG@3，不把秒和 NDCG 直接相加。
- 参数全部锁定后，才生成种子流 `20277911` 的 201 个新排队确认场景。原 201 场测试结果没有参与幂指数选择。
- 站位没有新的问卷，因此原 7 个留出几何组只作为诊断性结果，不能视为模型提出后的全新确认集。

线性恒等响应在选择阶段的排队耗时为 76.218 s，站位分组交叉验证 NDCG@3 为 0.9317。

## 3. 锁定参数

| method                           | alpha           | queue_weights     | station_weights   |
|:---------------------------------|:----------------|:------------------|:------------------|
| Original linear Ours             | (1.0, 1.0, 1.0) | (0.1, 0.2, 0.7)   | (0.2, 0.7, 0.1)   |
| Recalibrated linear model        | (1.0, 1.0, 1.0) | (0.1, 0.2, 0.7)   | (0.2, 0.7, 0.1)   |
| Shared common-exponent model     | (1.0, 1.0, 1.0) | (0.1, 0.2, 0.7)   | (0.2, 0.7, 0.1)   |
| Shared term-specific power model | (1.0, 1.5, 2.0) | (0.1, 0.6, 0.3)   | (0.2, 0.7, 0.1)   |
| Queue-specific power upper bound | (0.5, 2.0, 2.0) | (0.1, 0.65, 0.25) | (0.3, 0.6, 0.1)   |

“Queue-specific power upper bound”允许指数只服务排队任务，因此不属于最终统一模型，只用于判断共享约束的代价。

## 4. 全新排队确认结果

| method                           |   mean_total_trip_time |   p95_total_trip_time |   mean_social_exposure |   mean_oracle_regret |   oracle_choice_accuracy |
|:---------------------------------|-----------------------:|----------------------:|-----------------------:|---------------------:|-------------------------:|
| Queue-specific power upper bound |                 75.902 |                 190.4 |                  4.362 |               13.424 |                    0.652 |
| Shared term-specific power model |                 77.854 |                 194.9 |                  4.593 |               15.376 |                    0.607 |
| Original linear Ours             |                 80.646 |                 198.4 |                  5.233 |               18.168 |                    0.622 |
| Recalibrated linear model        |                 80.646 |                 198.4 |                  5.233 |               18.168 |                    0.622 |
| Shared common-exponent model     |                 80.646 |                 198.4 |                  5.233 |               18.168 |                    0.622 |

配对差值为“对比方法减原线性 Ours”，负值表示幂函数更快：

| method                           |   delta_time_vs_original |   ci_low |   ci_high |
|:---------------------------------|-------------------------:|---------:|----------:|
| Queue-specific power upper bound |                   -4.744 |   -8.983 |    -1.055 |
| Shared term-specific power model |                   -2.792 |   -7.746 |     1.937 |
| Recalibrated linear model        |                    0     |    0     |     0     |
| Shared common-exponent model     |                    0     |    0     |     0     |

![全新确认集耗时](figures/figure_1_queue_confirmation.png)

![配对置信区间](figures/figure_2_queue_paired_intervals.png)

## 5. 站位结果

| method                             |   development_group_cv_ndcg |   diagnostic_test_ndcg |   diagnostic_choice_regret |   diagnostic_top1_accuracy |
|:-----------------------------------|----------------------------:|-----------------------:|---------------------------:|---------------------------:|
| Original linear Ours               |                      0.9317 |                 0.9153 |                      0.051 |                     0.7857 |
| Recalibrated linear model          |                      0.9317 |                 0.9153 |                      0.051 |                     0.7857 |
| Shared common-exponent model       |                      0.9317 |                 0.9153 |                      0.051 |                     0.7857 |
| Shared term-specific power model   |                      0.9343 |                 0.8918 |                      0.051 |                     0.7857 |
| Queue-specific power upper bound   |                      0.9181 |                 0.8929 |                      0.051 |                     0.7857 |
| Station-specific power upper bound |                      0.9349 |                 0.9153 |                      0.051 |                     0.7857 |

开发集的成组交叉验证配对差值定义为“幂模型减重新校准的线性模型”：

| method                             |   delta_cv_ndcg_vs_linear |   ci_low |   ci_high |
|:-----------------------------------|--------------------------:|---------:|----------:|
| Queue-specific power upper bound   |                   -0.0136 |  -0.0302 |   -0.0011 |
| Shared common-exponent model       |                    0      |   0      |    0      |
| Shared term-specific power model   |                    0.0026 |  -0.0049 |    0.0112 |
| Station-specific power upper bound |                    0.0032 |  -0.007  |    0.0137 |

站位应优先解释 development GroupKFold 列；diagnostic test 列来自此前已经定义并看过的 7 个几何组，只用于检查是否出现明显反向结果。

![站位分组验证](figures/figure_3_station_validation.png)

## 6. 响应曲线与选择权衡

![共享幂响应](figures/figure_4_shared_response_curves.png)

![双任务选择权衡](figures/figure_5_cross_task_search.png)

## 7. 结论边界

所有项共用一个指数时，选择规则返回 $p=1$，即数据没有支持统一的整体幂变换。三项分别使用共享指数时，$\boldsymbol\alpha=(1.0,1.5,2.0)$；它在全新排队确认集比原线性模型快 2.792 s，但 95% CI 为 [-7.746, 1.937] s，区间跨 0。站位分组交叉验证只提高 0.0026，95% CI 为 [-0.0049, 0.0112]，同样没有显著证据；旧留出组 NDCG 反而从 0.9153 降至 0.8918。

只针对排队选择的 $\boldsymbol\alpha=(0.5,2.0,2.0)$ 能显著缩短 4.744 s，95% CI [-8.983, -1.055]，但它在站位交叉验证下降 0.0136，95% CI [-0.0302, -0.0011]，说明这一收益来自任务特定校准，不能作为统一模型证据。

因此本轮验证**不支持用幂函数替换当前线性统一公式**。逐项幂变换有排队改善趋势，但未证明能同时改善两个任务；继续提高性能需要检查项间交互或第三项的信息压缩，而不能仅增加逐项非线性。即使后续模型改善，也仍需与只使用三个公式项的树模型以及全原始特征学习模型比较，才能判断剩余差距来自聚合形式还是信息表示。
