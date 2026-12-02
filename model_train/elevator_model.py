import math
import pandas as pd
import numpy as np
from sklearn.metrics import cohen_kappa_score, confusion_matrix, classification_report
import matplotlib.pyplot as plt
import seaborn as sns
import datetime
import os
from functools import lru_cache

# -------------------------- 中文字体配置 --------------------------
plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# -----------------------------------------------------------------------------
# --- 1. 核心配置与坐标生成 ---
# ======================= 可配置参数 =======================
DOMINANCE_THRESHOLD = 0.8    # 合理集判定-绝对优势阈值
SIGNIFICANCE_FACTOR = 0.76   # 合理集判定-相对显著性因子
# !!! 注意：四维度搜索计算量大，建议步长从0.1或0.05开始 !!!
WEIGHT_STEP = 0.05           # 权重搜索步长（0.05-快速, 0.02-精细, 0.01-极慢）
MIN_ACCURACY = 0.0           # 最低准确率阈值（过滤无效组合）

# [新增] 风险效用中，角落位置的奖励系数，用于缩放其影响
RISK_CORNER_COEFFICIENT = 0.5

@lru_cache(maxsize=16)
def get_elevator_config(rows, cols):
    """通用函数：动态生成电梯宫格坐标、门位置"""
    config = {'rows': rows, 'cols': cols, 'coords': {}}
    for i in range(rows):
        for j in range(cols):
            pos = i * cols + j + 1
            config['coords'][pos] = (j, i)
    config['door_coord'] = ((cols - 1) / 2, -0.5)
    return config

# -----------------------------------------------------------------------------
# --- 2. [已更新] 最终版四维度效用计算函数 ---
def get_button_pos(df, scenario_id):
    """获取指定场景的按钮位置"""
    scenario_df = df[df['scenario_id'] == scenario_id]
    button_row = scenario_df[scenario_df['is_button_pos'] == 1]
    return button_row['option_pos'].iloc[0] if not button_row.empty else None

# 特征计算

# 计算到电梯门的距离 
def calculate_dist_to_door(pos, rows, cols):
    config = get_elevator_config(rows, cols)
    return math.dist(config['coords'][pos], config['door_coord'])

# 计算到电梯按钮的距离
def calculate_dist_to_button(pos, rows, cols, button_pos):
    if button_pos is None: return 999
    config = get_elevator_config(rows, cols)
    return math.dist(config['coords'][pos], config['coords'][button_pos])

# 计算是否为角落位置
def calculate_is_corner(pos, rows, cols):
    corners = {1, cols, (rows - 1) * cols + 1, rows * cols}
    return 1.0 if pos in corners else 0.0

# 计算到最近已占乘客的距离
def calculate_min_dist_to_occupied(pos, occupied, rows, cols):
    """[已更新] 计算到最近已占乘客的距离"""
    if not occupied:
        return 0  # 电梯为空，社交距离
    config = get_elevator_config(rows, cols)
    return min([math.dist(config['coords'][pos], config['coords'][o]) for o in occupied])

# 效用函数
def u_accessibility(dist_door): return 1.0 / (0.1 + dist_door)
def u_efficiency(dist_button): return 1.0 / (0.1 + dist_button)
def u_risk(is_corner):
    """[已更新] 风险效用，带系数的角落奖励"""
    return RISK_CORNER_COEFFICIENT * is_corner
def u_competition(min_dist_occupied):
    """[已更新] 竞争效用，目标是最大化与最近人的距离"""
    return min_dist_occupied

def total_score(scores, weights):
    """总得分：计算四个维度的加权总和"""
    return (weights['accessibility'] * scores['accessibility'] +
            weights['efficiency'] * scores['efficiency'] +
            weights['risk'] * scores['risk'] +
            weights['competition'] * scores['competition'])

# -----------------------------------------------------------------------------
# --- 3. 置信度模型 ---
def parse_occupied(occ_data):
    if pd.isna(occ_data) or occ_data in ["[]", ""]: return []
    try:
        if isinstance(occ_data, str):
            cleaned = occ_data.strip("[]'\" ")
            return [int(x.strip()) for x in cleaned.split(",") if x.strip().isdigit()] if cleaned else []
        elif isinstance(occ_data, list): return [int(x) for x in occ_data if str(x).isdigit()]
        return []
    except: return []

# 构建置信度模型
def create_confidence_model(df):
    confidence_model = {}
    for scenario_id, group in df.groupby('scenario_id'):
        sample_row = group.iloc[0]
        rows, cols = sample_row['rows'], sample_row['cols']
        occupied = parse_occupied(sample_row['occupied_pos'])
        scene_key = (rows, cols, tuple(sorted(occupied)))
        probabilities = dict(zip(group['option_pos'].astype(int), group['popularity_score']))
        sorted_choices = sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
        plausible_set = set()
        if sorted_choices:
            max_prob = sorted_choices[0][1]
            if max_prob >= DOMINANCE_THRESHOLD:
                plausible_set.add(sorted_choices[0][0])
            else:
                prob_thresh = max_prob * SIGNIFICANCE_FACTOR
                for pos, prob in sorted_choices:
                    if prob >= prob_thresh: plausible_set.add(pos)
                    else: break
        confidence_model[scene_key] = {'plausible_set': plausible_set}
    return confidence_model

