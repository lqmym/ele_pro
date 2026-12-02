




# 自动搜索公式系数最佳值，不改变权重



import pandas as pd
import numpy as np
import warnings
import math
from functools import lru_cache
import random
from itertools import product
import time
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
warnings.filterwarnings('ignore')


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

# 修改效用函数，使其接受可调参数
def u_op(is_button_pos, dist_to_button, op_coeff1, op_coeff2):
    return (op_coeff1 * is_button_pos) + (1.0 / (op_coeff2 + dist_to_button))

def u_ps(min_dist_to_occupied, rows, cols, ps_coeff):
    if min_dist_to_occupied is None or np.isnan(min_dist_to_occupied):
        min_dist_to_occupied = int(rows) * int(cols)
    diagonal = math.sqrt(int(rows)**2 + int(cols)**2)
    return ps_coeff * min_dist_to_occupied / diagonal if diagonal > 0 else 0

def u_sec(is_corner, pos, rows, cols, sec_coeff1, sec_coeff2):
    return (sec_coeff1 * is_corner) + (sec_coeff2 * is_wall(pos, rows, cols))

def calculate_component_scores(row, weights, coefficients):
    pos = row['option_pos']
    
    # 使用可调系数计算每个组件的得分
    u_op_score = u_op(row['is_button_pos'], row['dist_to_button'], 
                     coefficients['op_coeff1'], coefficients['op_coeff2'])
    u_ps_score = u_ps(row['min_dist_to_occupied'], row['rows'], row['cols'],
                     coefficients['ps_coeff'])
    u_sec_score = u_sec(row['is_corner'], pos, row['rows'], row['cols'],
                       coefficients['sec_coeff1'], coefficients['sec_coeff2'])
    
    # 计算加权总分
    total_score = (
        weights['op'] * u_op_score +
        weights['ps'] * u_ps_score +
        weights['sec'] * u_sec_score
    )
    
    return u_op_score, u_ps_score, u_sec_score, total_score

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
# --- 2. 系数搜索函数 ---
# ==========================================================

def evaluate_coefficient_set(coefficients, df, weights):
    """
    评估一组系数的性能
    """
    X_data = df[['layout_category', 'dist_to_door', 'dist_to_button',
                'min_dist_to_occupied', 'is_corner', 'path_length_from_door',
                'is_button_pos', 'rows', 'cols', 'option_pos']].copy()
    
    y_best = df['is_best_position']
    y_reasonable = df['in_reasonable_set']
    groups = df['scenario_id']
    
    # 计算组件得分和总得分
    component_scores = X_data.apply(lambda row: calculate_component_scores(row, weights, coefficients), axis=1)
    component_df = pd.DataFrame(
        component_scores.tolist(), 
        columns=['u_op_score', 'u_ps_score', 'u_sec_score', 'total_score'],
        index=X_data.index
    )
    
    test_scores = component_df['total_score']
    
    # 按场景ID计算预测结果
    scenario_predictions = []
    scenario_truth = []
    scenario_reasonable_truth = []
    
    # 用于计算AUC的预测概率和真实标签
    all_y_true_best = []
    all_y_scores_best = []
    all_y_true_reasonable = []
    all_y_scores_reasonable = []
    
    for scenario in groups.unique():
        mask = (groups == scenario)
        scenario_data = X_data[mask]
        scenario_y_true = y_best[mask]
        scenario_y_reasonable = y_reasonable[mask]
        scenario_scores = test_scores[mask]
        
        if mask.any():
            # 预测最佳位置
            best_idx = scenario_scores.idxmax()
            predicted_best = scenario_data.loc[best_idx, 'option_pos']
            
            # 真实最佳位置
            true_best_idx = scenario_y_true[scenario_y_true == 1].index
            if len(true_best_idx) > 0:
                true_best = scenario_data.loc[true_best_idx[0], 'option_pos']
                is_correct = 1 if predicted_best == true_best else 0
                
                scenario_predictions.append(is_correct)
                scenario_truth.append(1)
                
                # 合理集预测
                reasonable_truth = scenario_y_reasonable.loc[best_idx]
                scenario_reasonable_truth.append(reasonable_truth)
            
            # 收集AUC计算数据
            all_y_true_best.extend(scenario_y_true.tolist())
            all_y_scores_best.extend(scenario_scores.tolist())
            all_y_true_reasonable.extend(scenario_y_reasonable.tolist())
            all_y_scores_reasonable.extend(scenario_scores.tolist())
    
    # 转换为数组
    scenario_predictions = np.array(scenario_predictions)
    scenario_truth = np.array(scenario_truth)
    scenario_reasonable_truth = np.array(scenario_reasonable_truth)
    
    # 计算场景级别指标
    if len(scenario_predictions) > 0:
        acc = accuracy_score(scenario_truth, scenario_predictions)
        prec = precision_score(scenario_truth, scenario_predictions, zero_division=0)
        rec = recall_score(scenario_truth, scenario_predictions, zero_division=0)
        f1 = f1_score(scenario_truth, scenario_predictions, zero_division=0)
        reasonable_acc = scenario_reasonable_truth.mean()
    else:
        acc = prec = rec = f1 = reasonable_acc = 0
    
    # 计算AUC
    try:
        auc_best = roc_auc_score(all_y_true_best, all_y_scores_best)
    except:
        auc_best = 0.5  # 如果无法计算AUC，设为随机水平
    
    try:
        auc_reasonable = roc_auc_score(all_y_true_reasonable, all_y_scores_reasonable)
    except:
        auc_reasonable = 0.5
    
    # 综合评分（加权平均）
    combined_score = (
        0.15 * acc +  # 准确率
        0.20 * prec +  # 精确率
        0.20 * rec +   # 召回率
        0.20 * f1 +    # F1分数
        0.15 * auc_best +  # AUC（最佳位置）
        0.10 * reasonable_acc  # 合理集准确率
    )
    
    return {
        'accuracy': acc,
        'precision': prec,
        'recall': rec,
        'f1': f1,
        'auc_best': auc_best,
        'auc_reasonable': auc_reasonable,
        'reasonable_accuracy': reasonable_acc,
        'combined_score': combined_score
    }

