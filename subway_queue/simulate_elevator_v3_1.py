import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
import random

# ==========================================
# 1. 配置参数
# ==========================================
CONFIG = {
    # --- 基础物理与业务 ---
    'DELTA_T': 2.5,           # 每个人通过闸机所需时间
    'SPAWN_DURATION': 40.0,   # [新增] 生成所有行人的时间窗口 (40秒内出完所有人)
    'MAX_SIM_DURATION': 300.0,# [修改] 安全超时时间 (5分钟)，防止无限循环
    'TOTAL_AGENTS_PER_SIDE': 50,  # 每侧生成的总行人数量
    'DT': 0.1,  # 模拟时间步长
    'AGENT_RADIUS': 0.3,    # 行人半径
    'V_DESIRED': 1.3,       # 期望速度
    'V_QUEUE': 1.0,         # 排队时速度
    'V_MAX': 1.5,           # 最大速度
    'REPULSION_STRENGTH': 5.0, # 斥力强度
    'REPULSION_RANGE': 0.8,    # 斥力范围
    'STOP_DISTANCE': 0.1,   # 停止距离
    'QUEUE_GAP': 0.7,       # 排队间隔
    'COMMIT_DISTANCE': 1.0, # 提交距离

    # --- 坐标布局 ---
    'GATES_POS': {
        'G001': [4.0, 10], 'G008': [5.0, 10], 'G007': [6.0, 10], 'G006': [7.0, 10], 'G057': [8.0, 10],
        'G002': [23.0, 10], 'G003': [24.0, 10], 'G004': [25.0, 10], 'G005': [26.0, 10], 'G009': [27.0, 10]
    },
    'SPAWN_LEFT': {'pos': [1, 2], 'group': 'LEFT'},
    'SPAWN_RIGHT': {'pos': [30, 2], 'group': 'RIGHT'},
    
    # --- V3 特有参数: 换队逻辑 ---
    'W_MOVE': 0.6,  # 权重设置
    'W_QUEUE': 0.4, # 权重设置
    'SWITCH_CHECK_INTERVAL': 3,  # 换队检查间隔
    'SWITCH_THRESHOLD': 3.0,  # 换队阈值
}

LEFT_GROUP_IDS = ['G001', 'G008', 'G007', 'G006', 'G057']
RIGHT_GROUP_IDS = ['G002', 'G003', 'G004', 'G005', 'G009']

# ==========================================
# 2. 视觉风格
# ==========================================
STYLE = {
    'BG_COLOR': '#ecf0f1',       
    'GRID_COLOR': '#ffffff',     
    'WALL_COLOR': "#7f91a3",     
    'GATE_BODY': '#bdc3c7',      
    'GATE_BORDER': '#7f8c8d',    
    'AGENT_LEFT': "#59a8dd",     
    'AGENT_RIGHT': "#e4685a",    
    'AGENT_EDGE': '#ffffff',     
    'TEXT_COLOR': '#2c3e50',     
    'HIGHLIGHT': '#f1c40f',      
}
plt.style.use('ggplot') 

# ==========================================
# 3. 统计模块
# ==========================================
class StatsRecorder:
    def __init__(self):
        self.time_history = []
        self.queue_std_history = []
        self.finished_agents_time = []

    def record_frame(self, time, gates):
        queues = [len(g.queue) for g in gates]
        self.time_history.append(time)
        self.queue_std_history.append(np.std(queues))

    def record_finish(self, duration):
        self.finished_agents_time.append(duration)

    def plot_analysis(self, final_gates, total_time, filename):
        fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(18, 6), facecolor='#f0f0f0')
        fig.suptitle(f'Simulation Analytics (Total Time: {total_time:.1f}s)', fontsize=16)
        
        # 1. 负载均衡
        ax1.plot(self.time_history, self.queue_std_history, color='#8e44ad')
        ax1.set_title("Load Imbalance (Queue Std Dev)")
        ax1.set_xlabel("Time (s)")
        
        # 2. 通行时间分布
        if self.finished_agents_time:
            avg_time = np.mean(self.finished_agents_time)
            ax2.hist(self.finished_agents_time, bins=15, color='#27ae60', alpha=0.8, edgecolor='white')
            ax2.axvline(avg_time, color='red', linestyle='--', linewidth=2, label=f'Avg: {avg_time:.1f}s')
            ax2.legend()
        ax2.set_title("Passage Time Distribution")
        ax2.set_xlabel("Time (s)")
        
        # 3. 吞吐量
        gate_ids = [g.id for g in final_gates]
        counts = [g.total_passed for g in final_gates]
        colors = [STYLE['AGENT_LEFT'] if g.id in LEFT_GROUP_IDS else STYLE['AGENT_RIGHT'] for g in final_gates]
        ax3.bar(gate_ids, counts, color=colors)
        ax3.set_title("Total Throughput per Gate")
        ax3.tick_params(axis='x', rotation=45)
        
        plt.tight_layout()
        plt.savefig(filename, dpi=100)
        print(f"Analysis saved to '{filename}'")
        plt.close()

