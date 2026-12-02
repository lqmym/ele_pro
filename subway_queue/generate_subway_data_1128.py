"""
改进版地铁闸机选择训练数据生成器
核心创新：
1. 动态决策时间（基于行走距离+服务时间）
2. 队列长度估计（D/M/1队列模型）
3. 相对竞争特征（捕捉闸机间替代关系）
4. 时间分段特征（区分高峰/平峰行为）
5. 负样本增强（解决选择偏差）
6. 高效历史查询（二分查找优化）
"""

import pandas as pd
import numpy as np
from datetime import timedelta
from tqdm import tqdm
import bisect
import time

# ==========================================
# 配置参数 (全部可调)
# ==========================================
INPUT_FILE = './subway_queue/subway_exit_log.csv'
OUTPUT_FILE = './subway_queue/training_dataset_logit.csv'

# 行为参数
WALKING_SPEED = 1.2  # 米/秒 (成年人平均步行速度)
SERVICE_RATE = 2.0   # 秒/人 (闸机处理时间)
PROCESSING_TIME = 1.5  # 秒 (固定处理时间，如刷卡)
BASE_LAG_TIME = 3.0  # 秒 (无距离时的最小决策延迟)

# 计算优化
USE_BINARY_SEARCH = True  # 启用二分查找加速历史查询
ENABLE_NEGATIVE_SAMPLES = True  # 生成负样本（未选择的闸机）
NEGATIVE_SAMPLE_WEIGHT = 0.3  # 负样本权重

# 闸机物理配置
GATE_DISTANCES = {
    'G_1': 0.0,   # 扶梯正前方
    'G_2': 1.5, 
    'G_3': 3.0, 
    'G_4': 4.5, 
    'G_5': 6.0    # 最远端
}
GATES = list(GATE_DISTANCES.keys())

def estimate_queue_length(gate_history, decision_time, service_rate=SERVICE_RATE):
    """
    高效估计决策时刻的队列长度
    优化：利用预计算的服务结束时间 + 二分查找
    
    队列长度 = 决策时刻前到达人数 - 决策时刻前完成服务人数
    """
    if gate_history.empty:
        return 0
    
    # 获取决策时间点前完成服务的人数 (服务结束时间 <= decision_time)
    # 使用二分查找定位
    end_times = gate_history['service_end'].values
    idx = bisect.bisect_right(end_times, decision_time)
    served_count = idx
    
    # 获取决策时间点前到达的人数 (ExitTime <= decision_time)
    exit_times = gate_history['ExitTime'].values
    idx_arr = bisect.bisect_right(exit_times, decision_time)
    arrived_count = idx_arr
    
    # 队列长度不能为负
    queue_len = max(0, arrived_count - served_count)
    return queue_len

