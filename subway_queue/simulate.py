import numpy as np
import matplotlib.pyplot as plt
import random
import time

# 自动选择最优权重

# ==========================================
# 1. 基础配置 (移除可视化相关配置)
# ==========================================

CONFIG = {
    # 权重将在运行时动态修改
    'W_MOVE': 0.5,       
    'W_QUEUE': 0.5,      
    
    # --- 物理参数 ---
    'AGENT_RADIUS': 0.3,    
    'V_DESIRED': 1.5,       
    'V_QUEUE': 1.2,         
    'V_MAX': 2.0,           
    'REPULSION_STRENGTH': 5.0, 
    'REPULSION_RANGE': 0.8,    
    'STOP_DISTANCE': 0.1,   
    'QUEUE_GAP': 0.7,       
    
    # --- 业务参数 ---
    'DELTA_T': 1.5,         
    'MAX_SIM_DURATION': 90.0, # 设置较长的超时时间防止未跑完
    'TOTAL_AGENTS_PER_SIDE': 50, 
    'DT': 0.1,
    'COMMIT_DISTANCE': 1.0, 
    
    # --- 坐标 ---
    'GATES_POS': {
        'G001': [4.0, 10], 'G008': [6.0, 10], 'G007': [8.0, 10], 'G006': [10.0, 10], 'G057': [12.5, 10],
        'G002': [19.0, 10], 'G003': [21.0, 10], 'G004': [23.0, 10], 'G005': [25.0, 10], 'G009': [27.0, 10]
    },
    'SPAWN_LEFT': {'pos': [1, 2], 'group': 'LEFT'},
    'SPAWN_RIGHT': {'pos': [30, 2], 'group': 'RIGHT'}
}

LEFT_GROUP_IDS = ['G001', 'G008', 'G007', 'G006', 'G057']
RIGHT_GROUP_IDS = ['G002', 'G003', 'G004', 'G005', 'G009']

# ==========================================
# 2. 核心类 (剥离了绘图代码，只保留逻辑)
# ==========================================

class Gate:
    def __init__(self, uid):
        self.id = uid
        self.pos = np.array(CONFIG['GATES_POS'][uid])
        self.queue = [] 
        self.processing_time_left = 0
        self.total_passed = 0

    def get_tail_position(self):
        offset = np.array([0, -0.8]) 
        if not self.queue:
            return self.pos + offset
        last_agent = self.queue[-1]
        return last_agent.pos + np.array([0, -CONFIG['QUEUE_GAP']])

    def get_queue_cost(self):
        return len(self.queue) * CONFIG['DELTA_T']

    def update(self, dt):
        if self.queue:
            head_agent = self.queue[0]
            dist_to_gate = np.linalg.norm(head_agent.pos - self.pos)
            if dist_to_gate < 0.2:
                if self.processing_time_left > 0:
                    self.processing_time_left -= dt
                else:
                    finished_agent = self.queue.pop(0)
                    finished_agent.is_finished = True 
                    finished_agent.finish_time = self.current_sim_time # 记录完成时间
                    self.total_passed += 1
                    if self.queue:
                        self.processing_time_left = CONFIG['DELTA_T']
        # 注入当前时间以便Agent记录
        self.current_sim_time = 0 