stats = StatsRecorder()

# ==========================================
# 4. 核心类定义
# ==========================================
class Gate:
    def __init__(self, uid):
        self.id = uid
        self.pos = np.array(CONFIG['GATES_POS'][uid])
        self.queue = [] 
        self.processing_time_left = 0
        self.total_passed = 0
        self.neighbors = [] 

    def get_tail_position(self):
        offset = np.array([0, -0.8]) 
        if not self.queue: return self.pos + offset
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
                    stats.record_finish(finished_agent.time_elapsed)
                    self.total_passed += 1
                    if self.queue:
                        self.processing_time_left = CONFIG['DELTA_T']

class Agent:
    def __init__(self, uid, spawn_info, all_gates):
        self.id = uid
        self.pos = np.array(spawn_info['pos'], dtype=float) + np.random.uniform(-1.0, 1.0, 2)
        self.group = spawn_info['group']
        self.color = STYLE['AGENT_LEFT'] if self.group == 'LEFT' else STYLE['AGENT_RIGHT']
        self.state = 'MOVING' 
        self.all_gates = all_gates
        self.target_gate = None
        self.velocity = np.zeros(2) 
        self.time_elapsed = 0
        self.is_finished = False 
        
        # 初始决策
        self.make_initial_decision()

    def calculate_cost(self, gate):
        tail_pos = gate.get_tail_position()
        dist = np.linalg.norm(tail_pos - self.pos)
        is_same_group = (self.group == 'LEFT' and gate.id in LEFT_GROUP_IDS) or \
                        (self.group == 'RIGHT' and gate.id in RIGHT_GROUP_IDS)
        if not is_same_group: return float('inf')

        move_cost = dist / CONFIG['V_DESIRED']
        queue_cost = gate.get_queue_cost()
        return CONFIG['W_MOVE'] * move_cost + CONFIG['W_QUEUE'] * queue_cost

    def make_initial_decision(self):
        best_gate = None
        min_cost = float('inf')
        for gate in self.all_gates:
            cost = self.calculate_cost(gate)
            if cost < min_cost:
                min_cost = cost
                best_gate = gate
        self.target_gate = best_gate

    def consider_switching_queue(self):
        if self.state != 'QUEUEING': return
        if not self.target_gate: return
        if self.target_gate.queue and self.target_gate.queue[0] == self: return
        # if self.target_gate.queue and (self.target_gate.queue[0] == self or self.target_gate.queue[1] == self): return

        current_gate = self.target_gate
        current_cost = self.calculate_cost(current_gate)
        
        candidates = [current_gate] + current_gate.neighbors
        best_candidate = current_gate
        best_cost = current_cost
        
        for gate in candidates:
            if (self.group == 'LEFT' and gate.id not in LEFT_GROUP_IDS) or \
               (self.group == 'RIGHT' and gate.id not in RIGHT_GROUP_IDS): continue
            
            new_cost = self.calculate_cost(gate)
            if new_cost < best_cost - CONFIG['SWITCH_THRESHOLD']:
                best_cost = new_cost
                best_candidate = gate
        
        if best_candidate != current_gate:
            if self in current_gate.queue: current_gate.queue.remove(self)
            self.target_gate = best_candidate
            self.state = 'MOVING' 
            direction = (best_candidate.get_tail_position() - self.pos)
            norm = np.linalg.norm(direction)
            if norm > 0: self.velocity = (direction / norm) * CONFIG['V_DESIRED']

    def apply_forces(self, all_agents):
        force = np.zeros(2)
        target_pos = None
        
        if self.state == 'MOVING':
            target_pos = self.target_gate.get_tail_position()
            desired_speed = CONFIG['V_DESIRED']
            driving_factor = 2.0
        elif self.state == 'QUEUEING':
            try:
                if self not in self.target_gate.queue:
                    self.state = 'MOVING'
                    return np.zeros(2)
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
            if other.id == self.id: continue
            if other.is_finished: continue
            if self.state == 'QUEUEING' and other.state == 'MOVING': continue
            
            diff = self.pos - other.pos
            dist = np.linalg.norm(diff)
            safe_dist = CONFIG['AGENT_RADIUS'] * 2 + 0.1
            
            if dist < CONFIG['REPULSION_RANGE']:
                repulsion = CONFIG['REPULSION_STRENGTH'] * np.exp((safe_dist - dist) * 2)
                if self.state == 'QUEUEING' and other.state == 'QUEUEING': repulsion *= 0.5
                if dist > 0.01: force += (diff / dist) * repulsion
        return force

    def update_physics(self, dt, all_agents, frame_num):
        if self.state == 'QUEUEING' and frame_num % CONFIG['SWITCH_CHECK_INTERVAL'] == 0:
            if random.random() < 0.7: self.consider_switching_queue()

        force = self.apply_forces(all_agents)
        self.velocity += force * dt
        speed = np.linalg.norm(self.velocity)
        if speed > CONFIG['V_MAX']: self.velocity = (self.velocity / speed) * CONFIG['V_MAX']
        next_pos = self.pos + self.velocity * dt

        if self.state == 'MOVING':
            gate_line_limit = 9.8 
            if next_pos[1] > gate_line_limit:
                tail_pos = self.target_gate.get_tail_position()
                dist_to_tail = np.linalg.norm(self.pos - tail_pos)
                if dist_to_tail > 0.5: 
                    self.velocity[1] = 0 
                    next_pos[1] = gate_line_limit 

        if self.state == 'QUEUEING':
            try:
                my_idx = self.target_gate.queue.index(self)
                tgt = self.target_gate.pos if my_idx == 0 else self.target_gate.queue[my_idx-1].pos + np.array([0, -CONFIG['QUEUE_GAP']])
                if np.linalg.norm(self.pos - tgt) < 0.05: self.velocity = np.zeros(2)
            except: pass

        self.pos = next_pos
        
        if self.state == 'MOVING':
            tail_pos = self.target_gate.get_tail_position()
            dist_to_tail = np.linalg.norm(self.pos - tail_pos)
            if dist_to_tail < 0.5:
                self.state = 'QUEUEING'
                self.velocity = np.zeros(2) 
                self.target_gate.queue.append(self)
                if len(self.target_gate.queue) == 1:
                    self.target_gate.processing_time_left = CONFIG['DELTA_T']

