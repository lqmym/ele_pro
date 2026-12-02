import numpy as np
import pandas as pd
import itertools
import math

# ==========================================================
# --- 1. 核心升级区：基于您定义的坐标和规则 ---
# ==========================================================

def get_elevator_config(rows, cols):
    """
    根据电梯尺寸，动态生成配置信息，包括坐标映射和关键点位置。
    完全遵循您定义的规则。
    """
    config = {
        'rows': rows,
        'cols': cols,
        'positions': list(range(1, rows * cols + 1)),
        'coords': {}
    }
    
    # 生成坐标映射 (从1开始的位置编号)
    for i in range(rows):
        for j in range(cols):
            pos_number = i * cols + j + 1
            config['coords'][pos_number] = (j, i) # (x, y)
            
    # 根据您的规则动态计算门和按钮的坐标
    # a x b -> cols x rows
    config['door_coord'] = ((cols - 1) / 2, -0.5)
    config['button_coord'] = (cols - 1, -0.5) # x坐标是 a-1, 即 cols-1
    
    return config

def euclidean_distance(coord1, coord2):
    # 计算两点间的欧氏距离
    return math.sqrt((coord1[0] - coord2[0])**2 + (coord1[1] - coord2[1])**2)

def calculate_passenger_layout_features(layout, rows, cols):
    """
    为任何尺寸的电梯布局动态计算特征。
    此函数现在完全依赖于 get_elevator_config 生成的动态配置。
    """
    # 1. 获取当前场景的动态配置
    config = get_elevator_config(rows, cols)
    coord_map = config['coords']
    door_coord = config['door_coord']
    button_coord = config['button_coord']
    
    num_passengers = len(layout)
    
    # 2. 动态计算关键位置 (基于1-based编号)
    total_positions = rows * cols
    corner_positions = {1, cols, (rows - 1) * cols + 1, total_positions}
    center_pos = (rows // 2) * cols + (cols // 2) + 1 if rows % 2 != 0 and cols % 2 != 0 else -1

    if num_passengers == 0:
        return {'num_passengers': 0, 'avg_inter_dist': 0, 'max_inter_dist': 0, 'min_inter_dist':0, 'avg_dist_to_door': 99, 'min_dist_to_door': 99, 'avg_dist_to_button': 99, 'min_dist_to_button': 99, 'centroid_dist_to_center': 99, 'corners_occupied': 0, 'center_occupied': 0}
        
    coords = [coord_map[p] for p in layout]
    
    # 3. 计算所有特征 (逻辑与之前一致，但现在基于动态配置)
    inter_dists = [euclidean_distance(p1, p2) for p1, p2 in itertools.combinations(coords, 2)] if num_passengers > 1 else [0]
    avg_inter_dist = np.mean(inter_dists)
    max_inter_dist = np.max(inter_dists)
    min_inter_dist = np.min(inter_dists) if num_passengers > 1 else 0
    
    dists_to_door = [euclidean_distance(c, door_coord) for c in coords]
    dists_to_button = [euclidean_distance(c, button_coord) for c in coords]
    avg_dist_to_door = np.mean(dists_to_door)
    min_dist_to_door = np.min(dists_to_door)
    avg_dist_to_button = np.mean(dists_to_button)
    min_dist_to_button = np.min(dists_to_button)
    
    centroid_x = np.mean([c[0] for c in coords])
    centroid_y = np.mean([c[1] for c in coords])
    geometric_center_coord = ((cols - 1) / 2, (rows - 1) / 2)
    centroid_dist_to_center = euclidean_distance((centroid_x, centroid_y), geometric_center_coord)
    
    corners_occupied = sum(1 for pos in layout if pos in corner_positions)
    center_occupied = 1 if center_pos != -1 and center_pos in layout else 0
    
    return {
        'num_passengers': num_passengers, 'avg_inter_dist': avg_inter_dist, 'max_inter_dist': max_inter_dist,
        'min_inter_dist': min_inter_dist, 'avg_dist_to_door': avg_dist_to_door, 'min_dist_to_door': min_dist_to_door,
        'avg_dist_to_button': avg_dist_to_button, 'min_dist_to_button': min_dist_to_button,
        'centroid_dist_to_center': centroid_dist_to_center, 'corners_occupied': corners_occupied,
        'center_occupied': center_occupied
    }

# (通用分类器函数保持不变，因为它基于行为学特征)
def classify_layout(num_passengers, occupied_coords, door_coord, min_inter_dist, center_occupied):
    if num_passengers == 0: return 'Empty'
    if num_passengers == 1: return 'Lone Passenger'
    dists_to_door = [euclidean_distance(c, door_coord) for c in occupied_coords]
    if np.mean(dists_to_door) < 1.5: return 'Door Guardian'
    if min_inter_dist < 1.5: return 'Compact Mode'
    if center_occupied: return 'Central Controller'
    return 'Extreme Dispersion'


# ==========================================================
# --- 2. 示例：如何使用新的通用函数 ---
# ==========================================================

print("--- 场景1: 3x3 电梯 ---")
layout_3x3 = [1, 5, 9] # 对角线
features_3x3 = calculate_passenger_layout_features(layout_3x3, rows=3, cols=3)
print(pd.Series(features_3x3))

print("\n--- 场景2: 2x3 电梯 ---")
layout_2x3 = [1, 6] # 对角线
features_2x3 = calculate_passenger_layout_features(layout_2x3, rows=2, cols=3)
print(pd.Series(features_2x3))

print("\n--- 场景3: 3x2 电梯 ---")
layout_3x2 = [1, 6] # 对角线
features_3x2 = calculate_passenger_layout_features(layout_3x2, rows=3, cols=2)
print(pd.Series(features_3x2))

print("\n--- 场景4: 2x2 电梯 ---")
layout_2x2 = [1, 4] # 对角线
features_2x2 = calculate_passenger_layout_features(layout_2x2, rows=2, cols=2)
print(pd.Series(features_2x2))