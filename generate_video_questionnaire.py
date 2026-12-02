#!/usr/bin/env python3
"""Build an offline video questionnaire and editable Chinese Word forms.

Standalone stimulus generation. Does not run old experiment drivers, refit
policies, alter published outcomes, or manufacture participant responses.
Examples are declared before model scoring. Static 2D geometry is hypothetical.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import heapq
import itertools
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import zipfile

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "iros_validation_followup_v1/dependencies"))

import joblib
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


@dataclass(frozen=True)
class Parameters:
    cabin_width_m: float = 3.0
    cabin_depth_m: float = 3.0
    candidate_pitch_m: float = 1.0
    robot_width_m: float = 0.9
    robot_length_m: float = 0.9
    human_radius_m: float = 0.20
    clearance_m: float = 0.03
    door_clear_width_m: float = 1.10
    cabin_button_x_m: float = 2.6
    cabin_button_y_m: float = 0.0
    training_grid_scale_m: float = 0.8
    personal_space_m: float = 1.2
    queue_capacity_anchor: int = 9
    queue_door_pitch_m: float = 3.0226
    queue_person_pitch_m: float = 0.8
    robot_speed_m_s: float = 0.9
    human_speed_m_s: float = 1.0
    planning_step_m: float = 0.05
    observation_duration_s: float = 2.0
    flow_start_s: float = 8.0
    duration_s: float = 16.0
    fps: int = 15


PARAM = Parameters()
P_FEATURES = ["button_distance_grid", "max_button_distance_grid",
              "nearest_person_distance_grid", "passenger_count",
              "nearest_corner_distance_grid", "max_corner_distance_grid",
              "lateral_distance_to_centerline_grid"]
Q_FEATURES = ["current_floor", "target_floor", "door_distance_m",
              "visible_queue_count", "elevator_floor", "elevator_direction"]
Q_MODEL = ROOT / "unified_framework_rerun60_v1/queue_models/repeat_00.joblib"
P_MODEL = ROOT / "station_button_euclidean_results_v1/model_folds/repeat_00_fold_0.joblib"
P_WEIGHT = ROOT / "station_button_euclidean_results_v1/formula_folds/repeat_00_fold_0.json"

# These eight conditions are fixed before loading models. No result-dependent
# rejection or search is performed. The two matched static P scenes are mirror
# controls; they are not claimed to be eight independent random building samples.
SCENES = [
    dict(id="Q01", stage="Q", title="大厅候梯", current_floor=6, target_floor=10,
         floors=[2, 5, 9], directions=[1, 1, -1], counts=[1, 4, 2]),
    dict(id="Q02", stage="Q", title="大厅候梯", current_floor=6, target_floor=2,
         floors=[7, 10, 4], directions=[-1, -1, 1], counts=[4, 1, 2]),
    dict(id="Q03", stage="Q", title="大厅候梯", current_floor=3, target_floor=9,
         floors=[2, 7, 1], directions=[1, -1, 1], counts=[3, 1, 3]),
    dict(id="Q04", stage="Q", title="大厅候梯", current_floor=10, target_floor=4,
         floors=[6, 11, 9], directions=[1, -1, -1], counts=[1, 3, 2]),
    dict(id="P01", stage="P", title="轿厢站位", occupied=[3], flow=False),
    dict(id="P02", stage="P", title="轿厢站位", occupied=[1], flow=False),
    dict(id="P03", stage="P", title="轿厢站位", occupied=[9, 4], flow=True,
         flow_goal=[1.5, 2.65]),
    dict(id="P04", stage="P", title="轿厢站位", occupied=[3, 8, 4], flow=True,
         flow_goal=[1.5, 1.5]),
]
PRACTICE = [
    dict(id="Q00", stage="Q", title="大厅练习", current_floor=6, target_floor=11,
         floors=[4, 8, 10], directions=[1, -1, -1], counts=[2, 1, 2], practice_choice=1),
    dict(id="P00", stage="P", title="站位练习", occupied=[9], flow=False, practice_choice=4),
]
BY_ID = {scene["id"]: scene for scene in SCENES + PRACTICE}
ITEMS = [
    dict(key="appropriateness", title="行为合适度", role="primary",
         text_q="机器人选择这处等待位置是合适的。",
         text_p="机器人选择这处站位是合适的。"),
    dict(key="anticipated_comfort", title="预期舒适度", role="secondary",
         text_q="如果我位于标记P的位置，机器人这样行动会让我感到舒适。",
         text_p="如果我位于标记P的位置，机器人这样行动会让我感到舒适。"),
    dict(key="space_preservation", title="空间保留", role="secondary",
         text_q="机器人为乘客保留了足够的通行与活动空间。",
         text_p="机器人为乘客保留了足够的通行与活动空间。"),
]
SCALE_LABEL = "1非常不同意；2不同意；3比较不同意；4中立；5比较同意；6同意；7非常同意；NA无法判断。"


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def csv_file(path, rows, fields=None):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def cabin_position(candidate):
    zero = candidate - 1
    row, col = zero // 3, 2 - zero % 3
    return (col + 0.5) * PARAM.candidate_pitch_m, (row + 0.5) * PARAM.candidate_pitch_m


def distance_to_rectangle(point, center, half_x, half_y):
    return math.hypot(max(abs(point[0] - center[0]) - half_x, 0),
                      max(abs(point[1] - center[1]) - half_y, 0))


def people_positions(scene):
    if scene["stage"] == "P":
        return [cabin_position(c) for c in scene["occupied"]]
    return [(index * PARAM.queue_door_pitch_m, 0.65 + j * PARAM.queue_person_pitch_m)
            for index, count in enumerate(scene["counts"]) for j in range(count)]


def start_position(scene):
    return ((PARAM.cabin_width_m / 2, -0.85) if scene["stage"] == "P"
            else (1.5 * PARAM.queue_door_pitch_m, 3.0))


def robot_clear(scene, point):
    x, y = point
    hx = PARAM.robot_width_m / 2 + PARAM.clearance_m
    hy = PARAM.robot_length_m / 2 + PARAM.clearance_m
    if scene["stage"] == "P":
        if x < hx - 1e-9 or x > PARAM.cabin_width_m - hx + 1e-9:
            return False
        if y < -1.0 or y + hy > PARAM.cabin_depth_m + 1e-9:
            return False
        if y - hy < 0 < y + hy:
            if abs(x - PARAM.cabin_width_m / 2) + hx > PARAM.door_clear_width_m / 2 + 1e-9:
                return False
    elif not (-1.1 <= x <= 2 * PARAM.queue_door_pitch_m + 1.1 and 0.5 <= y <= 5.5):
        return False
    return all(distance_to_rectangle(person, point, hx, hy) >= PARAM.human_radius_m - 1e-9
               for person in people_positions(scene))


def segment_clear(a, b, clear):
    count = max(1, math.ceil(math.dist(a, b) / 0.02))
    return all(clear(tuple(a[k] + (b[k] - a[k]) * i / count for k in (0, 1)))
               for i in range(count + 1))


def plan(start, goal, clear):
    step = PARAM.planning_step_m
    key = lambda p: tuple(int(round(v / step)) for v in p)
    location = lambda n: (n[0] * step, n[1] * step)
    source, target = key(start), key(goal)
    if not clear(location(source)) or not clear(location(target)):
        return None
    pending = [(math.dist(start, goal), 0.0, source)]
    costs, parents = {source: 0.0}, {}
    neighbors = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    while pending:
        _, cost, node = heapq.heappop(pending)
        if cost > costs[node] + 1e-10:
            continue
        if node == target:
            result = [location(node)]
            while node in parents:
                node = parents[node]
                result.append(location(node))
            result.reverse()
            simplified, index = [result[0]], 0
            while index < len(result) - 1:
                following = len(result) - 1
                while not segment_clear(result[index], result[following], clear):
                    following -= 1
                simplified.append(result[following])
                index = following
            return simplified
        for dx, dy in neighbors:
            nxt = node[0] + dx, node[1] + dy
            point = location(nxt)
            if not clear(point) or not segment_clear(location(node), point, clear):
                continue
            new_cost = cost + step * math.hypot(dx, dy)
            if new_cost < costs.get(nxt, math.inf) - 1e-10:
                costs[nxt], parents[nxt] = new_cost, node
                heapq.heappush(pending, (new_cost + math.dist(point, goal), new_cost, nxt))
    return None


def path_length(path):
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def along(path, distance):
    for a, b in zip(path, path[1:]):
        length = math.dist(a, b)
        if distance <= length:
            return tuple(a[k] + (b[k] - a[k]) * distance / max(length, 1e-12) for k in (0, 1))
        distance -= length
    return tuple(path[-1])


def candidate_frame(scene):
    start = start_position(scene)
    if scene["stage"] == "Q":
        distances = [math.dist(start, (c * PARAM.queue_door_pitch_m, 0)) for c in range(3)]
        desired = 1 if scene["target_floor"] > scene["current_floor"] else -1
        records, routes = [], {}
        for c in range(3):
            goal = (c * PARAM.queue_door_pitch_m,
                    0.75 if scene["counts"][c] == 0 else
                    0.65 + (scene["counts"][c] - 1) * PARAM.queue_person_pitch_m + 0.85)
            path = plan(start, goal, lambda point: robot_clear(scene, point))
            if path is None:
                raise ValueError(f"Predefined queue has unreachable tail: {scene['id']}/{c}")
            routes[c] = path
            gap = abs(scene["floors"][c] - scene["current_floor"])
            maximum_gap = max(scene["current_floor"] - 1, 12 - scene["current_floor"])
            conflict = int((scene["current_floor"] - scene["floors"][c]) * desired < 0 or
                           scene["directions"][c] not in (0, desired))
            records.append(dict(scene_id=scene["id"], candidate=c,
                current_floor=scene["current_floor"], target_floor=scene["target_floor"],
                door_distance_m=distances[c], visible_queue_count=scene["counts"][c],
                elevator_floor=scene["floors"][c], elevator_direction=scene["directions"][c],
                move_cost=distances[c] / max(distances),
                social_cost=scene["counts"][c] / (scene["counts"][c] + PARAM.queue_capacity_anchor),
                context_cost=(gap / maximum_gap + conflict) / 2,
                context_disadvantage=gap / maximum_gap, flow_conflict=conflict))
        return pd.DataFrame(records), routes
    routes = {}
    for candidate in range(1, 10):
        if candidate in scene["occupied"]:
            continue
        trajectory = plan(start, cabin_position(candidate), lambda point: robot_clear(scene, point))
        if trajectory is not None:
            routes[candidate] = trajectory
    if not routes:
        raise ValueError(f"Predefined cabin has no feasible choice: {scene['id']}")
    distances = {c: math.dist(cabin_position(c), (PARAM.cabin_button_x_m, PARAM.cabin_button_y_m))
                 for c in routes}
    corners = [cabin_position(c) for c in (1, 3, 7, 9)]
    corner_distance = {c: min(math.dist(cabin_position(c), corner) for corner in corners)
                       for c in range(1, 10)}
    corner_maximum = max(corner_distance.values())
    maximum = max(distances.values())
    rows = []
    for candidate in routes:
        x, _ = cabin_position(candidate)
        nearest = min(math.dist(cabin_position(candidate), person) for person in people_positions(scene))
        delta = corner_distance[candidate] / corner_maximum
        conflict = int((candidate - 1) % 3 == 1)
        rows.append(dict(scene_id=scene["id"], candidate=candidate,
            button_distance_grid=distances[candidate] / PARAM.training_grid_scale_m,
            max_button_distance_grid=maximum / PARAM.training_grid_scale_m,
            nearest_person_distance_grid=nearest / PARAM.training_grid_scale_m,
            passenger_count=len(scene["occupied"]),
            nearest_corner_distance_grid=corner_distance[candidate] / PARAM.training_grid_scale_m,
            max_corner_distance_grid=corner_maximum / PARAM.training_grid_scale_m,
            lateral_distance_to_centerline_grid=abs(x - PARAM.cabin_width_m / 2) / PARAM.training_grid_scale_m,
            move_cost=distances[candidate] / maximum,
            social_cost=PARAM.personal_space_m / (nearest + PARAM.personal_space_m),
            context_disadvantage=delta, flow_conflict=conflict, context_cost=(delta + conflict) / 2))
    return pd.DataFrame(rows), routes


def choose(scene, frame, policy, models, weights):
    if policy == "ours":
        costs = frame[["move_cost", "social_cost", "context_cost"]].to_numpy() @ weights[scene["stage"]]
    elif policy == "learning":
        if scene["stage"] == "Q":
            costs = -models["Q"].predict(frame[Q_FEATURES])
        else:
            costs = -models["P"].decision_function(frame[P_FEATURES].to_numpy(float))
    elif policy == "heuristic":
        costs = (frame.visible_queue_count.to_numpy() if scene["stage"] == "Q"
                 else frame.button_distance_grid.to_numpy())
    else:
        raise ValueError(policy)
    best = min(range(len(frame)), key=lambda i: (round(float(costs[i]), 10),
               float(frame.iloc[i].move_cost), int(frame.iloc[i].candidate)))
    return int(frame.iloc[best].candidate), [float(value) for value in costs]


def flow_route(scene, robot_goal):
    if not scene.get("flow"):
        return None, None
    radius = PARAM.human_radius_m + PARAM.clearance_m
    def clear(point):
        x, y = point
        if not (radius <= x <= PARAM.cabin_width_m - radius and
                -1.2 <= y <= PARAM.cabin_depth_m - radius):
            return False
        if y - radius < 0 < y + radius and abs(x - PARAM.cabin_width_m / 2) + radius > PARAM.door_clear_width_m / 2:
            return False
        if any(math.dist(point, person) < 2 * PARAM.human_radius_m + PARAM.clearance_m
               for person in people_positions(scene)):
            return False
        return distance_to_rectangle(point, robot_goal, PARAM.robot_width_m / 2,
                                     PARAM.robot_length_m / 2) >= radius
    start, desired = (1.5, -1.0), tuple(scene["flow_goal"])
    # Same rule for every policy: route to the declared goal, otherwise advance
    # to the furthest reachable point on its approach ray and wait. Do not push
    # through a robot or assign flattering reactions to a particular policy.
    for fraction in np.linspace(1, 0, 31):
        point = tuple(start[k] + fraction * (desired[k] - start[k]) for k in (0, 1))
        trajectory = plan(start, point, clear)
        if trajectory is not None:
            return trajectory, dict(requested_goal=desired, actual_goal=trajectory[-1],
                                    reached_requested_goal=math.dist(trajectory[-1], desired) < 0.04,
                                    navigation_length_m=path_length(trajectory))
    raise ValueError("Incoming pedestrian cannot even wait outside")


WIDTH, HEIGHT = 1280, 720
FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT = {size: ImageFont.truetype(FONT_PATH, size) for size in (15, 17, 18, 20, 22, 25, 28)}
BG, INK, MUTED = "#F5F7F9", "#263D49", "#687E89"
ROBOT, HUMAN, OBSERVER = "#57999B", "#D5AE80", "#5D7FA1"


def label(draw, xy, value, size=20, fill=INK, anchor=None):
    draw.text(xy, str(value), font=FONT[size], fill=fill, anchor=anchor)


def coordinate(scene, point):
    if scene["stage"] == "P":
        return round(500 + point[0] * 130), round(520 - point[1] * 130)
    return round(340 + (point[0] + 1.2) * 94), round(184 + point[1] * 80)


def observer_index(scene):
    if scene["stage"] == "P":
        return 0
    return scene["counts"][0] + scene["counts"][1] - 1


def person(draw, scene, point, observer=False):
    x, y = coordinate(scene, point)
    scale = 130 if scene["stage"] == "P" else 85
    radius = round(PARAM.human_radius_m * scale)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=HUMAN, outline="#AD875C", width=2)
    draw.ellipse((x - 6, y - 6, x + 6, y + 6), outline="#FFF6EA", width=2)
    if observer:
        bx, by = x - radius - 8, y - radius - 10
        draw.ellipse((bx - 13, by - 13, bx + 13, by + 13), fill=OBSERVER)
        label(draw, (bx, by - 1), "P", 17, "white", "mm")


def render(scene, code, robot_path, human_path, time):
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    practice = scene["id"].endswith("00")
    label(draw, (44, 23), "乘梯行为视频" + (" · 练习" if practice else ""), 28)
    label(draw, (44, 69), "俯视仿真 · 非实拍", 18, MUTED)
    label(draw, (1230, 41), f"{scene['id']}-{'练习' if practice else code}", 25, anchor="ra")
    draw.line((44, 106, 1236, 106), fill="#DAE2E7", width=1)
    label(draw, (46, 153), scene["title"], 25)
    label(draw, (46, 210), "请设想你位于标记P的位置", 18, MUTED)
    draw.rounded_rectangle((47, 278, 69, 300), 5, fill=ROBOT)
    label(draw, (83, 275), "机器人", 18)
    draw.ellipse((47, 320, 69, 342), fill=HUMAN)
    label(draw, (83, 317), "乘客", 18)
    draw.ellipse((46, 362, 70, 386), fill=OBSERVER)
    label(draw, (58, 373), "P", 17, "white", "mm")
    label(draw, (83, 359), "你的假想位置", 18)
    if scene["stage"] == "P":
        left, front = coordinate(scene, (0, 0))
        right, rear = coordinate(scene, (PARAM.cabin_width_m, PARAM.cabin_depth_m))
        draw.rectangle((left, rear, right, front), fill="white")
        for value in (1, 2):
            x, _ = coordinate(scene, (value, 0))
            _, y = coordinate(scene, (0, value))
            draw.line((x, rear, x, front), fill="#E6EBEF", width=1)
            draw.line((left, y, right, y), fill="#E6EBEF", width=1)
        for candidate in range(1, 10):
            x, y = coordinate(scene, cabin_position(candidate))
            label(draw, (x - 44, y + 44), candidate, 17, "#8A9BA5", "mm")
        x0, _ = coordinate(scene, ((PARAM.cabin_width_m - PARAM.door_clear_width_m) / 2, 0))
        x1, _ = coordinate(scene, ((PARAM.cabin_width_m + PARAM.door_clear_width_m) / 2, 0))
        draw.line((left, front, left, rear, right, rear, right, front), fill="#71848F", width=8)
        draw.line((left, front, x0, front), fill="#71848F", width=8)
        draw.line((x1, front, right, front), fill="#71848F", width=8)
        draw.line((x0, front, x1, front), fill="#CCDFE1", width=4)
        label(draw, ((x0 + x1) // 2, front + 22), "门", 18, MUTED, "mm")
        bx, by = coordinate(scene, (PARAM.cabin_button_x_m, PARAM.cabin_button_y_m))
        draw.rounded_rectangle((bx - 9, by - 11, bx + 9, by + 11), 3, fill="#879DA9")
        label(draw, (bx, by + 29), "按钮", 17, MUTED, "mm")
        label(draw, (965, 170), "轿厢站位", 22)
        label(draw, (965, 215), f"{time:04.1f} s", 25)
        label(draw, (46, 480), "评分针对机器人行为", 17, MUTED)
        label(draw, (46, 512), "不评价动画画面质量", 17, MUTED)
    else:
        left, front = coordinate(scene, (-1.4, 0))
        right, rear = coordinate(scene, (2 * PARAM.queue_door_pitch_m + 1.4, 5.5))
        draw.rectangle((left, front, right, rear), fill="white", outline="#E2E8EC", width=2)
        for c in range(3):
            x, y = coordinate(scene, (c * PARAM.queue_door_pitch_m, 0))
            draw.rectangle((x - 56, y - 12, x + 56, y + 8), fill="#C9D4DC", outline="#788E9D", width=2)
            draw.line((x, y - 11, x, y + 7), fill="#96A9B6", width=2)
            arrow = {1: "↑", -1: "↓", 0: "—"}[scene["directions"][c]]
            label(draw, (x, y - 42), f"{c + 1}号  {scene['floors'][c]}层 {arrow}", 20, anchor="mm")
        label(draw, (46, 443), f"当前：{scene['current_floor']}层", 20)
        label(draw, (46, 480), f"目标：{scene['target_floor']}层", 20)
        label(draw, (46, 541), "上方显示决策时的楼层与方向", 15, MUTED)
        label(draw, (46, 569), "片段只展示走向队尾与停留", 15, MUTED)
        label(draw, (1110, 620), f"{time:04.1f} s", 22, anchor="ra")
    for index, point in enumerate(people_positions(scene)):
        person(draw, scene, point, index == observer_index(scene))
    robot_position = along(robot_path, max(time - PARAM.observation_duration_s, 0) * PARAM.robot_speed_m_s)
    x, y = coordinate(scene, robot_position)
    scale_x, scale_y = ((130, 130) if scene["stage"] == "P" else (94, 80))
    hx, hy = round(PARAM.robot_width_m * scale_x / 2), round(PARAM.robot_length_m * scale_y / 2)
    draw.rounded_rectangle((x - hx, y - hy, x + hx, y + hy), 12, fill=ROBOT, outline="#387D81", width=2)
    draw.rounded_rectangle((x - 16, y - 14, x + 16, y + 14), 5, fill="#EDF6F4")
    if human_path is not None and time >= PARAM.flow_start_s:
        point = along(human_path, (time - PARAM.flow_start_s) * PARAM.human_speed_m_s)
        person(draw, scene, point)
    label(draw, (44, 688), "机器人原速播放；所有尺寸为本视频的仿真假设，不代表现场测量。", 15, MUTED)
    return image


def encode(path, scene, code, robot_path, human_path):
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{WIDTH}x{HEIGHT}", "-r", str(PARAM.fps), "-i", "pipe:0", "-an",
               "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-threads", "2", str(path)]
    encoder = subprocess.Popen(command, stdin=subprocess.PIPE)
    samples = []
    try:
        for frame in range(round(PARAM.duration_s * PARAM.fps)):
            t = frame / PARAM.fps
            position = along(robot_path, max(t - PARAM.observation_duration_s, 0) * PARAM.robot_speed_m_s)
            if not robot_clear(scene, position):
                raise AssertionError(f"Static robot collision in {scene['id']}/{frame}")
            human_position = None if human_path is None or t < PARAM.flow_start_s else along(
                human_path, (t - PARAM.flow_start_s) * PARAM.human_speed_m_s)
            if human_position is not None and distance_to_rectangle(human_position, position,
                    PARAM.robot_width_m / 2, PARAM.robot_length_m / 2) < PARAM.human_radius_m:
                raise AssertionError("Incoming human intersects robot")
            encoder.stdin.write(render(scene, code, robot_path, human_path, t).tobytes())
            samples.append(dict(frame=frame, time_s=t, robot_x_m=position[0], robot_y_m=position[1],
                                moving_human_x_m="" if human_position is None else human_position[0],
                                moving_human_y_m="" if human_position is None else human_position[1]))
    finally:
        encoder.stdin.close()
        code_status = encoder.wait()
    if code_status:
        raise RuntimeError(f"ffmpeg returned {code_status}")
    return samples


def presentations():
    result = {}
    for group, scene_ids in (("A", ["Q01", "Q03", "P01", "P03"]),
                              ("B", ["Q02", "Q04", "P02", "P04"])):
        for index, permutation in enumerate(itertools.permutations("ABC")):
            order = list(scene_ids)
            if index % 2:
                order = order[2:] + order[:2]
            if index >= 3:
                order = [order[1], order[0], order[3], order[2]]
            trials = []
            for position, sid in enumerate(order):
                rotation = position % 3
                codes = list(permutation[rotation:] + permutation[:rotation])
                trials.append(dict(scene_id=sid, stage=BY_ID[sid]["stage"], codes=codes))
            result[f"{group}{index + 1}"] = trials
    return result


def hyperlink(paragraph, label_text, target):
    from docx.opc.constants import RELATIONSHIP_TYPE
    rid = paragraph.part.relate_to(target, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    element = OxmlElement("w:hyperlink")
    element.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "347D85")
    props.append(color)
    run.append(props)
    text_element = OxmlElement("w:t")
    text_element.text = label_text
    run.append(text_element)
    element.append(run)
    paragraph._p.append(element)


def setup_document(title):
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin, section.bottom_margin = Cm(1.7), Cm(1.5)
    section.left_margin, section.right_margin = Cm(1.8), Cm(1.8)
    style = document.styles["Normal"]
    style.font.name, style.font.size = "Noto Sans CJK SC", Pt(10)
    style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Noto Sans CJK SC")
    style.paragraph_format.space_after = Pt(6)
    style.paragraph_format.line_spacing = 1.15
    for heading in ("Title", "Heading 1", "Heading 2"):
        document.styles[heading].font.name = "Noto Sans CJK SC"
        document.styles[heading]._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Noto Sans CJK SC")
        document.styles[heading].font.color.rgb = RGBColor.from_string("263D49")
    document.core_properties.title = title
    document.core_properties.subject = "独立视频行为评价；待预测试；无参与者数据"
    footer = section.footer.paragraphs[0]
    footer.alignment = 2
    footer.add_run("乘梯行为视频评价 · ")
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    return document


def form_document(public, name, trials):
    document = setup_document(f"乘梯行为视频评价问卷 {name}")
    document.add_heading("乘梯行为视频评价问卷", 0)
    document.add_paragraph(f"问卷版本：{name}    参与者匿名编号：____________    日期：____________")
    document.add_heading("参加说明与知情选择", 1)
    for value in (
        "本研究了解人们如何评价机器人在电梯大厅和轿厢中的行为。你将观看2段练习视频和12段正式视频，预计用时10–15分钟；具体时间以预测试为准。视频均为仿真，不是真实拍摄，也不展示电梯未来调度。",
        "请设想自己位于视频中标记P的乘客位置，评价机器人做出的选择与停留。没有标准答案，不需要判断电梯多久到达，也不评价画面质量。",
        "参加完全自愿。可以不参加或中途退出，也可以对无法判断的题目填写NA。不会收集姓名、电话或身份证号；匿名编号仍属于研究记录，需按团队的数据管理安排保存。",
        "本问卷和配套网页不会自动向服务器上传回答。纸质或Word答卷及网页导出文件，应按研究者告知的渠道提交。提交后是否可撤回及保存期限，请研究者在发放前说明。",
        "研究负责人及联系方式：________________；数据保存期限及撤回方式：________________（发放前填写）。",
    ):
        document.add_paragraph(value)
    document.add_paragraph("□ 我已满18周岁，理解上述说明，并自愿参加。  □ 我不同意参加（请停止作答）。")
    document.add_heading("基本情况", 1)
    document.add_paragraph("年龄段：□18–24 □25–34 □35–44 □45–54 □55及以上 □不愿回答")
    document.add_paragraph("乘电梯频率：□几乎每天 □每周数次 □每月数次 □更少 □不愿回答")
    document.add_paragraph("与移动机器人接触经验：□无 □只见过/了解过 □实际接触过 □相关研究/工作 □不愿回答")
    document.add_paragraph("是否参加过本项目此前的站位问卷：□否 □是 □不确定 □不愿回答")
    document.add_page_break()
    document.add_heading("练习与评分说明", 1)
    document.add_paragraph("蓝绿色方形表示机器人，浅棕色圆形表示乘客，P标记你的假想位置。所有版本采用相同速度、镜头和执行规则，版本字母不代表优劣。")
    for sid in ("Q00", "P00"):
        paragraph = document.add_paragraph()
        hyperlink(paragraph, f"打开{sid}练习视频（不计入评价）", f"../clips/{sid}_practice.mp4")
    document.add_paragraph("大厅片段显示决策时观察到的楼层和方向，以及机器人走向队尾的过程，不展示完整候梯耗时。轿厢片段展示进入与站位；部分片段稍后有另一位乘客进入。")
    document.add_paragraph("正式视频请按每页列出的顺序观看，允许重播。看完每段立即填写三项评分；看完同场景全部三段后再填写偏好。")
    document.add_paragraph(SCALE_LABEL)
    document.add_paragraph("三个题项分别记录，不需要相加。若因视频播放异常无法判断，可填写NA，并说明异常。")
    document.add_paragraph("理解确认：视频中的P表示________；这些视频是 □仿真 □实拍。此题只检查说明是否清楚，不评价个人偏好。")
    document.add_paragraph("不要根据版本字母猜测策略。不同版本若看不出区别，可以选择“无明显区别”。")
    for position, trial in enumerate(trials, 1):
        document.add_page_break()
        sid, codes = trial["scene_id"], trial["codes"]
        scene = BY_ID[sid]
        document.add_heading(f"场景{position}  {sid}  {scene['title']}", 1)
        context = (f"机器人当前在{scene['current_floor']}层，目标为{scene['target_floor']}层。"
                   if scene["stage"] == "Q" else "机器人进入轿厢后选择一个可达位置停驻。")
        document.add_paragraph(context + "请设想你位于图中P的位置。")
        document.add_picture(str(public / "stills" / f"{sid}.jpg"), width=Cm(16.7))
        paragraph = document.add_paragraph("播放顺序：")
        for i, code in enumerate(codes):
            if i:
                paragraph.add_run(" → ")
            hyperlink(paragraph, f"{sid}-{code}", f"../clips/{sid}_{code}.mp4")
        document.add_paragraph("每段看完立即填写该列。" + SCALE_LABEL)
        table = document.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for cell, value in zip(table.rows[0].cells, ["评价题项", *[f"{sid}-{c}" for c in codes]]):
            cell.text = value
        for item in ITEMS:
            cells = table.add_row().cells
            cells[0].text = item["text_q" if scene["stage"] == "Q" else "text_p"]
            for cell in cells[1:]:
                cell.text = "____ / NA"
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for row in table.rows:
            row.cells[0].width = Cm(9.2)
            for cell in row.cells[1:]:
                cell.width = Cm(2.4)
        document.add_paragraph("若实际乘梯，你更愿意遇到哪个版本？（单选）")
        document.add_paragraph("  ".join(f"□{sid}-{code}" for code in codes) + "  □无明显区别  □无法判断")
        document.add_paragraph("理由或播放异常（可选）：________________________________________________")
        document.add_paragraph("________________________________________________________________________")
    document.save(public / "word" / f"视频问卷_{name}.docx")


def researcher_document(private, mapping):
    document = setup_document("乘梯行为视频问卷实施说明")
    document.add_heading("乘梯行为视频问卷实施说明", 0)
    sections = [
        ("使用范围与准备", [
            "本材料包含24段正式刺激（大厅4场景、九宫格站位4场景，各3策略）和2段练习。它是待预测试的研究材料，不是已完成的用户研究，也不代表已获伦理批准。先确认所在机构的人类参与者研究要求，填写负责人、联系方式、保存期限和撤回方式，再正式发放。",
            "先找6–8人预测试播放、理解和耗时，预测试回答不并入确认性主分析。正式人数可先按40–50名新参与者安排预算，再根据主要指标的预期效应、变异和重复设计做事前功效分析；不保证这一人数足以检测小差异。",
            "本研究应优先招募未参加原站位问卷的参与者。若纳入旧参与者，应记录并预先说明独立性边界，必要时做分层或敏感性分析。新视频不保证与所有历史问卷的空间配置完全无重叠；mirror静态场景也不能按独立随机建筑抽样解释。" ]),
        ("分配与播放", [
            "A组观看Q01、Q03、P01、P03；B组观看Q02、Q04、P02、P04。每人4个场景、12段正式视频。每组6种顺序版本A1–A6或B1–B6，平衡方法的三个播放位置，并交替阶段先后。它不是所有可能序列的完全平衡设计。",
            "使用presentation_orders.csv预先安排参与者；每12人一个区组，随机打乱12个版本后分配，余数尽量均衡。不要按参与者意见临时选择版本。Word文件与网页所选版本的场景及播放顺序完全一致。",
            "只发受试者文件夹，不发研究者用的策略映射、候选成本、源代码或本说明。A/B/C是逐场景重排的中性标签，不对应固定方法。保留相同输出，不为获得显著差异而替换场景或动作。",
            "网页可双击index.html离线打开。每段播放完再回答三题；允许重播和无法判断，异常播放可单独标记。回答只存于当前浏览器会话，刷新/关闭可能丢失，应在完成后导出JSON和CSV并自行提交。没有服务器收集，也没有为研究团队提供自动备份。" ]),
        ("策略与输入冻结", [
            "大厅使用repeat_00保存的Ours权重(0.20,0.10,0.70)、同一保存包中的LambdaMART及最短队列。站位使用repeat_00_fold_0的Ours权重(0.15,0.75,0.10)、同折Linear LTR及最近按钮。两个保存包在生成本批场景输出前按索引选定，不比较不同折以寻找好看的视频。",
            "站位第一项是按钮到候选中心的欧氏距离归一化；第二项d0/(dnear+d0)，d0=1.2m；第三项是归一化角点距离和中央列冲突的等权混合。队列公式保持当前单帧三项式。没有根据新评价调权重。",
            "大厅学习基线仅输入当前楼层、目标楼层、门距、可见人数、显示楼层、显示方向。站位学习基线仅输入当前模型的七个可观测几何字段。后续进人不作为初始决策输入。按物理米距除以原训练换算尺度0.8m构造格距字段；新视频1.0m候选间距属于新的展示几何，不是对原问卷逐格复刻。" ]),
        ("几何与执行边界", [
            "九宫格轿厢假设3.0×3.0m，候选间距1.0m，机器人外形0.9×0.9m，门净宽1.10m，按钮在门右侧。编号按图上987/654/321，门位于321一侧正中。这些均非现场测量，四宫格真机预览保留不改。候选数量不是额定容量。",
            "机器人以0.9m/s平移，轴对齐矩形静态膨胀0.03m，A*与视线简化仅为共有执行器，不是本文新算法。该执行器加入了物理轮廓过滤，因此视频不是旧纯网格仿真成绩的逐帧回放。没有加减速、转弯动力学、感知误差或机械臂按键。",
            "大厅相邻门中心距3.0226m、观察点位于2/3门之间后方3.0m。每门1–4位乘客；门保持关闭、楼层与方向是初始观测标注，不仿真未来到站或完整旅程。不能用这些片段评价到达目标楼层耗时。",
            "P01/P02是左右占用镜像的静态对照。P03/P04在第8秒有一位乘客进入，固定其起点、目标与行走速度1.0m/s；各策略使用相同的避障/无法到达则等待规则，实际路径可能因机器人位置不同而不同。初始乘客不主动让行。此为受控通道情境，不是来自真实客流采样的效果估计。" ]),
        ("题项与分析计划", [
            "主要结局为1–7分行为合适度；次要结局为预期舒适度、空间保留及同场景总体偏好。NA与无明显区别分开编码。三题是项目适配草案，不宣称已完成量表验证，不默认合并总分。视频舒适评价不能等同于真实共乘时的感受。",
            "预先指定每阶段Ours与学习基线、Ours与简单规则的比较。可用有序混合效应模型，将参与者和场景作为分组因素，检查策略、阶段及交互；8个受控场景不足以支撑对所有电梯情境的广泛推断。报告效应量、95%区间与多重比较校正，并记录缺失原因。",
            "排除规则应在看结果前制定，例如未同意、未满18岁、重复提交或明显播放/数据损坏。不能因不喜欢Ours、偏好相同动作或选择NA而任意删除。不要把同一人的12次评分当作12名独立参与者。",
            "此目录只提供材料、空响应模板和策略输出，不含真实参与者作答、p值或人类偏好胜率。主问卷收集完不再用它挑场景、调整权重或改换基线后仍称独立测试。" ]),
    ]
    for title, paragraphs in sections:
        document.add_heading(title, 1)
        for paragraph in paragraphs:
            document.add_paragraph(paragraph)
    document.add_heading("研究者策略映射", 1)
    table = document.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, value in zip(table.rows[0].cells, ("场景", "版本", "策略", "选择")):
        cell.text = value
    for entry in mapping:
        for cell, value in zip(table.add_row().cells, (entry["scene_id"], entry["version"], entry["policy_name"], entry["chosen_candidate"])):
            cell.text = str(value)
    document.save(private / "实验实施说明_研究者版.docx")


WEB_TEMPLATE = r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>乘梯行为视频评价问卷</title>
<style>
:root{--ink:#263d49;--muted:#687e89;--line:#dce4e9;--accent:#417d83}*{box-sizing:border-box}
body{margin:0;background:#f5f7f9;color:var(--ink);font:16px/1.7 system-ui,"Noto Sans CJK SC",sans-serif}
main{max-width:1040px;margin:30px auto;padding:0 22px 50px}h1{font-size:27px}h2{font-size:22px}h3{font-size:18px}
.card{background:white;border:1px solid var(--line);border-radius:12px;padding:22px 28px;margin:20px 0}
.note{background:#fff8ed;border-left:4px solid #d5ae80;padding:12px 18px}.muted{color:var(--muted)}
button{font:inherit;cursor:pointer;padding:9px 18px;border:1px solid #bbcbd2;border-radius:7px;background:white;color:var(--ink);margin:7px 8px 7px 0}
button.primary{background:var(--accent);color:white;border-color:var(--accent)}button:disabled{opacity:.4;cursor:not-allowed}
input,select,textarea{font:inherit;border:1px solid #bacbd3;border-radius:5px;padding:6px 9px}textarea{width:100%;min-height:65px}
video{width:100%;max-height:590px;background:#f5f7f9;border:1px solid var(--line);border-radius:8px}
label{cursor:pointer}.field{margin:13px 0}.row{display:flex;gap:20px;flex-wrap:wrap}.rating{margin:17px 0;padding-bottom:16px;border-bottom:1px solid var(--line)}
.options{display:flex;flex-wrap:wrap;gap:11px;margin:9px 0}.options label{padding:4px 7px;background:#f5f7f9;border-radius:5px}.progress{height:6px;background:#dfe8ec;border-radius:3px}.progress>span{display:block;height:100%;background:#79a4a7}
small{font-size:13px}.hidden{display:none}a{color:var(--accent)}table{border-collapse:collapse;width:100%}td,th{border:1px solid var(--line);padding:8px;text-align:left}
</style><main><h1>乘梯行为视频评价问卷</h1><div id="app"></div></main>
<script id="study-config" type="application/json">__CONFIG__</script>
<script>
const C=JSON.parse(document.getElementById('study-config').textContent), app=document.getElementById('app');
let S={form:'A1',participant:'',demographics:{},trials:[],ratings:[],preferences:[],practice:0,trial:0,clip:0,start:null};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function setup(){app.innerHTML=`<div class="note">预测试材料。研究者正式发放前须填写负责人、联系方式、数据保存期限和撤回方式，并确认机构要求。此网页不自动上传或永久保存回答，完成后须导出文件。</div>
<div class="card"><h2>参加说明</h2><p>本问卷了解人们如何评价机器人在电梯大厅和轿厢中的行为。你将观看2段练习和12段正式视频，预计10–15分钟，具体以预测试为准。所有视频均为仿真，不是真实拍摄。</p>
<p>请设想自己位于视频标记P的位置。没有标准答案；不需要猜测电梯何时到达，也不评价画面质量。参加自愿，可中途退出或对无法判断的题目选NA。</p>
<p>不要求姓名、电话或身份证号。请使用研究者分配的匿名编号；本页不使用远程分析服务。你导出的文件仍需按研究者说明提交与保存。</p>
<p class="muted">负责人及联系方式：由研究者发放时另行提供。数据保存期限与撤回办法：由研究者发放时另行说明。</p>
<div class="field"><label><input type="checkbox" id="consent"> 我已满18周岁，理解说明，并自愿参加。</label></div>
<div class="row"><label>匿名编号 <input id="pid" maxlength="32" placeholder="研究者分配的编号"></label><label>问卷版本 <select id="form">${Object.keys(C.forms).map(f=>`<option>${f}</option>`).join('')}</select></label></div>
<div class="field"><label>年龄段 <select id="age"><option>不愿回答</option><option>18–24</option><option>25–34</option><option>35–44</option><option>45–54</option><option>55及以上</option></select></label></div>
<div class="field"><label>乘电梯频率 <select id="frequency"><option>不愿回答</option><option>几乎每天</option><option>每周数次</option><option>每月数次</option><option>更少</option></select></label></div>
<div class="field"><label>接触移动机器人的经验 <select id="experience"><option>不愿回答</option><option>无</option><option>只见过或了解过</option><option>实际接触过</option><option>相关研究或工作</option></select></label></div>
<div class="field"><label>参加过本项目此前的站位问卷吗 <select id="previous"><option>不愿回答</option><option>否</option><option>是</option><option>不确定</option></select></label></div>
<button class="primary" onclick="begin()">同意并开始练习</button><p><a href="gallery.html">只预览全部视频，不填写问卷</a></p></div>`;}
function begin(){const pid=document.getElementById('pid').value.trim();if(!document.getElementById('consent').checked||!pid){alert('请确认自愿参加并填写研究者分配的匿名编号；不同意可直接关闭页面。');return;}
S.participant=pid;S.form=document.getElementById('form').value;S.trials=C.forms[S.form];S.start=new Date().toISOString();['age','frequency','experience','previous'].forEach(k=>S.demographics[k]=document.getElementById(k).value);practice();}
function practice(){let id=S.practice===0?'Q00':'P00';app.innerHTML=`<div class="card"><h2>练习 ${S.practice+1}/2</h2><p>蓝绿色方形是机器人，浅棕圆形是乘客，P是你的假想位置。练习不计入评价。</p><video id="vid" controls playsinline preload="metadata" src="clips/${id}_practice.mp4"></video>
<p>${S.practice===0?'大厅显示的是决策时观察到的楼层、方向。片段不呈现完整候梯耗时。':'轿厢视频展示机器人进入并站定；部分正式片段稍后会有其他乘客进入。'}</p>
<p>三个评分分别记录，1=非常不同意，7=非常同意，4=中立；无法判断选NA。不同版本可以得到相同评分。</p>
<label><input id="understand" type="checkbox"> 我理解P的含义，以及这些视频是仿真。</label><br><button class="primary" onclick="nextPractice()">${S.practice===0?'下一段练习':'开始正式评价'}</button></div>`;}
function nextPractice(){if(!document.getElementById('understand').checked){alert('请先确认说明是否清楚；如不清楚，请询问研究者。');return;}if(S.practice++===0){practice();}else{showClip();}}
function showClip(){const tr=S.trials[S.trial],code=tr.codes[S.clip],id=tr.scene_id,scene=C.scenes[id];const n=S.trial*3+S.clip;
app.innerHTML=`<div class="progress"><span style="width:${n/12*100}%"></span></div><div class="card"><h2>场景 ${S.trial+1}/4 · 视频 ${n+1}/12 · ${id}-${code}</h2>
<p>${scene.stage==='Q'?`机器人当前在${scene.current_floor}层，目标为${scene.target_floor}层。`:'机器人进入轿厢并选择站位。'} 请设想自己位于标记P的位置。</p>
<video id="vid" controls playsinline preload="metadata" poster="stills/${id}.jpg" src="clips/${id}_${code}.mp4"></video><p id="watchState" class="muted">请播放完整视频，再填写评价。可重播。</p>
<label><input type="checkbox" id="broken"> 视频无法正常播放</label>
${C.items.map((item,i)=>`<div class="rating"><strong>${i+1}. ${esc(item[scene.stage==='Q'?'text_q':'text_p'])}</strong><div class="options">${[1,2,3,4,5,6,7,'NA'].map(v=>`<label><input type="radio" name="${item.key}" value="${v}">${v}</label>`).join('')}</div></div>`).join('')}
<small>1非常不同意 · 2不同意 · 3比较不同意 · 4中立 · 5比较同意 · 6同意 · 7非常同意；NA无法判断。</small>
<div class="field"><label>理由或播放异常（可选）<textarea id="comment"></textarea></label></div><button class="primary" id="next" onclick="saveClip()" disabled>保存本段评价并继续</button></div>`;
let v=document.getElementById('vid');S.watch={ended:false,played_seconds:0,replays:0,lastTime:null,clipOpenedAt:performance.now()};
v.addEventListener('timeupdate',()=>{let now=v.currentTime;if(S.watch.lastTime!==null){let dt=now-S.watch.lastTime;if(dt>0&&dt<.7&&!v.seeking)S.watch.played_seconds+=dt;}S.watch.lastTime=now;});
v.addEventListener('ended',()=>{S.watch.ended=true;S.watch.replays++;document.getElementById('watchState').textContent='已播放到结尾。请按个人判断评分，允许NA。';document.getElementById('next').disabled=false;});
document.getElementById('broken').addEventListener('change',e=>document.getElementById('next').disabled=!(S.watch.ended||e.target.checked));}
function saveClip(){let ratings={};for(const item of C.items){const selected=document.querySelector(`input[name="${item.key}"]:checked`);if(!selected){alert('请回答全部三题；无法判断可选NA。');return;}ratings[item.key]=selected.value==='NA'?null:Number(selected.value);}
const tr=S.trials[S.trial],broken=document.getElementById('broken').checked;S.ratings.push({scene_id:tr.scene_id,stage:tr.stage,version:tr.codes[S.clip],global_order:S.trial*3+S.clip+1,within_scene_order:S.clip+1,...ratings,playback_problem:broken,comment:document.getElementById('comment').value,watch:{...S.watch,clipOpenedAt:undefined},elapsed_on_page_s:(performance.now()-S.watch.clipOpenedAt)/1000});
if(++S.clip<3){showClip();}else{preference();}}
function preference(){const tr=S.trials[S.trial];app.innerHTML=`<div class="card"><h2>${tr.scene_id} · 总体偏好</h2><p>如果实际乘梯，你更愿意遇到哪个版本？请选择一个，也可选无明显区别或无法判断。</p>
<div class="options">${[...tr.codes,'no_difference','cannot_judge'].map(v=>`<label><input type="radio" name="pref" value="${v}">${v==='no_difference'?'无明显区别':v==='cannot_judge'?'无法判断':tr.scene_id+'-'+v}</label>`).join('')}</div>
<label>理由（可选）<textarea id="prefcomment"></textarea></label><button class="primary" onclick="savePreference()">保存并继续</button></div>`;}
function savePreference(){const picked=document.querySelector('input[name="pref"]:checked');if(!picked){alert('请选择偏好，或无明显区别/无法判断。');return;}S.preferences.push({scene_id:S.trials[S.trial].scene_id,value:picked.value,comment:document.getElementById('prefcomment').value});S.clip=0;if(++S.trial<4){showClip();}else{finish();}}
function download(type){const data={schema_version:C.schema_version,participant_id:S.participant,form:S.form,consent:true,demographics:S.demographics,started_at:S.start,finished_at:S.finished,ratings:S.ratings,preferences:S.preferences};let text,mime;
if(type==='json'){text=JSON.stringify(data,null,2);mime='application/json';}else{const fields=['participant_id','form','scene_id','stage','version','global_order','within_scene_order',...C.items.map(i=>i.key),'playback_problem','ended','played_seconds','elapsed_on_page_s','preference','comment'];const quote=v=>'"'+String(v??'').replace(/"/g,'""')+'"';let rows=S.ratings.map(r=>({participant_id:S.participant,form:S.form,...r,ended:r.watch.ended,played_seconds:r.watch.played_seconds,preference:S.preferences.find(p=>p.scene_id===r.scene_id).value}));text='\ufeff'+[fields.map(quote).join(','),...rows.map(r=>fields.map(k=>quote(r[k]===null?'NA':r[k])).join(','))].join('\r\n');mime='text/csv;charset=utf-8';}
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:mime}));a.download='video_questionnaire_'+S.participant.replace(/[^\w-]/g,'_')+'_'+S.form+'.'+type;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
function finish(){S.finished=new Date().toISOString();app.innerHTML=`<div class="card"><h2>感谢参与</h2><p>已完成12段正式视频与4次总体偏好。回答尚未上传；请导出JSON和CSV，并按研究者说明提交。关闭或刷新页面后，回答可能无法恢复。</p><button class="primary" onclick="download('json')">保存JSON完整答卷</button><button onclick="download('csv')">保存CSV评分表</button><p>如果决定退出而不提交，可直接关闭页面。提交后的撤回方式请联系研究者。</p></div>`;}
setup();
</script></html>'''


def create_web(public, forms):
    scenes = {scene["id"]: {key: scene[key] for key in ("stage", "title", "current_floor", "target_floor") if key in scene}
              for scene in SCENES}
    payload = dict(schema_version="video_questionnaire_v2", forms=forms, scenes=scenes, items=ITEMS)
    (public / "index.html").write_text(WEB_TEMPLATE.replace("__CONFIG__", json.dumps(payload, ensure_ascii=False)), encoding="utf-8")
    sections = []
    for scene in SCENES:
        videos = "".join(f'<div><h3>{scene["id"]}-{code}</h3><video controls preload="metadata" '
                         f'poster="stills/{scene["id"]}.jpg" src="clips/{scene["id"]}_{code}.mp4"></video></div>' for code in "ABC")
        sections.append(f'<section><h2>{scene["id"]} {scene["title"]}</h2><div class="videos">{videos}</div></section>')
    source = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>乘梯行为视频预览</title>
<style>body{font:16px/1.7 system-ui,sans-serif;max-width:1300px;margin:30px auto;padding:0 20px;background:#f5f7f9;color:#263d49}h1{font-size:27px}h2{font-size:21px}h3{font-size:17px}.videos{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}video{width:100%}section{background:white;padding:16px 22px;margin:24px 0;border-radius:10px}@media(max-width:800px){.videos{grid-template-columns:1fr}}a{color:#417d83}</style>
<h1>乘梯行为视频预览</h1><p>24段正式视频，所有版本使用中性标签。该页面仅预览，不收集评价。正式参与者应按分配版本进入<a href="index.html">问卷页面</a>，不提前浏览所有视频。</p>
<p>视频为假设尺寸的俯视仿真，不是现场复现，不显示未来调度。轿厢九宫格与真机四宫格是不同验证环境。</p>''' + "\n".join(sections) + '</html>'
    (public / "gallery.html").write_text(source, encoding="utf-8")


def archive_folder(target, folder):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path != target and path.suffix != ".zip":
                archive.write(path, path.relative_to(folder))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "video_questionnaire_v2")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--skip-existing-videos", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    public, private = output / "受试者材料", output / "研究者材料"
    for path in (public / "clips", public / "stills", public / "word", private / "frame_logs"):
        path.mkdir(parents=True, exist_ok=True)
    q_bundle, p_bundle = joblib.load(Q_MODEL), joblib.load(P_MODEL)
    if q_bundle["features"] != Q_FEATURES or p_bundle["features"] != P_FEATURES:
        raise ValueError("Saved models do not match the allowed observable inputs")
    models = {"Q": q_bundle["models"]["lambdamart"], "P": p_bundle["models"]["pairwise_ltr"]}
    weights = {"Q": np.asarray(q_bundle["weights"]["ours"], float),
               "P": np.asarray(json.loads(P_WEIGHT.read_text())["weights"]["ours"], float)}
    assert np.allclose(weights["Q"], (.2, .1, .7)) and np.allclose(weights["P"], (.15, .75, .1))
    forms, mapping, trajectories, all_terms, all_scores = presentations(), [], [], [], []
    for index, scene in enumerate(SCENES + PRACTICE):
        frame, routes = candidate_frame(scene)
        all_terms.extend(frame.to_dict("records"))
        # Different seeded permutation per scene, independent of outputs.
        policies = ["ours", "learning", "heuristic"]
        random.Random(2026110500 + index).shuffle(policies)
        selections = [("practice", "practice")] if "practice_choice" in scene else list(zip("ABC", policies))
        for code, policy in selections:
            if policy == "practice":
                chosen, costs = scene["practice_choice"], []
            else:
                chosen, costs = choose(scene, frame, policy, models, weights)
            robot_path = routes[chosen]
            arrival = PARAM.observation_duration_s + path_length(robot_path) / PARAM.robot_speed_m_s
            if arrival >= (PARAM.flow_start_s - .2 if scene.get("flow") else PARAM.duration_s - 2):
                raise ValueError(f"Predefined clip timing is too short: {scene['id']}/{code}, {arrival}")
            human_path, human_info = flow_route(scene, robot_path[-1])
            clip_id = f"{scene['id']}_{code}"
            if policy != "practice":
                name = {"ours": "Ours", "learning": "LambdaMART" if scene["stage"] == "Q" else "Linear LTR",
                        "heuristic": "Shortest queue" if scene["stage"] == "Q" else "Nearest button"}[policy]
                mapping.append(dict(scene_id=scene["id"], stage=scene["stage"], version=code,
                    policy=policy, policy_name=name, chosen_candidate=chosen,
                    robot_navigation_length_m=path_length(robot_path), arrival_s=arrival))
                for (_, row), cost in zip(frame.iterrows(), costs):
                    all_scores.append(dict(scene_id=scene["id"], version=code, policy=policy,
                        candidate=int(row.candidate), ranking_cost=cost,
                        selected=int(row.candidate) == chosen))
            trajectories.append(dict(clip_id=clip_id, robot_path_m=robot_path,
                                     incoming_human_path_m=human_path, incoming_human_outcome=human_info))
            render(scene, "初始场景", robot_path, human_path, 0).save(public / "stills" / f"{scene['id']}.jpg", quality=92)
            target = public / "clips" / f"{clip_id}.mp4"
            if not args.plan_only and not (args.skip_existing_videos and target.is_file()):
                samples = encode(target, scene, code, robot_path, human_path)
                csv_file(private / "frame_logs" / f"{clip_id}.csv", samples)
            print(f"{clip_id}: {policy} -> {chosen}; arrival={arrival:.3f}s; flow={human_info}", flush=True)
    csv_file(private / "policy_mapping.csv", mapping)
    csv_file(private / "candidate_inputs_and_terms.csv", all_terms,
             fields=list(dict.fromkeys(key for row in all_terms for key in row)))
    csv_file(private / "candidate_policy_scores.csv", all_scores)
    dump(private / "trajectories.json", trajectories)
    dump(private / "scenes.json", SCENES + PRACTICE)
    dump(private / "presentation_orders.json", forms)
    csv_file(private / "presentation_orders.csv", [dict(form=name, scene_order=i + 1,
        scene_id=trial["scene_id"], video_1=f"{trial['scene_id']}-{trial['codes'][0]}",
        video_2=f"{trial['scene_id']}-{trial['codes'][1]}", video_3=f"{trial['scene_id']}-{trial['codes'][2]}")
        for name, trials in forms.items() for i, trial in enumerate(trials)])
    csv_file(private / "response_template_empty.csv", [], fields=["participant_id", "form", "scene_id", "stage", "version",
        "global_order", "within_scene_order", *[item["key"] for item in ITEMS], "preference", "playback_problem", "comment"])
    dump(private / "protocol.json", dict(status="materials for piloting; no participant responses",
        generated_on="2026-11-05", source_script=Path(__file__).name,
        dimensions_are_hypothetical=True, parameters=asdict(PARAM),
        frozen_queue_model=str(Q_MODEL.relative_to(ROOT)), frozen_station_model=str(P_MODEL.relative_to(ROOT)),
        station_weight_source=str(P_WEIGHT.relative_to(ROOT)),
        formula_weights={key: value.tolist() for key, value in weights.items()},
        queue_features=Q_FEATURES, station_features=P_FEATURES,
        scene_selection="four fixed queue conditions and four fixed station conditions; no policy/outcome rejection",
        historical_layout_overlap_not_exhaustively_excluded=True,
        main_clips=24, practice_clips=2, per_participant_main_clips=12,
        form_count=len(forms), primary_endpoint="appropriateness (ordinal 1-7)", secondary_endpoints=["anticipated_comfort", "space_preservation", "preference"],
        items_are_adapted_draft_not_validated_scale=True,
        human_responses_generated=False, no_existing_results_or_latex_changed=True,
        restrictions=["not a full elevator trip-time replay", "not a physical safety certificate",
                      "no turn/acceleration model", "observer ratings are not real copresence comfort",
                      "eight controlled scenes do not establish population-wide scene generalization",
                      "complete team contacts, consent details and institutional review before distribution"]
    ))
    create_web(public, forms)
    for name, trials in forms.items():
        form_document(public, name, trials)
    researcher_document(private, mapping)
    # Compact overview with no policy names, appropriate for inspecting geometry.
    contact = Image.new("RGB", (WIDTH, HEIGHT), BG)
    for index, scene in enumerate(SCENES):
        entry = next(row for row in trajectories if row["clip_id"] == f"{scene['id']}_A")
        tile = render(scene, "A", entry["robot_path_m"], entry["incoming_human_path_m"], 12).resize((WIDTH // 4, HEIGHT // 2))
        contact.paste(tile, (index % 4 * (WIDTH // 4), index // 4 * (HEIGHT // 2)))
    contact.save(output / "场景总览.png")
    if not args.plan_only:
        archive_folder(output / "受试者材料.zip", public)
        archive_folder(output / "完整材料_含研究者映射.zip", output)
    print(f"Output: {output}", flush=True)


if __name__ == "__main__":
    main()
