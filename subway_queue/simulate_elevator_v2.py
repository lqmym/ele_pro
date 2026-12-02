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
DEBUG_MODE = False

CONFIG = {
    'DT': 0.1,                  # 时间步长
    'AGENT_RADIUS': 0.3,        # 智能体半径
    'V_DESIRED': 1.3,           # 期望速度
    'V_MAX': 1.5,               # 最大速度
    'REPULSION_STRENGTH': 10.0, # 排斥力强度
    'REPULSION_RANGE': 0.8,     # 排斥力范围
    'QUEUE_GAP': 0.65,          # 队列间距
    'CURRENT_FLOOR': 3,         # 当前楼层
    'TOTAL_FLOORS': 15,         # 总楼层数
    'ELEVATOR_CAPACITY': 9,     # 电梯容量
    'DOOR_OPEN_DURATION': 3.0,  # 开门时间
    'WAIT_AT_FLOOR_DURATION': 6.0,  # 等待时间
    'DOOR_CLOSE_DURATION': 3.0,     # 关门时间
    'MAX_AGENTS_PER_ROUND': 30,     # 每轮固定30人
    'SPAWN_REGION': [1.0, 1.0, 2.5, 2.5],   # 固定生成区域
    'RETHINK_INTERVAL': 0.05,       # 智能体重新选择电梯的时间间隔
    'DECISION_LOCK_TIME': 10.0,     # 决策锁时间，防止频繁切换
    'FLOOR_WEIGHTS': [30, 5, 0, 5, 10, 10, 10, 20, 20, 20, 10, 5, 5, 5, 5],
    'FLOOR_TRAVEL_TIME': 1.5,       # 每层楼间路过时间
    # --- 新模型权重 ---
    'SMART_WEIGHTS': {
        'W_DIST': 0.35,     # 距离项权重 (+)
        'W_STATE': -0.05,   # 状态项权重 (-)
        'W_CROWD': -0.60,   # 拥挤度权重 (-)
        'SWITCH_THRESHOLD': 0.05    # 切换阈值防止震荡
    },  
    'WALL_Y': 10.0,         # 墙的Y坐标
    'ELEVATOR_POS': {'E1': [11.0, 10.0], 'E2': [14.0, 10.0], 'E3': [17.0, 10.0]},  # Changed to 3m spacing
    'FPS': 30,              # 帧率
    'MAX_SIM_TIME': 300,    # 强制截止时间防止死循环
}

STYLE = {
    'BG_COLOR': '#ecf0f1', 'WALL_COLOR': "#34495e", 'GATE_BODY': '#95a5a6',
    'GATE_OPEN': '#2ecc71', 'GATE_MOVING_UP': '#f1c40f', 'GATE_MOVING_DOWN': '#e67e22',
    'GATE_STOPPED': '#e74c3c', 'DASHBOARD_BG': '#2c3e50', 'AGENT_UP': "#3498db",
    'AGENT_DOWN': "#9b59b6", 'TEXT_COLOR': '#2c3e50',
}

# 创建输出目录
OUTPUT_DIR = "sim_outputs3"
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

# Global stats dictionary
STATS = {
    'current_sim_time': 0,
    'finished_agents': 0,
    'queue_times': [],
    'journey_times': []
}

