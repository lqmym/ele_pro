import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
import matplotlib.lines as mlines
import random

# ==========================================
# 1. 核心配置：纯物理仿真参数
# ==========================================

CONFIG = {
    # --- 效用函数权重 (核心) ---
    # 在没有人工距离惩罚的情况下，我们稍微提升移动权重的占比
    # 模拟现实：人其实很懒，哪怕远处的空着，如果太远了也不想走
    'W_MOVE': 0.45,       # 移动成本权重 (时间)
    'W_QUEUE': 0.55,      # 排队成本权重 (时间)
    
    # --- 动力学参数 ---
    'V_ROBOT': 1.4,         # 行人平均步行速度 (m/s, 约 5km/h)
    'DELTA_T': 2.5,         # 单人通过闸机耗时 (刷卡+通行, s)
    'CROSSING_PENALTY': 20.0, # 跨越左右分区的心理/物理阻隔成本 (米)
    
    # --- 智能体决策逻辑 ---
    'RETHINK_INTERVAL': 15,  # 反应频率：每1.5秒(15帧)重新评估一次
    'SWITCH_THRESHOLD': 0.8, # 迟滞阈值：新路径显著优于旧路径才切换
    'COMMIT_DISTANCE': 3.5,  # 承诺距离：进入闸机前 3.5m 锁定目标，不再换道
    
    # --- 场景布局 (单位: 米) ---
    # 保持稍微拉开的间距，以便视觉观察
    'GATES_POS': {
        # 左侧组 (入口偏左)
        'G001': [5.0, 12], 'G008': [6.5, 12], 'G007': [8.0, 12], 'G006': [9.5, 12], 'G057': [11.5, 12],
        # 右侧组 (入口偏右)
        'G002': [19.0, 12], 'G003': [20.5, 12], 'G004': [22.0, 12], 'G005': [23.5, 12], 'G009': [25.5, 12]
    },
    'SPAWN_LEFT': {'pos': [2, 2], 'group': 'LEFT'},
    'SPAWN_RIGHT': {'pos': [28, 2], 'group': 'RIGHT'}
}

# 组别定义用于跨区判定
LEFT_GROUP_IDS = ['G001', 'G008', 'G007', 'G006', 'G057']
RIGHT_GROUP_IDS = ['G002', 'G003', 'G004', 'G005', 'G009']

# ==========================================
# 2. 统计模块
# ==========================================
class StatsRecorder:
    def __init__(self):
        self.time_history = []
        self.queue_std_history = []
        self.finished_agents_time = []
        self.total_finished_count = 0

    def record_frame(self, time, gates):
        queues = [len(g.queue) for g in gates]
        self.time_history.append(time)
        self.queue_std_history.append(np.std(queues))

    def record_agent_finish(self, start_time, end_time):
        self.finished_agents_time.append(end_time - start_time)
        self.total_finished_count += 1

    def plot_analysis(self):
        fig_stats, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
        fig_stats.suptitle('Simulation Performance Analysis (Physics Based)', fontsize=16)

        ax1.plot(self.time_history, self.queue_std_history, color='#800080', alpha=0.8)
        ax1.set_title("Queue Load Imbalance (Std Dev)")
        ax1.set_xlabel("Time (s)")
        ax1.set_ylabel("Std Dev")
        ax1.grid(True, linestyle='--', alpha=0.6)

        if self.finished_agents_time:
            ax2.hist(self.finished_agents_time, bins=20, color='#2ca02c', alpha=0.7, edgecolor='black')
            avg_time = np.mean(self.finished_agents_time)
            ax2.axvline(avg_time, color='red', linestyle='--', linewidth=2, label=f'Avg: {avg_time:.2f}s')
            ax2.legend()
        ax2.set_title("Passage Time Distribution")
        
        plt.tight_layout()
        plt.show()

stats = StatsRecorder()

# ==========================================
# 3. 核心类定义
# ==========================================

class Gate:
    def __init__(self, uid):
        self.id = uid
        self.pos = np.array(CONFIG['GATES_POS'][uid])
        # [修改] 移除了人工深度惩罚，完全依赖 pos 的物理坐标
        self.queue = []
        self.processing_time_left = 0
        self.total_passed = 0  

    def get_queue_cost(self):
        # 估算排队时间 = 人数 * 单人耗时
        return len(self.queue) * CONFIG['DELTA_T']

    def update(self, dt, current_time):
        if self.queue:
            if self.processing_time_left > 0:
                self.processing_time_left -= dt
            else:
                finished_agent = self.queue.pop(0)
                finished_agent.is_finished = True
                self.total_passed += 1 
                stats.record_agent_finish(finished_agent.start_time, current_time)
                if self.queue:
                    self.processing_time_left = CONFIG['DELTA_T']