def grid_search_coefficients(df, weights, search_space, n_top=20):
    """
    网格搜索最佳系数组合
    """
    print("🔍 开始网格搜索...")
    print(f"搜索空间大小: {len(list(product(*search_space.values())))} 种组合")
    
    results = []
    total_combinations = len(list(product(*search_space.values())))
    current_combination = 0
    
    start_time = time.time()
    
    # 生成所有可能的系数组合
    for op_coeff1 in search_space['op_coeff1']:
        for op_coeff2 in search_space['op_coeff2']:
            for ps_coeff in search_space['ps_coeff']:
                for sec_coeff1 in search_space['sec_coeff1']:
                    for sec_coeff2 in search_space['sec_coeff2']:
                        current_combination += 1
                        
                        coefficients = {
                            'op_coeff1': op_coeff1,
                            'op_coeff2': op_coeff2,
                            'ps_coeff': ps_coeff,
                            'sec_coeff1': sec_coeff1,
                            'sec_coeff2': sec_coeff2
                        }
                        
                        # 评估当前系数组合
                        metrics = evaluate_coefficient_set(coefficients, df, weights)
                        
                        results.append({
                            'coefficients': coefficients,
                            'accuracy': metrics['accuracy'],
                            'precision': metrics['precision'],
                            'recall': metrics['recall'],
                            'f1': metrics['f1'],
                            'auc_best': metrics['auc_best'],
                            'auc_reasonable': metrics['auc_reasonable'],
                            'reasonable_accuracy': metrics['reasonable_accuracy'],
                            'combined_score': metrics['combined_score']
                        })
                        
                        # 进度显示
                        if current_combination % 100 == 0:
                            elapsed_time = time.time() - start_time
                            progress = current_combination / total_combinations
                            estimated_total = elapsed_time / progress if progress > 0 else 0
                            remaining = estimated_total - elapsed_time
                            
                            print(f"进度: {current_combination}/{total_combinations} "
                                  f"({progress:.1%}) - 预计剩余: {remaining/60:.1f}分钟")
    
    # 按综合评分排序
    results.sort(key=lambda x: x['combined_score'], reverse=True)
    
    print(f"\n✅ 网格搜索完成! 总共测试了 {len(results)} 种系数组合")
    print(f"⏱️ 总耗时: {(time.time() - start_time)/60:.2f} 分钟")
    
    return results[:n_top]

