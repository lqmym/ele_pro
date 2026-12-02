import pandas as pd
import numpy as np
import time

# ==========================================
# 1. 数据准备
# ==========================================
df = pd.read_csv('./subway_queue/training_dataset_logit.csv')
print(f"数据加载成功！共 {len(df)} 条样本。")

V_ROBOT = 1.2
GATES = ['G_1', 'G_2', 'G_3', 'G_4', 'G_5']
DELTA_T_WINDOW = 30.0  # 假设流量是按30秒统计的

# ==========================================
# 2. 特征工程 (仅保留两项)
# ==========================================
# 维度变为: [样本数, 闸机数, 特征数=2]
X_features = np.zeros((len(df), len(GATES), 2))
y_true = np.zeros(len(df), dtype=int)
gate_map = {g: i for i, g in enumerate(GATES)}

print("正在构建双因素特征矩阵...")

for i, row in df.iterrows():
    if row['Choice'] in gate_map:
        y_true[i] = gate_map[row['Choice']]
    else:
        continue
        
    for j, g in enumerate(GATES):
        dist = row[f'Dist_{g}']
        n_flow = row[f'Flow_{g}']
        
        # --- 1. 效率项 (Efficiency/Move) ---
        c_move = dist / V_ROBOT
        
        # --- 2. 拥挤项 (Crowding/Queue) ---
        # 依然使用平方项逻辑: N * (N / Window)
        c_queue = n_flow * (n_flow / DELTA_T_WINDOW)
        
        # (已删除惩罚项 c_penalty)
        
        X_features[i, j, 0] = c_move
        X_features[i, j, 1] = c_queue

# ==========================================
# 3. 损失函数
# ==========================================
def calc_loss(w1, w2, features, labels):
    # Utility = -(w1 * Move + w2 * Queue)
    utility = -1 * (w1 * features[:, :, 0] + 
                    w2 * features[:, :, 1])
    
    # Softmax
    max_u = np.max(utility, axis=1, keepdims=True)
    exp_u = np.exp(utility - max_u)
    sum_exp_u = np.sum(exp_u, axis=1, keepdims=True)
    probs = exp_u / (sum_exp_u + 1e-10)
    
    # NLL
    picked_probs = probs[np.arange(len(labels)), labels]
    picked_probs = np.clip(picked_probs, 1e-10, 1.0)
    return -np.sum(np.log(picked_probs))

# ==========================================
# 4. 一维递归搜索 (Single Variable Search)
# ==========================================
# 因为 w2 = 1 - w1，所以只需搜索 w1 一个变量
def recursive_1d_search(center_w1, step_size, depth, max_depth=4):
    """
    一维递归搜索：只找 w1，自动算出 w2
    """
    if depth > max_depth:
        return center_w1

    print(f"\n>>> [第 {depth} 层] 步长: {step_size:.4f}, 中心 w1: {center_w1:.4f}")
    
    if depth == 1:
        # 第一层全范围扫描 (0 到 1)
        search_range = np.arange(0, 1.0001, step_size)
    else:
        # 后续层局部扫描 (中心点 +/- 10步)
        radius = step_size * 10
        search_range = np.arange(max(0, center_w1 - radius), min(1, center_w1 + radius), step_size)

    best_loss = float('inf')
    best_w1 = center_w1

    for w1 in search_range:
        # 强制约束
        w2 = 1.0 - w1
        
        loss = calc_loss(w1, w2, X_features, y_true)
        
        if loss < best_loss:
            best_loss = loss
            best_w1 = w1

    best_w2 = 1.0 - best_w1
    print(f"    最佳: w1={best_w1:.4f}, w2={best_w2:.4f}, Loss={best_loss:.2f}")
    
    return recursive_1d_search(best_w1, step_size / 10.0, depth + 1, max_depth)

# ==========================================
# 5. 执行训练
# ==========================================
print("开始双因素权重训练 (w1 + w2 = 1)...")
# 初始步长 0.05
final_w1 = recursive_1d_search(0.5, 0.05, 1, 4)
final_w2 = 1.0 - final_w1

# ==========================================
# 6. 结果与验证
# ==========================================
print("\n" + "="*40)
print("【最终训练结果】")
print("="*40)
print(f"w1 (效率/距离权重): {final_w1:.5f}  ({final_w1:.2%})")
print(f"w2 (拥挤/流量权重): {final_w2:.5f}  ({final_w2:.2%})")
print("-" * 40)

# 计算准确率
def get_acc(w1, w2):
    u = -1 * (w1*X_features[:,:,0] + w2*X_features[:,:,1])
    preds = np.argmax(u, axis=1)
    return np.mean(preds == y_true)

acc = get_acc(final_w1, final_w2)
print(f"模型准确率: {acc:.2%}")

# 解释
print("\n>>> 结论:")
if final_w1 > final_w2:
    print("这群乘客更【懒】：距离产生的阻力 > 拥挤产生的阻力。")
else:
    print("这群乘客更【急】：拥挤产生的阻力 > 距离产生的阻力。")
    ratio = final_w2 / (final_w1 + 1e-10)
    print(f"他们对拥挤的敏感度是对距离敏感度的 {ratio:.1f} 倍。")