class Agent:
    def __init__(self, uid, spawn_info, all_gates, start_time):
        self.id = uid
        # 增加一些出生点的随机性，模拟人群宽度
        self.pos = np.array(spawn_info['pos'], dtype=float) + np.random.uniform(-1.0, 1.0, 2)
        self.group_origin = spawn_info['group']
        # 使用更写实的颜色
        self.color = '#3b5998' if self.group_origin == 'LEFT' else '#c0392b' 
        self.start_time = start_time
        
        self.state = 'MOVING' 
        self.is_locked = False 
        self.all_gates = all_gates
        
        # 初始决策
        self.target_gate, self.current_cost = self.evaluate_best_gate()
        self.is_finished = False
        self.decision_timer = random.randint(0, CONFIG['RETHINK_INTERVAL']) # 错峰决策

    def calculate_single_gate_cost(self, gate):
        # [核心修改] 纯物理计算
        # 1. 计算欧几里得距离 (直线距离)
        # 注意：这里假设了可以走直线。如果场景有墙，应该用寻路算法(A*)距离，
        # 但在这个开阔大厅场景中，欧几里得距离是很好的近似。
        physical_dist = np.linalg.norm(gate.pos - self.pos)
        
        # 2. 跨区逻辑 (模拟物理阻隔)
        is_same_side = False
        if self.group_origin == 'LEFT' and gate.id in LEFT_GROUP_IDS: is_same_side = True
        elif self.group_origin == 'RIGHT' and gate.id in RIGHT_GROUP_IDS: is_same_side = True
        
        if not is_same_side:
            physical_dist += CONFIG['CROSSING_PENALTY']
            
        # 3. 转化为时间成本 (Cost = Time)
        t_move = physical_dist / CONFIG['V_ROBOT']
        t_queue = gate.get_queue_cost()
        
        # 4. 加权总成本
        return CONFIG['W_MOVE'] * t_move + CONFIG['W_QUEUE'] * t_queue

    def evaluate_best_gate(self):
        best_gate = None
        min_cost = float('inf')
        for gate in self.all_gates:
            cost = self.calculate_single_gate_cost(gate)
            if cost < min_cost:
                min_cost = cost
                best_gate = gate
        return best_gate, min_cost

    def update_decision(self):
        if self.state != 'MOVING': return
        
        # 锁定逻辑
        dist_to_target = np.linalg.norm(self.target_gate.pos - self.pos)
        if dist_to_target < CONFIG['COMMIT_DISTANCE']:
            self.is_locked = True
            return

        # 换道逻辑
        current_target_cost = self.calculate_single_gate_cost(self.target_gate)
        potential_best_gate, potential_min_cost = self.evaluate_best_gate()
        
        if potential_best_gate.id != self.target_gate.id:
            # 只有显著优势才换道
            if potential_min_cost < (current_target_cost - CONFIG['SWITCH_THRESHOLD']):
                self.target_gate = potential_best_gate
                self.current_cost = potential_min_cost

    def move(self, dt):
        if self.state == 'MOVING':
            if not self.is_locked:
                self.decision_timer += 1
                if self.decision_timer % CONFIG['RETHINK_INTERVAL'] == 0:
                    self.update_decision()

            direction = self.target_gate.pos - self.pos
            dist = np.linalg.norm(direction)
            
            if dist < 0.5: # 到达判定
                self.state = 'QUEUEING'
                self.target_gate.queue.append(self)
                if len(self.target_gate.queue) == 1:
                    self.target_gate.processing_time_left = CONFIG['DELTA_T']
            else:
                # 简单的避让抖动 (模拟人群拥挤)
                jitter = np.random.uniform(-0.05, 0.05, 2)
                step = (direction / dist) * CONFIG['V_ROBOT'] * dt + jitter
                self.pos += step

# ==========================================
# 4. 仿真主循环与环境绘制
# ==========================================

all_gates = [Gate(uid) for uid in CONFIG['GATES_POS'].keys()]
agents = []
frame_cnt = 0
total_frames = 600

fig, ax = plt.subplots(figsize=(12, 6))