def random_search_coefficients(df, weights, search_space, n_iter=1000, n_top=20):
    """
    随机搜索最佳系数组合（当搜索空间太大时使用）
    """
    print("🔍 开始随机搜索...")
    print(f"搜索迭代次数: {n_iter}")
    
    results = []
    start_time = time.time()
    
    for i in range(n_iter):
        # 随机选择系数
        coefficients = {
            'op_coeff1': random.choice(search_space['op_coeff1']),
            'op_coeff2': random.choice(search_space['op_coeff2']),
            'ps_coeff': random.choice(search_space['ps_coeff']),
            'sec_coeff1': random.choice(search_space['sec_coeff1']),
            'sec_coeff2': random.choice(search_space['sec_coeff2'])
        }
        
        # 评估当前系数组合
        metrics = evaluate_coefficient_set(coefficients, df, weights)
        
        results.append({
            'coefficients': coefficients,
            'accuracy': metrics['accuracy'],
            'precision': metrics['precision'],
            'recall': metrics['recall'],
            'f1': metrics['f1'],
            'auc_best': metrics['auc_best'],
            'auc_reasonable': metrics['auc_reasonable'],
            'reasonable_accuracy': metrics['reasonable_accuracy'],
            'combined_score': metrics['combined_score']
        })
        
        # 进度显示
        if (i + 1) % 100 == 0:
            elapsed_time = time.time() - start_time
            progress = (i + 1) / n_iter
            estimated_total = elapsed_time / progress if progress > 0 else 0
            remaining = estimated_total - elapsed_time
            
            print(f"进度: {i+1}/{n_iter} ({progress:.1%}) - "
                  f"当前最佳综合评分: {max(r['combined_score'] for r in results):.4f} - "
                  f"预计剩余: {remaining/60:.1f}分钟")
    
    # 按综合评分排序
    results.sort(key=lambda x: x['combined_score'], reverse=True)
    
    print(f"\n✅ 随机搜索完成! 总共测试了 {len(results)} 种系数组合")
    print(f"⏱️ 总耗时: {(time.time() - start_time)/60:.2f} 分钟")
    
    return results[:n_top]

# ==========================================================
# --- 3. 定义搜索空间 ---
# ==========================================================

# 定义系数的搜索范围
search_space = {
    # u_op: (op_coeff1 * is_button_pos) + (1.0 / (op_coeff2 + dist_to_button))
    'op_coeff1': [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],  # 原值0.5
    'op_coeff2': [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5],  # 原值0.1
    
    # u_ps: ps_coeff * min_dist_to_occupied / diagonal
    'ps_coeff': [0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5],  # 原值1.0
    
    # u_sec: (sec_coeff1 * is_corner) + (sec_coeff2 * is_wall)
    'sec_coeff1': [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0],  # 原值0.5
    'sec_coeff2': [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]  # 原值0.2
}

# 原始系数（用于基准测试）
original_coefficients = {
    'op_coeff1': 0.5,
    'op_coeff2': 0.1,
    'ps_coeff': 1.0,
    'sec_coeff1': 0.5,
    'sec_coeff2': 0.2
}

# ==========================================================
# --- 4. 执行系数搜索 ---
# ==========================================================

print("="*60)
print("🎯 开始系数优化搜索")
print("="*60)

# 首先测试原始系数的性能
print("\n📊 测试原始系数性能...")
original_metrics = evaluate_coefficient_set(original_coefficients, df_full, FIXED_FORMULA_WEIGHTS)

print(f"原始系数性能:")
print(f"  准确率: {original_metrics['accuracy']:.4f}")
print(f"  精确率: {original_metrics['precision']:.4f}")
print(f"  召回率: {original_metrics['recall']:.4f}")
print(f"  F1分数: {original_metrics['f1']:.4f}")
print(f"  AUC(最佳位置): {original_metrics['auc_best']:.4f}")
print(f"  AUC(合理集): {original_metrics['auc_reasonable']:.4f}")
print(f"  合理集准确率: {original_metrics['reasonable_accuracy']:.4f}")
print(f"  综合评分: {original_metrics['combined_score']:.4f}")

# 计算搜索空间大小
total_combinations = (
    len(search_space['op_coeff1']) * 
    len(search_space['op_coeff2']) * 
    len(search_space['ps_coeff']) * 
    len(search_space['sec_coeff1']) * 
    len(search_space['sec_coeff2'])
)

print(f"\n📈 搜索空间总计: {total_combinations} 种系数组合")

