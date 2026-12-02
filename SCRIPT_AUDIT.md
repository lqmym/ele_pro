# 当前脚本审查记录

审查范围：工作区内 51 个 `.py` 文件（包括本次新增的独立评估脚本）。所有文件均可被 Python AST 解析，没有语法错误；这不等于都能直接运行，因为不少旧脚本依赖的 CSV 或第三方包已经不在当前目录。

## 最可能是你忘记的两个入口

### 权重搜索

- `model_train/13.py`：使用当前数据 `training_dataset_merge_new_1102.csv`；在每个 GroupKFold 训练折内以 0.01 步长搜索 `op`、`ps`、`sec` 三个权重，`ac` 被固定为 0。这是当前目录里最符合“权重搜索 + 模型对比”的脚本。
- `model_train/14.py`：也是当前数据，并生成现存的 `selected_models_evaluation_results_new_1208.csv`，但它并没有实际搜索权重。搜索循环已注释，函数内部直接硬编码 `op=0.39, ac=0, ps=0.54, sec=0.07`，还覆盖了文件顶部另一组 `0.1, 0, 0.7, 0.2` 配置。
- `model_train/9.py`：搜索的是公式内部的五个系数，不是总公式的权重，而且读取缺失的旧文件 `training_dataset_merge_new.csv`。
- `evaluation_test/evaluation_confidence_251021_new_data.py`、`model_train/elevator_model.py`、`model_train/train_all_model_old.py`：都包含真正的四权重网格搜索，但读取的分别是缺失的旧版合并数据，不能直接用于当前 `_1102.csv`。

### 模型对比

- `model_train/7.py`：当前 `_1102.csv` 上比较公式、Logistic Regression、Random Forest、XGBoost、LightGBM、MLP、CNN。
- `model_train/10.py`：在上述基础上增加 CatBoost、FT-Transformer、TabNet。
- `model_train/11.py`：尝试增加 rtdl 系列模型与 TabPFN。
- `model_train/13.py`：权重搜索后比较传统模型和若干自定义 PyTorch 网络。
- `model_train/14.py`：最后一次产生现存结果文件的模型对比版本；比较传统模型与自定义的 TabTransformer V2、NeuroGBM、CTL-X、NodeTabTransformer、ConTextTab。
- `model_train/15.py`：只读取 `selected_models_evaluation_results_new_1208.csv` 重新绘图。

`model_train/13.py` 和 `model_train/14.py` 中带论文式名称的网络是文件内自行编写的简化网络，并非相应论文/官方库的可核验复现。因此不宜直接在论文中称为这些方法的正式 SOTA 实现。

## 现有评估的主要方法问题

1. 当前 76 个场景实际只有 38 个不同空间布局。Q1–Q38 是楼层差 2，Q39–Q76 是相同布局的楼层差 10。旧脚本仅按 `scenario_id` 分组，配对布局可能分别进入训练折和测试折，形成近重复信息泄漏。
2. 旧脚本将一个场景内“第一名位置”转成逐行二分类。因为每个场景只有一个正类，普通 accuracy 会被大量非最佳位置抬高。`selected_models_evaluation_results_new_1208.csv` 中公式的 `测试准确率=0.952` 不是场景选对率；其 precision/recall/F1 约 0.882 才等价于当时定义下的 Top-1。
3. `model_train/14.py` 在交叉验证前对全数据执行 `StandardScaler.fit_transform`，存在预处理泄漏。
4. `model_train/14.py` 的函数名和输出文字声称自动寻权重，但实际搜索被注释并硬编码权重。
5. “合理集”由固定阈值 0.8 和相对阈值 0.76 构造。这可以作为自定义指标，但不是独立真值，不能代替直接的场景排序指标。
6. 数据只有 378 行、38 个独立布局。复杂深度网络的参数量远超有效样本量，结果容易不稳定；需要布局分组交叉验证和置信区间。

## 数据与分析脚本

- `data_process/process_surver.py`：Q1–Q38、楼层差 2、每题分母 68，生成 `training_dataset_new_1102.csv`（189 行）。
- `data_process/process_survey_high.py`：相同 38 个布局的长行程版本，场景编号平移为 Q39–Q76、楼层差 10、每题分母 43，生成 `training_dataset_new_high_1102.csv`（189 行）。
- 当前合并文件 `training_dataset_merge_new_1102.csv` 含上述两部分共 378 行；数值相同，`is_wall` 仅有整数/浮点存储类型差异。目录中没有单独的合并脚本。
- `data_visualizations/analyze_correlation.py`：当前合并数据的相关性热力图。
- `scenario_analysis/anaylize_data.py`：当前合并数据的描述统计、场景首选位置和图表分析。
- `kmeans/kmeans_deepseek.py`：根据乘客数、离散程度、门口/中心占用等规则生成布局类别；名字含 kmeans，但主体是特征与规则分类函数，并未执行 KMeans 拟合。

## `model_train` 其余脚本

