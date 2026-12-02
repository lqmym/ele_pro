#!/usr/bin/env python3
"""Render reproducible cabin-behavior previews, not experimental outcomes.

The user's robot candidate numbering is 1 2 / 3 4, front to rear. The door
is centered between 1 and 2; the button is on its right. People have separate
continuous coordinates. No questionnaire vote, future flow or outcome is used
to select examples. Existing benchmark drivers and outputs are not modified.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
import heapq
import html
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import zipfile

for thread_variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[thread_variable] = "1"

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "iros_validation_followup_v1/dependencies"))

import joblib
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class Geometry:
    # All metric dimensions below are illustrative, not site measurements.
    width_m: float = 2.4
    depth_m: float = 2.4
    robot_width_m: float = 0.9
    robot_length_m: float = 0.9
    human_radius_m: float = 0.20
    clearance_m: float = 0.04
    door_width_m: float = 1.10
    button_x_m: float = 2.15
    button_y_m: float = 0.0
    training_grid_scale_m: float = 0.8
    personal_space_m: float = 1.2
    navigation_step_m: float = 0.05
    robot_speed_m_s: float = 0.9

    @property
    def candidates(self):
        return {1: (0.6, 0.6), 2: (1.8, 0.6),
                3: (0.6, 1.8), 4: (1.8, 1.8)}

    @property
    def start(self):
        return (self.width_m / 2, -0.8)


GEOMETRY = Geometry()
FEATURES = ["button_distance_grid", "max_button_distance_grid",
            "nearest_person_distance_grid", "passenger_count",
            "nearest_corner_distance_grid", "max_corner_distance_grid",
            "lateral_distance_to_centerline_grid"]
POLICIES = ("ours", "linear_ltr", "nearest_button")
MODEL_PATH = ROOT / "station_button_euclidean_results_v1/model_folds/repeat_00_fold_0.joblib"
WEIGHTS_PATH = ROOT / "station_button_euclidean_results_v1/formula_folds/repeat_00_fold_0.json"
# Fixed semantic examples, defined before loading or comparing policy scores.
SCENES = [
    {"scene_id": "C01", "people": [(0.4, 0.4)], "description": "靠门左侧有一位乘客"},
    {"scene_id": "C02", "people": [(2.0, 0.4)], "description": "靠门右侧有一位乘客"},
    {"scene_id": "C03", "people": [(2.0, 0.4), (0.4, 2.0)],
     "description": "靠门右侧和后排左侧各有一位乘客"},
]


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def write_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def clear_position(point, people, geo=GEOMETRY):
    """Axis-aligned rectangular footprint against walls and person disks.

    This is a static 2D geometric check, not a kinodynamic safety certificate.
    The door is the only opening in the front wall y=0.
    """
    x, y = point
    half_x = geo.robot_width_m / 2 + geo.clearance_m
    half_y = geo.robot_length_m / 2 + geo.clearance_m
    if x < half_x - 1e-9 or x > geo.width_m - half_x + 1e-9:
        return False
    if y < -1.0 or y + half_y > geo.depth_m + 1e-9:
        return False
    if y - half_y < 0 < y + half_y:
        # While crossing the front wall, the whole inflated robot must fit.
        if abs(x - geo.width_m / 2) + half_x > geo.door_width_m / 2 + 1e-9:
            return False
    for px, py in people:
        dx = max(abs(x - px) - half_x, 0)
        dy = max(abs(y - py) - half_y, 0)
        if math.hypot(dx, dy) < geo.human_radius_m - 1e-9:
            return False
    return True


def clear_segment(a, b, people):
    checks = max(1, math.ceil(math.dist(a, b) / 0.0125))
    return all(clear_position((a[0] + (b[0] - a[0]) * i / checks,
                               a[1] + (b[1] - a[1]) * i / checks), people)
               for i in range(checks + 1))


def route(goal, people, geo=GEOMETRY):
    step = geo.navigation_step_m
    key = lambda xy: tuple(int(round(value / step)) for value in xy)
    point = lambda ij: (ij[0] * step, ij[1] * step)
    start_node, goal_node = key(geo.start), key(goal)
    if not clear_position(point(start_node), people) or not clear_position(goal, people):
        return None
    moves = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    costs, parents = {start_node: 0.0}, {}
    pending = [(math.dist(geo.start, goal), 0.0, start_node)]
    while pending:
        _, cost, node = heapq.heappop(pending)
        if cost > costs[node] + 1e-10:
            continue
        if node == goal_node:
            raw = [point(node)]
            while node in parents:
                node = parents[node]
                raw.append(point(node))
            raw.reverse()
            # Line-of-sight simplification, with the same footprint check.
            simplified, index = [raw[0]], 0
            while index < len(raw) - 1:
                target = len(raw) - 1
                while not clear_segment(raw[index], raw[target], people):
                    target -= 1
                simplified.append(raw[target])
                index = target
            return simplified
        for dx, dy in moves:
            following = node[0] + dx, node[1] + dy
            location = point(following)
            if not clear_position(location, people):
                continue
            if not clear_segment(point(node), location, people):
                continue
            following_cost = cost + step * math.hypot(dx, dy)
            if following_cost + 1e-10 < costs.get(following, float("inf")):
                costs[following] = following_cost
                parents[following] = node
                heapq.heappush(pending, (following_cost + math.dist(location, goal),
                                         following_cost, following))
    return None


def candidate_records(scene):
    people = scene["people"]
    paths = {candidate: route(position, people)
             for candidate, position in GEOMETRY.candidates.items()}
    feasible = {c: path for c, path in paths.items() if path is not None}
    if not feasible:
        raise ValueError(f"No reachable robot position in {scene['scene_id']}")
    button = GEOMETRY.button_x_m, GEOMETRY.button_y_m
    distances = {c: math.dist(button, GEOMETRY.candidates[c]) for c in feasible}
    maximum = max(distances.values())
    rows = []
    for candidate in feasible:
        x, y = GEOMETRY.candidates[candidate]
        nearest = min(math.dist((x, y), p) for p in people)
        # Literal existing 2x2 context: every cell is a corner; both columns
        # belong to the even-grid central corridor. Do not alter it for clips.
        rows.append(dict(scene_id=scene["scene_id"], candidate=candidate,
            x_m=x, y_m=y,
            button_distance_grid=distances[candidate] / GEOMETRY.training_grid_scale_m,
            max_button_distance_grid=maximum / GEOMETRY.training_grid_scale_m,
            nearest_person_distance_grid=nearest / GEOMETRY.training_grid_scale_m,
            passenger_count=len(people), nearest_corner_distance_grid=0.0,
            max_corner_distance_grid=0.0,
            lateral_distance_to_centerline_grid=abs(x - GEOMETRY.width_m / 2) / GEOMETRY.training_grid_scale_m,
            move_cost=distances[candidate] / maximum,
            social_cost=GEOMETRY.personal_space_m / (nearest + GEOMETRY.personal_space_m),
            context_disadvantage=0.0, flow_conflict=1, context_cost=0.5))
    return pd.DataFrame(rows), feasible


def choose(frame, policy, model, weights):
    if policy == "ours":
        costs = frame[["move_cost", "social_cost", "context_cost"]].to_numpy() @ weights
    elif policy == "linear_ltr":
        costs = -model.decision_function(frame[FEATURES].to_numpy(float))
    elif policy == "nearest_button":
        costs = frame.move_cost.to_numpy()
    else:
        raise ValueError(policy)
    winner = min(range(len(frame)), key=lambda i: (round(float(costs[i]), 10),
                 float(frame.iloc[i].move_cost), int(frame.iloc[i].candidate)))
    return int(frame.iloc[winner].candidate), costs


def path_length(path):
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def at_distance(path, distance):
    for a, b in zip(path, path[1:]):
        length = math.dist(a, b)
        if distance <= length:
            fraction = distance / max(length, 1e-12)
            return a[0] + fraction * (b[0] - a[0]), a[1] + fraction * (b[1] - a[1])
        distance -= length
    return tuple(path[-1])


WIDTH, HEIGHT = 1280, 720
SCALE, ORIGIN = 150, (460, 270)
FONT_FILE = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONTS = {size: ImageFont.truetype(FONT_FILE, size) for size in (16, 18, 20, 23, 26, 30)}
BG, INK, MUTED = "#F4F6F8", "#233641", "#657883"
TEAL, OCHRE = "#4D9898", "#D7AD79"


def pixel(position):
    return tuple(round(ORIGIN[i] + position[i] * SCALE) for i in (0, 1))


def text(draw, xy, label, size=20, color=INK, anchor=None):
    draw.text(xy, label, font=FONTS[size], fill=color, anchor=anchor)


def dashed(draw, a, b, fill, width=1):
    length = math.dist(a, b)
    for distance in range(0, int(length), 12):
        p = tuple(a[i] + (b[i] - a[i]) * distance / length for i in (0, 1))
        q = tuple(a[i] + (b[i] - a[i]) * min(distance + 5, length) / length for i in (0, 1))
        draw.line((p, q), fill=fill, width=width)


def render_frame(scene, code, path, t, schematic=False):
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    text(draw, (48, 25), "轿厢站位行为预览", 30)
    text(draw, (48, 72), "俯视图 · 几何假设仿真，非实拍", 18, MUTED)
    text(draw, (1218, 42), f"{scene['scene_id']}  /  {code}", 26, anchor="ra")
    draw.line((48, 108, 1232, 108), fill="#DCE2E7", width=1)
    # Consistent, neutral explanation; no policy name, cost or recommendation.
    text(draw, (52, 185), "布局说明", 23)
    for line_index, line in enumerate(("门位于1、2之间的正中", "按钮位于门的右侧",
                                       "1、2靠门，3、4在后排", "四个编号是机器人候选位",
                                       "乘客位置独立于机器人分区")):
        text(draw, (52, 231 + 34 * line_index), line, 18, MUTED)
    draw.ellipse((54, 451, 76, 473), fill=OCHRE)
    text(draw, (90, 449), "乘客", 18)
    draw.rounded_rectangle((53, 492, 77, 516), 5, fill=TEAL)
    text(draw, (90, 491), "机器人", 18)
    text(draw, (52, 570), "动作在所有版本中均以原速播放", 16, MUTED)

    left, front = pixel((0, 0))
    right, rear = pixel((GEOMETRY.width_m, GEOMETRY.depth_m))
    draw.rectangle((left, front, right, rear), fill="#FFFFFF")
    # Faint 3x3 human spatial reference; NOT the robot's occupancy filter.
    for value in (0.8, 1.6):
        dashed(draw, pixel((value, 0)), pixel((value, GEOMETRY.depth_m)), "#E5E9EC")
        dashed(draw, pixel((0, value)), pixel((GEOMETRY.width_m, value)), "#E5E9EC")
    for candidate, point in GEOMETRY.candidates.items():
        x, y = pixel(point)
        draw.ellipse((x - 15, y - 15, x + 15, y + 15), outline="#CBD4DA", width=2)
        text(draw, (x, y - 51), str(candidate), 23, MUTED, anchor="mm")
    # Walls and the centered doorway.
    half_door = GEOMETRY.door_width_m / 2
    x0 = pixel((GEOMETRY.width_m / 2 - half_door, 0))[0]
    x1 = pixel((GEOMETRY.width_m / 2 + half_door, 0))[0]
    wall_color = "#647783"
    draw.line((left, front, left, rear, right, rear, right, front), fill=wall_color, width=9)
    draw.line((left, front, x0, front), fill=wall_color, width=9)
    draw.line((x1, front, right, front), fill=wall_color, width=9)
    draw.line((x0, front, x1, front), fill="#CAE4E4", width=5)
    text(draw, (round((x0 + x1) / 2), front - 25), "门", 20, anchor="mm")
    bx, by = pixel((GEOMETRY.button_x_m, GEOMETRY.button_y_m))
    draw.rounded_rectangle((bx - 10, by - 12, bx + 10, by + 12), 4, fill="#879BAA")
    text(draw, (bx, by - 30), "按钮", 18, anchor="mm")
    for px, py in scene["people"]:
        x, y = pixel((px, py))
        radius = round(GEOMETRY.human_radius_m * SCALE)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=OCHRE, outline="#A97D4F", width=2)
        draw.ellipse((x - 9, y - 9, x + 9, y + 9), outline="#FFF7EE", width=2)
    if not schematic:
        travelled = max(t - 2.0, 0) * GEOMETRY.robot_speed_m_s
        x, y = pixel(at_distance(path, travelled))
        half_x = round(GEOMETRY.robot_width_m * SCALE / 2)
        half_y = round(GEOMETRY.robot_length_m * SCALE / 2)
        draw.rounded_rectangle((x - half_x, y - half_y, x + half_x, y + half_y),
                               radius=16, fill=TEAL, outline="#357777", width=3)
        draw.rounded_rectangle((x - 24, y - 21, x + 24, y + 21), 7, fill="#E9F3F1")
        draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#357777")
    text(draw, (928, 230), "单次观测", 23)
    text(draw, (928, 273), "随后执行站位选择", 18, MUTED)
    text(draw, (928, 329), f"{t:04.1f} s", 30)
    text(draw, (928, 381), "人员保持原位", 18, MUTED)
    text(draw, (928, 414), "未模拟乘客让行", 18, MUTED)
    text(draw, (48, 678), "预览尺寸：轿厢2.4×2.4 m；机器人0.9×0.9 m；均非现场实测。", 16, MUTED)
    return image


def encode_clip(path, scene, code, trajectory, fps, seconds):
    command = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps), "-i", "pipe:0", "-an",
               "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", "-threads", "2", str(path)]
    encoder = subprocess.Popen(command, stdin=subprocess.PIPE)
    frame_log = []
    try:
        for frame in range(round(fps * seconds)):
            t = frame / fps
            location = at_distance(trajectory, max(t - 2, 0) * GEOMETRY.robot_speed_m_s)
            if not clear_position(location, scene["people"]):
                raise AssertionError(f"Footprint collision at frame {frame}")
            encoder.stdin.write(render_frame(scene, code, trajectory, t).tobytes())
            frame_log.append(dict(frame=frame, time_s=t, x_m=location[0], y_m=location[1]))
    finally:
        encoder.stdin.close()
        status = encoder.wait()
    if status:
        raise RuntimeError(f"ffmpeg failed with status {status}")
    return frame_log


def gallery(output, manifest):
    cards = []
    for scene in SCENES:
        clips = [entry for entry in manifest if entry["scene_id"] == scene["scene_id"]]
        videos = "".join(
            f'<div><h3>版本 {entry["code"]}</h3><video controls preload="metadata" '
            f'poster="{entry["poster"]}" src="{entry["video"]}"></video>'
            f'<a href="{entry["video"]}">打开视频</a></div>' for entry in clips)
        cards.append(f'<section><h2>{scene["scene_id"]} {html.escape(scene["description"])}</h2>'
                     f'<div class="clips">{videos}</div></section>')
    source = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>轿厢站位行为预览</title><style>
body{font:16px/1.7 system-ui,sans-serif;margin:32px auto;max-width:1260px;color:#233641;background:#f4f6f8;padding:0 20px}
h1{font-size:27px}h2{font-size:21px}h3{font-size:17px}.clips{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
video{width:100%;background:white;border-radius:8px}section{background:white;padding:16px 24px;border-radius:12px;margin:24px 0}
a{color:#377d85}.note{border-left:4px solid #d7ad79;padding:10px 20px;background:#fffaf2}img{max-width:100%}
@media(max-width:850px){.clips{grid-template-columns:1fr}}
</style><h1>轿厢站位行为预览</h1>
<p>门位于1、2之间正中，按钮位于门右侧。1、2靠门，3、4在后排。四个编号表示大尺寸机器人的候选停驻区域；乘客使用独立位置，不按机器人四宫格计数。</p>
<p class="note">这是依据布局描述制作的仿真预览，不是现场复现、正式问卷素材或新实验结果。轿厢2.4×2.4 m、机器人0.9×0.9 m、门净宽1.10 m均为假设，须按实测尺寸校准。</p>
<p>每个场景的三个版本共享人员位置、机器人速度（0.9 m/s）、静态避障规划器、镜头与12秒时长；策略名称不显示在视频中。保留不同策略做出相同选择的版本，不筛选“更有优势”的镜头。版本字母逐场景轮换，不代表固定策略。</p>
<p>前2秒为单次观测，随后执行已冻结策略。乘客保持静止，门保持开启，不模拟未来人流或乘客让行。机器人以不旋转的矩形轮廓进行静态碰撞检查；这不是动态导航安全性验证，也没有模拟机械臂按键。</p>
<p><strong>四宫格的验证边界：</strong>现有第三项对2×2四个候选都为0.5，不能用这些视频证明第三项有效。正式研究前还需确定问题、播放顺序、独立参与者与伦理流程。本预览不提供人类偏好评分。</p>
''' + "\n".join(cards) + '</html>'
    (output / "index.html").write_text(source, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "independent_robot_behavior_preview_v1")
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--seconds", type=float, default=12)
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    if args.fps <= 0 or args.seconds <= 2:
        raise ValueError("A positive FPS and duration above two seconds are required")
    output = args.output.resolve()
    public, private = output / "viewer", output / "researcher"
    for directory in (public / "clips", public / "posters", private / "frame_logs"):
        directory.mkdir(parents=True, exist_ok=True)
    bundle = joblib.load(MODEL_PATH)
    if bundle["features"] != FEATURES:
        raise ValueError("Frozen model's feature protocol changed")
    weights = np.asarray(json.loads(WEIGHTS_PATH.read_text())["weights"]["ours"])
    assert np.allclose(weights, (0.15, 0.75, 0.10))
    learner = bundle["models"]["pairwise_ltr"]
    terms, mapping, trajectories, public_manifest = [], [], [], []
    # One seeded base permutation, then rotate so a version never denotes one
    # fixed policy across all three scenes. Mapping is researcher-only.
    base_order = list(POLICIES)
    random.Random(20261105).shuffle(base_order)
    for scene_index, scene in enumerate(SCENES):
        frame, paths = candidate_records(scene)
        terms.extend(frame.to_dict("records"))
        order = base_order[scene_index:] + base_order[:scene_index]
        for code, policy in zip("ABC", order):
            chosen, scores = choose(frame, policy, learner, weights)
            path = paths[chosen]
            arrival = 2 + path_length(path) / GEOMETRY.robot_speed_m_s
            if arrival >= args.seconds - 1:
                raise ValueError("Clip must include at least one second after arrival")
            name = f"{scene['scene_id']}_{code}"
            mapping.append(dict(scene_id=scene["scene_id"], code=code, policy=policy,
                chosen_candidate=chosen, navigation_length_m=path_length(path),
                arrival_from_video_start_s=arrival,
                scores=json.dumps([float(value) for value in scores]),
                candidates=json.dumps(frame.candidate.tolist()),
                weights=json.dumps(weights.tolist()) if policy == "ours" else ""))
            trajectories.append(dict(scene_id=scene["scene_id"], code=code,
                chosen_candidate=chosen, path_m=path))
            manifest_entry = dict(scene_id=scene["scene_id"], code=code,
                video=f"clips/{name}.mp4", poster=f"posters/{name}.jpg")
            public_manifest.append(manifest_entry)
            render_frame(scene, code, path, 0).save(public / manifest_entry["poster"], quality=92)
            if not args.plan_only:
                logs = encode_clip(public / manifest_entry["video"], scene, code, path,
                                   args.fps, args.seconds)
                write_rows(private / "frame_logs" / f"{name}.csv", logs)
            print(f"{name}: {policy} -> candidate {chosen}, {path_length(path):.3f} m", flush=True)
    write_rows(private / "policy_mapping.csv", mapping)
    write_rows(private / "candidate_terms.csv", terms)
    dump(private / "trajectories.json", trajectories)
    dump(private / "scenes.json", SCENES)
    duplicates = {}
    for scene in SCENES:
        entries = [entry for entry in mapping if entry["scene_id"] == scene["scene_id"]]
        duplicates[scene["scene_id"]] = {str(candidate): [entry["policy"] for entry in entries
            if entry["chosen_candidate"] == candidate]
            for candidate in sorted({entry["chosen_candidate"] for entry in entries})}
    dump(private / "protocol.json", dict(
        status="illustrative preview, not formal experiment or site reconstruction",
        assumptions=asdict(GEOMETRY), human_grid="3x3 physical references at 0.4/1.2/2.0 m",
        robot_candidates_user_numbering=GEOMETRY.candidates,
        user_confirmed=["door centered between 1 and 2", "button to right of door",
                        "1/2 front, 3/4 rear", "robot 2x2 candidates, people finer 3x3"],
        model_source=str(MODEL_PATH.relative_to(ROOT)),
        formula_weight_source=str(WEIGHTS_PATH.relative_to(ROOT)),
        frozen_training_fold="repeat_00_fold_0 chosen by index before examining these scenes",
        model_features=FEATURES, weights=weights.tolist(), context_cost_all_candidates=0.5,
        plans_selected_without_questionnaire_or_outcome_labels=True,
        unchanged_files="existing simulator, formulas, experiment results and LaTeX",
        identical_decisions_by_scene=duplicates, fps=args.fps, duration_s=args.seconds,
        missing_site_measurements=["cabin width/depth", "door clear opening", "button position",
                                   "robot footprint/turning envelope", "real passenger positions"],
        limitations=["static humans and open door", "axis-aligned translation, no turning model",
                     "no button pressing or arm reach", "no HRI preference or comfort outcomes",
                     "2x2 context term is constant; cannot validate term3 effectiveness",
                     "continuous footprint feasibility differs from old coarse-grid benchmark filter"]
    ))
    gallery(public, public_manifest)
    render_frame(SCENES[0], "布局示意", [], 0, schematic=True).save(output / "layout_preview.png")
    montage = Image.new("RGB", (WIDTH, HEIGHT), BG)
    for index, scene in enumerate(SCENES):
        for column, code in enumerate("ABC"):
            record = next(row for row in trajectories if row["scene_id"] == scene["scene_id"] and row["code"] == code)
            tile = render_frame(scene, code, record["path_m"], args.seconds - 1).resize((WIDTH // 3, HEIGHT // 3))
            montage.paste(tile, (column * (WIDTH // 3), index * (HEIGHT // 3)))
    montage.save(output / "contact_sheet.png")
    if not args.plan_only:
        with zipfile.ZipFile(output / "viewer_preview.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(public.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(public))
    print(f"Output: {output}", flush=True)


if __name__ == "__main__":
    main()