# ==========================================
# 5. 主程序与渲染
# ==========================================
gates = [Gate(uid) for uid in CONFIG['GATES_POS'].keys()]
# V3 特有：预计算邻居
sorted_gates = sorted(gates, key=lambda g: g.pos[0])
for i in range(len(sorted_gates)):
    current = sorted_gates[i]
    if i > 0:
        if abs(sorted_gates[i-1].pos[0] - current.pos[0]) < 5.0: current.neighbors.append(sorted_gates[i-1])
    if i < len(sorted_gates) - 1:
        if abs(sorted_gates[i+1].pos[0] - current.pos[0]) < 5.0: current.neighbors.append(sorted_gates[i+1])

agents = []
left_spawned = 0
right_spawned = 0
frame_cnt = 0
sim_finished = False

fig, ax = plt.subplots(figsize=(12, 6), facecolor=STYLE['BG_COLOR'])

def update(frame):
    global frame_cnt, left_spawned, right_spawned, sim_finished
    if sim_finished: return

    frame_cnt += 1
    current_time = frame_cnt * CONFIG['DT']
    
    # [修改] 使用独立的 SPAWN_DURATION 控制生成进度
    progress = current_time / CONFIG['SPAWN_DURATION']
    target_count = int(progress * CONFIG['TOTAL_AGENTS_PER_SIDE'])
    
    while left_spawned < target_count and left_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
        agents.append(Agent(len(agents), CONFIG['SPAWN_LEFT'], gates))
        left_spawned += 1
    while right_spawned < target_count and right_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
        agents.append(Agent(len(agents), CONFIG['SPAWN_RIGHT'], gates))
        right_spawned += 1

    for g in gates: g.update(CONFIG['DT'])
    
    active_agents = [a for a in agents if not a.is_finished]
    for a in active_agents:
        a.time_elapsed += CONFIG['DT']
        if a.state == 'MOVING' and frame_cnt % 10 == 0:
            if np.linalg.norm(a.pos - a.target_gate.get_tail_position()) > CONFIG['COMMIT_DISTANCE']:
                a.make_initial_decision()
        a.update_physics(CONFIG['DT'], active_agents, frame_cnt)

    stats.record_frame(current_time, gates)

    all_spawned = (left_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE']) and (right_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE'])
    
    # [核心修改] 只有当所有人都生成且活跃人数为0时才停止
    # 增加 MAX_SIM_DURATION 作为安全保险
    if all_spawned and len(active_agents) == 0:
        sim_finished = True
        print(f"Simulation Finished at {current_time:.1f}s.")
        stats.plot_analysis(gates, current_time, "simulation_v3_analysis.png")
    elif current_time >= CONFIG['MAX_SIM_DURATION']:
        sim_finished = True
        print(f"Simulation Timeout at {current_time:.1f}s (Max Duration Reached).")
        stats.plot_analysis(gates, current_time, "simulation_v3_analysis.png")

    ax.clear()
    ax.set_facecolor(STYLE['BG_COLOR'])
    ax.set_xlim(0, 32)
    ax.set_ylim(0, 15)
    ax.grid(True, color=STYLE['GRID_COLOR'], linestyle='-', linewidth=1.5, zorder=0)
    
    ax.add_patch(patches.Rectangle((0, 9.8), 3.5, 0.5, color=STYLE['WALL_COLOR'], zorder=1))
    ax.add_patch(patches.Rectangle((8.5, 9.8), 14.0, 3, color=STYLE['WALL_COLOR'], zorder=1))
    ax.add_patch(patches.Rectangle((27.5, 9.8), 4.5, 0.5, color=STYLE['WALL_COLOR'], zorder=1))
    
    for g in gates:
        q_len = len(g.queue)
        status_color = '#2ecc71' if q_len < 3 else '#e74c3c'
        ax.add_patch(patches.Rectangle((g.pos[0]-0.4, g.pos[1]-0.5), 0.8, 1.0, facecolor=STYLE['GATE_BODY'], edgecolor=STYLE['GATE_BORDER'], linewidth=1, zorder=2))
        ax.plot([g.pos[0], g.pos[0]], [g.pos[1]-0.5, g.pos[1]+0.5], color='#95a5a6', linewidth=1, alpha=0.5, zorder=3)
        ax.add_patch(patches.Rectangle((g.pos[0]-0.3, g.pos[1]+0.3), 0.6, 0.1, color=status_color, zorder=4))
        ax.text(g.pos[0], g.pos[1]+0.8, f"{g.id}", ha='center', fontsize=6, fontweight='bold', color=STYLE['TEXT_COLOR'], zorder=5)
        ax.text(g.pos[0], g.pos[1]-1.5, f"Q:{q_len}", ha='center', fontsize=7, color='#7f8c8d', zorder=5)

    for a in active_agents:
        if a.state == 'QUEUEING':
            fc = a.color; alpha = 1.0; lw = 1.5
        else:
            fc = a.color; alpha = 0.5; lw = 0.5
            if a.target_gate:
                tail = a.target_gate.get_tail_position()
                if np.linalg.norm(a.pos - tail) < 3.0:
                    ax.plot([a.pos[0], tail[0]], [a.pos[1], tail[1]], color=STYLE['HIGHLIGHT'], alpha=0.3, linewidth=1, linestyle='--')

        circle = patches.Circle((a.pos[0], a.pos[1]), radius=CONFIG['AGENT_RADIUS'], facecolor=fc, edgecolor=STYLE['AGENT_EDGE'], linewidth=lw, alpha=alpha, zorder=10)
        ax.add_patch(circle)

    ax.set_title(f"Strategy V3: Smart Queue Switching | Time: {current_time:.1f}s", fontsize=14, color=STYLE['TEXT_COLOR'], pad=20)
    ax.set_xticks([]); ax.set_yticks([]); 
    for spine in ax.spines.values(): spine.set_visible(False)

# [修改] 使用生成器控制动画帧，确保视频只录制到仿真结束
def sim_generator():
    frame = 0
    # 设置一个非常大的上限(例如5000帧)，但依靠 sim_finished 提前退出
    while not sim_finished and frame < 5000:
        yield frame
        frame += 1

print("Initializing V3 Simulation...")
Writer = animation.writers['ffmpeg']
writer = Writer(fps=30, bitrate=2500)
# 使用 frames=sim_generator
ani = animation.FuncAnimation(fig, update, frames=sim_generator, interval=20, repeat=False, save_count=5000)
ani.save('subway_v3_switch.mp4', writer=writer)