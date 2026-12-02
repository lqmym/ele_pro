import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.patches as patches
import random
import time

# ==========================================
# 1. 配置参数
# ==========================================
CONFIG = {
    # --- 策略选择 ---
    # 'SMART', 'NEAREST_FLOOR', 'MIN_QUEUE'
    'STRATEGY': 'NEAREST_FLOOR', 

    # --- 基础物理 ---
    'DT': 0.1,      # 时间步长            
    'AGENT_RADIUS': 0.3,      # 智能体半径  
    'V_DESIRED': 2.0,           
    'V_MAX': 2.5,               
    'REPULSION_STRENGTH': 10.0, 
    'REPULSION_RANGE': 0.8,   # 排斥范围
    'QUEUE_GAP': 0.65,          # 队列间距

    # --- 楼层与业务逻辑 ---
    'CURRENT_FLOOR': 3,         
    'TOTAL_FLOORS': 15,         
    'ELEVATOR_CAPACITY': 9,     
    'DOOR_OPEN_DURATION': 2.0,  
    
    'MAX_ACTIVE_AGENTS': 15,    
    'SPAWN_CHANCE': 0.25,       
    'SPAWN_REGION': [1.0, 1.0, 4.0, 4.0],  

    'RETHINK_INTERVAL': 0.5,    
    'DECISION_LOCK_TIME': 3.0,  

    'FLOOR_WEIGHTS': [30, 5, 0, 5, 10, 10, 10, 20, 20, 20, 10, 5, 5, 5, 5],

    'EXISTING_LOAD_MEAN': 1.0,  
    'EXISTING_LOAD_STD': 1.0,   
    'STOP_PROB_BASE': 0.25,     
    'FLOOR_TRAVEL_TIME': 1.5,   

    # --- Smart模式权重 ---
    'WEIGHTS': {
        'W1': 0.2, 'W2': 0.45, 'W3': 0.35, 'SWITCH_THRESHOLD': 0.15
    },

    'WALL_Y': 10.0,             
    'ELEVATOR_POS': {'E1': [14.0, 10.0], 'E2': [20.0, 10.0], 'E3': [26.0, 10.0]},  
    'VIDEO_DURATION': 60,       
    'FPS': 30,                  
}

STATS = {
    'total_spawned': 0,
    'finished_agents': 0,
    'current_sim_time': 0.0,
    'queue_times': [],      
    'journey_times': []     
}

STYLE = {
    'BG_COLOR': '#ecf0f1',
    'WALL_COLOR': "#34495e",
    'GATE_BODY': '#95a5a6',
    'GATE_OPEN': '#2ecc71',      
    'GATE_MOVING_UP': '#f1c40f', 
    'GATE_MOVING_DOWN': '#e67e22', 
    'GATE_STOPPED': '#e74c3c',  
    'DASHBOARD_BG': '#2c3e50',
    'AGENT_UP': "#3498db",       
    'AGENT_DOWN': "#9b59b6",     
    'TEXT_COLOR': '#2c3e50',
}
plt.style.use('ggplot')

