import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
import random

# ==========================================
# 1. 配置参数
# ==========================================

CONFIG = {
    # --- 决策权重 ---
    'W_MOVE': 0.6,       
    'W_QUEUE': 0.4,      
    
    # --- 物理参数 ---
    'AGENT_RADIUS': 0.3,    
    'V_DESIRED': 1.5,       
    'V_QUEUE': 1.2,         
    'V_MAX': 2.0,           
    'REPULSION_STRENGTH': 5.0, 
    'REPULSION_RANGE': 0.8,    
    'STOP_DISTANCE': 0.1,   
    'QUEUE_GAP': 0.7,       # 排队间距
    
    # --- 业务参数 ---
    'DELTA_T': 1.5,         
    'MAX_SIM_DURATION': 60.0, 
    'TOTAL_AGENTS_PER_SIDE': 50, 
    'DT': 0.1,
    'COMMIT_DISTANCE': 1.0, 
    
    # --- 坐标 (紧凑型布局: 间距1.0米) ---
    # 闸机线位于 Y=10.0
    'GATES_POS': {
        # 左侧组 (x=4 到 8)
        'G001': [4.0, 10], 'G008': [5.0, 10], 'G007': [6.0, 10], 'G006': [7.0, 10], 'G057': [8.0, 10],
        # 右侧组 (x=23 到 27)
        'G002': [23.0, 10], 'G003': [24.0, 10], 'G004': [25.0, 10], 'G005': [26.0, 10], 'G009': [27.0, 10]
    },
    'SPAWN_LEFT': {'pos': [1, 2], 'group': 'LEFT'},
    'SPAWN_RIGHT': {'pos': [30, 2], 'group': 'RIGHT'}
}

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

    def record_frame(self, time, gates):
        queues = [len(g.queue) for g in gates]
        self.time_history.append(time)
        self.queue_std_history.append(np.std(queues))

    def record_finish(self, duration):
        self.finished_agents_time.append(duration)

    def plot_analysis(self, final_gates, total_time):
        # 视频生成模式下，最后保存这张图为图片
        fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(16, 5))
        fig.suptitle(f'Simulation Performance (Finished in {total_time:.1f}s)', fontsize=14)
        
        ax1.plot(self.time_history, self.queue_std_history, color='purple')
        ax1.set_title("Queue Imbalance (Std Dev)")
        ax1.set_xlabel("Time (s)")
        ax1.grid(True, alpha=0.3)

        if self.finished_agents_time:
            ax2.hist(self.finished_agents_time, bins=15, color='#2ca02c', edgecolor='black', alpha=0.7)
            avg = np.mean(self.finished_agents_time)
            ax2.axvline(avg, color='red', linestyle='--', label=f'Avg: {avg:.1f}s')
            ax2.legend()
        ax2.set_title("Passage Time Distribution")

        gate_ids = [g.id for g in final_gates]
        counts = [g.total_passed for g in final_gates]
        colors = ['#1f77b4' if g.id in LEFT_GROUP_IDS else '#d62728' for g in final_gates]
        ax3.bar(gate_ids, counts, color=colors, alpha=0.7)
        ax3.set_title("Total Throughput per Gate")
        ax3.tick_params(axis='x', rotation=45, labelsize=8)
        
        plt.tight_layout()
        plt.savefig("simulation_analysis.png") # 保存统计图
        print("Performance analysis chart saved to 'simulation_analysis.png'")
        plt.close()

stats = StatsRecorder()

# ==========================================
# 3. 核心类定义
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
                    stats.record_finish(finished_agent.time_elapsed)
                    self.total_passed += 1
                    if self.queue:
                        self.processing_time_left = CONFIG['DELTA_T']

class Agent:
    def __init__(self, uid, spawn_info, all_gates):
        self.id = uid
        self.pos = np.array(spawn_info['pos'], dtype=float) + np.random.uniform(-1.0, 1.0, 2)
        self.group = spawn_info['group']
        # 经典配色
        self.color = '#1f77b4' if self.group == 'LEFT' else '#d62728'
        
        self.state = 'MOVING' 
        self.all_gates = all_gates
        self.target_gate = None
        self.velocity = np.zeros(2) 
        self.time_elapsed = 0
        self.is_finished = False 
        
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
                if my_idx == 0:
                    target_pos = self.target_gate.pos 
                else:
                    prev_agent = self.target_gate.queue[my_idx - 1]
                    target_pos = prev_agent.pos + np.array([0, -CONFIG['QUEUE_GAP']])
                desired_speed = CONFIG['V_QUEUE']
                driving_factor = 8.0 
            except ValueError:
                return np.zeros(2)

        direction = target_pos - self.pos
        dist = np.linalg.norm(direction)
        
        if dist < CONFIG['STOP_DISTANCE']:
            return -self.velocity * 5.0
            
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

    def update_physics(self, dt, all_agents):
        force = self.apply_forces(all_agents)
        self.velocity += force * dt
        
        speed = np.linalg.norm(self.velocity)
        if speed > CONFIG['V_MAX']:
            self.velocity = (self.velocity / speed) * CONFIG['V_MAX']
        
        next_pos = self.pos + self.velocity * dt

        # 墙体约束 (闸机线 Y=9.8)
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
                if my_idx == 0: tgt = self.target_gate.pos
                else: 
                    prev = self.target_gate.queue[my_idx-1]
                    tgt = prev.pos + np.array([0, -CONFIG['QUEUE_GAP']])
                if np.linalg.norm(self.pos - tgt) < 0.05:
                    self.velocity = np.zeros(2)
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
# 4. 主程序 (生成视频)
# ==========================================

