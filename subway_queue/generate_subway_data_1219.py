import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

# ==========================================
# 1. 数据准备 (模拟读取 Excel)
# ==========================================


df_raw = pd.read_excel('subway_queue\subway_data.xlsx')


# ==========================================
# 2. 核心算法：微观数据生成器 (The Pulse Generator)
# ==========================================
def generate_micro_arrivals(df):
    """
    将5分钟聚合数据转化为微秒级到达时间戳
    假设：每个5分钟区间内有一班列车到达，客流服从正态分布
    """
    micro_records = []
    base_date = datetime(2025, 1, 1) # 假设今天的日期
    
    print("正在生成微观数据...")
    
    for idx, row in df.iterrows():
        # 解析时间字符串 "07:30~07:34" -> 07:30:00
        time_str = row['Time'].split('~')[0]
        start_dt = datetime.strptime(time_str, "%H:%M").replace(
            year=base_date.year, month=base_date.month, day=base_date.day
        )
        
        # 遍历每个闸机
        for gate in df.columns:
            if gate == 'Time': continue
            
            count = row[gate]
            if count == 0: continue
            
            # --- 脉冲模拟逻辑 ---
            # 假设列车在5分钟窗口的第 60秒~120秒 之间到达
            # 使用正态分布生成到达时间的偏移量 (秒)
            # loc=90: 平均在第1分半钟到达, scale=60: 标准差60秒
            offsets = np.random.normal(loc=90, scale=60, size=count)
            
            # 限制偏移量在 0~300秒 之间 (防止越界到下一个时段)
            offsets = np.clip(offsets, 0, 299)
            
            for offset in offsets:
                arrival_time = start_dt + timedelta(seconds=offset)
                # 增加一点微秒级的随机抖动，避免时间完全重复
                arrival_time += timedelta(microseconds=np.random.randint(0, 1000000))
                
                micro_records.append({
                    'GateID': gate,
                    'ArrivalTime': arrival_time,
                    'TimeWindow': row['Time']
                })
                
    # 转换为 DataFrame 并按时间排序
    df_micro = pd.DataFrame(micro_records)
    df_micro = df_micro.sort_values('ArrivalTime').reset_index(drop=True)
    return df_micro

# ==========================================
# 3. 核心算法：排队情景模拟 (Queue Simulator)
# ==========================================
def simulate_queuing(df_micro):
    """
    基于生成的到达时间，计算每个人的排队和出站时间
    规则：FCFS (先来先服务), 单服务台
    """
    print("正在模拟排队过程...")
    
    # 记录每个闸机上一个人的完成时间 (Free Time)
    gate_free_time = {} 
    
    results = []
    
    for idx, row in df_micro.iterrows():
        gate = row['GateID']
        arrival = row['ArrivalTime']
        
        # 初始化该闸机的空闲时间
        if gate not in gate_free_time:
            gate_free_time[gate] = arrival
            
        # --- 排队计算核心公式 ---
        # 开始服务时间 = max(我到达的时间, 上一个人离开的时间)
        start_service = max(arrival, gate_free_time[gate])
        
        # 计算排队等待时长
        wait_duration = (start_service - arrival).total_seconds()

        # 模拟刷卡耗时 (正态分布: 平均3.0秒, 波动0.5秒)
        service_duration = max(1.0, np.random.normal(3.0, 0.5))
        
        # 离开时间
        exit_time = start_service + timedelta(seconds=service_duration)
        
        # 更新闸机空闲时间
        gate_free_time[gate] = exit_time
        
        results.append({
            'UserID': idx + 1,
            'GateID': gate,
            'ArrivalTime': arrival,
            'StartService': start_service,
            'ExitTime': exit_time,
            'WaitTime_Sec': round(wait_duration, 3), # 保留3位小数(毫秒级)
            'ServiceTime_Sec': round(service_duration, 3)
        })
        
    return pd.DataFrame(results)

# ==========================================
# 4. 执行与可视化
# ==========================================

# A. 生成微观到达数据
df_micro_input = generate_micro_arrivals(df_raw)

# B. 运行排队模拟
df_simulation = simulate_queuing(df_micro_input)

# C. 结果展示
print("\n--- 模拟结果预览 (前10条) ---")
# 显示微秒级时间戳
print(df_simulation[['GateID', 'ArrivalTime', 'ExitTime', 'WaitTime_Sec']].head(10))

# D. 统计分析：哪个时段排队最严重？
# 将数据按1分钟重采样，看平均等待时间
df_simulation.set_index('ArrivalTime', inplace=True)
df_resampled = df_simulation.groupby('GateID').resample('5Min')['WaitTime_Sec'].mean().unstack(level=0)

print("\n--- 瓶颈分析: 各闸机平均等待时间 (秒) ---")
print(df_resampled.fillna(0).round(2).tail(5)) # 看最后几个时段

# E. 绘图：瞬间排队长度可视化
# 我们只画最繁忙的 G009 和 G005
plt.figure(figsize=(12, 6))

# 筛选 G009 的数据
g009_data = df_simulation[df_simulation['GateID'] == 'G009'].reset_index() # reset index to get ArrivalTime back

# 绘制等待时间散点图
plt.scatter(g009_data['ArrivalTime'], g009_data['WaitTime_Sec'], 
            alpha=0.6, s=10, label='Passenger Wait Time (G009)', color='red')

plt.title("Micro-Simulation: Passenger Waiting Time at Gate G009")
plt.xlabel("Time")
plt.ylabel("Wait Time (Seconds)")
plt.grid(True, alpha=0.3)
plt.legend()
plt.show()

# 保存结果
df_simulation.to_csv('subway_queue/micro_simulation_result.csv')