class Agent:
    def __init__(self, uid, spawn_info, all_gates):
        self.id = uid
        self.pos = np.array(spawn_info['pos'], dtype=float) + np.random.uniform(-1.0, 1.0, 2)
        self.group = spawn_info['group']
        self.state = 'MOVING' 
        self.all_gates = all_gates
        self.target_gate = None
        self.velocity = np.zeros(2) 
        self.is_finished = False 
        self.finish_time = 0
        self.start_time = 0 # 将在生成时赋值
        self.make_decision()

    def make_decision(self):
        best_gate = None
        min_cost = float('inf')
        for gate in self.all_gates:
            tail_pos = gate.get_tail_position()
            dist = np.linalg.norm(tail_pos - self.pos)
            is_same = (self.group == 'LEFT' and gate.id in LEFT_GROUP_IDS) or \
                      (self.group == 'RIGHT' and gate.id in RIGHT_GROUP_IDS)
            if not is_same: dist += 18.0 
            
            # 使用全局 CONFIG 的当前权重
            cost = CONFIG['W_MOVE'] * (dist/CONFIG['V_DESIRED']) + CONFIG['W_QUEUE'] * gate.get_queue_cost()
            if cost < min_cost:
                min_cost = cost
                best_gate = gate
        self.target_gate = best_gate

    def apply_forces(self, all_agents):
        force = np.zeros(2)
        target_pos = None
        
        if self.state == 'MOVING':
            target_pos = self.target_gate.get_tail_position()
            desired_speed = CONFIG['V_DESIRED']
            driving_factor = 2.0
        elif self.state == 'QUEUEING':
            try:
                my_idx = self.target_gate.queue.index(self)
                if my_idx == 0: target_pos = self.target_gate.pos 
                else:
                    prev_agent = self.target_gate.queue[my_idx - 1]
                    target_pos = prev_agent.pos + np.array([0, -CONFIG['QUEUE_GAP']])
                desired_speed = CONFIG['V_QUEUE']
                driving_factor = 8.0 
            except ValueError: return np.zeros(2)

        direction = target_pos - self.pos
        dist = np.linalg.norm(direction)
        if dist < CONFIG['STOP_DISTANCE']: return -self.velocity * 5.0
        
        desired_v = (direction / dist) * desired_speed
        force += (desired_v - self.velocity) * driving_factor

        for other in all_agents:
            if other.id == self.id or other.is_finished: continue
            if self.state == 'QUEUEING' and other.state == 'MOVING': continue
            
            diff = self.pos - other.pos
            dist = np.linalg.norm(diff)
            safe_dist = CONFIG['AGENT_RADIUS'] * 2 + 0.1
            if dist < CONFIG['REPULSION_RANGE']:
                repulsion = CONFIG['REPULSION_STRENGTH'] * np.exp((safe_dist - dist) * 2)
                if self.state == 'QUEUEING' and other.state == 'QUEUEING': repulsion *= 0.5
                if dist > 0.01: force += (diff / dist) * repulsion
        return force

    def update_physics(self, dt, all_agents):
        force = self.apply_forces(all_agents)
        self.velocity += force * dt
        speed = np.linalg.norm(self.velocity)
        if speed > CONFIG['V_MAX']: self.velocity = (self.velocity / speed) * CONFIG['V_MAX']
        
        next_pos = self.pos + self.velocity * dt
        
        # 墙体约束
        if self.state == 'MOVING':
            if next_pos[1] > 9.8:
                tail_pos = self.target_gate.get_tail_position()
                if np.linalg.norm(self.pos - tail_pos) > 0.5:
                    self.velocity[1] = 0
                    next_pos[1] = 9.8

        # 锁定
        if self.state == 'QUEUEING':
            try:
                my_idx = self.target_gate.queue.index(self)
                tgt = self.target_gate.pos if my_idx == 0 else self.target_gate.queue[my_idx-1].pos + np.array([0, -CONFIG['QUEUE_GAP']])
                if np.linalg.norm(self.pos - tgt) < 0.05: self.velocity = np.zeros(2)
            except: pass

        self.pos = next_pos
        
        if self.state == 'MOVING':
            tail_pos = self.target_gate.get_tail_position()
            if np.linalg.norm(self.pos - tail_pos) < 0.5:
                self.state = 'QUEUEING'
                self.velocity = np.zeros(2) 
                self.target_gate.queue.append(self)
                if len(self.target_gate.queue) == 1:
                    self.target_gate.processing_time_left = CONFIG['DELTA_T']

# ==========================================
# 3. 单次仿真函数 (Headless)
# ==========================================