gates = [Gate(uid) for uid in CONFIG['GATES_POS'].keys()]
agents = []
left_spawned = 0
right_spawned = 0
frame_cnt = 0
sim_finished = False

# 计算总帧数
MAX_FRAMES = int(CONFIG['MAX_SIM_DURATION'] / CONFIG['DT']) + 50

fig, ax = plt.subplots(figsize=(12, 6))

def update(frame):
    global frame_cnt, left_spawned, right_spawned, sim_finished
    
    # 如果结束，不再更新逻辑，保持最后一帧
    if sim_finished: return

    frame_cnt += 1
    current_time = frame_cnt * CONFIG['DT']
    
    # --- 生成 ---
    progress = current_time / (CONFIG['MAX_SIM_DURATION'] * 0.8)
    target_count = int(progress * CONFIG['TOTAL_AGENTS_PER_SIDE'])
    
    while left_spawned < target_count and left_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
        agents.append(Agent(len(agents), CONFIG['SPAWN_LEFT'], gates))
        left_spawned += 1
        
    while right_spawned < target_count and right_spawned < CONFIG['TOTAL_AGENTS_PER_SIDE']:
        agents.append(Agent(len(agents), CONFIG['SPAWN_RIGHT'], gates))
        right_spawned += 1

    # --- 更新 ---
    for g in gates: g.update(CONFIG['DT'])
    
    active_agents = [a for a in agents if not a.is_finished]
    for a in active_agents:
        a.time_elapsed += CONFIG['DT']
        if a.state == 'MOVING' and frame_cnt % 10 == 0:
            target = a.target_gate.get_tail_position()
            if np.linalg.norm(a.pos - target) > CONFIG['COMMIT_DISTANCE']:
                a.make_decision()
        a.update_physics(CONFIG['DT'], active_agents)

    stats.record_frame(current_time, gates)

    # --- 结束判定 ---
    all_spawned = (left_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE']) and \
                  (right_spawned >= CONFIG['TOTAL_AGENTS_PER_SIDE'])
    
    if (all_spawned and len(active_agents) == 0) or (current_time >= CONFIG['MAX_SIM_DURATION']):
        sim_finished = True
        print(f"Simulation Finished at {current_time:.1f}s. Finalizing charts...")
        stats.plot_analysis(gates, current_time)

    # --- 绘图 ---
    ax.clear()
    ax.set_xlim(0, 32)
    ax.set_ylim(0, 15)
    
    # [绘制墙体] 适应 1米 紧凑间距
    # 左闸机范围: 4.0 ~ 8.0 | 左墙在 < 3.6
    ax.add_patch(patches.Rectangle((0, 9.8), 3.5, 0.5, color='#555555')) 
    # 中间隔离墙: > 8.4 且 < 22.6
    ax.add_patch(patches.Rectangle((8.5, 9.8), 14.0, 3, color='#555555')) 
    # 右闸机范围: 23.0 ~ 27.0 | 右墙在 > 27.4
    ax.add_patch(patches.Rectangle((27.5, 9.8), 4.5, 0.5, color='#555555')) 
    
    # 绘制闸机 (每个宽0.8, 间隙0.2)
    for g in gates:
        # 地面标识
        ax.add_patch(patches.Rectangle((g.pos[0]-0.4, g.pos[1]-0.5), 0.8, 1.0, 
                                       facecolor='#cccccc', edgecolor='none', alpha=0.5))
        # 闸机阻挡臂
        ax.plot([g.pos[0]-0.4, g.pos[0]-0.4], [g.pos[1]-0.5, g.pos[1]+0.5], color='black', linewidth=1)
        ax.plot([g.pos[0]+0.4, g.pos[0]+0.4], [g.pos[1]-0.5, g.pos[1]+0.5], color='black', linewidth=1)
        
        # 文字缩小适应紧凑布局
        ax.text(g.pos[0], g.pos[1]+0.8, f"{g.id}", ha='center', fontsize=5, fontweight='bold')
        ax.text(g.pos[0], g.pos[1]+1.5, f"{g.total_passed}", ha='center', fontsize=5, color='blue')

    # 智能体
    for a in active_agents:
        alpha = 1.0 if a.state == 'QUEUEING' else 0.7
        edge_col = 'black'
        if a.state == 'MOVING':
            tail = a.target_gate.get_tail_position()
            dist = np.linalg.norm(a.pos - tail)
            if dist <= CONFIG['COMMIT_DISTANCE']:
                edge_col = 'gold' 

        circle = patches.Circle((a.pos[0], a.pos[1]), radius=CONFIG['AGENT_RADIUS'], 
                                facecolor=a.color, edgecolor=edge_col, alpha=alpha)
        ax.add_patch(circle)

    ax.set_title(f"Simulation Recording | Time: {current_time:.1f}s | Active: {len(active_agents)}")
    ax.set_xticks([])
    ax.set_yticks([])

print("Rendering simulation to 'subway_simulation.mp4'... Please wait.")

# 设置视频写入器
try:
    # 尝试使用 ffmpeg writer
    Writer = animation.writers['ffmpeg']
    writer = Writer(fps=30, metadata=dict(artist='SimUser'), bitrate=2000)
    
    ani = animation.FuncAnimation(fig, update, frames=MAX_FRAMES, interval=20, repeat=False)
    ani.save('subway_simulation.mp4', writer=writer)
    print("Success: Video saved as 'subway_simulation.mp4'")
    
except KeyError:
    print("Error: FFmpeg not found. Cannot save MP4.")
    print("Please install ffmpeg (e.g., 'conda install ffmpeg' or download from ffmpeg.org)")
except Exception as e:
    print(f"An error occurred while saving: {e}")