# 根据搜索空间大小选择搜索策略
if total_combinations <= 10000:
    # 网格搜索
    top_results = grid_search_coefficients(df_full, FIXED_FORMULA_WEIGHTS, search_space, n_top=20)
else:
    # 随机搜索（如果搜索空间太大）
    print("搜索空间过大，使用随机搜索...")
    top_results = random_search_coefficients(df_full, FIXED_FORMULA_WEIGHTS, search_space, n_iter=5000, n_top=20)

# ==========================================================
# --- 5. 显示和保存结果 ---
# ==========================================================

print("\n" + "="*60)
print("🏆 最佳系数组合结果")
print("="*60)

# 显示前10个最佳结果
print(f"\n📊 前10个最佳系数组合:")
print("排名 | 综合评分 | 准确率 | 精确率 | 召回率 | F1 | AUC(最佳) | 合理集准确率 | 系数详情")
print("-" * 120)

for i, result in enumerate(top_results[:10], 1):
    coeff = result['coefficients']
    print(f"{i:2d}   | {result['combined_score']:.4f}   | {result['accuracy']:.4f} | {result['precision']:.4f} | "
          f"{result['recall']:.4f} | {result['f1']:.4f} | {result['auc_best']:.4f}   | "
          f"{result['reasonable_accuracy']:.4f}      | "
          f"op({coeff['op_coeff1']:.2f},{coeff['op_coeff2']:.2f}) "
          f"ps({coeff['ps_coeff']:.2f}) "
          f"sec({coeff['sec_coeff1']:.2f},{coeff['sec_coeff2']:.2f})")

# 最佳系数
best_coefficients = top_results[0]['coefficients']
best_metrics = top_results[0]

print(f"\n🎯 最佳系数组合:")
print(f"  u_op: ({best_coefficients['op_coeff1']:.2f} * is_button_pos) + (1.0 / ({best_coefficients['op_coeff2']:.2f} + dist_to_button))")
print(f"  u_ps: {best_coefficients['ps_coeff']:.2f} * min_dist_to_occupied / diagonal")
print(f"  u_sec: ({best_coefficients['sec_coeff1']:.2f} * is_corner) + ({best_coefficients['sec_coeff2']:.2f} * is_wall)")

print(f"\n📈 最佳系数性能:")
print(f"  准确率: {best_metrics['accuracy']:.4f} (原始: {original_metrics['accuracy']:.4f})")
print(f"  精确率: {best_metrics['precision']:.4f} (原始: {original_metrics['precision']:.4f})")
print(f"  召回率: {best_metrics['recall']:.4f} (原始: {original_metrics['recall']:.4f})")
print(f"  F1分数: {best_metrics['f1']:.4f} (原始: {original_metrics['f1']:.4f})")
print(f"  AUC(最佳位置): {best_metrics['auc_best']:.4f} (原始: {original_metrics['auc_best']:.4f})")
print(f"  AUC(合理集): {best_metrics['auc_reasonable']:.4f} (原始: {original_metrics['auc_reasonable']:.4f})")
print(f"  合理集准确率: {best_metrics['reasonable_accuracy']:.4f} (原始: {original_metrics['reasonable_accuracy']:.4f})")
print(f"  综合评分: {best_metrics['combined_score']:.4f} (原始: {original_metrics['combined_score']:.4f})")

# 计算性能提升
accuracy_improvement = best_metrics['accuracy'] - original_metrics['accuracy']
precision_improvement = best_metrics['precision'] - original_metrics['precision']
recall_improvement = best_metrics['recall'] - original_metrics['recall']
f1_improvement = best_metrics['f1'] - original_metrics['f1']
auc_best_improvement = best_metrics['auc_best'] - original_metrics['auc_best']
auc_reasonable_improvement = best_metrics['auc_reasonable'] - original_metrics['auc_reasonable']
reasonable_improvement = best_metrics['reasonable_accuracy'] - original_metrics['reasonable_accuracy']
combined_improvement = best_metrics['combined_score'] - original_metrics['combined_score']

print(f"\n📊 性能提升:")
print(f"  准确率提升: {accuracy_improvement:+.4f}")
print(f"  精确率提升: {precision_improvement:+.4f}")
print(f"  召回率提升: {recall_improvement:+.4f}")
print(f"  F1分数提升: {f1_improvement:+.4f}")
print(f"  AUC(最佳位置)提升: {auc_best_improvement:+.4f}")
print(f"  AUC(合理集)提升: {auc_reasonable_improvement:+.4f}")
print(f"  合理集准确率提升: {reasonable_improvement:+.4f}")
print(f"  综合评分提升: {combined_improvement:+.4f}")

