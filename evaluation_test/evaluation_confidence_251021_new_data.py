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
MIN_ACCURACY = 0.0           # 最低准确率阈值

@lru_cache(maxsize=16)
def get_elevator_config(rows, cols):
    """通用函数：动态生成电梯宫格坐标、门位置"""
    config = {'rows': rows, 'cols': cols, 'coords': {}}
    for i in range(rows):
        for j in range(cols):
            pos = i * cols + j + 1
            config['coords'][pos] = (j, i) # (x, y) -> (列索引, 行索引)
    config['door_coord'] = ((cols - 1) / 2, -0.5)
    return config

# -----------------------------------------------------------------------------
# --- 2. [已更新] 最终版综合模型效用计算函数 ---
def get_button_pos(df, scenario_id):
    """获取指定场景的按钮位置"""
    scenario_df = df[df['scenario_id'] == scenario_id]
    button_row = scenario_df[scenario_df['is_button_pos'] == 1]
    return button_row['option_pos'].iloc[0] if not button_row.empty else None

# --- 辅助特征计算函数 ---
def calculate_dist_to_door(pos, rows, cols):
    config = get_elevator_config(rows, cols)
    return math.dist(config['coords'][pos], config['door_coord'])

def calculate_dist_to_button(pos, rows, cols, button_pos):
    if button_pos is None: return 999
    config = get_elevator_config(rows, cols)
    return math.dist(config['coords'][pos], config['coords'][button_pos])

def calculate_min_dist_to_occupied(pos, occupied, rows, cols):
    if not occupied: return 999  # 电梯为空，个人空间极大，给予高分
    config = get_elevator_config(rows, cols)
    return min([math.dist(config['coords'][pos], config['coords'][o]) for o in occupied])

def calculate_is_corner(pos, rows, cols):
    corners = {1, cols, (rows - 1) * cols + 1, rows * cols}
    return 1.0 if pos in corners else 0.0

def calculate_is_wall(pos, rows, cols):
    """判断一个位置是否靠墙但不是角落"""
    if calculate_is_corner(pos, rows, cols): return 0.0 # 角落单独计算
    config = get_elevator_config(rows, cols)
    x, y = config['coords'][pos]
    return 1.0 if x == 0 or x == cols - 1 or y == 0 or y == rows - 1 else 0.0

# --- 四个核心维度的效用函数 ---
def u_operational_convenience(pos, button_pos, dist_button):
    """1. 操作便利性: 结合对按钮位的强力加分和对附近位置的距离奖励"""
    is_button_pos = 1.0 if pos == button_pos else 0.0
    return (2.0 * is_button_pos) + (1.0 / (0.1 + dist_button))

def u_accessibility_sigmoid(dist_door, cols):
    """2. 出入便捷性: 使用S型函数惩罚门口冲突区，奖励内部稳定区"""
    # path_len 使用 dist_door 作为其在线性模型中的等价实现
    # S型函数的中心点设在电梯深度的一半 (0.5 * cols)
    try:
        return 1.0 / (1.0 + math.exp(-2 * (dist_door - 0.5 * cols)))
    except OverflowError:
        return 0.0 # 避免 exp() 溢出

def u_personal_space(min_dist, rows, cols):
    """3. 个人空间: 归一化的社交距离，将电梯尺寸作为调节参数"""
    diagonal = math.hypot(rows, cols) # 计算电梯对角线长度
    return min_dist / diagonal if diagonal > 0 else 0

def u_psychological_security(pos, rows, cols):
    """4. 心理安全: 对角落和墙边进行分层奖励"""
    is_corner = calculate_is_corner(pos, rows, cols)
    is_wall = calculate_is_wall(pos, rows, cols)
    # 角落 > 墙边 > 中央
    return (1.0 * is_corner) + (0.2 * is_wall)

def total_score(scores, weights):
    """总得分：计算四个维度的加权总和"""
    return (weights['op_convenience'] * scores['op_convenience'] +
            weights['accessibility'] * scores['accessibility'] +
            weights['personal_space'] * scores['personal_space'] +
            weights['psych_security'] * scores['psych_security'])

