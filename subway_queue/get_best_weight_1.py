import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# ==========================================
# 1. 准备数据 (同之前)
# ==========================================
FILE_PATH = 'subway_queue/micro_simulation_result.csv' # 请确保文件存在
V_robot = 1.0  

group_left = ['G001', 'G008', 'G007', 'G006', 'G057']
group_right = ['G009', 'G005', 'G004', 'G003', 'G002']

gate_distances = {
    'G009': 0.0, 'G005': 1.5, 'G004': 2.5, 'G003': 3.5, 'G002': 4.5,
    'G001': 0.0, 'G008': 1.0, 'G006': 2.0, 'G007': 3.0, 'G057': 4.5
}

# 读取并处理数据
df_sim = pd.read_csv(FILE_PATH)
df_sim['ArrivalTime'] = pd.to_datetime(df_sim['ArrivalTime'])
df_sim = df_sim.sort_values('ArrivalTime').reset_index(drop=True)

# ==========================================
# 2. 预计算每个用户的"选项特征"
# ==========================================
# 为了加快遍历速度，我们先算出每个用户面对各闸机的 U_move 和 U_queue
# 存入一个列表，每个元素是一个用户的决策情景
print("正在预处理数据...")

user_scenarios = []

for idx, row in df_sim.iterrows():
    chosen_gate = row['GateID']
    user_arrival = row['ArrivalTime']
    
    # 确定物理分组
    if chosen_gate in group_right:
        candidate_gates = group_right
    elif chosen_gate in group_left:
        candidate_gates = group_left
    else:
        continue

    # 获取排队上下文
    start_t = user_arrival - pd.Timedelta(seconds=30)
    end_t = user_arrival + pd.Timedelta(seconds=30)
    subset = df_sim[(df_sim['ArrivalTime'] >= start_t) & (df_sim['ArrivalTime'] <= end_t)]
    current_wait_times = subset.groupby('GateID')['WaitTime_Sec'].mean()
    
    # 构建该用户的选项表
    options = []
    for gate in candidate_gates:
        u_move = gate_distances.get(gate, 10.0) / V_robot
        u_queue = current_wait_times.get(gate, 0.0)
        options.append({
            'gate': gate,
            'u_move': u_move,
            'u_queue': u_queue
        })
    
    user_scenarios.append({
        'user_id': row['UserID'],
        'actual_choice': chosen_gate,
        'options': options
    })

print(f"数据预处理完成，共 {len(user_scenarios)} 个决策样本。")

# ==========================================
# 3. 网格搜索 (Grid Search) - 核心逻辑
# ==========================================
print("开始通过准确率拟合权重...")

results = []
# 遍历 w_move 从 0.0 到 1.0，步长 0.01
# w_queue 会自动变成 1 - w_move
for w_move in np.linspace(0, 1, 101):
    w_queue = 1.0 - w_move
    
    correct_count = 0
    total_count = len(user_scenarios)
    
    for user in user_scenarios:
        # 对于每个用户，计算所有选项的 Cost
        best_gate = None
        min_cost = float('inf')
        
        for opt in user['options']:
            # 你的核心公式在这里！！！
            cost = w_move * opt['u_move'] + w_queue * opt['u_queue']
            
            if cost < min_cost:
                min_cost = cost
                best_gate = opt['gate']
        
        # 判断预测是否正确
        if best_gate == user['actual_choice']:
            correct_count += 1
            
    accuracy = correct_count / total_count
    results.append((w_move, accuracy))

# ==========================================
# 4. 寻找最佳点并绘图
# ==========================================
results_df = pd.DataFrame(results, columns=['w_move', 'accuracy'])
best_row = results_df.loc[results_df['accuracy'].idxmax()]

best_w_move = best_row['w_move']
best_w_queue = 1.0 - best_w_move
best_acc = best_row['accuracy']

print("\n" + "="*50)
print("   基于【准确率】的拟合结果   ")
print("="*50)
print(f"最佳准确率: {best_acc*100:.2f}%")
print(f"最佳 w_move (移动权重): {best_w_move:.2f}")
print(f"最佳 w_queue (排队权重): {best_w_queue:.2f}")
print("-" * 30)
if best_w_queue > 0:
    print(f"等效比率: 1秒走路痛苦 = {best_w_move/best_w_queue:.2f}秒排队痛苦")

# 画图
plt.figure(figsize=(10, 6))
plt.plot(results_df['w_move'], results_df['accuracy'], label='Accuracy Curve', color='blue', linewidth=2)
plt.axvline(x=best_w_move, color='red', linestyle='--', label=f'Best w_move={best_w_move:.2f}')
plt.title(f'Weight Sensitivity Analysis (Max Accuracy = {best_acc*100:.1f}%)')
plt.xlabel('Weight of Movement (w_move)')
plt.ylabel('Prediction Accuracy')
plt.grid(True, alpha=0.3)
plt.legend()
plt.show()