# -----------------------------------------------------------------------------
# --- 4. 核心功能：计算指定权重下的模型准确率 ---
def calculate_accuracy(df, confidence_model, target_weights, button_pos_map):
    all_results = []
    for scenario_id, group in df.groupby('scenario_id'):
        sample_row = group.iloc[0]
        rows, cols = sample_row['rows'], sample_row['cols']
        occupied = parse_occupied(sample_row['occupied_pos'])
        button_pos = button_pos_map.get(scenario_id)
        
        candidates = [p for p in range(1, rows * cols + 1) if p not in occupied]
        if not candidates: continue
        
        best_pos, best_score = None, -float('inf')
        for pos in candidates:
            # [已更新] 使用新的效用函数计算得分
            scores = {
                'accessibility': u_accessibility(calculate_dist_to_door(pos, rows, cols)),
                'efficiency': u_efficiency(calculate_dist_to_button(pos, rows, cols, button_pos)),
                'risk': u_risk(calculate_is_corner(pos, rows, cols)),
                'competition': u_competition(calculate_min_dist_to_occupied(pos, occupied, rows, cols))
            }
            current_score = total_score(scores, target_weights)
            if current_score > best_score:
                best_score, best_pos = current_score, pos

        scene_key = (rows, cols, tuple(sorted(occupied)))
        plausible_set = confidence_model.get(scene_key, {}).get('plausible_set', set())
        is_plausible = 1 if (best_pos in plausible_set) else 0

        for _, row in group.iterrows():
            all_results.append({
                '场景编号': row['scenario_id'], '宫格大小': f"{rows}x{cols}",
                '实际位置': row['option_pos'], '预测位置': best_pos,
                '预测是否合理': is_plausible
            })
    if not all_results: return 0.0, pd.DataFrame()
    results_df = pd.DataFrame(all_results)
    accuracy = results_df['预测是否合理'].mean()
    return accuracy, results_df

# -----------------------------------------------------------------------------
# --- 5. 四维度权重搜索 ---
def search_best_weights(df, confidence_model, button_pos_map):
    print(f"\n开始四维度权重搜索（步长：{WEIGHT_STEP}）...")
    print("搜索维度: [可达性, 效率, 风险, 竞争]")
    
    best_accuracy, best_weights, best_results = MIN_ACCURACY, None, None
    weight_records = []
    
    # 三层嵌套循环，第四个权重自动计算
    for w_a in np.arange(0.0, 1.0 + WEIGHT_STEP, WEIGHT_STEP):
        w_a = round(w_a, 4)
        for w_e in np.arange(0.0, 1.0 - w_a + WEIGHT_STEP, WEIGHT_STEP):
            w_e = round(w_e, 4)
            for w_r in np.arange(0.0, 1.0 - w_a - w_e + WEIGHT_STEP, WEIGHT_STEP):
                w_r = round(w_r, 4)
                w_c = round(1.0 - w_a - w_e - w_r, 4)
                if w_c < -1e-9: continue

                current_weights = {'accessibility': w_a, 'efficiency': w_e, 'risk': w_r, 'competition': w_c}
                accuracy, results = calculate_accuracy(df, confidence_model, current_weights, button_pos_map)
                
                if accuracy >= MIN_ACCURACY:
                    weight_records.append({
                        'accessibility_weight': w_a, 'efficiency_weight': w_e, 
                        'risk_weight': w_r, 'competition_weight': w_c, 'accuracy': accuracy
                    })
                
                if accuracy > best_accuracy:
                    best_accuracy, best_weights, best_results = accuracy, current_weights.copy(), results.copy()
                    print(f"  > 新最优组合! 准确率: {best_accuracy:.4f}, 权重(A,E,R,C): ({w_a:.2f}, {w_e:.2f}, {w_r:.2f}, {w_c:.2f})")

    print(f"\n权重搜索完成！共遍历 {len(weight_records)} 个有效组合。")
    print("--- 最优结果 ---")
    print(f"  最优权重 (可达性, 效率, 风险, 竞争):")
    print(f"    ({best_weights['accessibility']:.4f}, {best_weights['efficiency']:.4f}, {best_weights['risk']:.4f}, {best_weights['competition']:.4f})")
    print(f"  最高准确率（预测合理率）：{best_accuracy:.4f}")
    
    return best_weights, best_accuracy, best_results, pd.DataFrame(weight_records)

