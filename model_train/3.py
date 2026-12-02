import pandas as pd
import numpy as np
import warnings
import math
from functools import lru_cache
import random
warnings.filterwarnings('ignore')


# 公式模型微调--使用全部数据进行预测


# 固定随机种子
np.random.seed(42)
random.seed(42)

# ==========================================================
# --- 0. 公式模型配置 ---
# ==========================================================
FIXED_FORMULA_WEIGHTS = {
    'op': np.float64(0.1),
    'ac': np.float64(0.0),
    'ps': np.float64(0.7),
    'sec': np.float64(0.2)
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

# def u_ac(path_length_from_door, cols):
#     center = 0.5 * cols
#     return 1.0 / (1.0 + math.exp(-2 * (path_length_from_door - center)))

def u_ps(min_dist_to_occupied, rows, cols):
    if min_dist_to_occupied is None or np.isnan(min_dist_to_occupied):
        min_dist_to_occupied = int(rows) * int(cols)
    diagonal = math.sqrt(int(rows)**2 + int(cols)**2)
    return min_dist_to_occupied / diagonal if diagonal > 0 else 0

def u_sec(is_corner, pos, rows, cols):
    return (0.5 * is_corner) + (0.2 * is_wall(pos, rows, cols))

def calculate_component_scores(row, weights):
    pos = row['option_pos']
    
    # 计算每个组件的得分
    u_op_score = u_op(row['is_button_pos'], row['dist_to_button'])
    # u_ac_score = u_ac(row['path_length_from_door'], row['cols'])
    u_ps_score = u_ps(row['min_dist_to_occupied'], row['rows'], row['cols'])
    u_sec_score = u_sec(row['is_corner'], pos, row['rows'], row['cols'])
    
    # 计算加权总分
    total_score = (
        weights['op'] * u_op_score +
        # weights['ac'] * u_ac_score +
        weights['ps'] * u_ps_score +
        weights['sec'] * u_sec_score
    )
    
    return u_op_score, u_ac_score, u_ps_score, u_sec_score, total_score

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

print(f"📊 使用全部数据: {len(all_scenario_ids)} 个场景, {len(df_full)} 行")

# ==========================================================
# --- 2. 直接使用全部数据进行预测 ---
# ==========================================================

def predict_with_formula_model(df, fixed_weights):
    # 提取需要的列
    X_data = df[['layout_category', 'dist_to_door', 'dist_to_button',
                'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
                'is_button_pos', 'rows', 'cols', 'option_pos']].copy()
    
    y_best = df['is_best_position']
    y_reasonable = df['in_reasonable_set']
    groups = df['scenario_id']
    
    # 计算组件得分和总得分
    component_scores = X_data.apply(lambda row: calculate_component_scores(row, fixed_weights), axis=1)
    component_df = pd.DataFrame(
        component_scores.tolist(), 
        columns=['u_op_score', 'u_ac_score', 'u_ps_score', 'u_sec_score', 'total_score'],
        index=X_data.index
    )
    
    test_scores = component_df['total_score']
    
    # 按场景ID计算预测结果
    scenario_predictions = []
    scenario_truth = []
    scenario_reasonable_truth = []
    
    # 存储每个场景的预测结果
    scenario_results = {}
    
    for scenario in groups.unique():
        mask = (groups == scenario)
        scenario_data = X_data[mask]
        scenario_y_true = y_best[mask]
        scenario_y_reasonable = y_reasonable[mask]
        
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
                
                # 存储场景结果
                scenario_results[scenario] = {
                    'predicted_best': predicted_best,
                    'true_best': true_best,
                    'is_correct': is_correct,
                    'reasonable_truth': reasonable_truth
                }
    
    # 转换为数组
    scenario_predictions = np.array(scenario_predictions)
    scenario_truth = np.array(scenario_truth)
    scenario_reasonable_truth = np.array(scenario_reasonable_truth)
    
    if len(scenario_predictions) > 0:
        # 计算指标（按场景ID）
        from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
        acc = accuracy_score(scenario_truth, scenario_predictions)
        prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
        rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
        f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
        reasonable_acc = scenario_reasonable_truth.mean()
    else:
        acc = prec = rec = f1 = reasonable_acc = 0
    
    # 为每个位置设置预测标签
    y_pred = pd.Series(0, index=y_best.index)
    for scenario in groups.unique():
        mask = (groups == scenario)
        if mask.any():
            best_idx = test_scores[mask].idxmax()
            y_pred.loc[best_idx] = 1
    
    # 创建详细的预测结果DataFrame - 直接从原始df复制，确保包含所有列
    predictions_df = df.copy()
    predictions_df['预测标签_is_best_position'] = y_pred
    
    # 添加组件得分和总得分
    predictions_df = pd.concat([predictions_df, component_df], axis=1)
    
    # 场景预测是否正确（基于场景ID级别）
    scenario_correctness = {}
    for scenario, result in scenario_results.items():
        mask = (groups == scenario)
        scenario_data = X_data[mask]
        for idx in scenario_data.index:
            scenario_correctness[idx] = result['is_correct']
    
    predictions_df['场景预测是否正确'] = predictions_df.index.map(scenario_correctness)
    
    # 合理集预测是否正确（只有预测为最佳位置时才计算）
    predictions_df['合理集预测是否正确'] = np.where(
        y_pred == 1, 
        (y_reasonable == 1).astype(int), 
        np.nan  # 只有预测为最佳位置时才计算合理集预测
    )
    
    return {
        "模型类型": "公式模型",
        "模型名称": "公式模型 (固定权重)",
        "测试准确率": acc,
        "测试精确率": prec,
        "测试召回率": rec,
        "测试F1": f1,
        "测试AUC": np.nan,
        "测试合理集准确率": reasonable_acc
    }, predictions_df, scenario_results

# ==========================================================
# --- 3. 使用全部数据进行预测 ---
# ==========================================================

# 公式模型预测
formula_res, predictions_df, scenario_results = predict_with_formula_model(
    df_full, FIXED_FORMULA_WEIGHTS
)

print("\n" + "="*60)
print("📈 公式模型评估结果:")
print("="*60)
print(f"准确率: {formula_res['测试准确率']:.4f}")
print(f"精确率: {formula_res['测试精确率']:.4f}")
print(f"召回率: {formula_res['测试召回率']:.4f}")
print(f"F1分数: {formula_res['测试F1']:.4f}")
print(f"合理集准确率: {formula_res['测试合理集准确率']:.4f}")

# 重新排列列，让关键列在前面
key_columns = [
    'scenario_id', 'option_pos', 
    'is_best_position', '预测标签_is_best_position', '场景预测是否正确',
    'in_reasonable_set', '合理集预测是否正确', 
    'u_op_score', 'u_ac_score', 'u_ps_score', 'u_sec_score', 'total_score'
]
other_columns = [col for col in predictions_df.columns if col not in key_columns]
final_columns = key_columns + other_columns

final_predictions_df = predictions_df[final_columns]

# 重命名列使其更清晰
final_predictions_df = final_predictions_df.rename(columns={
    'is_best_position': '真实标签_is_best_position',
    'in_reasonable_set': '合理集标签_in_reasonable_set'
})

# 保存预测结果到CSV文件
output_filename = 'formula_model_predictions_full.csv'
final_predictions_df.to_csv(output_filename, index=False, encoding='utf-8-sig')

print(f"\n✅ 预测结果已保存到: {output_filename}")
print(f"📊 预测结果文件包含 {len(final_predictions_df)} 行数据")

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
metrics_df = pd.DataFrame([formula_res])
metrics_filename = 'formula_model_metrics_full.csv'
metrics_df.to_csv(metrics_filename, index=False, encoding='utf-8-sig')
print(f"📈 评估指标已保存到: {metrics_filename}")

# 保存场景级别的详细结果
scenario_details = []
for scenario, result in scenario_results.items():
    scenario_details.append({
        'scenario_id': scenario,
        'predicted_best_position': result['predicted_best'],
        'true_best_position': result['true_best'],
        'is_correct': result['is_correct'],
        'in_reasonable_set': result['reasonable_truth']
    })

scenario_df = pd.DataFrame(scenario_details)
scenario_filename = 'formula_model_scenario_details.csv'
scenario_df.to_csv(scenario_filename, index=False, encoding='utf-8-sig')
print(f"📋 场景级别详细结果已保存到: {scenario_filename}")

print("\n🎯 公式模型评估完成！")