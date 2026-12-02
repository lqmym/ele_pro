import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
import random
import os
import pandas as pd

# ==========================================
# 1. 配置参数 (保留原参数，删除动态随机部分)
# ==========================================
CONFIG = {
    'DT': 0.1,
    'AGENT_RADIUS': 0.3,
    'V_DESIRED': 1.3,
    'V_MAX': 1.5,
    'REPULSION_STRENGTH': 10.0,
    'REPULSION_RANGE': 0.8,
    'QUEUE_GAP': 0.65,
    'CURRENT_FLOOR': 3,
    'TOTAL_FLOORS': 15,
    'ELEVATOR_CAPACITY': 9,
    'DOOR_OPEN_DURATION': 2.0,
    'MAX_AGENTS_PER_ROUND': 30, # 每轮固定30人
    'SPAWN_REGION': [1.0, 1.0, 4.0, 4.0],
    'RETHINK_INTERVAL': 0.5,
    'DECISION_LOCK_TIME': 3.0,
    'FLOOR_WEIGHTS': [30, 5, 0, 5, 10, 10, 10, 20, 20, 20, 10, 5, 5, 5, 5],
    'FLOOR_TRAVEL_TIME': 1.5,
    # --- 新模型权重 ---
    'SMART_WEIGHTS': {
        'W_DIST': 0.4,    # 距离项权重 (+)
        'W_STATE': -0.1,  # 状态项权重 (-)
        'W_CROWD': -0.5,  # 拥挤度权重 (-)
        'SWITCH_THRESHOLD': 0.05 # 切换阈值防止震荡
    },
    'WALL_Y': 10.0,
    'ELEVATOR_POS': {'E1': [14.0, 10.0], 'E2': [20.0, 10.0], 'E3': [26.0, 10.0]},
    'FPS': 30,
    'MAX_SIM_TIME': 120, # 强制截止时间防止死循环
}

STYLE = {
    'BG_COLOR': '#ecf0f1', 'WALL_COLOR': "#34495e", 'GATE_BODY': '#95a5a6',
    'GATE_OPEN': '#2ecc71', 'GATE_MOVING_UP': '#f1c40f', 'GATE_MOVING_DOWN': '#e67e22',
    'GATE_STOPPED': '#e74c3c', 'DASHBOARD_BG': '#2c3e50', 'AGENT_UP': "#3498db",
    'AGENT_DOWN': "#9b59b6", 'TEXT_COLOR': '#2c3e50',
}

# 创建输出目录
OUTPUT_DIR = "sim_outputs"
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

