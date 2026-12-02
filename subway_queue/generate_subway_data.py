import pandas as pd
import numpy as np
import random
from datetime import datetime, timedelta

def generate_subway_data(file_name='./subway_queue/subway_exit_log.csv'):
    # --- 设定参数 ---
    start_time = datetime(2025, 11, 24, 8, 0, 0)
    num_trains = 12  # 模拟1小时
    gates = ['G_1', 'G_2', 'G_3', 'G_4', 'G_5']
    
    # ==========================================
    # 修改点 1: 闸机选择概率 (就近原则)
    # ==========================================
    # G_1 (最近): 30% 的人首选
    # G_2: 25%
    # G_3: 20%
    # G_4: 15%
    # G_5 (最远): 10% (只有极少数人愿意走那么远，或者是有大件行李)
    gate_weights = [0.30, 0.25, 0.20, 0.15, 0.10] 
    
    # 闸机基础服务时间 (秒)
    # G_5 依然设为宽通道(Wide Gate)，处理稍慢，人脸识别耗时更长
    base_service_time = {'G_1': 1.5, 'G_2': 1.5, 'G_3': 1.5, 'G_4': 1.5, 'G_5': 3.0}

    all_records = []
    user_id_counter = 20001
    
    # 记录每个闸机下一次变为空闲的时间点
    gate_free_time = {g: start_time for g in gates}

    print("正在模拟基于[就近原则]的早高峰数据...")

    for train_idx in range(num_trains):
        # 列车每5分钟一班
        train_arrival = start_time + timedelta(minutes=5 * train_idx)
        
        # 生成 300-400 名乘客
        num_passengers = int(np.random.normal(350, 40))
        
        passengers = []
        for _ in range(num_passengers):
            # 步行时间：去 G_1 最快，去 G_5 最慢
            # 我们给每个闸机设定不同的基础步行耗时
            # 即使人们想去 G_1，但如果 G_1 队太长，现实中会有人换道
            # 但为了简化生成器，我们假设人们按 gate_weights 固有偏好选择
            
            chosen_gate = random.choices(gates, weights=gate_weights, k=1)[0]
            
            # 模拟步行到闸机口的时间差异 (G_1 近，耗时短；G_5 远，耗时长)
            gate_index = gates.index(chosen_gate)
            distance_penalty = gate_index * 5  # 每远一个闸机，多走5秒
            walk_duration = max(10, np.random.normal(30 + distance_penalty, 10))
            
            arrival_at_gate = train_arrival + timedelta(seconds=walk_duration)
            
            passengers.append({
                'arrival': arrival_at_gate,
                'gate': chosen_gate,
                'id': user_id_counter
            })
            user_id_counter += 1
        
        # 按到达时间排序
        passengers.sort(key=lambda x: x['arrival'])

        # 处理排队逻辑
        for p in passengers:
            gate = p['gate']
            arrival_time = p['arrival']
            
            # 服务耗时
            process_duration = max(1.0, np.random.normal(base_service_time[gate], 0.5))
            
            # 开始服务时间 = max(人到闸机口, 闸机把上一个人送走)
            start_process_time = max(arrival_time, gate_free_time[gate])
            
            exit_time = start_process_time + timedelta(seconds=process_duration)
            gate_free_time[gate] = exit_time
            
            all_records.append([p['id'], gate, exit_time])

    df = pd.DataFrame(all_records, columns=['UserID', 'GateID', 'ExitTime'])
    df = df.sort_values('ExitTime')
    
    df.to_csv(file_name, index=False)
    print(f"生成完成！共 {len(df)} 条数据，保存为 {file_name}")
    print("分布预览 (各闸机人数):")
    print(df['GateID'].value_counts())
    return df

if __name__ == "__main__":
    generate_subway_data()