# 保存结果到CSV
results_df = pd.DataFrame([
    {
        'rank': i + 1,
        'op_coeff1': r['coefficients']['op_coeff1'],
        'op_coeff2': r['coefficients']['op_coeff2'],
        'ps_coeff': r['coefficients']['ps_coeff'],
        'sec_coeff1': r['coefficients']['sec_coeff1'],
        'sec_coeff2': r['coefficients']['sec_coeff2'],
        'accuracy': r['accuracy'],
        'precision': r['precision'],
        'recall': r['recall'],
        'f1': r['f1'],
        'auc_best': r['auc_best'],
        'auc_reasonable': r['auc_reasonable'],
        'reasonable_accuracy': r['reasonable_accuracy'],
        'combined_score': r['combined_score']
    }
    for i, r in enumerate(top_results)
])

# 添加原始系数作为参考
original_row = {
    'rank': 0,
    'op_coeff1': original_coefficients['op_coeff1'],
    'op_coeff2': original_coefficients['op_coeff2'],
    'ps_coeff': original_coefficients['ps_coeff'],
    'sec_coeff1': original_coefficients['sec_coeff1'],
    'sec_coeff2': original_coefficients['sec_coeff2'],
    'accuracy': original_metrics['accuracy'],
    'precision': original_metrics['precision'],
    'recall': original_metrics['recall'],
    'f1': original_metrics['f1'],
    'auc_best': original_metrics['auc_best'],
    'auc_reasonable': original_metrics['auc_reasonable'],
    'reasonable_accuracy': original_metrics['reasonable_accuracy'],
    'combined_score': original_metrics['combined_score']
}

results_df = pd.concat([pd.DataFrame([original_row]), results_df], ignore_index=True)

# 保存结果
results_filename = 'coefficient_optimization_results_comprehensive.csv'
results_df.to_csv(results_filename, index=False, encoding='utf-8-sig')
print(f"\n💾 搜索结果已保存到: {results_filename}")

# 保存最佳系数配置
best_coeff_config = {
    'best_coefficients': best_coefficients,
    'performance_metrics': best_metrics,
    'original_coefficients': original_coefficients,
    'original_metrics': original_metrics,
    'improvements': {
        'accuracy': accuracy_improvement,
        'precision': precision_improvement,
        'recall': recall_improvement,
        'f1': f1_improvement,
        'auc_best': auc_best_improvement,
        'auc_reasonable': auc_reasonable_improvement,
        'reasonable_accuracy': reasonable_improvement,
        'combined_score': combined_improvement
    },
    'search_space': search_space,
    'fixed_weights': FIXED_FORMULA_WEIGHTS
}

import json
config_filename = 'best_coefficients_config_comprehensive.json'
with open(config_filename, 'w', encoding='utf-8') as f:
    json.dump(best_coeff_config, f, indent=2, ensure_ascii=False)

print(f"⚙️  最佳系数配置已保存到: {config_filename}")

# 生成详细的性能对比报告
print(f"\n📋 性能对比报告:")
print("="*80)
print(f"{'指标':<15} {'原始系数':<10} {'最佳系数':<10} {'提升':<10} {'提升百分比':<12}")
print("-"*80)
metrics_comparison = [
    ('准确率', original_metrics['accuracy'], best_metrics['accuracy']),
    ('精确率', original_metrics['precision'], best_metrics['precision']),
    ('召回率', original_metrics['recall'], best_metrics['recall']),
    ('F1分数', original_metrics['f1'], best_metrics['f1']),
    ('AUC(最佳)', original_metrics['auc_best'], best_metrics['auc_best']),
    ('AUC(合理集)', original_metrics['auc_reasonable'], best_metrics['auc_reasonable']),
    ('合理集准确率', original_metrics['reasonable_accuracy'], best_metrics['reasonable_accuracy']),
    ('综合评分', original_metrics['combined_score'], best_metrics['combined_score'])
]

for name, orig, best in metrics_comparison:
    improvement = best - orig
    improvement_pct = (improvement / orig * 100) if orig > 0 else float('inf')
    print(f"{name:<15} {orig:.4f}     {best:.4f}     {improvement:+.4f}     {improvement_pct:+.2f}%")

print("\n🎉 系数优化完成!")