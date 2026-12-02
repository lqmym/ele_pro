import pandas as pd
import numpy as np
import math
import itertools

# ==============================================================================
# 1. 用户配置区 - 您需要根据您的问卷来填写这里
# ==============================================================================

# --- A. 描述您问卷中的每个场景 ---
# 为您PDF中的每一个问题（每一页）创建一个条目。
# "occupied_pos" 是关键，需要您根据图片准确填写。
# occupied_pos: 这是最重要的，请根据图片准确填写乘客的位置编号。
# options: 填写这道题提供了哪些空位选项。
# door_coord, button_coord: 坐标。
# floor_diff: 楼层差。
"""
# # 3x3宫格坐标
# nine_grid_coords_3x3 = {
#     1: (0, 0), 2: (1, 0), 3: (2, 0), 
#     4: (0, 1), 5: (1, 1), 6: (2, 1),
#     7: (0, 2), 8: (1, 2), 9: (2, 2),
# }
# 'door_coord': (1, -0.5), # 门在位置2前方
# 'button_coord': (2, -0.5), # 按钮在3前方

# # 3x2宫格坐标
# six_grid_coords_3x2 = {
#     1: (0, 0), 2: (1, 0), 3: (2, 0), 
#     4: (0, 1), 5: (1, 1), 6: (2, 1),
# }
# 'door_coord': (1, -0.5), # 门在位置2前方
# 'button_coord': (2, -0.5), # 按钮在3前方

# # 2x3宫格坐标
# six_grid_coords_2x3 = {
#     1: (0, 0), 2: (1, 0), 
#     3: (0, 1), 4: (1, 1), 
#     5: (0, 2), 6: (1, 2),
# }
# 'door_coord': (0.5, -0.5), # 门在位置1和2前方
# 'button_coord': (1, -0.5), # 按钮在2前方

# # 2x2宫格坐标
# eight_grid_coords_2x2 = {
#     1: (0, 0), 2: (1, 0), 
#     3: (0, 1), 4: (1, 1),
# }
# 'door_coord': (0.5, -0.5), # 门在位置1和2前方
# 'button_coord': (1, -0.5), # 按钮在2前方
"""

