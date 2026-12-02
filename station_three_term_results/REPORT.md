# 电梯站位三项式独立评估

## 结论摘要

- 数据：`training_dataset_merge_new_1102.csv`，共 378 个候选位置、76 个问卷场景。
- 宫格场景数为 2x2：12、2x3：18、3x2：14、3x3：32。所以总体结果不是“纯 3×3”结果，按宫格拆分的结果另见 `subgroup_comparison.csv`。
- 实际只有 38 个独立空间布局；短行程与长行程问卷共享同一布局。因此交叉验证按空间布局分组，而不是只按 `scenario_id` 分组。
- 等权公式相当于固定选择 $w_m=w_s=w_f=1/3$；它并不是“没有参数”。
- 外层交叉验证学习权重相对等权公式的 NDCG@3 变化为 -0.004，选择遗憾变化为 -0.009（负值更好）。
- 外层各折学得权重的平均值为 $(0.220, 0.530, 0.250)$；在全部问卷上重新拟合、仅供后续部署候选的权重为 $(0.150, 0.600, 0.250)$。
- NDCG@3 最高的方法是 Pairwise GBDT（0.895）；选择遗憾最低的方法是 Formula: nested-CV weights（0.060）。
- 在布局聚类配对 bootstrap 下，相对等权公式能稳定提高 NDCG@3 的主要比较模型有 0 个，能稳定降低选择遗憾的有 0 个；“稳定”指差值的 95% 区间不跨 0。

## 被测试的公式

对候选站位 $c$，定义总成本

$$
C(c)=w_m C_m(c)+w_s C_s(c)+w_f C_f(c),
\qquad w_m+w_s+w_f=1,\quad w_i\ge 0.
$$

程序内部用等价的效用 $U(c)=1-C(c)$ 排序，选择 $U(c)$ 最大的位置。

### 1. 当前移动成本

$$
C_m(c)=\frac{L(c)-L_{\min}}{L_{\max}-L_{\min}+\varepsilon}.
$$

$L(c)$ 使用问卷数据中的 `path_length_from_door`，即从门经按钮到站位的路径长度。同一场景内归一化后无量纲，越短越好。

### 2. 当前社交成本

$$
C_s(c)=1-\frac{d_{\min}(c)-d_{\min}^{\mathrm{scene}}}{d_{\max}^{\mathrm{scene}}-d_{\min}^{\mathrm{scene}}+\varepsilon}.
$$

$d_{\min}(c)$ 是候选位置到最近已有人位置的距离。无人在内或所有候选距离相同时，该项对所有候选都记为零成本，不人为制造差异。

### 3. 后续人流干扰成本

$$
C_f(c)=e(\Delta f)\,P_{\mathrm{pass}}(c),\qquad
e(\Delta f)=\min\left(1,\frac{|\Delta f|}{\Delta f_{\mathrm{ref}}}\right),
$$

$$
P_{\mathrm{pass}}(c)=\frac{1}{|Z_c|}\sum_{z\in Z_c}
\frac{\sigma_{dz}(c)}{\sigma_{dz}}.
$$

$Z_c$ 是机器人站定后仍可供后来乘客使用的空位集合；$\sigma_{dz}$ 是门到未来站位 $z$ 的最短路径数，$\sigma_{dz}(c)$ 是其中经过候选位置 $c$ 的路径数。该项明确假设后续至少存在潜在人流。当前乘客位置作为障碍，未来目的位置均匀分布，等长最短路径等概率；入口取门中心正前方最近的可通行格，偶数列时可有两个并列入口。问卷测试中的 $\Delta f_{\mathrm{ref}}=10$ 由数据覆盖范围得到；部署时应由建筑地图/任务范围实时给出，而不是写死。

### 宫格通用性

公式中没有写死 9 个位置或 3×3 坐标。程序根据运行时的 `rows`、`cols` 和当前占用集合生成候选节点、门位置与路径图；前两项在当前候选集合内归一化，第三项在相应的 $r\times c$ 图上计算。因此同一表达式可直接用于方形或矩形宫格。当前问卷能够做实证检验的尺寸为 2×2、2×3、3×2 和 3×3；更大宫格在数学与程序上可计算，但其行为偏好仍需要新增问卷或现场数据验证。

## 评估方法

- 目标是每个场景中的问卷选择分布 `popularity_score`，不是逐行普通分类。
- 五折外层 GroupKFold 按空间布局分组，使成对的短/长行程版本永远位于同一折。
- 权重只在外层训练数据的内层分组验证中选择；测试折不参与选权重。
- 单项基线和“每次删除一项”的消融用于判断三项各自及组合的贡献。
- 所有数据驱动模型只接收最新公式的三个无量纲项，不加入按钮、角落、墙边等旧特征。
- 主比较模型与任务结构对齐：TOPSIS 是多准则决策基线；条件 Logit 直接拟合场景内选择分布；RankSVM 直接学习候选对的相对顺序；成对随机森林和成对 GBDT 提供非线性排序对比。随机排序使用精确期望，不依赖某一次随机抽样。
- 未把普通 Ridge/kNN/随机森林回归作为主要对比，因为它们把同一选择集中的候选行当作普通独立回归样本；未把 MLP/TabTransformer 作为主要对比，因为数据实际上只有 38 个独立空间布局，深度模型的参数规模与有效样本量不匹配。

### 指标选择

1. **NDCG@3（主排序指标，越大越好）**：以问卷得票率作为分级相关性，关注最终最可能被机器人考虑的前三个位置；当候选少于三个时取全部候选。它同时利用第一、第二、第三名信息，不把得票接近的候选武断地变成正负标签。
2. **选择遗憾（主决策指标，越小越好）**：

   $$
   R_s=\max_{c\in\mathcal C_s}y_s(c)-y_s(\hat c_s).
   $$

   它表示模型选中位置相对问卷最优位置损失了多少得票率。即使 Top-1 选错，只要两个位置得票很接近，惩罚也很小。