def reconstruct_enhanced_dataset(file_path):
    print(f"🚀 读取数据: {file_path}")
    start_time = time.time()
    
    # 读取并预处理数据
    df = pd.read_csv(file_path, parse_dates=['ExitTime'])
    df = df.sort_values('ExitTime').reset_index(drop=True)
    
    # 预计算服务结束时间 (ExitTime - SERVICE_RATE)
    df['service_end'] = df['ExitTime'] - timedelta(seconds=SERVICE_RATE)
    
    # 为每个闸机建立时间索引（用于二分查找）
    gate_histories = {}
    for gate in GATES:
        gate_df = df[df['GateID'] == gate].copy()
        gate_histories[gate] = {
            'ExitTime': gate_df['ExitTime'].values,
            'service_end': gate_df['service_end'].values,
            'df': gate_df
        }
    
    # 为整个历史建立时间索引（用于全局流量计算）
    all_exit_times = df['ExitTime'].values
    all_gate_ids = df['GateID'].values
    
    training_rows = []
    total_users = len(df)
    print(f"⏱️ 准备就绪! 开始为 {total_users:,} 位乘客重构决策场景...")
    
    # 主循环：为每位乘客构建特征
    for i in tqdm(range(total_users), desc="构建特征"):
        current_user = df.iloc[i]
        gate_id = current_user['GateID']
        
        # ================================
        # 1. 动态计算决策时间
        # ================================
        distance = GATE_DISTANCES[gate_id]
        walking_time = distance / WALKING_SPEED
        total_delay = walking_time + PROCESSING_TIME + BASE_LAG_TIME
        decision_time = current_user['ExitTime'] - timedelta(seconds=total_delay)
        
        # ================================
        # 2. 提取时间上下文特征
        # ================================
        hour = decision_time.hour
        is_morning_peak = 1 if 7 <= hour < 9 else 0
        is_evening_peak = 1 if 17 <= hour < 19 else 0
        
        # ================================
        # 3. 全局流量窗口 (过去60秒)
        #    用于计算相对特征
        # ================================
        window_start = decision_time - timedelta(seconds=60)
        
        # 二分查找窗口内所有记录
        left_idx = bisect.bisect_left(all_exit_times, window_start)
        right_idx = bisect.bisect_right(all_exit_times, decision_time)
        window_subset = df.iloc[left_idx:right_idx]
        
        # 计算窗口内总流量
        total_flow_in_window = len(window_subset)
        
        # ================================
        # 4. 为每个闸机构建特征
        # ================================
        base_features = {
            'UserID': current_user['UserID'],
            'Choice': gate_id,
            'DecisionTime': decision_time,
            'IsMorningPeak': is_morning_peak,
            'IsEveningPeak': is_evening_peak,
            'TotalFlow60s': total_flow_in_window
        }
        
        gate_features = {}
        
        # 收集所有闸机的Recency值用于计算中位数
        all_recency = []
        
        for g in GATES:
            # --- 4.1 静态特征 ---
            gate_features[f'Dist_{g}'] = GATE_DISTANCES[g]
            
            # --- 4.2 动态流量特征 (30秒窗口) ---
            flow_window_start = decision_time - timedelta(seconds=30)
            flow_left = bisect.bisect_left(all_exit_times, flow_window_start)
            flow_right = bisect.bisect_right(all_exit_times, decision_time)
            
            # 二分查找该闸机在窗口内的记录
            gate_mask = (all_gate_ids[flow_left:flow_right] == g)
            flow_count = np.sum(gate_mask)
            gate_features[f'Flow_{g}'] = flow_count
            
            # --- 4.3 队列长度估计 ---
            hist = gate_histories[g]
            if len(hist['ExitTime']) > 0:
                # 二分查找决策时间前的所有记录
                idx_end = bisect.bisect_right(hist['ExitTime'], decision_time)
                gate_hist = hist['df'].iloc[:idx_end]
                
                queue_len = estimate_queue_length(gate_hist, decision_time)
                gate_features[f'QueueLen_{g}'] = queue_len
                gate_features[f'IsBusy_{g}'] = 1 if queue_len > 0 else 0
                
                # 计算Recency（上次服务完成时间）
                if idx_end > 0:
                    last_service_end = hist['service_end'][idx_end-1]
                    seconds_since_last = (decision_time - pd.Timestamp(last_service_end)).total_seconds()
                else:
                    seconds_since_last = 60.0  # 默认空闲
            else:
                queue_len = 0
                seconds_since_last = 60.0
                gate_features[f'QueueLen_{g}'] = 0
                gate_features[f'IsBusy_{g}'] = 0
            
            gate_features[f'Recency_{g}'] = seconds_since_last
            all_recency.append(seconds_since_last)
        
        # 计算全局Recency中位数（用于相对特征）
        median_recency = np.median(all_recency) if all_recency else 0
        
        # --- 4.4 相对竞争特征 (第二轮循环) ---
        for g in GATES:
            # 流量占比
            flow_ratio = gate_features[f'Flow_{g}'] / total_flow_in_window if total_flow_in_window > 0 else 0
            gate_features[f'FlowRatio_{g}'] = flow_ratio
            
            # 距离优势 (vs 最近闸机)
            min_dist = min(GATE_DISTANCES.values())
            gate_features[f'DistAdvantage_{g}'] = GATE_DISTANCES[g] - min_dist
            
            # 空闲优势 (vs 其他闸机中位数)
            recency_adv = gate_features[f'Recency_{g}'] - median_recency
            gate_features[f'RecencyAdvantage_{g}'] = recency_adv
            
            # 交互特征
            gate_features[f'Dist_x_MorningPeak_{g}'] = gate_features[f'Dist_{g}'] * is_morning_peak
            gate_features[f'QueueLen_x_EveningPeak_{g}'] = gate_features[f'QueueLen_{g}'] * is_evening_peak
        
        # --- 4.5 合并特征 ---
        row_features = {**base_features, **gate_features}
        training_rows.append(row_features)
    
    # ================================
    # 5. 负样本增强 (解决选择偏差)
    # ================================
    if ENABLE_NEGATIVE_SAMPLES:
        print("\n✨ 生成负样本 (捕捉未选择行为)...")
        enhanced_rows = []
        
        for row in tqdm(training_rows, desc="生成负样本"):
            chosen_gate = row['Choice']
            
            # 保留原始正样本
            positive_sample = row.copy()
            positive_sample['IsActualChoice'] = 1
            positive_sample['SampleWeight'] = 1.0
            enhanced_rows.append(positive_sample)
            
            # 为每个未选择的闸机生成负样本
            for g in GATES:
                if g == chosen_gate:
                    continue
                
                negative_sample = row.copy()
                negative_sample['Choice'] = g  # 伪标签：该闸机未被选择
                negative_sample['IsActualChoice'] = 0
                negative_sample['SampleWeight'] = NEGATIVE_SAMPLE_WEIGHT
                enhanced_rows.append(negative_sample)
        
        df_train = pd.DataFrame(enhanced_rows)
        print(f"✅ 负样本增强完成! 样本量: {len(training_rows):,} → {len(df_train):,} (+{len(df_train)/len(training_rows)-1:.1%})")
    else:
        df_train = pd.DataFrame(training_rows)
        df_train['IsActualChoice'] = 1
        df_train['SampleWeight'] = 1.0
    
    # ================================
    # 6. 保存与验证
    # ================================
    processing_time = time.time() - start_time
    print(f"\n⏱️ 数据重构完成! 耗时: {processing_time:.2f}秒 ({len(df_train)/processing_time:.1f} 样本/秒)")
    
    # 保存数据
    df_train.to_csv(OUTPUT_FILE, index=False)
    print(f"💾 训练数据已保存至: {OUTPUT_FILE}")
    
    # 简单验证
    print("\n🔍 数据验证:")
    if 'QueueLen_G_1' in df_train.columns:
        g1_queue_mean = df_train['QueueLen_G_1'].mean()
        print(f"  • G_1 平均队列长度: {g1_queue_mean:.2f} 人")
    
    if ENABLE_NEGATIVE_SAMPLES:
        actual_ratio = df_train['IsActualChoice'].mean()
        print(f"  • 正样本比例: {actual_ratio:.2%}")
    
    # 高峰时段验证
    morning_peak = df_train[df_train['IsMorningPeak'] == 1]
    if not morning_peak.empty:
        g1_dist_effect = morning_peak['Dist_G_1'].mean() - morning_peak['Dist_G_5'].mean()
        print(f"  • 早高峰G_1 vs G_5距离差: {g1_dist_effect:.1f}米 (应≈6.0)")
    
    return df_train