def run_single_simulation(w_move, w_queue, run_id):
    # 1. 设置权重
    CONFIG['W_MOVE'] = w_move
    CONFIG['W_QUEUE'] = w_queue
    
    # 2. 固定随机种子以保证公平对比
    random.seed(42)
    np.random.seed(42)
    
    # 3. 初始化对象
    gates = [Gate(uid) for uid in CONFIG['GATES_POS'].keys()]
    agents = []
    left_spawned = 0
    right_spawned = 0
    current_time = 0.0
    frame_cnt = 0
    
    finished_agents_durations = []
    queue_imbalance_records = [] # 记录每一帧的不平衡度
    
    # 4. 纯逻辑循环 (无绘图)
    while True:
        frame_cnt += 1
        current_time += CONFIG['DT']
        
        # 同步时间给 Gate (用于记录 finish_time)
        for g in gates: g.current_sim_time = current_time
        
        # --- 生成 ---
        # 稍微加速生成以增加压力测试效果
        progress = current_time / (CONFIG['MAX_SIM_DURATION'] * 0.6) 
        target_count = int(progress * CONFIG['TOTAL_AGENTS_PER_SIDE'])
        
        while left_spawned < target_count and left_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
            new_agent = Agent(len(agents), CONFIG['SPAWN_LEFT'], gates)
            new_agent.start_time = current_time
            agents.append(new_agent)
            left_spawned += 1
            
        while right_spawned < target_count and right_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
            new_agent = Agent(len(agents), CONFIG['SPAWN_RIGHT'], gates)
            new_agent.start_time = current_time
            agents.append(new_agent)
            right_spawned += 1
            
        # --- 更新 ---
        for g in gates: g.update(CONFIG['DT'])
        
        active_agents = [a for a in agents if not a.is_finished]
        
        # 记录不平衡度
        current_queues = [len(g.queue) for g in gates]
        queue_imbalance_records.append(np.std(current_queues))
        
        for a in active_agents:
            if a.state == 'MOVING' and frame_cnt % 10 == 0:
                target = a.target_gate.get_tail_position()
                if np.linalg.norm(a.pos - target) > CONFIG['COMMIT_DISTANCE']:
                    a.make_decision()
            a.update_physics(CONFIG['DT'], active_agents)
            
        # --- 结束判定 ---
        all_spawned = (left_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE']) and \
                      (right_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE'])
        
        if all_spawned and len(active_agents) == 0:
            break
        
        if current_time >= CONFIG['MAX_SIM_DURATION']:
            break
            
    # 5. 计算指标
    for a in agents:
        if a.is_finished:
            finished_agents_durations.append(a.finish_time - a.start_time)
            
    avg_time = np.mean(finished_agents_durations) if finished_agents_durations else 999.0
    avg_imbalance = np.mean(queue_imbalance_records)
    
    return avg_time, avg_imbalance

# ==========================================
# 4. 自动寻参主程序
# ==========================================

print("Starting Parameter Optimization (Grid Search)...")
print("-" * 50)
print(f"{'W_MOVE':<10} | {'W_QUEUE':<10} | {'Avg Time (s)':<15} | {'Imbalance (Std)':<15}")
print("-" * 50)

# 定义搜索空间 (0.0 到 1.0，步长 0.05)
w_move_values = np.linspace(0.0, 1.0, 21)
results_time = []
results_imbalance = []

for i, w_move in enumerate(w_move_values):
    w_queue = 1.0 - w_move
    
    # 运行单次仿真
    avg_t, avg_imb = run_single_simulation(w_move, w_queue, i)
    
    results_time.append(avg_t)
    results_imbalance.append(avg_imb)

    
    print(f"{w_move:.2f}       | {w_queue:.2f}       | {avg_t:.2f}            | {avg_imb:.2f}")

# ==========================================
# 5. 结果可视化与分析
# ==========================================

# 寻找最优解 (这里定义最优为：平均时间 * 0.7 + 不平衡度 * 0.3 的加权分数最低，或者仅看时间)
# 我们这里简单取“平均时间最低”的作为最优，通常时间低也意味着负载均衡好
best_idx = np.argmin(results_time)
# best_idx = np.argmin([t*0.7 + imb*0.3 for t, imb in zip(results_time, results_imbalance)])
best_w_move = w_move_values[best_idx]
best_w_queue = 1.0 - best_w_move

print("-" * 50)
print(f"BEST RESULT FOUND:")
print(f"W_MOVE = {best_w_move:.2f}, W_QUEUE = {best_w_queue:.2f}")
print(f"Min Avg Time = {results_time[best_idx]:.2f}s")

# 绘图
fig, ax1 = plt.subplots(figsize=(10, 6))

color = 'tab:red'
ax1.set_xlabel('Weight of Move (W_MOVE)')
ax1.set_ylabel('Avg Passage Time (s)', color=color)
ax1.plot(w_move_values, results_time, color=color, marker='o', label='Time (Efficiency)')
ax1.tick_params(axis='y', labelcolor=color)
ax1.grid(True, linestyle='--', alpha=0.5)

# 双轴显示不平衡度
ax2 = ax1.twinx()  
color = 'tab:blue'
ax2.set_ylabel('Queue Imbalance (Std Dev)', color=color)  
ax2.plot(w_move_values, results_imbalance, color=color, marker='s', linestyle='--', label='Imbalance (Fairness)')
ax2.tick_params(axis='y', labelcolor=color)

plt.title('Parameter Sensitivity Analysis: Move vs Queue Weight\n'
          f'Best Performance at W_MOVE={best_w_move:.2f}')
fig.tight_layout()  
plt.show()