# ==========================================
# 2. 核心类修改 (支持预设数据)
# ==========================================
class Elevator:
    def __init__(self, uid, pos, init_floor, init_passengers):
        self.id = uid
        self.pos = np.array(pos)
        self.queue = []
        self.incoming_calls = set()     # 记录已呼叫该电梯的智能体ID
        self.current_floor = float(init_floor)  # 当前所在楼层
        self.state = 'IDLE'
        self.travel_dir = 0     # 1: up, -1: down, 0: idle
        self.door_timer = 0
        self.destinations = set()   # 电梯当前前往的楼层
        self.existing_passengers = init_passengers
        self.wait_timer = 0  # New timer for waiting at floor
        self.door_close_timer = 0  # Timer for door closing
        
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
            else: 
                self.travel_dir = 0
                self.state = 'OPEN'
                self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                self.wait_timer = CONFIG['WAIT_AT_FLOOR_DURATION']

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

    # 在 Elevator 类中添加
    def get_queue_position(self, index):
        """根据队列索引计算绝对目标位置（不依赖其他智能体实时位置）"""
        base_pos = self.pos + np.array([0, -1.5])  # 队列起始点（电梯下方1.5单位）
        return base_pos + np.array([0, -index * CONFIG['QUEUE_GAP']])

    def get_tail_position(self):
        """队尾位置 = 当前队列长度对应的绝对位置"""
        return self.get_queue_position(len(self.queue))
    
    def get_direction_penalty(self, agent_intent_dir):
        """对应公式中的 D_penalty: 方向相同0，相反4"""
        if self.travel_dir == 0: return 0
        if self.current_floor >= CONFIG['CURRENT_FLOOR'] and self.travel_dir == -1: return 0
        if self.current_floor <= CONFIG['CURRENT_FLOOR'] and self.travel_dir == 1: return 0

        return 4
    
    # --- 检查新任务 ---
    def check_new_tasks(self):
        if len(self.queue) > 0: self.destinations.add(CONFIG['CURRENT_FLOOR'])

    # --- 决定移动方向 ---
    def decide_direction(self):
        if not self.destinations: self.travel_dir = 0; self.state = 'IDLE'; return
        curr_int = int(round(self.current_floor))
        if self.travel_dir == 0:
            nearest = min(self.destinations, key=lambda x: abs(x - self.current_floor))
            self.travel_dir = 1 if nearest > curr_int else -1 if nearest < curr_int else 0
            if self.travel_dir == 0: 
                self.state = 'OPEN'
                self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                self.wait_timer = CONFIG['WAIT_AT_FLOOR_DURATION']
            else: self.state = 'MOVING'
            return
        
        has_ahead = any(f > curr_int for f in self.destinations) if self.travel_dir == 1 else any(f < curr_int for f in self.destinations)
        if not has_ahead:
            if self.destinations: self.travel_dir *= -1; self.state = 'MOVING'
            else: self.travel_dir = 0; self.state = 'IDLE'
        else: self.state = 'MOVING'

    def update(self, dt, stats, current_sim_time):
        self.check_new_tasks()
        
        # 更新全局统计信息
        STATS['current_sim_time'] = current_sim_time
        
        # --- IDLE ---
        # 电梯空闲时，根据目标楼层决定移动方向
        if self.state == 'IDLE':
            if self.destinations:
                self.decide_direction()

        # --- OPEN ---
        elif self.state == 'OPEN':
            # Handle door timing sequence: open -> wait -> close
            # 把手门定时顺序：打开->等待->关闭
            if self.door_timer > 0:
                # Opening phase
                self.door_timer -= dt
                if self.door_timer <= 0:
                    # Transition to waiting phase
                    # 过渡到等待阶段
                    self.door_timer = 0
                    self.wait_timer = CONFIG['WAIT_AT_FLOOR_DURATION']
            elif self.wait_timer > 0:
                # Waiting phase - process passengers during this time
                # 等待阶段在这段时间内处理乘客
                self.wait_timer -= dt
                
                is_at_lobby = abs(self.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
                if is_at_lobby:
                    agents_to_enter = []
                    # Process agents trying to enter during wait time
                    # 在等待时间内尝试进入的进程代理
                    for i, agent in enumerate(self.queue):
                        dist_to_center = np.linalg.norm(agent.pos - (self.pos + np.array([0, 0.5])))
                        
                        # Only process agents that have reached the elevator
                        # 仅处理已经到达电梯的代理
                        if dist_to_center > 0.8: continue 

                        # Double check capacity
                        # 双重检查容量
                        if self.existing_passengers < CONFIG['ELEVATOR_CAPACITY']:
                            agents_to_enter.append(i)
                            agent.is_finished = True
                            # 记录进入电梯的时间
                            enter_time = current_sim_time
                            q_dur = enter_time - agent.spawn_time
                            travel_floors = abs(agent.dest_floor - CONFIG['CURRENT_FLOOR'])
                            travel_time = travel_floors * CONFIG['FLOOR_TRAVEL_TIME']
                            total_journey = q_dur + travel_time
                            # 记录完成的人数
                            stats['finished'] += 1
                            stats['queue_times'].append(q_dur)
                            stats['journey_times'].append(total_journey)
                            # 记录进入电梯的时间
                            if agent.id in self.incoming_calls:
                                self.incoming_calls.remove(agent.id)
                            self.existing_passengers += 1
                            self.destinations.add(agent.dest_floor)
                            
                            # Set travel direction if elevator was idle
                            # 如果电梯空闲，则根据乘客意图设置移动方向
                            if self.travel_dir == 0:
                                self.travel_dir = agent.intent_dir
                        else:
                            break
                    
                    for i in sorted(agents_to_enter, reverse=True):
                        self.queue.pop(i)

                if self.wait_timer <= 0:
                    # Transition to closing phase
                    # 过渡到关闭阶段
                    self.wait_timer = 0
                    self.door_close_timer = CONFIG['DOOR_CLOSE_DURATION']
            elif self.door_close_timer > 0:
                # Closing phase
                self.door_close_timer -= dt
                if self.door_close_timer <= 0:
                    # Door closed, decide next action
                    self.door_close_timer = 0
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
                    self.wait_timer = CONFIG['WAIT_AT_FLOOR_DURATION']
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
            # 到达目标楼层后切换状态
            if abs(self.current_floor - round(self.current_floor)) < 0.05:
                curr_int = int(round(self.current_floor))
                if curr_int in self.destinations:
                    self.current_floor = float(curr_int)
                    self.state = 'OPEN'
                    self.door_timer = CONFIG['DOOR_OPEN_DURATION']
                    self.wait_timer = CONFIG['WAIT_AT_FLOOR_DURATION']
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
        
        # === 新增：相邻切换状态管理 ===
        self.adjacent_switch_used = False          # 是否已使用切换机会
        self.adjacent_switch_threshold = 0         # 触发切换的队列长度阈值
        self.last_queue_check_time = 0.5           # 避免高频检查的冷却计时器

        # === 1. 构建拓扑并初始化邻居 ===
        # 按x坐标排序电梯（假设电梯沿x轴线性排列）
        self.elevator_ranking = sorted(all_elevators, key=lambda e: e.pos[0])
        
        # 初始选择（这里会设定 self.target_elevator）
        self.press_hall_button()
        self.choose_best_elevator(first_time=True) 
        
        # 确保初始化时邻居关系正确
        self._update_neighbors()

    # --- 【新增辅助方法】更新左右邻居 ---
    def _update_neighbors(self):
        if not self.target_elevator:
            self.left_elevator = None
            self.right_elevator = None
            return

        try:
            idx = self.elevator_ranking.index(self.target_elevator)
            self.left_elevator = self.elevator_ranking[idx-1] if idx > 0 else None
            self.right_elevator = self.elevator_ranking[idx+1] if idx < len(self.elevator_ranking)-1 else None
        except ValueError:
            self.left_elevator = None
            self.right_elevator = None

    def press_hall_button(self):
        idles = [e for e in self.all_elevators if e.state == 'IDLE']
        if idles:
            best = min(idles, key=lambda e: abs(e.current_floor - CONFIG['CURRENT_FLOOR']))
            best.receive_hall_call(CONFIG['CURRENT_FLOOR'])
    
    def choose_best_elevator(self, first_time=False, allow_adjacent_only=False):
        # 如果已经使用过相邻切换，禁止再次切换
        if self.adjacent_switch_used:
            return
        
        # 非SMART策略不参与动态决策（除首次选择）
        if self.strategy != 'SMART' and not first_time:
            return
        
        # 决策已锁定且非特殊场景时禁止重新决策
        if self.decision_locked and not first_time and not allow_adjacent_only:
            return
        
        # === 【修复核心】：确定评估范围 ===
        # 逻辑修改：只有 first_time 可以看所有电梯。
        # 之后的所有决策（无论是定时器触发 还是 队列长度触发），都只能看相邻电梯。
        if first_time:
            elevators_to_evaluate = self.all_elevators
        else:
            # 必须先更新邻居关系，确保基于当前位置找邻居
            self._update_neighbors() 
            
            # 仅包含：当前目标、左邻居、右邻居
            elevators_to_evaluate = [self.target_elevator]
            if self.left_elevator: elevators_to_evaluate.append(self.left_elevator)
            if self.right_elevator: elevators_to_evaluate.append(self.right_elevator)
            
            # 去重
            elevators_to_evaluate = list(set(elevators_to_evaluate))

        # === 评分逻辑 ===
        best_score, best_e, current_score = -float('inf'), None, -float('inf')
        
        # 迟滞阈值
        hysteresis = 0.5

        for e in elevators_to_evaluate:
            if self.strategy == 'SMART':
                dist_phys = np.linalg.norm(self.pos - e.pos)
                term_dist = 1.0 / (0.1 + dist_phys)
                
                f_diff = e.current_floor - CONFIG['CURRENT_FLOOR']
                d_penalty = e.get_direction_penalty(self.intent_dir)
                term_state = np.sqrt(f_diff**2 + d_penalty**2)
                
                term_crowd = len(e.queue) / float(CONFIG['ELEVATOR_CAPACITY'])
                
                score = (CONFIG['SMART_WEIGHTS']['W_DIST'] * term_dist) + \
                        (CONFIG['SMART_WEIGHTS']['W_STATE'] * term_state) + \
                        (CONFIG['SMART_WEIGHTS']['W_CROWD'] * term_crowd)
            elif self.strategy == 'NEAREST_FLOOR':
                score = -abs(e.current_floor - CONFIG['CURRENT_FLOOR'])
            else:  # MIN_QUEUE
                score = -len(e.queue)
            
            if self.target_elevator and e.id == self.target_elevator.id:
                current_score = score
                score += hysteresis # 增加保持当前选择的倾向
            
            if score > best_score:
                best_score = score
                best_e = e

        # === 切换决策逻辑 ===
        should_switch = False
        if first_time:
            should_switch = True
        else:
            # 只要不是第一次，都遵循切换阈值逻辑（不管是定时触发还是强制相邻检查触发）
            if best_e != self.target_elevator and \
               best_score > (current_score + CONFIG['SMART_WEIGHTS']['SWITCH_THRESHOLD']):
                should_switch = True

        # === 执行切换 ===
        if should_switch and best_e:
            if self.target_elevator:
                if self.id in self.target_elevator.incoming_calls:
                    self.target_elevator.incoming_calls.remove(self.id)
                if self in self.target_elevator.queue:
                    self.target_elevator.queue.remove(self)
            
            if not first_time and DEBUG_MODE:
                print(f"Agent {self.id} switched E{self.target_elevator.id}->E{best_e.id} (Neighbor Only)")
            
            self.target_elevator = best_e
            self.target_elevator.incoming_calls.add(self.id)
            
            # 【重要】：切换成功后，立即更新邻居关系！
            # 这样如果从1切到2，下一次判断时，邻居就会变成1和3
            self._update_neighbors()
            
            # 如果是非首次切换，标记已使用（防止反复横跳）
            if not first_time:
                self.adjacent_switch_used = True
    
    def update_physics(self, dt, all_agents):
        if self.is_finished: return
        self.alive_time += dt
        
        if not self.decision_locked and self.alive_time > CONFIG['DECISION_LOCK_TIME']:
            self.decision_locked = True
        
        # 这里的定时思考也会调用 choose_best_elevator，
        # 由于上面修改了逻辑，这里调用时也会自动限制为“仅相邻电梯”
        if self.state == 'MOVING' and not self.decision_locked:
            self.rethink_timer += dt
            if self.rethink_timer > CONFIG['RETHINK_INTERVAL']:
                self.rethink_timer = 0
                self.choose_best_elevator() # 此处调用现已安全
    
        # === 队列过长时的额外检查 ===
        if (self.decision_locked and 
            self.state == 'QUEUEING' and 
            not self.adjacent_switch_used and 
            self.strategy == 'SMART'):
            
            self.last_queue_check_time += dt
            
            # 队列过长触发的检查
            if len(self.target_elevator.queue) > self.adjacent_switch_threshold:
                 # 降低检查频率
                if self.last_queue_check_time > 0.5:
                    self.last_queue_check_time = 0
                    if DEBUG_MODE:
                        print(f"Agent {self.id} triggered queue check")
                    # 这里传 allow_adjacent_only=True 其实在上面的逻辑里已经是默认行为了，
                    # 但保留参数也没问题
                    self.choose_best_elevator(allow_adjacent_only=True)

        # if self.is_finished: return
        # self.alive_time += dt
        
        # if not self.decision_locked and self.alive_time > CONFIG['DECISION_LOCK_TIME']:
        #     self.decision_locked = True
        
        # if self.state == 'MOVING' and not self.decision_locked:
        #     self.rethink_timer += dt
        #     if self.rethink_timer > CONFIG['RETHINK_INTERVAL']:
        #         self.rethink_timer = 0
        #         self.choose_best_elevator()
    
        # # === 【新增】决策锁定后的相邻电梯切换检查 ===
        # if (self.decision_locked and 
        #     self.state == 'QUEUEING' and 
        #     not self.adjacent_switch_used and 
        #     self.strategy == 'SMART'):
            
        #     # 冷却时间避免高频检查（每0.5秒检查一次）
        #     self.last_queue_check_time += dt
                
        #     # 仅当队列长度超过阈值时触发评估
        #     if len(self.target_elevator.queue) > self.adjacent_switch_threshold:
        #         # 打印调试信息（可选）
        #         if DEBUG_MODE:
        #             print(f"Agent {self.id} triggered adjacent switch check: "
        #                 f"queue length={len(self.target_elevator.queue)}")
                
        #         # 仅评估相邻电梯
        #         self.choose_best_elevator(allow_adjacent_only=True)
        


        force = np.zeros(2)
        target_pos = None

        if self.state == 'ENTERING':
            # 判断电梯是否不再适合进入 (非OPEN状态 或 不在当前层)
            is_elevator_open = (self.target_elevator.state == 'OPEN')
            is_at_lobby = (abs(self.target_elevator.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1)
            
            # 如果电梯关门了 或者 已经处于关门倒计时(wait_timer <= 0)，则放弃进入
            if not is_elevator_open or not is_at_lobby or self.target_elevator.wait_timer <= 0:
                self.state = 'QUEUEING'
                # 稍微重置速度，避免惯性撞墙
                self.velocity *= 0.5 

            target_pos = self.target_elevator.pos + np.array([0, 0.3])  # 电梯内位置
        else:
            target_pos = self.target_elevator.get_tail_position()   # 获取队列尾位置
        
        dist_to_target = np.linalg.norm(self.pos - target_pos)
        steering_target = target_pos 

        # --- 状态切换 ---
        if self.state == 'MOVING':
            dx = target_pos[0] - self.pos[0]
            if dx > 0.5:
                steering_target = np.array([target_pos[0], self.pos[1]])
            
            # 到达目标位置后切换状态
            if dist_to_target < 0.5:
                self.state = 'QUEUEING'
                if self not in self.target_elevator.queue:
                    self.target_elevator.queue.append(self)
        
        elif self.state == 'QUEUEING':
            self.decision_locked = True 
            if self in self.target_elevator.queue:
                idx = self.target_elevator.queue.index(self)
                # 电梯是否在当前楼层
                at_lobby = abs(self.target_elevator.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1  
                
                can_enter = False
                # Only consider entering when elevator is open and in wait phase
                # 只有在电梯开启并处于等待阶段时才考虑进入
                if self.target_elevator.state == 'OPEN' and at_lobby and self.target_elevator.wait_timer > 0:
                    target_dir = self.target_elevator.travel_dir
                    if target_dir == 0 or target_dir == self.intent_dir:
                        # Check if there are same-direction people ahead in queue
                        # 检查队列中是否有相同方向的人在前面
                        people_ahead = self.target_elevator.queue[:idx]
                        has_same_dir_ahead = False
                        for p in people_ahead:
                            # 如果前面有人方向和我一样(或者是电梯静止时，前面任何方向的人都是竞争者)
                            if target_dir == 0: 
                                has_same_dir_ahead = True
                                break
                            elif p.intent_dir == self.intent_dir:
                                has_same_dir_ahead = True
                                break
                    
                        # Only allow entry if no same-direction person is ahead
                        # 只有当队列中没有相同方向的人在前面时才允许进入
                        if not has_same_dir_ahead:
                            can_enter = True
                # 允许进入电梯
                if can_enter:
                    self.state = 'ENTERING'
                    steering_target = self.target_elevator.pos + np.array([0, 0.5])
                else:
                    # 使用基于索引的绝对位置（关键修复）
                    idx = self.target_elevator.queue.index(self)
                    steering_target = self.target_elevator.get_queue_position(idx)  # 替代原链式计算
                    
                    # 到达精确位置后锁定
                    if np.linalg.norm(self.pos - steering_target) < 0.05 and np.linalg.norm(self.velocity) < 0.5:
                        self.pos = steering_target.copy()  # 精确对齐
                        self.velocity = np.zeros(2)
                        return
                    
                    # 排队时的移动阻尼：在调整位置时不要跑太快，避免撞到前后的人
                    # 如果距离目标很近，强制减速
                    if np.linalg.norm(self.pos - steering_target) < 0.3:
                         self.velocity *= 0.8
            else:
                self.state = 'MOVING'

        # --- Move ---
        # 计算移动方向和距离
        direction = steering_target - self.pos
        dist = np.linalg.norm(direction)
        #  加速朝目标移动
        if dist > 0.05:
            # 【修复3：队列平滑移动】
            # 在队列中时降低期望速度，防止队伍剧烈震荡
            speed_limit = CONFIG['V_DESIRED'] * 0.6 if self.state == 'QUEUEING' else CONFIG['V_DESIRED']
            v_factor = 2.0 if self.state == 'ENTERING' else 1.0 
            
            desired = (direction / dist) * speed_limit * v_factor
            
            # 排队时增加转向力灵敏度，让它更快归位
            steering_force = 4.0 if self.state == 'QUEUEING' else 2.0
            force += (desired - self.velocity) * steering_force
        else:
            force -= self.velocity * 5.0 

        # --- 斥力计算 (Repulsion) ---
        for other in all_agents:
            if other.id == self.id: continue
            
            # 【修复3：排队混乱的核心修复】
            # 如果我是排队状态，且对方是同一个队列里在我前面的人，
            # 或者是已经进电梯的人，大幅减小斥力。
            # 这样允许我紧贴着前面的人站立，而不会被弹开。
            ignore_repulsion = False
            if self.state == 'QUEUEING' and self.target_elevator == other.target_elevator:
                 # 如果对方也在队列里
                 if other in self.target_elevator.queue:
                     my_idx = self.target_elevator.queue.index(self)
                     other_idx = self.target_elevator.queue.index(other)
                     # 只需要避免“被前面的人推开”，保留“不推挤后面的人”
                     # 但为了简单，排队时我们主要信任 get_queue_position 的绝对位置，
                     # 所以可以大幅减弱同队人之间的斥力
                     factor = 0.1 
                 else:
                     factor = 1.0
            elif self.state == 'ENTERING' and other.state == 'QUEUEING':
                factor = 0.2
            else:
                factor = 1.0
                
            diff = self.pos - other.pos
            d = np.linalg.norm(diff)
            if d < CONFIG['REPULSION_RANGE']:
                # 排队时斥力减半，避免把队列炸开
                if self.state == 'QUEUEING': factor *= 0.3
                
                repulsion = CONFIG['REPULSION_STRENGTH'] * np.exp((CONFIG['AGENT_RADIUS']*2 - d) * 2)
                force += (diff / (d + 0.01)) * repulsion * factor

        self.velocity += force * dt
        
        # 【限制排队最大速度】
        max_v = CONFIG['V_MAX']
        if self.state == 'QUEUEING': max_v *= 0.5 # 排队时不允许跑太快
            
        v_norm = np.linalg.norm(self.velocity)
        if v_norm > max_v:
            self.velocity = (self.velocity / v_norm) * max_v
        
        self.pos += self.velocity * dt
        
        # if self.pos[1] > CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']:
        #      can_enter = False
        #      if self.target_elevator.state == 'OPEN' and \
        #         self.target_elevator.wait_timer > 0 and \
        #         abs(self.target_elevator.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1 and \
        #         abs(self.pos[0] - self.target_elevator.pos[0]) < 1.0:
        #          can_enter = True
        #      if not can_enter:
        #          self.pos[1] = CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']
        #          self.velocity[1] = min(0, self.velocity[1])

        # 替换原有墙壁约束代码
        if self.pos[1] > CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']:
            # 允许进入状态智能体临时突破墙壁（仅当靠近电梯门时）
            is_entering_door = (
                self.state == 'ENTERING' and
                abs(self.pos[0] - self.target_elevator.pos[0]) < 1.0 and
                self.target_elevator.state == 'OPEN' and
                self.target_elevator.wait_timer > 0
            )
            if not is_entering_door:
                self.pos[1] = CONFIG['WALL_Y'] - CONFIG['AGENT_RADIUS']
                self.velocity[1] = min(0, self.velocity[1])  # 仅阻止向上穿透
        
        # 在 Agent.update_physics() 末尾添加
        if DEBUG_MODE and self.state == 'ENTERING':
            print(f"Agent {self.id} ENTERING: pos={self.pos}, target={steering_target}, "
                f"dist={dist:.2f}, vel={self.velocity}")

# ==========================================
# 3. 仿真管理器
# ==========================================
def run_simulation(round_idx, strategy, scenario_data):
    print(f"  > Strategy: {strategy}")
    fig, ax = plt.subplots(figsize=(10, 6), facecolor=STYLE['BG_COLOR'])
    
    # 初始化电梯 with fixed initial conditions for this round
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
        ax.set_xlim(0, 23); ax.set_ylim(0, 16); ax.axis('off')
        ax.add_patch(patches.Rectangle((0, 13.5), 23, 2.5, facecolor=STYLE['DASHBOARD_BG'], alpha=0.9))
        ax.text(1, 15, f"ROUND: {round_idx+1} | STRATEGY: {strategy}", color='#f1c40f', fontweight='bold')
        ax.text(18, 14.5, f"Done: {stats['finished']}/30\nTime: {sim_time:.1f}s", color='white', ha='center', fontname='monospace')

        # 'ELEVATOR_POS': {'E1': [11.0, 10.0], 'E2': [14.0, 10.0], 'E3': [17.0, 10.0]},  # Changed to 3m spacing   
        for seg in [(0,10), (12,13), (15,16), (18,23)]:
            ax.add_patch(patches.Rectangle((seg[0], CONFIG['WALL_Y']), seg[1]-seg[0], 5, color=STYLE['WALL_COLOR']))
            
        for e in elevators:
            is_at_lobby = abs(e.current_floor - CONFIG['CURRENT_FLOOR']) < 0.1
            # Determine color based on state
            if e.state == 'OPEN':
                # Differentiate between open phases
                if e.door_timer > 0:  # Opening
                    color, txt = STYLE['GATE_OPEN'],""
                elif e.wait_timer > 0:  # Waiting
                    color, txt = STYLE['GATE_MOVING_UP'],"UP"  # Using different color for waiting
                elif e.door_close_timer > 0:  # Closing
                    color, txt = STYLE['GATE_MOVING_DOWN'],"DOWN"  # Using different color for closing
                else:  # Idle after closing
                    color, txt = STYLE['GATE_BODY'],"IDLE"
            elif e.state == 'MOVING':
                if e.travel_dir == 1:
                    color, txt = STYLE['GATE_MOVING_UP'],"UP" 
                else:
                    color, txt = STYLE['GATE_MOVING_DOWN'],"DOWN"
            else:  # IDLE
                color, txt = STYLE['GATE_BODY'],"IDLE"
                
            # 绘制电梯
            ax.add_patch(patches.Rectangle((e.pos[0]-1, CONFIG['WALL_Y']), 2, 0.5, facecolor=color, edgecolor='black'))
            ax.text(e.pos[0], CONFIG['WALL_Y'] + 1.2, f"F{int(round(e.current_floor))}", ha='center', color='white', fontsize=9, fontweight='bold')
            ax.text(e.pos[0], CONFIG['WALL_Y'] - 0.8, f"Q:{len(e.queue)}", ha='center', color=STYLE['TEXT_COLOR'], fontsize=8)

            floor_num = int(round(e.current_floor))
            # 显示电梯任务
            tasks_str = str(sorted(list(e.destinations)))
            status_sym = f"{txt} F{floor_num:02d} -> {tasks_str}"
            ax.text(10, 13.5 + 1.8 - elevators.index(e)*0.6, f"{e.id}: {status_sym}", color='white', fontsize=9, fontname='monospace')


        # 绘制智能体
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
random.seed(42)  # Fixed seed for reproducible agent generation

for r in range(100):
    print(f"\n=== Round {r+1} ===")
    # 1. 预生成本轮数据 with fixed seed per round to ensure same conditions across strategies
    round_seed = 1000 + r  # Unique seed for each round
    random.seed(round_seed)
    np.random.seed(round_seed)
    
    scenario = {
        'elev_floors': [random.randint(1, CONFIG['TOTAL_FLOORS']) for _ in range(3)],
        'elev_loads': [int(np.clip(np.random.normal(1, 1), 0, 4)) for _ in range(3)],
        'agents': []
    }
    # 预生成30个智能体
    last_spawn = 0
    for i in range(CONFIG['MAX_AGENTS_PER_ROUND']):
        last_spawn += random.uniform(4.0, 6.0) # 间隔4-6秒出生一个
        scenario['agents'].append({
            'id': i,
            'spawn_time': last_spawn,
            'pos': [CONFIG['SPAWN_REGION'][0] + random.uniform(0, CONFIG['SPAWN_REGION'][2]),
                    CONFIG['SPAWN_REGION'][1] + random.uniform(0, CONFIG['SPAWN_REGION'][3])],
            'dest_floor': random.choice([f for f in range(1, CONFIG['TOTAL_FLOORS']+1) if f != CONFIG['CURRENT_FLOOR']])
        })
    
    # 2. 对三种策略运行仿真 using same scenario for all strategies
    round_stats = {}
    for strat in STRATEGIES:
        # Reset random seed before each strategy to ensure same agent generation order
        random.seed(round_seed)
        np.random.seed(round_seed)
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