3. **得票差加权的成对准确率（次指标）**：判断任意两候选的预测先后是否与问卷一致，并用两者得票差加权；差异越明确的候选对权重越大。
4. **Top-1（次指标）**：保留直观的“是否命中第一名”，但不作为单一结论依据。Top-2 没有作为主指标，因为每个场景有 2--9 个候选，在两候选场景中 Top-2 必然等于 1，不具可比性。

预测分数并列时，指标按并列位置随机排列的期望值计算，不再用某一个公式项额外打破并列。95% 区间按 38 个空间布局进行 cluster bootstrap，成对的短/长行程问卷不会被错误地当作独立样本。

## 结果

| 方法 | NDCG@3 | 选择遗憾 | 加权成对准确率 | Top-1 |
| --- | --- | --- | --- | --- |
| Pairwise GBDT | 0.895 | 0.072 | 0.809 | 0.632 |
| Formula: equal weights | 0.890 | 0.069 | 0.817 | 0.678 |
| Conditional logit | 0.888 | 0.063 | 0.812 | 0.658 |
| RankSVM | 0.887 | 0.064 | 0.817 | 0.671 |
| Formula: nested-CV weights | 0.886 | 0.060 | 0.826 | 0.658 |
| Pairwise random forest | 0.883 | 0.075 | 0.813 | 0.632 |
| TOPSIS: equal criteria weights | 0.879 | 0.068 | 0.810 | 0.651 |
| Ablation: without future flow | 0.873 | 0.068 | 0.795 | 0.632 |
| Ablation: without social | 0.771 | 0.123 | 0.653 | 0.559 |
| Only accessibility | 0.771 | 0.118 | 0.644 | 0.566 |
| Only social distance | 0.769 | 0.160 | 0.645 | 0.428 |
| Ablation: without accessibility | 0.755 | 0.173 | 0.626 | 0.398 |
| Random ranking (expected) | 0.653 | 0.260 | 0.500 | 0.237 |
| Only future flow | 0.639 | 0.288 | 0.474 | 0.197 |

NDCG@3、选择遗憾、Top-1 和成对准确率的 bootstrap 95% 区间见 `model_comparison.csv`。逐场景结果见 `scenario_predictions.csv`，相对等权公式的配对差值与区间见 `paired_comparisons_vs_equal_formula.csv`，排序模型各折参数见 `ranking_model_parameters.csv`。

## 跨宫格尺寸泛化

留一宫格尺寸外测会把某一种尺寸的全部场景从训练数据中删除，再用其余宫格学习权重或模型，最后只在从未出现过的尺寸上测试。这比普通随机划分更直接地检验公式能否跨宫格使用。

| 完全留出的宫格 | 方法 | NDCG@3 | 选择遗憾 | Top-1 |
| --- | --- | --- | --- | --- |
| 2x2 | Formula: equal weights | 0.986 | 0.003 | 0.958 |
| 2x2 | Formula: weights learned on other grids | 0.995 | 0.000 | 1.000 |
| 2x3 | Formula: equal weights | 0.895 | 0.126 | 0.611 |
| 2x3 | Formula: weights learned on other grids | 0.936 | 0.067 | 0.722 |
| 3x2 | Formula: equal weights | 0.852 | 0.085 | 0.643 |
| 3x2 | Formula: weights learned on other grids | 0.853 | 0.089 | 0.607 |
| 3x3 | Formula: equal weights | 0.867 | 0.055 | 0.625 |
| 3x3 | Formula: weights learned on other grids | 0.854 | 0.063 | 0.562 |

完整公式、机器学习和消融结果见 `cross_grid_generalization.csv`，按测试场景数加权汇总的结果见 `cross_grid_summary.csv`；每个目标宫格完全留出时得到的训练侧权重见 `cross_grid_weights.csv`。

## 论文图

- `figures/figure_1_overall_comparison.png|pdf`：全部方法总体 NDCG@3 与选择遗憾，并带 bootstrap 95% 区间；
- `figures/figure_2_formula_ablation.png|pdf`：三项删除实验和单项基线；
- `figures/figure_3_within_grid_generalization.png|pdf`：各宫格内部对未见布局的泛化；
- `figures/figure_4_cross_grid_generalization.png|pdf`：某种宫格完全不参与训练时的跨尺寸外推；
- `figures/figure_5_weight_stability.png|pdf`：五折、全数据和跨宫格权重稳定性；
- `figures/figure_6_future_flow_maps.png|pdf`：后续人流项在不同矩形宫格上的无量纲分布。

## 参数应该怎样处理

三项必须先变成同方向、同范围的无量纲量，再谈相加。归一化之后可以直接相加，但这已经隐含了等权参数。更稳妥的做法是：

1. 论文主结果报告外层交叉验证性能，不用“全数据最优准确率”代替泛化性能；
2. 将等权公式作为无需问卷拟合的基线；
3. 将分组交叉验证学出的权重作为数据驱动版本，同时报告各折权重波动；
4. 若学得权重跨折变化很大，说明 76 个场景不足以稳定识别三个权重，此时保留等权或收集更多布局，而不是宣称某个精确小数是固定真值。

## 解释边界

问卷没有直接询问“后续人流经过概率”，因此本结果只能检验这一结构假设与站位偏好的吻合程度，不能单凭该数据证明人流干扰是因果机制。所有对比方法使用完全相同的三个最新公式项，比较的是线性加权与不同数据驱动映射能力，而不是额外信息带来的优势。
