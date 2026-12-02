import pandas as pd
import numpy as np
from sklearn.model_selection import GroupKFold
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score
)
import warnings
import math
from functools import lru_cache
import random
warnings.filterwarnings('ignore')


# 公式模型微调--5折交叉验证



# 固定随机种子
np.random.seed(42)
random.seed(42)

# ==========================================================
# --- 0. 公式模型配置 ---
# ==========================================================
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.18),
    'ac': np.float64(0.51),
    'ps': np.float64(0.26),
    'sec': np.float64(0.05)
}

@lru_cache(maxsize=None)
def get_elevator_config(rows, cols):
    rows, cols = int(rows), int(cols)
    coords = {i * cols + j + 1: (j, i) for i in range(rows) for j in range(cols)}
    return coords

def is_wall(pos, rows, cols):
    rows, cols = int(rows), int(cols)
    pos = int(pos)
    config = get_elevator_config(rows, cols)
    if pos not in config: return 0.0
    x, y = config[pos]
    is_corner_flag = (x == 0 or x == cols - 1) and (y == 0 or y == rows - 1)
    on_wall_flag = (x == 0 or x == cols - 1 or y == 0 or y == rows - 1)
    return 1.0 if on_wall_flag and not is_corner_flag else 0.0

def u_op(is_button_pos, dist_to_button):
    return (0.5 * is_button_pos) + (1.0 / (0.1 + dist_to_button))

def u_ac(path_length_from_door, cols):
    center = 0.5 * cols
    return 1.0 / (1.0 + math.exp(-2 * (path_length_from_door - center)))

def u_ps(min_dist_to_occupied, rows, cols):
    if min_dist_to_occupied is None or np.isnan(min_dist_to_occupied):
        min_dist_to_occupied = int(rows) * int(cols)
    diagonal = math.sqrt(int(rows)**2 + int(cols)**2)
    return min_dist_to_occupied / diagonal if diagonal > 0 else 0

def u_sec(is_corner, pos, rows, cols):
    return (0.5 * is_corner) + (0.2 * is_wall(pos, rows, cols))

def calculate_total_score(row, weights):
    pos = row['option_pos']
    score = (
        weights['op'] * u_op(row['is_button_pos'], row['dist_to_button']) +
        weights['ac'] * u_ac(row['path_length_from_door'], row['cols']) +
        weights['ps'] * u_ps(row['min_dist_to_occupied'], row['rows'], row['cols']) +
        weights['sec'] * u_sec(row['is_corner'], pos, row['rows'], row['cols'])
    )
    return score

# ==========================================================
# --- 1. 数据准备 ---
# ==========================================================
print("加载数据...")
try:
    df_full = pd.read_csv('training_dataset_merge_new.csv')
    df_full['rows'] = df_full['rows'].astype(int)
    df_full['cols'] = df_full['cols'].astype(int)
except FileNotFoundError:
    print("错误: 'training_dataset_merge_new.csv' 未找到。")
    exit()

def create_ranking_targets(df):
    df_rank = df.copy()
    df_rank['is_best_position'] = 0
    best_positions = df_rank.groupby('scenario_id')['popularity_score'].idxmax()
    df_rank.loc[best_positions, 'is_best_position'] = 1
    df_rank['in_reasonable_set'] = 0
    for scenario in df_rank['scenario_id'].unique():
        scenario_mask = df_rank['scenario_id'] == scenario
        scenario_data = df_rank[scenario_mask]
        max_score = scenario_data['popularity_score'].max()
        if max_score >= 0.8:
            best_pos = scenario_data['popularity_score'].idxmax()
            df_rank.loc[best_pos, 'in_reasonable_set'] = 1
        else:
            threshold = max_score * 0.76
            reasonable_positions = scenario_data[scenario_data['popularity_score'] >= threshold].index
            df_rank.loc[reasonable_positions, 'in_reasonable_set'] = 1
    return df_rank

df_full = create_ranking_targets(df_full)
all_scenario_ids = df_full['scenario_id'].unique()
np.random.shuffle(all_scenario_ids)  # 随机打乱

# 数据比例 - 只使用100%数据
data_ratios = [1.0]
selected_features = [
    'layout_category', 'dist_to_door', 'dist_to_button',
    'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
    'is_button_pos', 'rows', 'cols', 'option_pos'
]

# 存储所有结果
all_results_list = []
all_predictions_list = []

# ==========================================================
# --- 2. 公式模型评估函数（按场景ID计算指标）---
# ==========================================================