def draw_environment(ax):
    """绘制逼真的车站环境布局"""
    # 1. 墙体 (Walls) - 深灰色实体
    wall_color = '#708090' # SlateGray
    # 左侧墙体
    ax.add_patch(patches.Rectangle((0, 11.5), 4, 1, color=wall_color))
    # 中间分隔墙 (Physical Barrier)
    ax.add_patch(patches.Rectangle((14, 10), 3, 4, color=wall_color))
    # 右侧墙体
    ax.add_patch(patches.Rectangle((27, 11.5), 3, 1, color=wall_color))
    
    # 2. 地面分区 (Zones) - 极淡的色块
    ax.add_patch(patches.Rectangle((0, 0), 15.5, 12, color='#E6F3FF', alpha=0.5)) # 左区
    ax.add_patch(patches.Rectangle((15.5, 0), 14.5, 12, color='#FFF0F0', alpha=0.5)) # 右区
    
    # 3. 承诺线 (Commit Line) - 虚线
    line_y = 12 - CONFIG['COMMIT_DISTANCE']
    ax.axhline(y=line_y, color='#999999', linestyle='--', linewidth=0.8, alpha=0.5)
    ax.text(15, line_y - 0.6, "Decision Commitment Line", ha='center', fontsize=7, color='#666666', style='italic')

def update(frame):
    global frame_cnt
    frame_cnt += 1
    dt = 0.1
    current_time = frame_cnt * dt 

    # 随机人流生成
    if random.random() < 0.3: agents.append(Agent(frame_cnt, CONFIG['SPAWN_LEFT'], all_gates, current_time))
    if random.random() < 0.3: agents.append(Agent(frame_cnt, CONFIG['SPAWN_RIGHT'], all_gates, current_time))

    for g in all_gates: g.update(dt, current_time)
    for a in agents: 
        if not a.is_finished: a.move(dt)
    
    stats.record_frame(current_time, all_gates)
    active_agents = [a for a in agents if not a.is_finished]

    # --- 绘图 ---
    ax.clear()
    ax.set_xlim(0, 30) 
    ax.set_ylim(0, 15) 
    
    # 1. 绘制环境
    draw_environment(ax)

    # 2. 绘制闸机 (Turnstiles)
    for g in all_gates:
        q_len = len(g.queue)
        # 根据排队长度变色 (绿->黄->红)
        color_intensity = min(q_len / 10.0, 1.0)
        gate_color = plt.cm.RdYlGn_r(color_intensity) # Reverse Red-Yellow-Green
        
        # 闸机主体
        ax.add_patch(patches.Rectangle((g.pos[0]-0.4, g.pos[1]-0.8), 0.8, 1.6, 
                                       linewidth=1, edgecolor='#333333', facecolor=gate_color, zorder=2))
        # 闸机拦阻杆示意
        ax.plot([g.pos[0]-0.3, g.pos[0]+0.3], [g.pos[1], g.pos[1]], color='black', linewidth=1, zorder=3)
        
        # 信息标签
        ax.text(g.pos[0], g.pos[1]+1.0, f"{g.id}", ha='center', fontsize=6, fontweight='bold', color='#333333')
        ax.text(g.pos[0], g.pos[1]-1.5, f"Q:{q_len}", ha='center', fontsize=6, color='#333333')

    # 3. 绘制行人 (Agents)
    for a in active_agents:
        if a.state == 'MOVING':
            # 连线：锁定后变实线
            style = '-' if a.is_locked else ':'
            alpha = 0.3 if a.is_locked else 0.15
            width = 1.0 if a.is_locked else 0.8
            
            ax.plot([a.pos[0], a.target_gate.pos[0]], [a.pos[1], a.target_gate.pos[1]], 
                    linestyle=style, color=a.color, alpha=alpha, linewidth=width, zorder=1)
            # 行人本体
            ax.add_patch(patches.Circle((a.pos[0], a.pos[1]), radius=0.25, color=a.color, zorder=4))
            
        elif a.state == 'QUEUEING':
            idx = a.target_gate.queue.index(a)
            # 排队时的紧凑站位
            ax.add_patch(patches.Circle((a.target_gate.pos[0], a.target_gate.pos[1] - 1.0 - idx*0.5), 
                                        radius=0.2, color=a.color, alpha=0.7, zorder=3))

    # 标题与信息
    ax.set_title(f"Physics-Based Crowd Simulation | Time: {current_time:.1f}s | Passed: {stats.total_finished_count}", fontsize=11)
    ax.set_xlabel("Meters")
    ax.set_yticks([]) # 隐藏Y轴刻度，更像平面图

    if frame_cnt >= total_frames:
        ani.event_source.stop()
        plt.close(fig)
        stats.plot_analysis()

ani = animation.FuncAnimation(fig, update, frames=total_frames+1, interval=40, repeat=False)
plt.show()