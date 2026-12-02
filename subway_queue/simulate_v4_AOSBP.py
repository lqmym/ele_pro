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
    'DELTA_T': 2.5,  
    'SPAWN_DURATION': 40.0,   # [新增]
    'MAX_SIM_DURATION': 300.0,# [修改]
    'TOTAL_AGENTS_PER_SIDE': 50, 
    'DT': 0.1,
    'AGENT_RADIUS': 0.3,    
    'V_DESIRED': 1.3,       
    'V_QUEUE': 1.0,         
    'V_MAX': 1.5,           
    'REPULSION_STRENGTH': 5.0, 
    'REPULSION_RANGE': 0.8,    
    'STOP_DISTANCE': 0.1,   
    'QUEUE_GAP': 0.7,       
    'COMMIT_DISTANCE': 1.0,   
    
    # --- V4 特有参数: AOSBP Cost Model ---
    'W_D': 1.0,   # 距离权重
    'W_Q': 1.2,   # 排队时间权重
    'W_L': 0.5,   # 设施几何权重
    
    # --- 坐标布局 ---
    'GATES_POS': {
        'G001': [4.0, 10], 'G008': [5.0, 10], 'G007': [6.0, 10], 'G006': [7.0, 10], 'G057': [8.0, 10],
        'G002': [23.0, 10], 'G003': [24.0, 10], 'G004': [25.0, 10], 'G005': [26.0, 10], 'G009': [27.0, 10]
    },
    'SPAWN_LEFT': {'pos': [1, 2], 'group': 'LEFT'},
    'SPAWN_RIGHT': {'pos': [30, 2], 'group': 'RIGHT'}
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
        
        ax1.plot(self.time_history, self.queue_std_history, color='#8e44ad')
        ax1.set_title("Load Imbalance (Queue Std Dev)")
        ax1.set_xlabel("Time (s)")
        
        if self.finished_agents_time:
            avg_time = np.mean(self.finished_agents_time)
            ax2.hist(self.finished_agents_time, bins=15, color='#27ae60', alpha=0.8, edgecolor='white')
            ax2.axvline(avg_time, color='red', linestyle='--', linewidth=2, label=f'Avg: {avg_time:.1f}s')
            ax2.legend()
        ax2.set_title("Passage Time Distribution")
        ax2.set_xlabel("Time (s)")
        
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
        self.geometric_cost = 2.0 

    def get_tail_position(self):
        offset = np.array([0, -0.8]) 
        if not self.queue: return self.pos + offset
        last_agent = self.queue[-1]
        return last_agent.pos + np.array([0, -CONFIG['QUEUE_GAP']])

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
        self.make_decision()

    def make_decision(self):
        best_gate = None
        min_cost = float('inf')
        
        valid_gates = LEFT_GROUP_IDS if self.group == 'LEFT' else RIGHT_GROUP_IDS
        
        for gate in self.all_gates:
            if gate.id not in valid_gates: continue
            
            # 1. 行走成本
            tail_pos = gate.get_tail_position()
            d_g = np.linalg.norm(tail_pos - self.pos)
            travel_time = d_g / CONFIG['V_DESIRED']
            
            # 2. 排队成本
            q_time = (len(gate.queue) * CONFIG['DELTA_T']) + CONFIG['DELTA_T']
            
            # 3. 设施成本
            l_cost = gate.geometric_cost
            
            cost = (CONFIG['W_D'] * travel_time) + \
                   (CONFIG['W_Q'] * q_time) + \
                   (CONFIG['W_L'] * l_cost)
            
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
    
    # [修改] 使用 SPAWN_DURATION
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
                a.make_decision()
        a.update_physics(CONFIG['DT'], active_agents, frame_cnt)

    stats.record_frame(current_time, gates)

    all_spawned = (left_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE']) and (right_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE'])
    
    # [核心修改] 终止条件
    if all_spawned and len(active_agents) == 0:
        sim_finished = True
        print(f"Simulation Finished at {current_time:.1f}s.")
        stats.plot_analysis(gates, current_time, "simulation_v4_analysis.png")
    elif current_time >= CONFIG['MAX_SIM_DURATION']:
        sim_finished = True
        print(f"Simulation Timeout at {current_time:.1f}s.")
        stats.plot_analysis(gates, current_time, "simulation_v4_analysis.png")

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

    ax.set_title(f"Strategy V4: AOSBP Minimum Cost | Time: {current_time:.1f}s", fontsize=14, color=STYLE['TEXT_COLOR'], pad=20)
    ax.set_xticks([]); ax.set_yticks([]); 
    for spine in ax.spines.values(): spine.set_visible(False)

# [修改] 使用生成器
def sim_generator():
    frame = 0
    while not sim_finished and frame < 5000:
        yield frame
        frame += 1

print("Initializing V4 Simulation...")
Writer = animation.writers['ffmpeg']
writer = Writer(fps=30, bitrate=2500)
ani = animation.FuncAnimation(fig, update, frames=sim_generator, interval=20, repeat=False, save_count=5000)
ani.save('subway_v4_aosbp.mp4', writer=writer)