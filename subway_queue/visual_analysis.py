import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from tqdm import tqdm

# ==========================================
# 1. 读取你生成的数据
# ==========================================
# 假设你已经有了 df_simulation (就是你图片里的数据)
# 这里为了演示，我需要先定义距离（根据之前的地图）
# 距离定义：迎面第一台距离为0，越往里越远
GATE_DISTANCES = {
    # 右侧组 (从外向里)
    'G009': 0, 'G005': 1, 'G004': 2, 'G003': 3, 'G002': 4,
    # 左侧组 (从外向里)
    'G001': 0, 'G008': 1, 'G007': 2, 'G006': 3, 'G057': 4
}

# ==========================================
# 2. 核心算法：重构“瞬间排队长度” (State Reconstruction)
# ==========================================
def reconstruct_decision_context(df):
    """
    对于每一行(每一个乘客)，计算在他到达的那一秒，
    其他所有闸机正在排队+服务的人数。
    """
    # 必须确保按到达时间排序
    df = df.sort_values('ArrivalTime').reset_index(drop=True)
    
    # 将时间字符串转换为 datetime 对象 (如果还不是的话)
    if not np.issubdtype(df['ArrivalTime'].dtype, np.datetime64):
        df['ArrivalTime'] = pd.to_datetime(df['ArrivalTime'])
        df['ExitTime'] = pd.to_datetime(df['ExitTime'])

    # 准备结果容器
    decision_features = []
    
    # 获取所有闸机ID
    all_gates = list(GATE_DISTANCES.keys())
    
    print("正在重构决策现场 (计算每人到达时的全场拥堵度)...")
    
    # 遍历每一个人
    for idx, row in tqdm(df.iterrows(), total=len(df)):
        arrival_t = row['ArrivalTime']
        
        # --- 关键逻辑：这一刻，谁还在系统里？ ---
        # 筛选条件：比我早到 (Arrival <= t) 且 还没走 (Exit > t) 的人
        # 这就是这一刻的“瞬间滞留人数” (排队+正在刷卡)
        mask_active = (df['ArrivalTime'] <= arrival_t) & (df['ExitTime'] > arrival_t)
        current_snapshot = df[mask_active]
        
        # 统计各闸机人数
        queue_counts = current_snapshot['GateID'].value_counts().to_dict()
        
        # 构建特征行
        feature_row = {
            'UserID': row['UserID'],
            'ArrivalTime': arrival_t,
            'ChosenGate': row['GateID'], # Target Y
            'WaitTime': row['WaitTime_Sec']
        }
        
        # 填充每个闸机的状态特征
        for gate in all_gates:
            # 特征1: 拥堵度 (Queue Length)
            q_len = queue_counts.get(gate, 0)
            feature_row[f'Q_{gate}'] = q_len
            
            # 特征2: 距离 (Distance - 静态)
            feature_row[f'Dist_{gate}'] = GATE_DISTANCES.get(gate, 99)
            
        decision_features.append(feature_row)
        
    return pd.DataFrame(decision_features)

# ==========================================
# 3. 运行重构
# ==========================================
# 假设你的数据变量名叫 df_simulation
# 如果你是从csv读取: df_simulation = pd.read_csv('your_data.csv')
df_simulation = pd.read_csv('subway_queue/micro_simulation_result.csv')
df_train = reconstruct_decision_context(df_simulation)

print("\n--- 训练数据预览 (Wide Format) ---")
# 看看前几行：UserID, ChosenGate, Q_G001, Q_G002 ...
cols_to_show = ['UserID', 'ChosenGate'] + [c for c in df_train.columns if 'Q_' in c][:5]
print(df_train[cols_to_show].tail(5))


# ==========================================
# 4. 可视化：排队长度 vs 选择概率
# ==========================================

# 我们重点分析右侧组：G009 (入口) vs G005 (备选)
# 看看当 G009 排队人数变多时，去 G005 的人是不是变多了？

def plot_decision_boundary(df_train):
    plt.figure(figsize=(12, 6))
    
    # 提取 G009 的拥堵度 和 G005 的拥堵度
    # x轴: G009 当时的排队人数
    # y轴: 这一刻乘客选择了谁？ (0=选了G009, 1=选了G005)
    
    # 筛选只去了 G009 或 G005 的人
    mask = df_train['ChosenGate'].isin(['G009', 'G005'])
    sub_df = df_train[mask].copy()
    
    # 标记颜色：选G009为蓝色，选G005为红色
    colors = np.where(sub_df['ChosenGate']=='G009', 'blue', 'red')
    
    # 添加抖动 (Jitter) 以防点重叠，方便观察
    jitter_x = sub_df['Q_G009'] + np.random.normal(0, 0.1, len(sub_df))
    jitter_y = sub_df['Q_G005'] + np.random.normal(0, 0.1, len(sub_df))
    
    plt.scatter(jitter_x, jitter_y, c=colors, alpha=0.5, s=20)
    
    # 绘制图例
    from matplotlib.lines import Line2D
    legend_elements = [Line2D([0], [0], marker='o', color='w', markerfacecolor='blue', label='Chosen G009 (Near)'),
                       Line2D([0], [0], marker='o', color='w', markerfacecolor='red', label='Chosen G005 (Far)')]
    
    plt.legend(handles=legend_elements)
    plt.title("Decision Boundary: When do people switch from G009 to G005?")
    plt.xlabel("Queue Length at G009 (Visual Pressure)")
    plt.ylabel("Queue Length at G005 (Alternative Option)")
    plt.grid(True, alpha=0.3)
    plt.show()

plot_decision_boundary(df_train)