- `1.py`：旧版不平衡二分类对比；依赖缺失的 `training_dataset_merge_new.csv`。
- `2.py`：增加场景排序/Brier 等指标的旧版对比；依赖缺失旧数据。
- `3.py`：固定公式在全部旧数据上的预测与分场景导出；没有独立测试折。
- `4.py`：固定公式五折结果与逐场景预测导出；依赖缺失旧数据。
- `5.py`：旧版 76 场景全模型五折对比；文件名仍指向缺失旧数据。
- `6.py`：读取目前不存在的 `selected_models_evaluation_results.csv` 绘图。
- `8.py`：公式、传统模型、MLP/CNN 以及不同宫格外部测试；依赖缺失的 `3x3_data.csv`、`2x2_data.csv` 等。
- `9.py`：固定总权重，网格/随机搜索操作、个人空间、安全项的内部系数；依赖缺失旧数据。
- `12.py`：`8.py` 的大幅扩展版，加入 CatBoost、FT-Transformer、TabNet；仍依赖缺失的分宫格 CSV。
- `ppt.py`：生成机器人电梯站位研究演示文稿，不参与训练评估。
- `train_all_model.py`：早期公式、传统分类器、MLP/CNN 汇总训练，并保存 `best_model.pkl`；依赖缺失旧数据。
- `train_all_model_Classification.py`：把位置当多分类目标的早期比较；依赖缺失旧数据。
- `train_all_model_Regression.py`：把 `popularity_score` 当回归目标的早期比较；依赖缺失的 `training_dataset_new.csv`。
- `train_all_model_old.py`：四项公式权重搜索加分类/神经网络对比的完整旧版；依赖缺失旧数据。
- `train_all_model_split_data.py`：按数据比例评估的旧版；依赖缺失旧数据。
- `train_ml_model.py`：Linear/Tree/RF/XGB/SVR/kNN 回归；依赖缺失的 `training_dataset_final.csv`。
- `train_mlp_model.py`：单独训练 MLP 回归；依赖缺失的 `training_dataset_final.csv`。
- `train_cnn_model.py`：单独训练一维 CNN 回归；依赖缺失的 `training_dataset_final.csv`。
- `elevator_model.py`：最早的 Accessibility/Efficiency/Risk/Competition 四权重搜索；依赖缺失的 `training_dataset_merge.csv`。

## `subway_queue` 脚本

这一组处理的是地铁闸机或三电梯门外的排队/调度，不是电梯内问卷站位模型，不能拿它们的权重直接解释站位偏好。

- `Passenger_Flow_rate.py`：地铁出站日志按分钟重采样。
- `generate_subway_data.py`：按固定闸机偏好生成合成出站日志。
- `generate_subway_data_1128.py`：由出站日志构造改进的离散选择训练数据。
- `generate_subway_data_1219.py`：微观到达与排队模拟，输出 `micro_simulation_result.csv`；其中 Windows 风格路径触发无效转义警告。
- `generate_train_data.py`：从出站日志生成五闸机的距离/队列选择数据。
- `get_best_weight.py`：用无截距 Logistic Regression 估计并归一化移动与排队影响。
- `get_best_weight_1.py`：对移动/排队两权重做 0.01 网格搜索。
- `queue_model.py`：用 softmax/cross-entropy 对一个自由权重做递归搜索。
- `visual_analysis.py`：从微观结果重建瞬时队列并画选择概率关系。
- `simulate.py`：无界面的排队仿真和两权重自动搜索。
- `simulate_v1.py`、`simulate_v2.py`、`simulate_v3.py`、`simulate_v4_AOSBP.py`、`simulate_v5_MSF.py`：闸机人流动画/策略逐版演化，后两者分别标为 AOSBP 与 MSF。
- `simulate_elevator.py`：三电梯门外的 SMART/最近楼层/最短队列选择动画。
- `simulate_elevator_v1.py`、`simulate_elevator_v2.py`：三种电梯选择策略的多轮可重复仿真、视频与汇总 CSV。
- `simulate_elevator_v3_1.py`：电梯门外动画的后续性能/渲染版本。

上述 `subway_queue` 数据文件当前均不存在：`subway_exit_log.csv`、`training_dataset_logit.csv`、`micro_simulation_result.csv`。因此依赖它们的脚本现在不能直接运行，需先执行相应数据生成链。

## 本次新增脚本

- `evaluate_station_three_term.py`：不导入任何项目旧脚本，独立读取问卷 CSV；构造最新的无量纲移动、社交、后续人流三项。新版将普通逐行回归/深度网络替换为与“场景内候选排序”对齐的随机期望、TOPSIS、条件 Logit、RankSVM、成对随机森林和成对 GBDT，并保留等权、训练折寻权、单项及删项消融。主指标为 NDCG@3 与选择遗憾，次指标为得票差加权成对准确率与 Top-1；预测并列按期望计分。所有方法都只使用三个最新公式项，并执行重复布局分组的嵌套验证、布局聚类 bootstrap 和留一宫格尺寸外测，输出 300 DPI PNG 与矢量 PDF 论文图。