# ==========================================
# 2. 核心类：电梯
# ==========================================
class Elevator:
    def __init__(self, uid, pos):
        self.id = uid
        self.pos = np.array(pos)
        self.queue = []            
        self.incoming_calls = set() 
        
        self.current_floor = float(random.randint(1, CONFIG['TOTAL_FLOORS']))
        self.state = 'IDLE' 
        self.travel_dir = 0 
        self.door_timer = 0
        
        self.destinations = set()
        self.existing_passengers = int(np.clip(np.random.normal(CONFIG['EXISTING_LOAD_MEAN'], CONFIG['EXISTING_LOAD_STD']), 0, CONFIG['ELEVATOR_CAPACITY'] - 1))
        
        for _ in range(self.existing_passengers):
            dest = random.randint(1, CONFIG['TOTAL_FLOORS'])
            if dest != self.current_floor:
                self.destinations.add(dest)
        
        if self.destinations:
            self.state = 'MOVING'
            self.decide_direction()

    #   接收大厅呼叫
    def receive_hall_call(self, floor):
        if self.state == 'IDLE':
            self.destinations.add(floor)
            if floor > self.current_floor:
                self.travel_dir = 1
                self.state = 'MOVING'
            elif floor < self.current_floor:
                self.travel_dir = -1
                self.state = 'MOVING'
            else:
                self.travel_dir = 0
                self.state = 'OPEN'
                self.door_timer = CONFIG['DOOR_OPEN_DURATION']

    def get_delta_score(self, agent_intent_dir):
        if self.state == 'IDLE': return 0.9
        if self.state == 'OPEN':
            if self.travel_dir == 0 or self.travel_dir == agent_intent_dir: return 0.8
            return 0.1
        if self.travel_dir == agent_intent_dir:
            is_passed = False
            if self.travel_dir == 1 and self.current_floor > CONFIG['CURRENT_FLOOR'] + 0.5: is_passed = True
            if self.travel_dir == -1 and self.current_floor < CONFIG['CURRENT_FLOOR'] - 0.5: is_passed = True
            return 0.0 if is_passed else 0.75
        else:
            return 0.1

    def get_tail_position(self):
        base_pos = self.pos + np.array([0, -1.5]) 
        if not self.queue: return base_pos
        last_agent = self.queue[-1]
        return last_agent.pos + np.array([np.random.uniform(-0.05, 0.05), -CONFIG['QUEUE_GAP']])

    def check_new_tasks(self):
        if len(self.queue) > 0:
            self.destinations.add(CONFIG['CURRENT_FLOOR'])

    def decide_direction(self):
        curr = self.current_floor
        curr_int = int(round(curr))
        
        if not self.destinations:
            self.travel_dir = 0
            self.state = 'IDLE'
            return

        if self.travel_dir == 0:
            nearest = min(self.destinations, key=lambda x: abs(x - curr))
            if nearest > curr_int: self.travel_dir = 1
            elif nearest < curr_int: self.travel_dir = -1
            else: 
                self.travel_dir = 0
                self.state = 'OPEN' 
                self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                return
            self.state = 'MOVING'
            return

        has_tasks_ahead = False
        if self.travel_dir == 1:
            if any(f > curr_int for f in self.destinations): has_tasks_ahead = True
        else:
            if any(f < curr_int for f in self.destinations): has_tasks_ahead = True
            
        if has_tasks_ahead:
            self.state = 'MOVING'
        else:
            if self.destinations:
                self.travel_dir *= -1
                self.state = 'MOVING'
            else:
                self.travel_dir = 0
                self.state = 'IDLE'

    def update(self, dt):
        self.check_new_tasks()
        
        # --- IDLE ---
        if self.state == 'IDLE':
            if self.destinations:
                self.decide_direction()

        # --- OPEN ---
        elif self.state == 'OPEN':
            self.door_timer -= dt
            
            is_at_lobby = abs(self.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
            if is_at_lobby:
                agents_to_enter = []
                # 注意：这里我们只处理物理进入后的逻辑(计分、移除)，
                # 真正的"进入动作"由Agent类控制，Agent走到位了，这里才会检测到。
                for i, agent in enumerate(self.queue):
                    dist_to_center = np.linalg.norm(agent.pos - (self.pos + np.array([0, 0.5])))
                    
                    # 只有真正走到电梯里的人才被移除
                    if dist_to_center > 0.8: continue 

                    # 再次确认容量（双重保险）
                    if self.existing_passengers < CONFIG['ELEVATOR_CAPACITY']:
                        agents_to_enter.append(i)
                        agent.is_finished = True
                        
                        enter_time = STATS['current_sim_time']
                        q_dur = enter_time - agent.spawn_time
                        travel_floors = abs(agent.dest_floor - CONFIG['CURRENT_FLOOR'])
                        travel_time = travel_floors * CONFIG['FLOOR_TRAVEL_TIME']
                        total_journey = q_dur + travel_time
                        
                        STATS['finished_agents'] += 1
                        STATS['queue_times'].append(q_dur)
                        STATS['journey_times'].append(total_journey)
                        
                        if agent.id in self.incoming_calls:
                            self.incoming_calls.remove(agent.id)
                        self.existing_passengers += 1
                        self.destinations.add(agent.dest_floor)
                        
                        # 激活空闲电梯方向
                        if self.travel_dir == 0:
                            self.travel_dir = agent.intent_dir
                    else:
                        break
                
                for i in sorted(agents_to_enter, reverse=True):
                    self.queue.pop(i)

            if self.door_timer <= 0:
                # 检查是否还有同方向的人没进来 (防止夹人)
                keep_open = False
                if is_at_lobby and self.existing_passengers < CONFIG['ELEVATOR_CAPACITY']:
                    for a in self.queue:
                        # 如果队列里有同方向的人，且他前面的阻挡者都已经进去了或也是同方向
                        # 简单起见，只要还有同方向的在排队，就稍微等等
                        if self.travel_dir == 0 or a.intent_dir == self.travel_dir:
                            keep_open = True
                            break
                
                if keep_open:
                    self.door_timer = 0.2
                else:
                    curr_int = int(round(self.current_floor))
                    if curr_int in self.destinations:
                        self.destinations.remove(curr_int)
                    self.decide_direction()

        # --- MOVING ---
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

# ==========================================
# 3. 智能体类
# ==========================================
class Agent:
    def __init__(self, uid, all_elevators, spawn_time):
        self.id = uid
        self.spawn_time = spawn_time 
        x_min, y_min, w, h = CONFIG['SPAWN_REGION']
        self.pos = np.array([x_min + np.random.uniform(0, w), y_min + np.random.uniform(0, h)])
        self.state = 'MOVING'
        self.all_elevators = all_elevators
        self.target_elevator = None
        self.velocity = np.zeros(2)
        self.is_finished = False
        
        self.rethink_timer = 0
        self.alive_time = 0.0       
        self.decision_locked = False 
        
        floors = list(range(1, CONFIG['TOTAL_FLOORS'] + 1))
        weights = CONFIG['FLOOR_WEIGHTS']
        while True:
            dest = random.choices(floors, weights=weights, k=1)[0]
            if dest != CONFIG['CURRENT_FLOOR']:
                self.dest_floor = dest
                break
                
        self.intent_dir = 1 if self.dest_floor > CONFIG['CURRENT_FLOOR'] else -1
        self.press_hall_button()
        self.choose_best_elevator(first_time=True)

    def press_hall_button(self):
        idle_elevators = [e for e in self.all_elevators if e.state == 'IDLE']
        if idle_elevators:
            best_idle = min(idle_elevators, key=lambda e: abs(e.current_floor - CONFIG['CURRENT_FLOOR']))
            best_idle.receive_hall_call(CONFIG['CURRENT_FLOOR'])

    def choose_best_elevator(self, first_time=False):
        if self.decision_locked and not first_time: return

        best_score = -float('inf')
        best_e = None
        current_score = -float('inf')
        strategy = CONFIG['STRATEGY']

        for e in self.all_elevators:
            score = 0
            if strategy == 'SMART':
                dist_phys = np.linalg.norm(self.pos - e.pos)
                term1 = 1.0 / (dist_phys + 1.0)
                delta = e.get_delta_score(self.intent_dir)
                floor_diff = abs(e.current_floor - CONFIG['CURRENT_FLOOR'])
                term2 = delta / (floor_diff + 0.5)
                est_load = len(e.queue) + len(e.incoming_calls)
                term3 = np.exp(-est_load / CONFIG['ELEVATOR_CAPACITY'])
                score = (CONFIG['WEIGHTS']['W1'] * term1) + (CONFIG['WEIGHTS']['W2'] * term2) + (CONFIG['WEIGHTS']['W3'] * term3)

            elif strategy == 'NEAREST_FLOOR':
                floor_diff = abs(e.current_floor - CONFIG['CURRENT_FLOOR'])
                score = -floor_diff 

            elif strategy == 'MIN_QUEUE':
                queue_len = len(e.queue)
                score = -queue_len 

            if self.target_elevator and e.id == self.target_elevator.id:
                current_score = score
            score += random.uniform(0, 0.01)

            if score > best_score:
                best_score = score
                best_e = e
        
        should_switch = False
        if first_time: should_switch = True
        elif best_e != self.target_elevator:
            if strategy == 'SMART':
                 if best_score > (current_score + CONFIG['WEIGHTS']['SWITCH_THRESHOLD']): should_switch = True
            else: should_switch = True

        if should_switch and best_e is not None:
            if self.target_elevator:
                if self.id in self.target_elevator.incoming_calls:
                    self.target_elevator.incoming_calls.remove(self.id)
                if self in self.target_elevator.queue:
                    self.target_elevator.queue.remove(self)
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
# 4. 主程序
# ==========================================
elevators = [Elevator(uid, pos) for uid, pos in CONFIG['ELEVATOR_POS'].items()]
agents = []
spawn_counter = 0

fig, ax = plt.subplots(figsize=(12, 8), facecolor=STYLE['BG_COLOR'])

def update(frame):
    global spawn_counter, agents
    
    sim_time = frame * (1.0 / CONFIG['FPS'])
    STATS['current_sim_time'] = sim_time
    
    if len([a for a in agents if not a.is_finished]) < CONFIG['MAX_ACTIVE_AGENTS']:
        if frame == 0 or random.random() < CONFIG['SPAWN_CHANCE']:
            agents.append(Agent(spawn_counter, elevators, sim_time))
            spawn_counter += 1
            STATS['total_spawned'] += 1
            
    for e in elevators:
        e.update(CONFIG['DT'])
        
    active_agents = []
    others_ref = [a for a in agents if not a.is_finished]
    for a in agents:
        if not a.is_finished:
            a.update_physics(CONFIG['DT'], others_ref)
            if not a.is_finished:
                active_agents.append(a)
    agents = active_agents

    # --- 绘图 ---
    ax.clear()
    ax.set_facecolor(STYLE['BG_COLOR'])
    ax.set_xlim(0, 32)
    ax.set_ylim(0, 16)
    
    dash_h = 2.5
    dash_y = 13.5
    ax.add_patch(patches.Rectangle((0, dash_y), 32, dash_h, facecolor=STYLE['DASHBOARD_BG'], alpha=0.9, zorder=0))
    ax.text(1, dash_y + 1.8, f"STRATEGY: {CONFIG['STRATEGY']}", color='#f1c40f', fontsize=12, fontweight='bold')
    
    q_times = STATS['queue_times']
    j_times = STATS['journey_times']
    avg_q = np.mean(q_times) if q_times else 0.0
    avg_j = np.mean(j_times) if j_times else 0.0
    metrics_str = (f"Finished: {STATS['finished_agents']}\n"
                   f"Avg Queue: {avg_q:.1f}s\n"
                   f"Avg Trip : {avg_j:.1f}s")
    ax.text(28, dash_y + 1.2, metrics_str, ha='center', va='center', color='white', fontsize=9, fontname='monospace')

    wy = CONFIG['WALL_Y']
    for seg in [(0,13), (15,19), (21,25), (27,32)]:
        ax.add_patch(patches.Rectangle((seg[0], wy), seg[1]-seg[0], 5, color=STYLE['WALL_COLOR']))

    for e in elevators:
        is_at_lobby = abs(e.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
        
        if e.state == 'OPEN' and is_at_lobby: c, txt = STYLE['GATE_OPEN'], ""
        elif e.state == 'OPEN': c, txt = STYLE['GATE_STOPPED'], "BUSY"
        elif e.state == 'STOPPED': c, txt = STYLE['GATE_STOPPED'], "WAIT"
        elif e.state == 'IDLE': c, txt = STYLE['GATE_BODY'], "IDLE"
        else:
            if e.travel_dir == 1: c, txt = STYLE['GATE_MOVING_UP'], "▲"
            elif e.travel_dir == -1: c, txt = STYLE['GATE_MOVING_DOWN'], "▼"
            else: c, txt = STYLE['GATE_BODY'], "-"
            
        ax.add_patch(patches.Rectangle((e.pos[0]-1, wy), 2, 0.5, facecolor=c, edgecolor='black'))
        floor_num = int(round(e.current_floor))
        
        # 显示电梯状态
        info_txt = f"F{floor_num} {txt}"
        ax.text(e.pos[0], wy + 1.2, info_txt, ha='center', color='white', fontsize=9, fontweight='bold')
        ax.text(e.pos[0], wy - 0.8, f"Q:{len(e.queue)}", ha='center', color=STYLE['TEXT_COLOR'], fontsize=8)
        
        # 显示电梯任务
        tasks_str = str(sorted(list(e.destinations)))
        status_sym = f"{txt} F{floor_num:02d} -> {tasks_str}"
        ax.text(10, dash_y + 1.8 - elevators.index(e)*0.6, f"{e.id}: {status_sym}", color='white', fontsize=9, fontname='monospace')

    for a in agents:
        color = STYLE['AGENT_UP'] if a.intent_dir == 1 else STYLE['AGENT_DOWN']
        c = patches.Circle(a.pos, CONFIG['AGENT_RADIUS'], facecolor=color, edgecolor='white')
        ax.add_patch(c)
        ax.text(a.pos[0], a.pos[1], str(a.dest_floor), ha='center', va='center', color='white', fontsize=7, fontweight='bold')

    ax.axis('off')

# ==========================================
# 5. 执行模拟
# ==========================================
strategy_name = CONFIG['STRATEGY']
print(f"Starting simulation: {strategy_name}")

ani = animation.FuncAnimation(fig, update, frames=CONFIG['VIDEO_DURATION']*CONFIG['FPS'], interval=1000/CONFIG['FPS'])
writer = animation.writers['ffmpeg'](fps=CONFIG['FPS'], bitrate=3000)
ani.save(f'sim_ordered_{strategy_name.lower()}.mp4', writer=writer)

print("\nGenerating Evaluation Plot...")


# --- 绘制评估结果图 ---
plt.figure(figsize=(10, 5))
q_times = STATS['queue_times']
j_times = STATS['journey_times']

# 子图1: 排队时间分布
plt.subplot(1, 2, 1)
if q_times:
    plt.hist(q_times, bins=15, color='#3498db', alpha=0.7, edgecolor='black')
    avg_q = np.mean(q_times)
    plt.axvline(avg_q, color='red', linestyle='dashed', linewidth=2, label=f'Avg: {avg_q:.1f}s')
    plt.legend()
plt.title(f"Queue Time Distribution ({strategy_name})")
plt.xlabel("Seconds")
plt.ylabel("Count")

# 子图2: 总行程时间分布
plt.subplot(1, 2, 2)
if j_times:
    plt.hist(j_times, bins=15, color='#9b59b6', alpha=0.7, edgecolor='black')
    avg_j = np.mean(j_times)
    plt.axvline(avg_j, color='red', linestyle='dashed', linewidth=2, label=f'Avg: {avg_j:.1f}s')
    plt.legend()
plt.title(f"Total Trip Time Distribution ({strategy_name})")
plt.xlabel("Seconds")
plt.ylabel("Count")

plt.tight_layout()
plot_filename = f'eval_{strategy_name.lower()}.png'
plt.savefig(plot_filename)
print(f"Evaluation plot saved as: {plot_filename}")
print(f"Avg Queue: {np.mean(q_times):.2f}s | Avg Trip: {np.mean(j_times):.2f}s")