SCENARIOS = {
    'Q1': {
        'description': '2x2电梯, 1人在位置2, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [2],
        'options': [1, 3, 4],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q2': { 
        'description': '2x2电梯, 无乘客, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [],
        'options': [1, 2, 3, 4],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q3': { 
        'description': '2x2电梯, 1人在位置3, 1人在位置4, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [3, 4],
        'options': [1, 2],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q4': {
        'description': '2x3电梯, 无乘客, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [],
        'options': [1, 2, 3, 4, 5, 6],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q5': {
        'description': '2x3电梯, 1人在位置2, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [2],
        'options': [1, 3, 4, 5, 6],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q6': { 
        'description': '3x2电梯, 1人在位置3, 按钮在3',
        'rows': 2, 'cols': 3,           
        'occupied_pos': [3],
        'options': [1, 2, 4, 5, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q7': { 
        'description': '3x2电梯, 无乘客, 按钮在3',
        'rows': 2, 'cols': 3,           
        'occupied_pos': [],
        'options': [1, 2, 3, 4, 5, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q8': { 
        'description': '3x2电梯, 1人在位置2, 1人在位置3, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [2, 3],
        'options': [1, 4, 5, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q9': { 
        'description': '3x3电梯, 无乘客, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [],
        'options': [1, 2, 3, 4, 5, 6, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q10': { 
        'description': '3x3电梯, 1人在位置5, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [5],
        'options': [1, 2, 3, 4, 6, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q11': {
        'description': '2x3电梯, 1人在位置4, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [4],
        'options': [1, 2, 3, 5, 6],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q12': { 
        'description': '3x2电梯, 1人在位置5, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [5],
        'options': [1, 2, 3, 4, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q13': { 
        'description': '3x3电梯, 1人在位置6, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [6],
        'options': [1, 2, 3, 4, 5, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q14': { 
        'description': '3x3电梯, 1人在位置9, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [9],
        'options': [1, 2, 3, 4, 5, 6, 7, 8],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q15': { 
        'description': '3x2电梯, 1人在位置1, 1人在位置3, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [1, 3],
        'options': [2, 4, 5, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q16': { 
        'description': '2x2电梯, 1人在位置1, 1人在位置4, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [1, 4],
        'options': [2, 3],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q17': {
        'description': '2x3电梯, 1人在位置1, 1人在位置5, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [1, 5],
        'options': [2, 3, 4, 6],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q18': { 
        'description': '2x2电梯, 1人在位置2, 1人在位置3, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [2, 3],
        'options': [1, 4],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q19': { 
        'description': '2x2电梯, 1人在位置2, 1人在位置4, 按钮在2',
        'rows': 2, 'cols': 2,
        'occupied_pos': [2, 4],
        'options': [1, 3],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q20': {
        'description': '2x3电梯, 1人在位置2, 1人在位置5, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [2, 5],
        'options': [1, 3, 4, 6],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q21': { 
        'description': '3x3电梯, 1人在位置3, 1人在位置4, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [3, 4],
        'options': [1, 2, 5, 6, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q22': { 
        'description': '3x2电梯, 1人在位置3, 1人在位置5, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [3, 5],
        'options': [1, 2, 4, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q23': { 
        'description': '3x2电梯, 1人在位置4, 1人在位置6, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [4, 6],
        'options': [1, 2, 3, 5],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q24': { 
        'description': '3x3电梯, 1人在位置1, 1人在位置3, 1人在位置4, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [1, 3, 4],
        'options': [2, 5, 6, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q25': { 
        'description': '3x2电梯, 1人在位置1, 1人在位置3, 1人在位置6, 按钮在3',
        'rows': 2, 'cols': 3,
        'occupied_pos': [1, 3, 6],
        'options': [2, 4, 5],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q26': { 
        'description': '3x3电梯, 1人在位置1, 1人在位置3, 1人在位置8, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [1, 3, 8],
        'options': [2, 4, 5, 6, 7, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q27': { 
        'description': '3x3电梯, 1人在位置1, 1人在位置6, 1人在位置7, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [1, 6, 7],
        'options': [2, 3, 4, 5, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q28': { 
        'description': '3x3电梯, 1人在位置2, 1人在位置3, 1人在位置8, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [2, 3, 8],
        'options': [1, 4, 5, 6, 7, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q29': { 
        'description': '3x2电梯, 1人在位置2, 1人在位置4, 1人在位置5, 按钮在3',
        'rows': 2, 'cols': 3, # 假设这是3
        'occupied_pos': [2, 4, 5],
        'options': [1, 3, 6],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q30': {
        'description': '2x3电梯, 1人在位置2, 1人在位置5, 1人在位置6, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [2, 5, 6],
        'options': [1, 3, 4],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q31': { 
        'description': '3x3电梯, 1人在位置2, 1人在位置6, 1人在位置8, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [2, 6, 8],
        'options': [1, 3, 4, 5, 7, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q32': { 
        'description': '3x3电梯, 1人在位置2, 1人在位置8, 1人在位置9, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [2, 8, 9],
        'options': [1, 3, 4, 5, 6, 7],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q33': { 
        'description': '3x3电梯, 1人在位置3, 1人在位置4, 1人在位置5, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [3, 4, 5],
        'options': [1, 2, 6, 7, 8, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q34': {
        'description': '2x3电梯, 1人在位置3, 1人在位置4, 1人在位置6, 按钮在2',
        'rows': 3, 'cols': 2,
        'occupied_pos': [3, 4, 6],
        'options': [1, 2, 5],
        'door_coord': (0.5, -0.5), # 门在位置1和2前方
        'button_coord': (1, -0.5), # 按钮在2前方
        'floor_diff': 10, # 假设长行程
    },
    'Q35': { 
        'description': '3x3电梯, 1人在位置3, 1人在位置4, 1人在位置8, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [3, 4, 8],
        'options': [1, 2, 5, 6, 7, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q36': { 
        'description': '3x3电梯, 1人在位置5, 1人在位置6, 1人在位置9, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [5, 6, 9],
        'options': [1, 2, 3, 4, 7, 8],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q37': { 
        'description': '3x3电梯, 1人在位置5, 1人在位置7, 1人在位置9, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [5, 7, 9],
        'options': [1, 2, 3, 4, 6, 8],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
    'Q38': { 
        'description': '3x3电梯, 1人在位置6, 1人在位置7, 1人在位置8, 按钮在3',
        'rows': 3, 'cols': 3, # 假设这是3
        'occupied_pos': [6, 7, 8],
        'options': [1, 2, 3, 4, 5, 9],
        'door_coord': (1, -0.5), # 门在位置2前方
        'button_coord': (2, -0.5), # 按钮在3前方
        'floor_diff': 10, # 假设长行程
    },
}

# --- B. 从您的PDF中手动录入投票结果 ---
# 将您PDF中每个问题的投票小计填入这里。
# 这是最准确、最可靠的方式。
VOTE_RESULTS = {
    'Q1': {1: 10, 2: 0, 3: 27, 4: 6},
    'Q2': {1: 2, 2: 24, 3: 8, 4: 9},
    'Q3': {1: 15, 2: 28, 3: 0, 4: 0}, 
    'Q4': {1: 1, 2: 21, 3: 6, 4: 2, 5: 6, 6: 7},
    'Q5': {1: 3, 2: 0, 3: 14, 4: 3, 5: 18, 6: 5},
    'Q6': {1: 8, 2: 3, 3: 0, 4: 23, 5: 6, 6: 3},
    'Q7': {1: 3, 2: 2, 3: 19, 4: 10, 5: 3, 6: 6},
    'Q8': {1: 5, 2: 0, 3: 0, 4: 30, 5: 2, 6: 6},
    'Q9': {1: 0, 2: 1, 3: 19, 4: 8, 5: 2, 6: 2, 7: 4, 8: 1, 9: 6},
    'Q10': {1: 5, 2: 1, 3: 19, 4: 6, 5: 0, 6: 1, 7: 3, 8: 0, 9: 8},
    'Q11': {1: 9, 2: 18, 3: 2, 4: 0, 5: 14, 6: 0},
    'Q12': {1: 4, 2: 0, 3: 27, 4: 6, 5: 0, 6: 6},
    'Q13': {1: 4, 2: 5, 3: 13, 4: 5, 5: 1, 6: 0, 7: 14, 8: 0, 9: 1},
    'Q14': {1: 6, 2: 1, 3: 20, 4: 6, 5: 1, 6: 1, 7: 7, 8: 0, 9: 0},
    'Q15': {1: 0, 2: 1, 3: 0, 4: 5, 5: 28, 6: 9},
    'Q16': {1: 0, 2: 30, 3: 13, 4: 0},
    'Q17': {1: 0, 2: 17, 3: 5, 4: 11, 5: 0, 6: 10},
    'Q18': {1: 31, 2: 0, 3: 0, 4: 12},
    'Q19': {1: 20, 2: 0, 3: 23, 4: 0},
    'Q20': {1: 18, 2: 0, 3: 15, 4: 4, 5: 0, 6: 6},
    'Q21': {1: 9, 2: 5, 3: 0, 4: 0, 5: 3, 6: 4, 7: 2, 8: 7, 9: 13},
    'Q22': {1: 29, 2: 3, 3: 0, 4: 5, 5: 0, 6: 6},
    'Q23': {1: 2, 2: 12, 3: 25, 4: 0, 5: 4, 6: 0},
    'Q24': {1: 0, 2: 3, 3: 0, 4: 0, 5: 5, 6: 4, 7: 4, 8: 4, 9: 23},
    'Q25': {1: 0, 2: 9, 3: 0, 4: 24, 5: 10, 6: 0},
    'Q26': {1: 0, 2: 7, 3: 0, 4: 5, 5: 9, 6: 14, 7: 0, 8: 0, 9: 8},
    'Q27': {1: 0, 2: 4, 3: 24, 4: 4, 5: 3, 6: 0, 7: 0, 8: 5, 9: 3},
    'Q28': {1: 6, 2: 0, 3: 0, 4: 12, 5: 0, 6: 3, 7: 20, 8: 0, 9: 2},
    'Q29': {1: 1, 2: 0, 3: 23, 4: 0, 5: 0, 6: 19},
    'Q30': {1: 15, 2: 0, 3: 21, 4: 7, 5: 0, 6: 0},
    'Q31': {1: 3, 2: 0, 3: 10, 4: 11, 5: 4, 6: 0, 7: 13, 8: 0, 9: 1},
    'Q32': {1: 1, 2: 0, 3: 14, 4: 13, 5: 4, 6: 2, 7: 9, 8: 0, 9: 0},
    'Q33': {1: 14, 2: 7, 3: 0, 4: 0, 5: 0, 6: 4, 7: 1, 8: 2, 9: 15},
    'Q34': {1: 6, 2: 35, 3: 0, 4: 0, 5: 2, 6: 0},
    'Q35': {1: 10, 2: 9, 3: 0, 4: 0, 5: 3, 6: 8, 7: 2, 8: 0, 9: 11},
    'Q36': {1: 10, 2: 3, 3: 16, 4: 3, 5: 0, 6: 0, 7: 10, 8: 1, 9: 0},
    'Q37': {1: 7, 2: 0, 3: 23, 4: 4, 5: 0, 6: 8, 7: 0, 8: 1, 9: 0},
    'Q38': {1: 12, 2: 2, 3: 17, 4: 6, 5: 5, 6: 0, 7: 0, 8: 0, 9: 1},
}

# 定义最终生成的数据集文件名
OUTPUT_DATASET_CSV = 'training_dataset_new_high_1102.csv'


# ==============================================================================
# 2. 核心功能函数区 - 您通常不需要修改这里
# (这些函数与我们之前讨论的完全一致) 
# ==============================================================================
def get_elevator_config(rows, cols):
    """根据电梯尺寸，动态生成配置信息，完全遵循您定义的规则。"""
    config = {'rows': rows, 'cols': cols, 'coords': {}}
    for i in range(rows):
        for j in range(cols):
            config['coords'][i * cols + j + 1] = (j, i)
    config['door_coord'] = ((cols - 1) / 2, -0.5)
    config['button_coord'] = (cols - 1, -0.5)
    return config

def euclidean_distance(coord1, coord2):
    # 计算二维空间中两点的欧氏距离
    return math.sqrt((coord1[0] - coord2[0])**2 + (coord1[1] - coord2[1])**2)

def classify_layout(context, num_passengers, occupied_coords, door_coord, min_inter_dist, center_occupied):
    """
    根据乘客数量、分布特征和空间位置关系，对电梯内的乘客布局进行分类。
    该函数通过一系列规则判断，将不同的乘客分布模式归类为预定义的布局类型，
    用于电梯空间利用效率和乘客行为分析。

    参数:
        context (dict): 当前场景的上下文信息，包括电梯配置和环境特征
        num_passengers (int): 电梯内的乘客数量
        occupied_coords (list): 已被乘客占据位置的坐标列表，每个坐标为(x, y)元组
        door_coord (tuple): 电梯门的坐标，格式为(x, y)
        min_inter_dist (float): 乘客之间的最小距离
        center_occupied (int): 电梯中心位置是否被占据，0表示未被占据，1表示被占据

    返回:
        str: 布局类型的字符串标识，可能的取值包括：
            - 'Empty': 空电梯（无乘客） 类别1
            - 'Lone Passenger': 单乘客（仅一名乘客） 类别5
            - 'Door Guardian': 守门模式（乘客集中在电梯门附近） 类别4
            - 'Compact Mode': 紧凑模式（乘客之间距离较近） 类别3
            - 'Central Controller': 中央控制模式（中心位置被乘客占据） 类别0
            - 'Extreme Dispersion': 极度分散模式（乘客分布较为分散） 类别2
    """
    # 空电梯场景：无乘客  类别1
    if num_passengers == 0:
        # return 'Empty'
        return 1

    # 单乘客场景：仅有一名乘客  类别5
    if num_passengers == 1:
        # return 'Lone Passenger'
        return 5

    # 中央控制模式：电梯中心位置被乘客占据   类别0
    if center_occupied:
        # return 'Central Controller'
        return 0
    
    if context['rows'] > 2:
        # 计算所有乘客到电梯门的距离
        dists_to_door = [euclidean_distance(c, door_coord) for c in occupied_coords]
        # 守门模式：乘客平均到电梯门的距离小于1.5个单位  类别4
        if np.mean(dists_to_door) < 1.5:
            # return 'Door Guardian'
            return 4

    # 紧凑模式：乘客之间的最小距离小于1.5个单位（表示乘客较为密集）  类别3
    if min_inter_dist < 1.5:
        # return 'Compact Mode'
        return 3

    # 极度分散模式：不符合上述任何模式的情况，乘客分布较为分散  类别2
    # return 'Extreme Dispersion'
    return 2


def is_wall(pos, rows, cols):
    rows, cols = int(rows), int(cols)
    pos = int(pos)
    config = get_elevator_config(rows, cols)
    # 注意: get_elevator_config 返回的是包含 'coords' 字典的 config
    coords = config.get('coords', {})
    # 如果位置编号不在 coords 中，返回 0.0（非墙面）
    if pos not in coords:
        # 可启用下面的调试打印来定位为何某些 pos 未被包含
        print(f"[is_wall] pos {pos} 不在 coords 中 (rows={rows}, cols={cols})")
        return 0.0
    x, y = coords[pos]
    is_corner_flag = (x == 0 or x == cols - 1) and (y == 0 or y == rows - 1)
    on_wall_flag = (x == 0 or x == cols - 1 or y == 0 or y == rows - 1)
    if on_wall_flag and not is_corner_flag:
        print("Wall position detected:", pos, "at", (x, y), "in", (rows, cols), "is_wall:", 1.0)
    else:
        print("Non-wall position:", pos, "at", (x, y), "in", (rows, cols), "is_wall:", 0.0)
  
    return 1.0 if on_wall_flag and not is_corner_flag else 0.0

def calculate_features_for_option(option_pos, context):
    """
    为电梯内的单个空位选项，根据其所处的情境，动态计算完整的特征向量。
    该函数是电梯乘客站位选择预测模型的核心组件，负责将空位位置和电梯环境信息转换为
    可用于机器学习的结构化特征数据。
    
    参数:
        option_pos (int): 待评估的空位位置编号（从1开始）
        context (dict): 包含当前电梯情境信息的字典，包括：
            - 'rows': 电梯行数
            - 'cols': 电梯列数
            - 'occupied_pos': 已被占据的位置编号列表
            - 'id': 场景标识符（如问卷问题编号）
            - 'floor_diff': 楼层差（目标楼层 - 当前楼层）
    
    返回:
        dict: 包含该空位选项所有特征的字典，可用于后续的模型训练或预测
    """
    # 1. 动态获取当前场景的环境配置
    # 调用get_elevator_config函数获取电梯的基本配置信息，包括坐标映射和关键点位置
    config = get_elevator_config(context['rows'], context['cols'])
    coord_map = config['coords']  # 位置编号到坐标的映射字典
    door_coord = config['door_coord']  # 电梯门的坐标
    button_coord = config['button_coord']  # 电梯按钮的坐标
    
    # 计算当前空位是否为按钮位置
    if option_pos == context['rows']:
        is_button_pos = 1
    else:
        is_button_pos = 0
    # # 计算当前空位是否为位置1（通常靠近电梯门）
    # if option_pos == 1:
    #     is_corner_1 = 1
    # else:
    #     is_corner_1 = 0

    # 从情境中提取关键信息
    rows, cols = context['rows'], context['cols']  # 电梯尺寸
    occupied_pos = context['occupied_pos']  # 已被占据的位置列表
    
    # 获取当前评估空位的坐标和已占用位置的坐标列表
    option_coord = coord_map[option_pos]  # 当前空位的坐标
    occupied_coords = [coord_map[p] for p in occupied_pos]  # 所有已被占据位置的坐标列表
    num_passengers = len(occupied_pos)  # 电梯内的乘客数量
    
    # 动态计算电梯的关键位置（角落和中心点）
    total_positions = rows * cols  # 电梯内的总位置数
    corner_positions = {1, cols, (rows - 1) * cols + 1, total_positions}  # 四个角落的位置编号
    # corner_positions = {(rows - 1) * cols + 1, total_positions}  # 两个角落的位置编号
    # 计算电梯中心点位置（仅当行数和列数都为奇数时才有中心点）
    center_pos = (rows // 2) * cols + (cols // 2) + 1 if rows % 2 != 0 and cols % 2 != 0 else -1
    
    # 2. 计算所有特征
    # 计算已存在乘客之间的距离特征
    inter_dists = [euclidean_distance(p1, p2) for p1, p2 in itertools.combinations(occupied_coords, 2)] if num_passengers > 1 else [99]
    min_inter_dist = np.min(inter_dists)  # 已存在乘客之间的最小距离
    # 判断电梯中心点是否被占据
    center_occupied = 1 if center_pos != -1 and center_pos in occupied_pos else 0
    
    # 调用classify_layout函数获取当前乘客布局的类别
    layout_category = classify_layout(context, num_passengers, occupied_coords, door_coord, min_inter_dist, center_occupied)
    # 获取楼层差信息
    floor_difference = context['floor_diff']
    # 计算当前空位到电梯门和按钮的距离
    dist_to_door = euclidean_distance(option_coord, door_coord)
    dist_to_button = euclidean_distance(option_coord, button_coord)
    
    # 计算当前空位到已有乘客的距离特征
    if occupied_coords:  # 如果有乘客在电梯内
        dists_to_occupied = [euclidean_distance(option_coord, occ) for occ in occupied_coords]  # 空位到每个已有乘客的距离
        min_dist_to_occupied = min(dists_to_occupied)  # 空位到最近乘客的距离
        avg_dist_to_occupied = np.mean(dists_to_occupied)  # 空位到所有乘客的平均距离
    else:  # 如果电梯内没有乘客
        min_dist_to_occupied = rows + cols  # 设置默认的最大距离（电梯对角线长度）
        avg_dist_to_occupied = rows + cols  # 设置默认的最大距离
        
    # 判断当前空位是否为角落位置
    is_corner = int(option_pos in corner_positions)
    # 计算从门到按钮再到空位的总路径长度（模拟用户的行动路径）
    path_length_from_door = euclidean_distance(door_coord, button_coord) + euclidean_distance(button_coord, option_coord)
    # 计算从按钮到空位的距离
    dist_from_button = euclidean_distance(button_coord, option_coord)

    is_w = is_wall(option_pos, rows, cols)

    # 假设context是包含'id'的字典，例如：context = {'id': 'Q21'}
    id_str = context['id']

    # 切片提取前缀（第一个字符'Q'）和数字部分（从索引1开始的子串）
    prefix = id_str[0]  # 固定为'Q'
    num_str = id_str[1:]  # 提取数字部分（如'21'）

    # 转换数字并计算新值
    try:
        num = int(num_str)
        new_num = num + 38
        result_id = f"{prefix}{new_num}"  # 拼接新的scenario_id（如'Q59'）
    except ValueError:
    # 若数字部分转换失败（按需求处理，这里默认保留原id）
        result_id = id_str
    return {
        # --- 标识符与宏观情境特征 ---
        
        'scenario_id': result_id,
        # 注释: 这是一个标识符，用于追踪该数据点来源于哪个问卷问题（例如 'Q2'）。
        # 详细解释: 这不是给模型学习的特征，但它在数据分析和调试阶段至关重要，
        # 让我们能将模型的预测结果与具体的问卷场景关联起来。
        
        'option_pos': option_pos,
        # 注释: 这是一个标识符，代表当前正在被评估的空位的位置编号。
        # 详细解释: 同样，这主要用于数据追踪，让我们知道这一行数据具体是在描述哪个空位选项。
        
        'layout_category': layout_category,
        # 注释: 描述当前整体乘客布局的宏观类别（例如 '门口聚集型', '极限分散型'）。
        # 详细解释: 这是给模型的一个“上帝视角”或“大局观”。它告诉模型，
        # 当前这个空位是处在一个什么样的社交氛围下。
        # 为什么它很重要: 一个空位的吸引力，会根据整体格局而改变。例如，在“门口聚集型”
        # 布局下，离门近可能不再是优点。这个特征让模型可以学习到这种复杂的、依赖于情境的规则。

        'floor_difference': floor_difference,
        # 注释: 描述用户个人行程的长短（目标楼层 - 当前楼层）。
        # 详细解释: 这个特征直接量化了用户的核心“任务需求”。
        # 为什么它很重要: 这是“舒适”与“便捷”两大决策驱动因素的调节器。
        # 楼层差大，模型会学到“舒适性”（如个人空间）的权重更高；
        # 楼层差小，模型会学到“便捷性”（如靠近门口）的权重更高。

        # --- 核心空间特征 ---
        
        'dist_to_door': dist_to_door,
        # 注释: 当前空位到电梯门的直线距离。
        # 详细解释: 量化了该位置的“出口便捷性”。
        # 为什么它很重要: 这是最基本的决策因素之一。值越小，通常越有吸引力，尤其是在短行程中。

        'dist_to_button': dist_to_button,
        # 注释: 当前空位到电梯按钮的直线距离。
        # 详细解释: 量化了该位置的“操作便捷性”。
        # 为什么它很重要: 尤其在需要按按钮的情境下，离按钮近可以减少移动，是一个明确的优点。
        
        'min_dist_to_occupied': min_dist_to_occupied,
        # 注释: 当前空位到最近一个已有乘客的距离。
        # 详细解释: 这是衡量“个人空间”或“社交安全距离”的核心指标。
        # 为什么它很重要: 这可能是影响决策的最强大特征。人类有避开陌生人的本能，
        # 这个值越大，意味着该位置提供的安全感越强，吸引力也越大。

        'avg_dist_to_occupied': avg_dist_to_occupied,
        # 注释: 当前空位到所有已有乘客的平均距离。
        # 详细解释: 衡量该位置的整体“开阔感”。
        # 为什么它很重要: 它补充了min_dist。一个位置可能离最近的人不远，但如果其他人
        # 都很远，它的“平均开阔感”就不错。它描述了该位置是否被“包围”。

        'is_corner': int(is_corner),
        # 注释: 一个布尔值（1或0），表示该位置是否是角落。
        # 详细解释: 标识出空间的特殊位置。
        # 为什么它很重要: 角落提供了两面墙的“依靠”，减少了需要监控的方向，
        # 心理上会带来更强的安全感，通常在长行程中更受欢迎。

        # --- 行为与路径特征 ---
        
        'path_length_from_door': path_length_from_door,
        # 注释: 模拟用户从进门、按按钮、到最终站位的总移动路径长度。
        # 详细解释: 计算公式为 dist(门 -> 按钮) + dist(按钮 -> 空位)。
        # 为什么它很重要: 这个特征比单独的距离特征更智能，它模拟了用户的“任务流程”。
        # 人们倾向于选择能让整个流程总移动距离最短的位置，这是一种“最小努力原则”的体现。

        'dist_from_button': dist_from_button,
        # 注释: 用户按完按钮后，从按钮到该空位的距离。
        # 详细解释: 这是总路径的第二部分。
        # 为什么它很重要: 它量化了用户完成主要任务（按按钮）后，需要“安顿下来”的成本。
        # 有时一个位置离门远，但离按钮非常近，这个特征就能捕捉到这种“操作后便捷性”的优点。


        # --- 电梯与位置基本属性 ---
        'rows': rows,
        'cols': cols,
        'is_button_pos': is_button_pos,
        # 'is_corner_1': is_corner_1,
        'occupied_pos': context['occupied_pos'], 
        'is_wall': is_w,
    }

# ==============================================================================
# 3. 主执行逻辑
# ==============================================================================
if __name__ == "__main__":
    training_data = []
    total_votes = 43  # 假设每个问题都有43票

    print("开始根据配置处理每个问卷场景...")
    for scenario_id, context in SCENARIOS.items():
        context['id'] = scenario_id # 将ID也加入context
        
        print(f"  - 正在处理场景 '{scenario_id}': {context['description']}")
        
        # 从VOTE_RESULTS中获取该场景的投票结果
        votes = VOTE_RESULTS.get(scenario_id, {})
        if not votes:
            print(f"    警告: 在VOTE_RESULTS中找不到 '{scenario_id}' 的投票数据，将跳过。")
            continue
            
        # 为该问题的每一个可选项，构建一行训练数据
        for option_pos in context['options']:
            features = calculate_features_for_option(option_pos, context)
            
            # 使用 .get(option_pos, 0) 来安全地处理得票为0的选项
            popularity_score = votes.get(option_pos, 0)
            features['popularity_score'] = popularity_score / total_votes  # 归一化得分
            
            training_data.append(features)

    # 转换为Pandas DataFrame
    final_dataset = pd.DataFrame(training_data)
    
    # 将类别特征转换为数值编码 (One-Hot Encoding)
    # final_dataset = pd.get_dummies(final_dataset, columns=['layout_category'], prefix='category')

    # 保存最终的数据集
    final_dataset.to_csv(OUTPUT_DATASET_CSV, index=False)
    
    print("\n处理完成！")
    print(f"成功生成训练数据集，已保存到: {OUTPUT_DATASET_CSV}")
    print(f"总共生成了 {len(final_dataset)} 条训练样本。")
    print("\n数据集预览:")
    print(final_dataset.head())