def evaluate_fixed_formula_model_with_predictions(X_data, y_best, y_reasonable, groups, fixed_weights, data_ratio):
    group_kfold = GroupKFold(n_splits=5)
    metrics = {k: [] for k in ['acc', 'prec', 'rec', 'f1', 'reasonable_acc']}
    fold_predictions = []
    
    for fold, (train_idx, test_idx) in enumerate(group_kfold.split(X_data, y_best, groups)):
        X_test = X_data.iloc[test_idx].copy()
        y_test = y_best.iloc[test_idx]
        y_test_reasonable = y_reasonable.iloc[test_idx]
        groups_test = groups.iloc[test_idx]

        # 计算公式模型得分
        test_scores = X_test.apply(lambda row: calculate_total_score(row, fixed_weights), axis=1)
        
        # 按场景ID计算预测结果
        scenario_predictions = []
        scenario_truth = []
        scenario_reasonable_truth = []
        
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            scenario_data = X_test[mask]
            scenario_y_true = y_test[mask]
            scenario_y_reasonable = y_test_reasonable[mask]
            
            if mask.any():
                # 预测最佳位置
                best_idx = test_scores[mask].idxmax()
                predicted_best = scenario_data.loc[best_idx, 'option_pos']
                
                # 真实最佳位置
                true_best_idx = scenario_y_true[scenario_y_true == 1].index
                if len(true_best_idx) > 0:
                    true_best = scenario_data.loc[true_best_idx[0], 'option_pos']
                    is_correct = 1 if predicted_best == true_best else 0
                    
                    scenario_predictions.append(is_correct)
                    scenario_truth.append(1)  # 每个场景都有一个真实最佳位置
                    
                    # 合理集预测
                    reasonable_truth = scenario_y_reasonable.loc[best_idx]
                    scenario_reasonable_truth.append(reasonable_truth)
        
        # 转换为数组
        scenario_predictions = np.array(scenario_predictions)
        scenario_truth = np.array(scenario_truth)
        scenario_reasonable_truth = np.array(scenario_reasonable_truth)
        
        if len(scenario_predictions) > 0:
            # 计算指标（按场景ID）
            acc = accuracy_score(scenario_truth, scenario_predictions)
            prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
            rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
            f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
            reasonable_acc = scenario_reasonable_truth.mean()
        else:
            acc = prec = rec = f1 = reasonable_acc = 0

        for k, v in zip(['acc', 'prec', 'rec', 'f1', 'reasonable_acc'], [acc, prec, rec, f1, reasonable_acc]):
            metrics[k].append(v)
            
        # 保存详细的预测结果（每个位置）
        # 首先为每个位置设置预测标签
        y_pred = pd.Series(0, index=y_test.index)
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            if mask.any():
                best_idx = test_scores[mask].idxmax()
                y_pred.loc[best_idx] = 1

        fold_df = X_test.copy()
        fold_df['数据比例'] = data_ratio
        fold_df['折数'] = fold + 1
        fold_df['scenario_id'] = groups_test
        fold_df['真实标签_is_best_position'] = y_test
        fold_df['预测标签_is_best_position'] = y_pred
        fold_df['预测得分'] = test_scores
        
        # 预测是否正确（基于场景ID级别）
        # 首先找出每个场景的真实最佳位置和预测最佳位置
        scenario_correctness = {}
        for scenario in groups_test.unique():
            mask = (groups_test == scenario)
            scenario_data = X_test[mask]
            scenario_y_true = y_test[mask]
            
            if mask.any():
                # 预测最佳位置
                best_idx = test_scores[mask].idxmax()
                predicted_best = scenario_data.loc[best_idx, 'option_pos']
                
                # 真实最佳位置
                true_best_idx = scenario_y_true[scenario_y_true == 1].index
                if len(true_best_idx) > 0:
                    true_best = scenario_data.loc[true_best_idx[0], 'option_pos']
                    is_correct = 1 if predicted_best == true_best else 0
                    
                    # 标记该场景的所有位置
                    for idx in scenario_data.index:
                        scenario_correctness[idx] = is_correct
        
        # 应用场景级别的正确性
        fold_df['场景预测是否正确'] = fold_df.index.map(scenario_correctness)
        
        # 合理集标签和预测
        fold_df['合理集标签_in_reasonable_set'] = y_test_reasonable
        
        # 合理集预测是否正确（只有预测为最佳位置时才计算）
        fold_df['合理集预测是否正确'] = np.where(
            y_pred == 1, 
            (y_test_reasonable == 1).astype(int), 
            np.nan  # 只有预测为最佳位置时才计算合理集预测
        )
        
        fold_predictions.append(fold_df)

    # 合并所有折的预测结果
    all_fold_predictions = pd.concat(fold_predictions, ignore_index=True)
    
    return {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "测试准确率": np.mean(metrics['acc']),
        "测试精确率": np.mean(metrics['prec']),
        "测试召回率": np.mean(metrics['rec']),
        "测试F1": np.mean(metrics['f1']),
        "测试AUC": np.nan,
        "测试合理集准确率": np.mean(metrics['reasonable_acc']),
        "数据比例": data_ratio
    }, all_fold_predictions