# -----------------------------------------------------------------------------
# --- 6. 模型评估与结果保存 ---
def evaluate_and_save_results(best_results, best_accuracy, best_weights, weight_records, output_dir, timestamp):
    if not weight_records.empty:
        record_path = os.path.join(output_dir, f"weight_search_records_{timestamp}.xlsx")
        weight_records.sort_values(by='accuracy', ascending=False).to_excel(record_path, index=False, engine="openpyxl")
        print(f"\n所有权重搜索记录已保存：{record_path}")

    for grid_size, group_df in best_results.groupby('宫格大小'):
        rows_eval, cols_eval = map(int, grid_size.split('x'))
        plausibility_rate = group_df['预测是否合理'].mean()
        y_true = group_df['实际位置'].astype(int).tolist()
        y_pred = group_df['预测位置'].astype(int).tolist()
        kappa = cohen_kappa_score(y_true, y_pred) if len(set(y_true)) > 1 and len(set(y_pred)) > 1 else 0.0
        
        positions = list(range(1, rows_eval * cols_eval + 1))
        position_names = [f"位置{i}" for i in positions]
        report = classification_report(y_true, y_pred, labels=positions, target_names=position_names, zero_division=0)
        
        txt_path = os.path.join(output_dir, f"evaluation_{grid_size}_{timestamp}.txt")
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(f"电梯站位模型评估报告（最优权重）- {grid_size}\n" + "="*70 + "\n")
            f.write(f"评估时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("搜索到的最优权重组合：\n"
                    f"  - Accessibility: {best_weights['accessibility']:.4f}\n"
                    f"  - Efficiency:    {best_weights['efficiency']:.4f}\n"
                    f"  - Risk:          {best_weights['risk']:.4f}\n"
                    f"  - Competition:   {best_weights['competition']:.4f}\n")
            f.write(f"风险效用角落系数: {RISK_CORNER_COEFFICIENT}\n")
            f.write(f"预测合理率：{plausibility_rate:.4f}\n")
            f.write(f"科恩卡帕系数：{kappa:.4f}\n\n分类报告：\n{report}")
        
        cm = confusion_matrix(y_true, y_pred, labels=positions)
        plt.figure(figsize=(10, 8))
        sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=position_names, yticklabels=position_names)
        plt.xlabel('预测位置'); plt.ylabel('实际位置'); plt.title(f'混淆矩阵（{grid_size}，最优权重）')
        img_path = os.path.join(output_dir, f"confusion_matrix_{grid_size}_{timestamp}.png")
        plt.savefig(img_path, dpi=300, bbox_inches='tight'); plt.close()
        print(f"{grid_size} 评估报告+混淆矩阵已保存")
    
    result_path = os.path.join(output_dir, f"best_prediction_results_{timestamp}.xlsx")
    best_results.to_excel(result_path, index=False, engine="openpyxl")
    print(f"最优权重的详细预测结果已保存：{result_path}")

# -----------------------------------------------------------------------------
# --- 7. 主函数 ---
def main(input_csv_path, output_dir):
    if not os.path.exists(output_dir): os.makedirs(output_dir)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    
    try:
        df = pd.read_csv(input_csv_path)
        print(f"成功读取CSV文件：{input_csv_path}，数据总行数：{len(df)}")
    except Exception as e:
        print(f"读取CSV失败：{str(e)}"); return
    
    print("\n正在预处理数据（缓存按钮位置）...")
    button_pos_map = {sid: get_button_pos(df, sid) for sid in df['scenario_id'].unique()}
    
    print("正在构建置信度模型...")
    confidence_model = create_confidence_model(df)
    print(f"置信度模型构建完成，包含 {len(confidence_model)} 个场景")
    
    best_weights, best_accuracy, best_results, weight_records = search_best_weights(df, confidence_model, button_pos_map)
    
    print("\n开始生成评估报告和结果文件...")
    evaluate_and_save_results(best_results, best_accuracy, best_weights, weight_records, output_dir, timestamp)
    
    print("\n" + "="*60 + "\n四维度模型权重搜索与评估全流程完成！")
    print(f"最优权重(A,E,R,C): ({best_weights['accessibility']:.4f}, {best_weights['efficiency']:.4f}, {best_weights['risk']:.4f}, {best_weights['competition']:.4f})")
    print(f"最高准确率：{best_accuracy:.4f}")
    print(f"结果保存目录：{output_dir}")

# -----------------------------------------------------------------------------
# --- 8. 程序入口 ---
if __name__ == "__main__":
    INPUT_CSV_PATH = "training_dataset_merge.csv"
    OUTPUT_DIR = "elevator_model_final_results"
    
    print("="*60 + "\n电梯站位模型权重搜索程序（最终版四维度模型）\n" + "="*60)
    main(INPUT_CSV_PATH, OUTPUT_DIR)