if __name__ == "__main__":
    # 生成增强版训练数据
    df_enhanced = reconstruct_enhanced_dataset(INPUT_FILE)
    
    # 高级验证 (可选)
    print("\n📊 高级行为验证 (样本量>1000时):")
    if len(df_enhanced) > 1000:
        # 验证1: G_1拥挤时是否转向G_5
        crowded_g1 = df_enhanced[
            (df_enhanced['QueueLen_G_1'] > 3) & 
            (df_enhanced['IsActualChoice'] == 1)
        ]
        
        if len(crowded_g1) > 50:
            g5_ratio = (crowded_g1['Choice'] == 'G_5').mean()
            normal_g5_ratio = (df_enhanced[df_enhanced['IsActualChoice'] == 1]['Choice'] == 'G_5').mean()
            print(f"  • G_1队列>3人时选择G_5的比例: {g5_ratio:.2%} (基准: {normal_g5_ratio:.2%})")
        
        # 验证2: 早高峰距离敏感度
        morning = df_enhanced[df_enhanced['IsMorningPeak'] == 1]
        if len(morning) > 100:
            # 计算距离每增加1米，选择概率变化
            from sklearn.linear_model import LogisticRegression
            
            X = morning[['Dist_G_1', 'QueueLen_G_1', 'Recency_G_1']].values
            y = (morning['Choice'] == 'G_1').astype(int).values
            
            model = LogisticRegression(max_iter=1000).fit(X, y)
            dist_coef = model.coef_[0][0]
            print(f"  • 早高峰距离系数: {dist_coef:.4f} (每米概率变化: {dist_coef*100:.2f}%)")
    
    print("\n✅ 全部完成! 数据已准备好用于离散选择建模")