# ==========================================================
# --- 3. 主循环：只使用100%数据 ---
# ==========================================================
for ratio in data_ratios:
    n_scenarios = int(len(all_scenario_ids) * ratio)
    selected_scenarios = all_scenario_ids[:n_scenarios]  # 已打乱，取前 n 个
    df_sub = df_full[df_full['scenario_id'].isin(selected_scenarios)].copy()
    print(f"\n{'='*60}")
    print(f"📊 评估数据比例: {ratio*100:.0f}% ({len(selected_scenarios)} 个场景, {len(df_sub)} 行)")

    y_best = df_sub['is_best_position']
    y_reasonable = df_sub['in_reasonable_set']
    X = df_sub[selected_features]
    groups = df_sub['scenario_id']

    # 公式模型评估（返回指标和预测结果）
    formula_res, predictions_df = evaluate_fixed_formula_model_with_predictions(
        X, y_best, y_reasonable, groups, FIXED_FORMULA_WEIGHTS, ratio
    )
    
    all_results_list.append(formula_res)
    all_predictions_list.append(predictions_df)
    
    print(f"✅ 公式模型评估完成 - 准确率: {formula_res['测试准确率']:.4f}, 合理集准确率: {formula_res['测试合理集准确率']:.4f}")

# 构建结果 DataFrame
results_df = pd.DataFrame(all_results_list)
print("\n" + "="*60)
print("📈 公式模型评估结果汇总:")
print("="*60)
for _, row in results_df.iterrows():
    print(f"数据比例: {row['数据比例']*100:.0f}%")
    print(f"  准确率: {row['测试准确率']:.4f}")
    print(f"  精确率: {row['测试精确率']:.4f}")
    print(f"  召回率: {row['测试召回率']:.4f}")
    print(f"  F1分数: {row['测试F1']:.4f}")
    print(f"  合理集准确率: {row['测试合理集准确率']:.4f}")
    print()

# 合并所有预测结果
all_predictions_df = pd.concat(all_predictions_list, ignore_index=True)

# 添加原始数据集的其他列
additional_columns = [col for col in df_full.columns if col not in all_predictions_df.columns]
if additional_columns:
    # 通过索引合并其他列
    merged_predictions = all_predictions_df.merge(
        df_full[['scenario_id', 'option_pos'] + additional_columns], 
        on=['scenario_id', 'option_pos'], 
        how='left'
    )
else:
    merged_predictions = all_predictions_df

# 重新排列列，让关键列在前面
key_columns = [
    '数据比例', '折数', 'scenario_id', 'option_pos', 
    '真实标签_is_best_position', '预测标签_is_best_position', '场景预测是否正确',
    '合理集标签_in_reasonable_set', '合理集预测是否正确', '预测得分'
]
other_columns = [col for col in merged_predictions.columns if col not in key_columns]
final_columns = key_columns + other_columns

final_predictions_df = merged_predictions[final_columns]

# 保存预测结果到CSV文件
output_filename = 'formula_model_predictions_detailed.csv'
final_predictions_df.to_csv(output_filename, index=False, encoding='utf-8-sig')

print(f"✅ 预测结果已保存到: {output_filename}")
print(f"📊 预测结果文件包含 {len(final_predictions_df)} 行数据")
print(f"📋 包含的列: {list(final_predictions_df.columns)}")

# 显示一些统计信息
print("\n📊 预测结果统计:")
print(f"总场景数: {len(all_scenario_ids)}")
print(f"正确预测的场景数: {final_predictions_df['场景预测是否正确'].sum()}")
print(f"场景级别准确率: {final_predictions_df['场景预测是否正确'].mean():.4f}")

# 合理集预测统计（只考虑预测为最佳位置的情况）
reasonable_predictions = final_predictions_df[final_predictions_df['预测标签_is_best_position'] == 1]
if len(reasonable_predictions) > 0:
    print(f"合理集预测准确率: {reasonable_predictions['合理集预测是否正确'].mean():.4f}")
else:
    print("合理集预测: 无预测为最佳位置的数据")

# 保存评估指标到CSV
metrics_filename = 'formula_model_metrics.csv'
results_df.to_csv(metrics_filename, index=False, encoding='utf-8-sig')
print(f"📈 评估指标已保存到: {metrics_filename}")

print("\n🎯 公式模型评估完成！")