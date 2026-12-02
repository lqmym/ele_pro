
"""
列名	        含义	                                作用
Choice	        这一行的人最终去了哪个闸机（Target）	  标签 (Y)
Dist_G_1	    G_1 离他多远	                        静态成本X1
Flow_G_1	    G_1 过去30秒走了多少人	                 拥挤度代理变量X2
Recency_G_1	    G_1 上次出人是几秒前	                 空闲度代理变量X3
Busy_G_1	    G_1 是否正忙 (0/1)	                    风险惩罚项X4

Dist_G_2...	    G_2 的相关特征	                        ...

"""

import pandas as pd
import numpy as np
from datetime import timedelta
from tqdm import tqdm  # 用于显示进度条

# ==========================================
# 配置参数
# ==========================================
INPUT_FILE = './subway_queue/subway_exit_log.csv'
OUTPUT_FILE = './subway_queue/training_dataset_logit.csv'

AVG_LAG_TIME = 5  # 假设回溯决策时间

# ==========================================
# 修改点 2: 距离参数映射 (就近原则)
# ==========================================
# 假设闸机间距 1.5米
# G_1 离扶梯口 0米 (直面扶梯)
# G_5 离扶梯口 6米 (最远)
GATE_DISTANCES = {
    'G_1': 0.0,   # 最优距离
    'G_2': 1.5, 
    'G_3': 3.0, 
    'G_4': 4.5, 
    'G_5': 6.0    # 劣势距离
}

def reconstruct_virtual_queue_v2(file_path):
    print(f"读取数据: {file_path}")
    df = pd.read_csv(file_path, parse_dates=['ExitTime'])
    df = df.sort_values('ExitTime').reset_index(drop=True)
    
    gates = list(GATE_DISTANCES.keys())
    training_rows = []

    print("开始重构特征 (模拟决策瞬间)...")
    
    for i in tqdm(range(len(df))):
        current_user = df.iloc[i]
        decision_time = current_user['ExitTime'] - timedelta(seconds=AVG_LAG_TIME)
        
        row_features = {
            'UserID': current_user['UserID'],
            'Choice': current_user['GateID']
        }
        
        # 获取历史切片
        history_subset = df[df['ExitTime'] < decision_time]
        
        # 过去 30秒 的流量窗口
        window_start = decision_time - timedelta(seconds=30)
        window_subset = history_subset[history_subset['ExitTime'] >= window_start]
        
        for g in gates:
            # 1. 静态特征: 距离
            row_features[f'Dist_{g}'] = GATE_DISTANCES[g]
            
            # 2. 动态特征: 流率 (Flow Rate) - 反映拥挤
            flow_count = window_subset[window_subset['GateID'] == g].shape[0]
            row_features[f'Flow_{g}'] = flow_count
            
            # 3. 动态特征: 空闲度 (Recency) - 反映队列可能已空
            gate_history = history_subset[history_subset['GateID'] == g]
            if not gate_history.empty:
                last_exit = gate_history.iloc[-1]['ExitTime']
                seconds_since_last = (decision_time - last_exit).total_seconds()
            else:
                seconds_since_last = 60.0
            
            row_features[f'Recency_{g}'] = seconds_since_last
            
            # 4. 拥堵/繁忙 标记
            # 如果 G_1 真的很挤，它的 Recency 经常 < 2.0
            row_features[f'IsBusy_{g}'] = 1 if seconds_since_last < 2.5 else 0

        training_rows.append(row_features)

    df_train = pd.DataFrame(training_rows)
    return df_train

if __name__ == "__main__":
    # 1. 先生成数据
    # (确保你有原始csv，如果已经运行过第一步，这行可以注释掉)
    # generate_subway_data_v2() 
    
    # 2. 转换特征
    df_model = reconstruct_virtual_queue_v2(INPUT_FILE)
    
    # 3. 保存
    df_model.to_csv(OUTPUT_FILE, index=False)
    print(f"\n完成！训练数据已保存至: {OUTPUT_FILE}")
    
    # 4. 简单验证逻辑有效性
    print("\n数据逻辑验证:")
    # 理论上：选择 G_5 的人，通常是因为 G_1 极其拥挤（Flow_G_1 很高）
    # 我们看看选择 G_5 的那些时刻，G_1 的平均流率是多少？
    
    subset_choose_g5 = df_model[df_model['Choice'] == 'G_5']
    subset_choose_g1 = df_model[df_model['Choice'] == 'G_1']
    
    if not subset_choose_g5.empty:
        flow_g1_when_g5_chosen = subset_choose_g5['Flow_G_1'].mean()
        flow_g1_when_g1_chosen = subset_choose_g1['Flow_G_1'].mean()
        
        print(f"当乘客选择 G_1 时，G_1 平均流量: {flow_g1_when_g1_chosen:.2f} 人/30s")
        print(f"当乘客被迫去 G_5 时，G_1 平均流量: {flow_g1_when_g5_chosen:.2f} 人/30s")
        print("(如果后者 > 前者，说明模型捕捉到了'G_1太挤所以去G_5'的逻辑)")