# -----------------------------------------------------------------------------
# --- 3. 置信度模型 (不变) ---
def parse_occupied(occ_data):
    if pd.isna(occ_data) or occ_data in ["[]", ""]: return []
    try:
        if isinstance(occ_data, str):
            cleaned = occ_data.strip("[]'\" ")
            return [int(x.strip()) for x in cleaned.split(",") if x.strip().isdigit()] if cleaned else []
        elif isinstance(occ_data, list): return [int(x) for x in occ_data if str(x).isdigit()]
        return []
    except: return []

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
# --- 4. [已更新] 核心功能：计算新模型准确率 ---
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
            # 预先计算所有需要的特征值
            dist_door = calculate_dist_to_door(pos, rows, cols)
            dist_button = calculate_dist_to_button(pos, rows, cols, button_pos)
            min_dist_occ = calculate_min_dist_to_occupied(pos, occupied, rows, cols)
            
            # 计算四个维度的效用
            scores = {
                'op_convenience': u_operational_convenience(pos, button_pos, dist_button),
                'accessibility': u_accessibility_sigmoid(dist_door, cols),
                'personal_space': u_personal_space(min_dist_occ, rows, cols),
                'psych_security': u_psychological_security(pos, rows, cols)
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
# --- 5. [已更新] 四维度权重搜索 ---
def search_best_weights(df, confidence_model, button_pos_map):
    print(f"\n开始四维度权重搜索（步长：{WEIGHT_STEP}）...")
    print("搜索维度: [操作便利性, 出入便捷性, 个人空间, 心理安全]")
    
    best_accuracy, best_weights, best_results = MIN_ACCURACY, None, None
    weight_records = []
    
    # 三层嵌套循环，第四个权重自动计算
    for w_op in np.arange(0.0, 1.0 + WEIGHT_STEP, WEIGHT_STEP):
        w_op = round(w_op, 4)
        for w_ac in np.arange(0.0, 1.0 - w_op + WEIGHT_STEP, WEIGHT_STEP):
            w_ac = round(w_ac, 4)
            for w_ps in np.arange(0.0, 1.0 - w_op - w_ac + WEIGHT_STEP, WEIGHT_STEP):
                w_ps = round(w_ps, 4)
                w_sec = round(1.0 - w_op - w_ac - w_ps, 4)
                if w_sec < -1e-9: continue

                current_weights = {'op_convenience': w_op, 'accessibility': w_ac, 'personal_space': w_ps, 'psych_security': w_sec}
                accuracy, results = calculate_accuracy(df, confidence_model, current_weights, button_pos_map)
                
                if accuracy >= MIN_ACCURACY:
                    weight_records.append({
                        'op_convenience_w': w_op, 'accessibility_w': w_ac, 
                        'personal_space_w': w_ps, 'psych_security_w': w_sec, 'accuracy': accuracy
                    })
                
                if accuracy > best_accuracy:
                    best_accuracy, best_weights, best_results = accuracy, current_weights.copy(), results.copy()
                    print(f"  > 新最优! Acc: {best_accuracy:.4f}, W(Op,Ac,Ps,Sec): ({w_op:.2f},{w_ac:.2f},{w_ps:.2f},{w_sec:.2f})")

    print(f"\n权重搜索完成！共遍历 {len(weight_records)} 个有效组合。")
    print("--- 最优结果 ---")
    print(f"  最优权重 (操作便利性, 出入便捷性, 个人空间, 心理安全):")
    print(f"    ({best_weights['op_convenience']:.4f}, {best_weights['accessibility']:.4f}, {best_weights['personal_space']:.4f}, {best_weights['psych_security']:.4f})")
    print(f"  最高准确率（预测合理率）：{best_accuracy:.4f}")
    
    return best_weights, best_accuracy, best_results, pd.DataFrame(weight_records)

# -----------------------------------------------------------------------------
# --- 6. [已更新] 模型评估与结果保存 ---
def evaluate_and_save_results(best_results, best_accuracy, best_weights, weight_records, output_dir, timestamp):
    if not weight_records.empty:
        record_path = os.path.join(output_dir, f"weight_search_records_{timestamp}.xlsx")
        weight_records.sort_values(by='accuracy', ascending=False).to_excel(record_path, index=False, engine="openpyxl")
        print(f"\n所有权重搜索记录已保存：{record_path}")

    for grid_size, group_df in best_results.groupby('宫格大小'):
        rows_eval, cols_eval = map(int, grid_size.split('x'))
        plausibility_rate = group_df['预测是否合理'].mean()
        y_true, y_pred = group_df['实际位置'].astype(int), group_df['预测位置'].astype(int)
        kappa = cohen_kappa_score(y_true, y_pred) if len(y_true.unique()) > 1 and len(y_pred.unique()) > 1 else 0.0
        
        positions = list(range(1, rows_eval * cols_eval + 1))
        position_names = [f"位置{i}" for i in positions]
        report = classification_report(y_true, y_pred, labels=positions, target_names=position_names, zero_division=0)
        
        txt_path = os.path.join(output_dir, f"evaluation_{grid_size}_{timestamp}.txt")
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(f"电梯站位模型评估报告（最优权重）- {grid_size}\n" + "="*70 + "\n")
            f.write("搜索到的最优权重组合：\n"
                    f"  - Operational Convenience: {best_weights['op_convenience']:.4f}\n"
                    f"  - Accessibility:           {best_weights['accessibility']:.4f}\n"
                    f"  - Personal Space:          {best_weights['personal_space']:.4f}\n"
                    f"  - Psychological Security:  {best_weights['psych_security']:.4f}\n")
            f.write(f"预测合理率：{plausibility_rate:.4f}\n")
            f.write(f"科恩卡帕系数：{kappa:.4f}\n\n分类报告：\n{report}")
        
        cm = confusion_matrix(y_true, y_pred, labels=positions)
        plt.figure(figsize=(10, 8)); sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=position_names, yticklabels=position_names)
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
    
    print("\n" + "="*60 + "\n最终版综合模型权重搜索与评估全流程完成！")
    print(f"最优权重(Op, Ac, Ps, Sec): ({best_weights['op_convenience']:.4f}, {best_weights['accessibility']:.4f}, {best_weights['personal_space']:.4f}, {best_weights['psych_security']:.4f})")
    print(f"最高准确率：{best_accuracy:.4f}")
    print(f"结果保存目录：{output_dir}")

# -----------------------------------------------------------------------------
# --- 8. 程序入口 ---
if __name__ == "__main__":
    INPUT_CSV_PATH = "training_dataset_merge_new.csv"
    OUTPUT_DIR = "elevator_model_comprehensive_results"
    
    print("="*60 + "\n电梯站位综合模型权重搜索程序\n" + "="*60)
    main(INPUT_CSV_PATH, OUTPUT_DIR)