import pandas as pd
import numpy as np
from sklearn.linear_model import LogisticRegression

# ==============================================================================
# 1. 配置物理参数 (基于提供的平面布局图)
# ==============================================================================
# 文件路径
FILE_PATH = 'subway_queue/micro_simulation_result.csv'

# 步行速度 (m/s)
V_robot = 1.2  

# --- 定义闸机分组 (关键步骤：基于图片中的物理隔离) ---
# 左侧组 (流向: 从左向右 -> )
group_left = ['G001', 'G008', 'G007', 'G006', 'G057']
# 右侧组 (流向: <- 从右向左)
group_right = ['G009', 'G005', 'G004', 'G003', 'G002']

# --- 定义闸机相对距离 (Distance from Entry Point) ---
# 逻辑：迎面遇到的第一台闸机距离为0，每往里走一台，增加约1.0米
# 修正：G057 与 G007 之间有明显空隙，给予较大距离惩罚
gate_distances = {
    # 右侧组 (入口在 G009)
    'G009': 0.0, 
    'G005': 1.5, 
    'G004': 2.5, 
    'G003': 3.5, 
    'G002': 4.5, # 最远
    
    # 左侧组 (入口在 G001)
    'G001': 0.0, 
    'G008': 1.0, 
    'G007': 2.0, 
    'G006': 3.0, 
    'G057': 4.5  # <--- 特殊处理：图片显示有大空隙，设为4.5
}

# ==============================================================================
# 2. 数据读取与预处理
# ==============================================================================
print("1. 正在读取仿真数据...")
try:
    df_sim = pd.read_csv(FILE_PATH)
except FileNotFoundError:
    print(f"错误：找不到文件 {FILE_PATH}。请确保上一以步骤生成的csv文件存在。")
    exit()

# 转换时间格式并排序
df_sim['ArrivalTime'] = pd.to_datetime(df_sim['ArrivalTime'])
df_sim = df_sim.sort_values('ArrivalTime').reset_index(drop=True)

# ==============================================================================
# 3. 构建离散选择训练集 (Constructing Choice Set)
# ==============================================================================
print("2. 正在构建决策特征矩阵 (根据布局图分组处理)...")

train_data = []

# 遍历每一个真实发生的出站决策
for idx, row in df_sim.iterrows():
    user_arrival = row['ArrivalTime']
    chosen_gate = row['GateID']
    
    # --- 步骤 A: 确定乘客所在的"物理组" ---
    # 乘客只能选择同侧的闸机，不能跨越中间的栏杆/服务中心
    if chosen_gate in group_right:
        candidate_gates = group_right
    elif chosen_gate in group_left:
        candidate_gates = group_left
    else:
        continue # 未知闸机，跳过
        
    # --- 步骤 B: 获取决策瞬间的排队状态 (Context) ---
    # 查找该时刻前后 30秒 的所有记录，计算平均等待时间作为"视觉预期"
    time_window_start = user_arrival - pd.Timedelta(seconds=30)
    time_window_end = user_arrival + pd.Timedelta(seconds=30)
    
    # 筛选时间窗口内的数据
    nearby_traffic = df_sim[
        (df_sim['ArrivalTime'] >= time_window_start) & 
        (df_sim['ArrivalTime'] <= time_window_end)
    ]
    
    # 计算备选闸机当前的平均排队时间
    current_wait_times = nearby_traffic.groupby('GateID')['WaitTime_Sec'].mean()
    
    # --- 步骤 C: 生成正负样本 ---
    for gate in candidate_gates:
        # 特征 1: 移动成本 (U_move)
        dist = gate_distances.get(gate, 10.0)
        u_move = dist / V_robot
        
        # 特征 2: 排队成本 (U_queue)
        # 如果附近没人排这个闸机，预期等待时间为0
        u_queue = current_wait_times.get(gate, 0.0)
        
        # 标签: 是否选中 (1=选中, 0=没选)
        is_chosen = 1 if gate == chosen_gate else 0
        
        train_data.append({
            'UserID': row['UserID'],
            'GateID': gate,
            'IsChosen': is_chosen,
            'U_move': u_move,
            'U_queue': u_queue
        })

df_train = pd.DataFrame(train_data)
print(f"   - 构建完成，共生成 {len(df_train)} 条决策样本。")

# ==============================================================================
# 4. 训练逻辑回归模型 (极大似然估计)
# ==============================================================================
print("3. 正在计算最佳权重...")

# 提取特征 X 和标签 y
X = df_train[['U_move', 'U_queue']]
y = df_train['IsChosen']

# 使用无截距的逻辑回归 (fit_intercept=False)
# 因为当距离=0且排队=0时，成本应严格为0
model = LogisticRegression(fit_intercept=False)
model.fit(X, y)

# ==============================================================================
# 5. 结果归一化与输出
# ==============================================================================
# 获取原始系数 (绝对值代表影响力)
raw_weights = model.coef_[0]
impact_move = abs(raw_weights[0])   # 走路的影响力
impact_queue = abs(raw_weights[1])  # 排队的影响力

# 归一化：使两者之和为 1
total_impact = impact_move + impact_queue
w_move_norm = impact_move / total_impact
w_queue_norm = impact_queue / total_impact

print("\n" + "="*60)
print("              排队决策模型最佳权重计算结果")
print("="*60)
print(f"模型公式: U_cost = w_move * (Distance/V) + w_queue * (QueueTime)")
print(f"数据来源: {FILE_PATH}")
print(f"约束条件: 考虑了左右分组隔离，且 w_move + w_queue = 1\n")

print(f"【计算结果】")
print(f"  w_move  (移动/懒惰权重): {w_move_norm:.4f}")
print(f"  w_queue (排队/焦虑权重): {w_queue_norm:.4f}")

print("-" * 60)
print("【结果解读】")

ratio = w_move_norm / w_queue_norm if w_queue_norm > 0 else 0

if ratio > 1.0:
    print(f"  发现乘客具有显著的【就近原则】。")
    print(f"  数据表明：乘客宁愿多排队 {ratio:.1f} 秒，也不愿多走 1 秒钟的路。")
    print(f"  建议：在 {group_right[0]} 和 {group_left[0]} 前方设置导流设施，强制分流。")
else:
    print(f"  发现乘客对排队非常敏感。")
    print(f"  数据表明：只要看到排队，乘客就会主动走向远端的空闲闸机。")
    print(f"  建议：无需额外干预，乘客具有自组织分流能力。")

print("="*60)