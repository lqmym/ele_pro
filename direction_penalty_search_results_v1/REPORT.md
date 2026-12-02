# 排队方向冲突强度搜索报告

## 搜索公式

本实验把排队接入项写成

$$
\phi_A^Q(c;\rho_D)=
\frac{\Delta f(c)+\rho_D\Delta f_{\max} I_Q(c)}
{(1+\rho_D)\Delta f_{\max}}
=
\frac{\delta_Q(c)+\rho_D I_Q(c)}{1+\rho_D}.
$$

其中 $I_Q\in\{0,1\}$ 只是冲突指示量，$\rho_D$ 才是方向冲突相对于最大楼层差的强度。当前公式对应 $\rho_D=1$。原实现中的 $\delta_Q=\Delta f/\Delta f_{\max}$ 已经使用最大楼层差作为分母，因此本次真正需要搜索的是 $\rho_D$，不是重复修改归一化。

## 无测试泄漏的选择过程

1. 对每个 $\rho_D$，只在352个开发场景上搜索三项权重，且每项权重不小于0.10。
2. 用88个验证场景选择 $\rho_D$。
3. 固定 $\rho_D$ 后，用开发+验证的440场重新搜索三项权重。
4. 最后只在220个独立测试场景上评估一次。

验证集选择得到

$$
\boxed{\rho_D=5},
$$

重新拟合后的三项权重为

$$
\boxed{\boldsymbol w_Q=(0.100,\,0.250,\,0.650)}.
$$

当前 $\rho_D=1$ 在相同440场上重新搜索得到的权重为

$$
\boldsymbol w_{Q,\rho=1}=(0.150,\,0.100,\,0.750).
$$

## 独立测试结果

| method                                               |   mean_total_trip_time |   p95_total_trip_time |   mean_oracle_regret |   oracle_choice_accuracy |
|:-----------------------------------------------------|-----------------------:|----------------------:|---------------------:|-------------------------:|
| Full-information one-step oracle                     |                 64.794 |               135.175 |                0     |                    1     |
| Random Forest (full observable; validation-selected) |                 83.787 |               210.137 |               18.993 |                    0.577 |
| Current formula ($\rho_D=1$)                         |                 88.869 |               214.837 |               24.075 |                    0.568 |
| Tuned formula ($\rho_D=5$)                           |                 89.706 |               209.425 |               24.911 |                    0.555 |
| Ablation: no direction penalty ($\rho_D=0$)          |                102.866 |               194.087 |               38.072 |                    0.386 |
| Random choice (50-seed mean)                         |                103.961 |               177.501 |               39.166 |                  nan     |

方向强度优化后的公式为 **89.706 s**，当前 $\rho_D=1$ 公式为 **88.869 s**。逐场配对差值“新公式减当前公式”为 **+0.836 s**，95% bootstrap区间为 **[-1.100, 3.149] s**。

完全删除方向惩罚（$\rho_D=0$）时为 **102.866 s**，相对当前公式增加 **13.997 s**，95%区间为 **[6.709, 21.480] s**。这用于判断方向信息本身是否必要。

验证集预选的完整可观察特征学习模型为 **83.787 s**。新公式减学习模型的配对差值为 **+5.918 s**，95%区间为 **[1.625, 10.457] s**。

![方向强度搜索](figures/figure_1_direction_penalty_search.png)

![独立测试比较](figures/figure_2_test_comparison.png)

## 解释限制

- 将分母改为最大楼层差主要完成量纲归一化；它不会单独改变接入项内三部电梯的排序。
- 能够改变决策的是 $\rho_D$，因为它改变了楼层差和方向冲突之间的相对比例。
- 搜索目标仍是机器人总耗时。如果方向兼容还承担人类可理解性或礼让约束，应将其作为约束或第二评价目标，而不能只凭耗时权重解释。

## 文件

- `rho_search.csv`：逐个方向强度的开发/验证结果。
- `all_development_weight_search.csv`：全部方向强度与权重组合。
- `test_selected_rows.csv`：最终各方法逐场选择。
- `test_summary.csv`：独立测试汇总。
- `paired_comparisons.json`：关键配对bootstrap结果。