# ==========================================
# 2. 核心类修改 (支持预设数据)
# ==========================================
class Elevator:
    def __init__(self, uid, pos, init_floor, init_passengers):
        self.id = uid
        self.pos = np.array(pos)
        self.queue = []
        self.incoming_calls = set()
        self.current_floor = float(init_floor)
        self.state = 'IDLE'
        self.travel_dir = 0
        self.door_timer = 0
        self.destinations = set()
        self.existing_passengers = init_passengers
        
        # 预设乘客的目标楼层
        for _ in range(self.existing_passengers):
            dest = random.randint(1, CONFIG['TOTAL_FLOORS'])
            if dest != self.current_floor:
                self.destinations.add(dest)
        if self.destinations:
            self.state = 'MOVING'
            self.decide_direction()

    def receive_hall_call(self, floor):
        if self.state == 'IDLE':
            self.destinations.add(floor)
            if floor > self.current_floor: self.travel_dir = 1; self.state = 'MOVING'
            elif floor < self.current_floor: self.travel_dir = -1; self.state = 'MOVING'
            else: self.travel_dir = 0; self.state = 'OPEN'; self.door_timer = CONFIG['DOOR_OPEN_DURATION']

    def get_delta_score(self, agent_intent_dir):
        if self.state == 'IDLE': return 0.9
        if self.state == 'OPEN':
            if self.travel_dir == 0 or self.travel_dir == agent_intent_dir: return 0.8
            return 0.1
        if self.travel_dir == agent_intent_dir:
            is_passed = (self.travel_dir == 1 and self.current_floor > CONFIG['CURRENT_FLOOR'] + 0.5) or \
                        (self.travel_dir == -1 and self.current_floor < CONFIG['CURRENT_FLOOR'] - 0.5)
            return 0.0 if is_passed else 0.75
        return 0.1

    def get_tail_position(self):
        base_pos = self.pos + np.array([0, -1.5])
        if not self.queue: return base_pos
        return self.queue[-1].pos + np.array([0, -CONFIG['QUEUE_GAP']])
    
    def get_direction_penalty(self, agent_intent_dir):
        """对应公式中的 D_penalty: 方向相同0，相反4"""
        if self.travel_dir == 0: return 0
        return 0 if self.travel_dir == agent_intent_dir else 4

    def check_new_tasks(self):
        if len(self.queue) > 0: self.destinations.add(CONFIG['CURRENT_FLOOR'])

    def decide_direction(self):
        if not self.destinations: self.travel_dir = 0; self.state = 'IDLE'; return
        curr_int = int(round(self.current_floor))
        if self.travel_dir == 0:
            nearest = min(self.destinations, key=lambda x: abs(x - self.current_floor))
            self.travel_dir = 1 if nearest > curr_int else -1 if nearest < curr_int else 0
            if self.travel_dir == 0: self.state = 'OPEN'; self.door_timer = CONFIG['DOOR_OPEN_DURATION']
            else: self.state = 'MOVING'
            return
        
        has_ahead = any(f > curr_int for f in self.destinations) if self.travel_dir == 1 else any(f < curr_int for f in self.destinations)
        if not has_ahead:
            if self.destinations: self.travel_dir *= -1; self.state = 'MOVING'
            else: self.travel_dir = 0; self.state = 'IDLE'
        else: self.state = 'MOVING'

    def update(self, dt, stats, current_sim_time):
        self.check_new_tasks()
        if self.state == 'IDLE' and self.destinations: self.decide_direction()
        elif self.state == 'OPEN':
            self.door_timer -= dt
            if abs(self.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1:
                entered = []
                for i, agent in enumerate(self.queue):
                    if np.linalg.norm(agent.pos - (self.pos + np.array([0, 0.5]))) > 0.8: continue
                    if self.existing_passengers < CONFIG['ELEVATOR_CAPACITY']:
                        entered.append(i); agent.is_finished = True
                        q_dur = current_sim_time - agent.spawn_time
                        trip_dur = q_dur + abs(agent.dest_floor - CONFIG['CURRENT_FLOOR']) * CONFIG['FLOOR_TRAVEL_TIME']
                        stats['queue_times'].append(q_dur); stats['journey_times'].append(trip_dur)
                        stats['finished'] += 1
                        self.existing_passengers += 1; self.destinations.add(agent.dest_floor)
                        if self.travel_dir == 0: self.travel_dir = agent.intent_dir
                    else: break
                for i in sorted(entered, reverse=True): self.queue.pop(i)
            
            if self.door_timer <= 0:
                keep_open = False
                if abs(self.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1 and self.existing_passengers < CONFIG['ELEVATOR_CAPACITY']:
                    if any(a.intent_dir == self.travel_dir or self.travel_dir == 0 for a in self.queue): keep_open = True
                if keep_open: self.door_timer = 0.2
                else:
                    curr_int = int(round(self.current_floor))
                    if curr_int in self.destinations: self.destinations.remove(curr_int)
                    self.decide_direction()
        elif self.state == 'MOVING':
            if abs(self.current_floor - round(self.current_floor)) < 0.02:
                self.decide_direction()
            
            if self.travel_dir == 0:
                if int(round(self.current_floor)) in self.destinations:
                    self.state = 'OPEN'
                    self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                else:
                    self.state = 'IDLE'
                return

            speed = 1.0 / CONFIG['FLOOR_TRAVEL_TIME']
            self.current_floor += self.travel_dir * speed * dt
            
            if self.current_floor >= CONFIG['TOTAL_FLOORS']: 
                self.current_floor = float(CONFIG['TOTAL_FLOORS'])
                self.travel_dir = -1
            if self.current_floor <= 1.0: 
                self.current_floor = 1.0
                self.travel_dir = 1

            if abs(self.current_floor - round(self.current_floor)) < 0.05:
                curr_int = int(round(self.current_floor))
                if curr_int in self.destinations:
                    self.current_floor = float(curr_int)
                    self.state = 'OPEN'
                    self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                    if curr_int != CONFIG['CURRENT_FLOOR']:
                        if self.existing_passengers > 0:
                            self.existing_passengers -= 1
class Agent:
    def __init__(self, data, all_elevators, strategy):
        self.id = data['id']
        self.spawn_time = data['spawn_time']
        self.pos = np.array(data['pos'])
        self.dest_floor = data['dest_floor']
        self.intent_dir = 1 if self.dest_floor > CONFIG['CURRENT_FLOOR'] else -1
        self.strategy = strategy
        self.all_elevators = all_elevators
        self.target_elevator = None
        self.velocity = np.zeros(2)
        self.is_finished = False
        self.state = 'MOVING'
        self.rethink_timer = 0
        self.alive_time = 0.0
        self.decision_locked = False
        self.press_hall_button()
        self.choose_best_elevator(first_time=True)

    # --- 新模型：按下大厅按钮 ---
    def press_hall_button(self):
        idles = [e for e in self.all_elevators if e.state == 'IDLE']
        if idles:
            best = min(idles, key=lambda e: abs(e.current_floor - CONFIG['CURRENT_FLOOR']))
            best.receive_hall_call(CONFIG['CURRENT_FLOOR'])

    def choose_best_elevator(self, first_time=False):
        if self.decision_locked and not first_time: return
        best_score, best_e, current_score = -float('inf'), None, -float('inf')
        for e in self.all_elevators:
            if self.strategy == 'SMART':
                # --- 新公式实现 ---
                # 1. Distance 项 (Weight: +0.4)
                dist_phys = np.linalg.norm(self.pos - e.pos)
                term_dist = 1.0 / (0.1 + dist_phys)
                
                # 2. 状态项 (Weight: -0.1)
                # fe: e.current_floor, fwait: CONFIG['CURRENT_FLOOR']
                f_diff = e.current_floor - CONFIG['CURRENT_FLOOR']
                d_penalty = e.get_direction_penalty(self.intent_dir)
                term_state = np.sqrt(f_diff**2 + d_penalty**2)
                
                # 3. 拥挤度项 (Weight: -0.5)
                # Ng: len(e.queue), N: CONFIG['ELEVATOR_CAPACITY']
                term_crowd = len(e.queue) / float(CONFIG['ELEVATOR_CAPACITY'])
                
                # 总分 = 0.4*S1 - 0.1*S2 - 0.5*S3
                score = (CONFIG['SMART_WEIGHTS']['W_DIST'] * term_dist) + (CONFIG['SMART_WEIGHTS']['W_STATE'] * term_state) + (CONFIG['SMART_WEIGHTS']['W_CROWD'] * term_crowd)

            elif self.strategy == 'NEAREST_FLOOR': score = -abs(e.current_floor - CONFIG['CURRENT_FLOOR'])
            else: score = -len(e.queue) # MIN_QUEUE
            if self.target_elevator and e.id == self.target_elevator.id: current_score = score
            if score > best_score: best_score = score; best_e = e
        
        should_switch = first_time or (self.strategy == 'SMART' and best_score > (current_score + CONFIG['SMART_WEIGHTS']['SWITCH_THRESHOLD'])) or (self.strategy != 'SMART' and best_e != self.target_elevator)
        if should_switch and best_e:
            if self.target_elevator:
                if self.id in self.target_elevator.incoming_calls: self.target_elevator.incoming_calls.remove(self.id)
                if self in self.target_elevator.queue: self.target_elevator.queue.remove(self)
            self.target_elevator = best_e
            self.target_elevator.incoming_calls.add(self.id)
    
    def update_physics(self, dt, all_agents):
        if self.is_finished: return
        self.alive_time += dt
        
        if not self.decision_locked and self.alive_time > CONFIG['DECISION_LOCK_TIME']:
            self.decision_locked = True
        
        if self.state == 'MOVING' and not self.decision_locked:
            self.rethink_timer += dt
            if self.rethink_timer > CONFIG['RETHINK_INTERVAL']:
                self.rethink_timer = 0
                self.choose_best_elevator()

        force = np.zeros(2)
        target_pos = None

        if self.state == 'ENTERING':
            target_pos = self.target_elevator.pos + np.array([0, 0.5])
        else:
            target_pos = self.target_elevator.get_tail_position()
        
        dist_to_target = np.linalg.norm(self.pos - target_pos)
        steering_target = target_pos 

        # --- 状态切换 ---
        if self.state == 'MOVING':
            dx = target_pos[0] - self.pos[0]
            if dx > 0.5:
                steering_target = np.array([target_pos[0], self.pos[1]])
            
            if dist_to_target < 0.5:
                self.state = 'QUEUEING'
                if self not in self.target_elevator.queue:
                    self.target_elevator.queue.append(self)
        
        elif self.state == 'QUEUEING':
            self.decision_locked = True 
            if self in self.target_elevator.queue:
                idx = self.target_elevator.queue.index(self)
                at_lobby = abs(self.target_elevator.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
                
                can_enter = False
                # 只有电梯开门且方向匹配才考虑进入
                if self.target_elevator.state == 'OPEN' and at_lobby:
                    target_dir = self.target_elevator.travel_dir
                    if target_dir == 0 or target_dir == self.intent_dir:
                        # 【核心修改】：检查前方是否有同方向的人
                        # 1. 获取所有排在我前面的人
                        people_ahead = self.target_elevator.queue[:idx]
                        
                        # 2. 检查是否有同方向的人
                        has_same_dir_ahead = False
                        for p in people_ahead:
                            # 如果前面有人方向和我一样(或者是电梯静止时，前面任何方向的人都是竞争者)
                            if target_dir == 0: 
                                has_same_dir_ahead = True # 静止电梯谁先到谁得
                                break
                            elif p.intent_dir == self.intent_dir:
                                has_same_dir_ahead = True
                                break
                        
                        # 3. 只有当没有同方向的人挡在前面时，才允许进入
                        if not has_same_dir_ahead:
                            can_enter = True
                
                if can_enter:
                    self.state = 'ENTERING'
                    steering_target = self.target_elevator.pos + np.array([0, 0.5])
                else:
                    # 正常排队
                    if idx == 0:
                        steering_target = self.target_elevator.pos + np.array([0, -1.0])
                    else:
                        prev = self.target_elevator.queue[idx-1]
                        steering_target = prev.pos + np.array([0, -CONFIG['QUEUE_GAP']])
                    
                    if np.linalg.norm(self.pos - steering_target) < 0.05:
                        self.pos = steering_target 
                        self.velocity = np.zeros(2) 
                        return 
            else:
                self.state = 'MOVING'

        # --- Move ---
        direction = steering_target - self.pos
        dist = np.linalg.norm(direction)
        if dist > 0.05:
            v_factor = 4.0 if self.state == 'ENTERING' else 1.0
            desired = (direction / dist) * CONFIG['V_DESIRED'] * v_factor
            force += (desired - self.velocity) * 4.0
        else:
            force -= self.velocity * 5.0 

        for other in all_agents:
            if other.id == self.id: continue
            diff = self.pos - other.pos
            d = np.linalg.norm(diff)
            if d < CONFIG['REPULSION_RANGE']:
                factor = 1.0
                if self.state == 'ENTERING' and other.state == 'QUEUEING':
                    factor = 0.2
                
                repulsion = CONFIG['REPULSION_STRENGTH'] * np.exp((CONFIG['AGENT_RADIUS']*2 - d) * 2)
                force += (diff / (d + 0.01)) * repulsion * factor

        self.velocity += force * dt
        v_norm = np.linalg.norm(self.velocity)
        if v_norm > CONFIG['V_MAX']:
            self.velocity = (self.velocity / v_norm) * CONFIG['V_MAX']
        
        self.pos += self.velocity * dt
        
        if self.pos[1] > CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']:
             can_enter = False
             if self.target_elevator.state == 'OPEN' and \
                abs(self.target_elevator.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1 and \
                abs(self.pos[0] - self.target_elevator.pos[0]) < 1.0:
                 can_enter = True
             if not can_enter:
                 self.pos[1] = CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']
                 self.velocity[1] = min(0, self.velocity[1])


# ==========================================
# 3. 仿真管理器
# ==========================================
def run_simulation(round_idx, strategy, scenario_data):
    print(f"  > Strategy: {strategy}")
    fig, ax = plt.subplots(figsize=(10, 6), facecolor=STYLE['BG_COLOR'])
    
    # 初始化电梯
    elevators = [Elevator(uid, pos, scenario_data['elev_floors'][i], scenario_data['elev_loads'][i]) 
                 for i, (uid, pos) in enumerate(CONFIG['ELEVATOR_POS'].items())]
    
    agents = []
    stats = {'queue_times': [], 'journey_times': [], 'finished': 0}
    pending_agents = list(scenario_data['agents']) # 待进入场景的智能体
    
    def update(frame):
        nonlocal agents
        sim_time = frame * CONFIG['DT']
        
        # 释放预设的智能体
        while pending_agents and sim_time >= pending_agents[0]['spawn_time']:
            data = pending_agents.pop(0)
            agents.append(Agent(data, elevators, strategy))
            
        for e in elevators: e.update(CONFIG['DT'], stats, sim_time)
        
        active_agents = [a for a in agents if not a.is_finished]
        for a in active_agents: a.update_physics(CONFIG['DT'], active_agents)
        agents = active_agents
        
        # 绘图部分
        ax.clear()
        ax.set_facecolor(STYLE['BG_COLOR'])
        ax.set_xlim(0, 32); ax.set_ylim(0, 16); ax.axis('off')
        ax.add_patch(patches.Rectangle((0, 13.5), 32, 2.5, facecolor=STYLE['DASHBOARD_BG'], alpha=0.9))
        ax.text(1, 15, f"ROUND: {round_idx+1} | STRATEGY: {strategy}", color='#f1c40f', fontweight='bold')
        ax.text(28, 14.5, f"Done: {stats['finished']}/30\nTime: {sim_time:.1f}s", color='white', ha='center', fontname='monospace')
        
        for seg in [(0,13), (15,19), (21,25), (27,32)]:
            ax.add_patch(patches.Rectangle((seg[0], CONFIG['WALL_Y']), seg[1]-seg[0], 5, color=STYLE['WALL_COLOR']))
            
        for e in elevators:
            is_at_lobby = abs(e.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
            color = STYLE['GATE_OPEN'] if (e.state == 'OPEN' and is_at_lobby) else (STYLE['GATE_STOPPED'] if e.state == 'OPEN' else (STYLE['GATE_MOVING_UP'] if e.travel_dir == 1 else STYLE['GATE_MOVING_DOWN'] if e.travel_dir == -1 else STYLE['GATE_BODY']))
            ax.add_patch(patches.Rectangle((e.pos[0]-1, CONFIG['WALL_Y']), 2, 0.5, facecolor=color, edgecolor='black'))
            ax.text(e.pos[0], CONFIG['WALL_Y'] + 1.2, f"F{int(round(e.current_floor))}", ha='center', color='white', fontsize=9, fontweight='bold')
            ax.text(e.pos[0], CONFIG['WALL_Y'] - 0.8, f"Q:{len(e.queue)}", ha='center', color=STYLE['TEXT_COLOR'], fontsize=8)

        for a in agents:
            c = patches.Circle(a.pos, CONFIG['AGENT_RADIUS'], facecolor=(STYLE['AGENT_UP'] if a.intent_dir == 1 else STYLE['AGENT_DOWN']), edgecolor='white')
            ax.add_patch(c)
            ax.text(a.pos[0], a.pos[1], str(a.dest_floor), ha='center', va='center', color='white', fontsize=7, fontweight='bold')

        if stats['finished'] >= 30: anim.event_source.stop()

    total_frames = int(CONFIG['MAX_SIM_TIME'] / CONFIG['DT'])
    anim = animation.FuncAnimation(fig, update, frames=total_frames, interval=1000/CONFIG['FPS'])
    
    video_path = os.path.join(OUTPUT_DIR, f"round_{round_idx+1}_{strategy.lower()}.mp4")
    writer = animation.FFMpegWriter(fps=CONFIG['FPS'], bitrate=2000)
    anim.save(video_path, writer=writer)
    plt.close()
    
    avg_q = np.mean(stats['queue_times']) if stats['queue_times'] else 0
    avg_j = np.mean(stats['journey_times']) if stats['journey_times'] else 0
    return avg_q, avg_j

# ==========================================
# 4. 主循环执行
# ==========================================
STRATEGIES = ['SMART', 'NEAREST_FLOOR', 'MIN_QUEUE']
all_results = []

print(f"Starting Experiment: 10 Rounds, 3 Strategies each.")

for r in range(10):
    print(f"\n=== Round {r+1} ===")
    # 1. 预生成本轮数据
    scenario = {
        'elev_floors': [random.randint(1, CONFIG['TOTAL_FLOORS']) for _ in range(3)],
        'elev_loads': [int(np.clip(np.random.normal(1, 1), 0, 4)) for _ in range(3)],
        'agents': []
    }
    # 预生成30个智能体
    last_spawn = 0
    for i in range(30):
        last_spawn += random.uniform(1.0, 3.0) # 间隔1-3秒出生一个
        scenario['agents'].append({
            'id': i,
            'spawn_time': last_spawn,
            'pos': [CONFIG['SPAWN_REGION'][0] + random.uniform(0, CONFIG['SPAWN_REGION'][2]),
                    CONFIG['SPAWN_REGION'][1] + random.uniform(0, CONFIG['SPAWN_REGION'][3])],
            'dest_floor': random.choice([f for f in range(1, CONFIG['TOTAL_FLOORS']+1) if f != CONFIG['CURRENT_FLOOR']])
        })
    
    # 2. 对三种策略运行仿真
    round_stats = {}
    for strat in STRATEGIES:
        aq, aj = run_simulation(r, strat, scenario)
        round_stats[strat] = (aq, aj)
        all_results.append({'round': r+1, 'strategy': strat, 'avg_queue': aq, 'avg_trip': aj})
    
    # 3. 打印本轮结果
    print(f"Round {r+1} Results:")
    for s in STRATEGIES:
        print(f"  [{s}] Avg Queue: {round_stats[s][0]:.2f}s | Avg Trip: {round_stats[s][1]:.2f}s")

# ==========================================
# 5. 最终统计与保存
# ==========================================
df = pd.DataFrame(all_results)
summary = df.groupby('strategy')[['avg_queue', 'avg_trip']].mean()

print("\n" + "="*30)
print("FINAL EVALUATION (Average of 10 rounds)")
print(summary)
print("="*30)

summary.to_csv(os.path.join(OUTPUT_DIR, "final_metrics.csv"))
df.to_csv(os.path.join(OUTPUT_DIR, "detailed_rounds.csv"))

print(f"\nAll files saved in '{OUTPUT_DIR}' folder.")