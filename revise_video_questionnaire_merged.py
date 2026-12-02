#!/usr/bin/env python3
"""Compact frozen v2 trajectories and assemble captioned scene compilations.

No policy is reselected or fitted. Old video_questionnaire_v2 stays unchanged.
Uses its stored trajectories and the shared drawing/style helpers only.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
from pathlib import Path
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Cm

import generate_video_questionnaire as base

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "video_questionnaire_v2"
FPS = base.PARAM.fps
INTRO_FRAMES = 2 * FPS
RATING_FRAMES = 2 * FPS
FINAL_HOLD_S = 1.5
FLOW_GAP_S = 0.8
FONT_LARGE = ImageFont.truetype(base.FONT_PATH, 48)
FONT_MEDIUM = ImageFont.truetype(base.FONT_PATH, 30)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def timestamp(seconds):
    milliseconds = round(seconds * 1000)
    return f"{milliseconds // 60000:02d}:{milliseconds // 1000 % 60:02d}.{milliseconds % 1000:03d}"


def encoder(path):
    return subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{base.WIDTH}x{base.HEIGHT}", "-r", str(FPS), "-i", "pipe:0", "-an",
        "-c:v", "libx264", "-profile:v", "high", "-level:v", "3.1",
        "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p", "-g", "30",
        "-keyint_min", "30", "-sc_threshold", "0", "-bf", "0", "-threads", "2",
        "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)


def finish_encoder(process):
    process.stdin.close()
    status = process.wait()
    if status:
        raise RuntimeError(f"Video encoding failed with exit code {status}")


def render_action(scene, version, trajectory, flow_start, time):
    frame = base.render(scene, version, trajectory["robot_path_m"], None, time)
    path = trajectory.get("incoming_human_path_m")
    if path and time >= flow_start:
        person_position = base.along(path, (time - flow_start) * base.PARAM.human_speed_m_s)
        base.person(ImageDraw.Draw(frame), scene, person_position)
    return frame


def render_card(scene, order, index, ending=False):
    image = Image.new("RGB", (base.WIDTH, base.HEIGHT), base.BG)
    draw = ImageDraw.Draw(image)
    version = order[index]
    base.label(draw, (72, 46), "乘梯行为评价 · 场景合辑", 25, base.MUTED)
    base.label(draw, (1208, 60), scene["id"], 25, anchor="ra")
    draw.rounded_rectangle((152, 150, 1128, 595), 22, fill="white", outline="#DAE4E8", width=2)
    draw.text((640, 207), f"{scene['id']}  ·  {scene['title']}", font=FONT_MEDIUM, fill=base.INK, anchor="mm")
    title = f"版本 {version} 播放完毕" if ending else f"第 {index + 1} / 3 段  ·  版本 {version}"
    draw.text((640, 298), title, font=FONT_LARGE, fill=base.INK, anchor="mm")
    if ending:
        subtitle = "请暂停视频，完成这个版本的三项评分"
        detail = (f"评分后继续：第 {index + 2} / 3 段 · 版本 {order[index + 1]}"
                  if index < 2 else "随后完成本场景的总体偏好选择")
    else:
        subtitle = f"即将播放 {scene['id']}-{version}"
        detail = "请设想你位于画面中标记 P 的乘客位置"
    base.label(draw, (640, 382), subtitle, 25, base.MUTED, "mm")
    base.label(draw, (640, 432), detail, 22, base.MUTED, "mm")
    for slot, code in enumerate(order):
        x = 510 + slot * 130
        active = slot == index
        draw.rounded_rectangle((x - 43, 489, x + 43, 548), 11,
                               fill="#E0EEEE" if active else "#F1F4F6",
                               outline=base.ROBOT if active else "#DCE4E8", width=2)
        base.label(draw, (x, 519), code, 25, anchor="mm")
    base.label(draw, (640, 653), "网页会在评分提示处自动暂停；单独播放时请手动暂停。", 18, base.MUTED, "mm")
    return image


def encode_card(path, frame, frame_count):
    process = encoder(path)
    pixels = frame.tobytes()
    try:
        for _ in range(frame_count):
            process.stdin.write(pixels)
    finally:
        finish_encoder(process)


def encode_action(path, scene, version, trajectory, timing, log_path):
    process = encoder(path)
    rows = []
    try:
        for frame_index in range(timing["action_frames"]):
            time = frame_index / FPS
            robot = base.along(trajectory["robot_path_m"], max(time - base.PARAM.observation_duration_s, 0)
                               * base.PARAM.robot_speed_m_s)
            if not base.robot_clear(scene, robot):
                raise AssertionError("Stored robot path failed static footprint check")
            human = None
            human_path = trajectory.get("incoming_human_path_m")
            if human_path and time >= timing["flow_start_s"]:
                human = base.along(human_path, (time - timing["flow_start_s"]) * base.PARAM.human_speed_m_s)
                if base.distance_to_rectangle(human, robot, base.PARAM.robot_width_m / 2,
                        base.PARAM.robot_length_m / 2) < base.PARAM.human_radius_m:
                    raise AssertionError("Incoming passenger overlaps robot")
            process.stdin.write(render_action(scene, version, trajectory, timing["flow_start_s"], time).tobytes())
            rows.append(dict(frame=frame_index, time_s=time, robot_x_m=robot[0], robot_y_m=robot[1],
                             incoming_x_m="" if human is None else human[0],
                             incoming_y_m="" if human is None else human[1]))
    finally:
        finish_encoder(process)
    base.csv_file(log_path, rows)


def timing_plan(trajectories):
    by_id = {row["clip_id"]: row for row in trajectories}
    records = {}
    for scene in base.SCENES + base.PRACTICE:
        ids = [key for key in by_id if key.startswith(scene["id"] + "_")]
        arrivals = {key: base.PARAM.observation_duration_s + base.path_length(by_id[key]["robot_path_m"])
                    / base.PARAM.robot_speed_m_s for key in ids}
        flow_start, flow_end = None, None
        if scene.get("flow"):
            flow_start = math.ceil((max(arrivals.values()) + FLOW_GAP_S) * FPS) / FPS
            flow_end = flow_start + max(base.path_length(by_id[key]["incoming_human_path_m"])
                                        / base.PARAM.human_speed_m_s for key in ids)
        for clip_id in ids:
            event_end = flow_end if flow_end is not None else arrivals[clip_id]
            frames = math.ceil((event_end + FINAL_HOLD_S) * FPS)
            records[clip_id] = dict(clip_id=clip_id, robot_arrival_s=arrivals[clip_id],
                flow_start_s=flow_start, flow_end_s=flow_end, action_frames=frames,
                action_duration_s=frames / FPS, source_duration_s=base.PARAM.duration_s,
                terminal_event_hold_s=frames / FPS - event_end,
                source_flow_start_s=base.PARAM.flow_start_s if scene.get("flow") else None)
    return records


def assemble(private, public, scene, order, timing, skip_existing=False):
    name = f"{scene['id']}_{order}"
    directory = private / "assembly"
    paths, chapters, cursor = [], [], 0
    for index, version in enumerate(order):
        begin = directory / f"{name}_{index}_intro.mp4"
        ending = directory / f"{name}_{index}_rating.mp4"
        if not skip_existing or not begin.exists():
            encode_card(begin, render_card(scene, order, index), INTRO_FRAMES)
        if not skip_existing or not ending.exists():
            encode_card(ending, render_card(scene, order, index, True), RATING_FRAMES)
        action = private / "action_clips" / f"{scene['id']}_{version}.mp4"
        action_frames = timing[f"{scene['id']}_{version}"]["action_frames"]
        chapter = dict(version=version, segment_number=index + 1, start_s=cursor / FPS,
            action_start_s=(cursor + INTRO_FRAMES) / FPS,
            action_end_s=(cursor + INTRO_FRAMES + action_frames) / FPS,
            pause_s=(cursor + INTRO_FRAMES + action_frames + 3) / FPS,
            end_s=(cursor + INTRO_FRAMES + action_frames + RATING_FRAMES) / FPS)
        chapters.append(chapter)
        paths.extend((begin, action, ending))
        cursor += INTRO_FRAMES + action_frames + RATING_FRAMES
    playlist = directory / f"{name}.txt"
    playlist.write_text("".join("file '" + str(path.resolve()).replace("'", "'\\''") + "'\n" for path in paths), encoding="utf-8")
    metadata = directory / f"{name}.ffmeta"
    metadata.write_text(";FFMETADATA1\ntitle=" + scene["id"] + "场景合辑\n" + "".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(ch['start_s'] * 1000)}\n"
        f"END={round(ch['end_s'] * 1000)}\ntitle={scene['id']}-版本{ch['version']}\n" for ch in chapters), encoding="utf-8")
    target = public / "videos" / f"{name}.mp4"
    if not skip_existing or not target.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(playlist),
            "-f", "ffmetadata", "-i", str(metadata), "-map", "0:v:0", "-map_metadata", "1",
            "-map_chapters", "1", "-c:v", "copy", "-movflags", "+faststart", str(target)], check=True)
    return dict(scene_id=scene["id"], order=order, file=f"videos/{name}.mp4",
                duration_s=cursor / FPS, frames=cursor, segments=chapters)


def replace_span(source, start, end, replacement):
    first, last = source.index(start), source.index(end)
    if last <= first:
        raise ValueError("Invalid template replacement range")
    return source[:first] + replacement + "\n" + source[last:]


NEW_PLAYER_JS = r'''
function showScene(){const tr=S.trials[S.trial],id=tr.scene_id,scene=C.scenes[id];
app.innerHTML=`<div class="progress"><span id="progressFill"></span></div><div class="card"><h2>场景 ${S.trial+1}/4 · ${id} 场景合辑</h2>
<p>${scene.stage==='Q'?`机器人当前在${scene.current_floor}层，目标为${scene.target_floor}层。`:'机器人进入轿厢并选择站位。'} 请设想自己位于P的位置。</p>
<p>合辑顺序：${tr.codes.join(' → ')}。每个版本结束会自动暂停；请评分后继续。</p>
<video id="vid" controls playsinline preload="metadata" poster="stills/${id}.jpg" src="${tr.video_file}"></video>
<button id="replay" onclick="replaySegment()">重看当前版本</button><div id="segmentPanel"></div></div>`;
const v=document.getElementById('vid');v.addEventListener('timeupdate',onVideoTime);
v.addEventListener('seeking',()=>{const ch=activeChapter();if(v.currentTime<ch.start_s-.15||v.currentTime>ch.pause_s+.7){v.currentTime=Math.max(ch.start_s,Math.min(v.currentTime,ch.pause_s));}if(S.watch)S.watch.lastTime=null;});
v.addEventListener('ended',onVideoTime);setSegment(false);}
function activeChapter(){return S.trials[S.trial].segments[S.clip];}
function setSegment(play){const tr=S.trials[S.trial],ch=activeChapter(),id=tr.scene_id,scene=C.scenes[id];
S.watch={ended:false,played_seconds:0,replays:0,lastTime:null,clipOpenedAt:performance.now()};
document.getElementById('progressFill').style.width=((S.trial*3+S.clip)/12*100)+'%';
document.getElementById('segmentPanel').innerHTML=`<h3>当前评价：${id}-${ch.version} · 第 ${S.clip+1}/3 段</h3>
<p id="watchState" class="muted">请播放至本版本的评分提示卡，视频会自动暂停。</p><label><input type="checkbox" id="broken"> 本版本无法正常播放</label>
${C.items.map((item,i)=>`<div class="rating"><strong>${i+1}. ${esc(item[scene.stage==='Q'?'text_q':'text_p'])}</strong><div class="options">${[1,2,3,4,5,6,7,'NA'].map(value=>`<label><input type="radio" name="${item.key}" value="${value}">${value}</label>`).join('')}</div></div>`).join('')}
<small>1非常不同意 · 2不同意 · 3比较不同意 · 4中立 · 5比较同意 · 6同意 · 7非常同意；NA无法判断。</small>
<div class="field"><label>理由或播放异常（可选）<textarea id="comment"></textarea></label></div>
<button class="primary" id="next" onclick="saveClip()" disabled>${S.clip<2?'保存评分，播放下一版本':'保存评分，填写总体偏好'}</button>`;
document.getElementById('broken').addEventListener('change',event=>document.getElementById('next').disabled=!(S.watch.ended||event.target.checked));
const v=document.getElementById('vid');v.pause();v.currentTime=ch.start_s;if(play)v.play().catch(()=>{document.getElementById('watchState').textContent='请点击视频播放按钮继续。';});}
function onVideoTime(){if(!S.watch||!document.getElementById('segmentPanel'))return;const v=document.getElementById('vid'),ch=activeChapter(),now=v.currentTime;
if(S.watch.lastTime!==null){let dt=now-S.watch.lastTime;if(dt>0&&dt<.7&&!v.seeking)S.watch.played_seconds+=dt;}S.watch.lastTime=now;
if(now>=ch.pause_s-.025){v.pause();if(!S.watch.ended){S.watch.ended=true;document.getElementById('watchState').textContent='当前版本已播放完毕，已自动暂停。请评分后继续，可重看本版本。';document.getElementById('next').disabled=false;}}}
function replaySegment(){const v=document.getElementById('vid');S.watch.replays++;S.watch.lastTime=null;v.currentTime=activeChapter().start_s;v.play().catch(()=>{});}
function saveClip(){const broken=document.getElementById('broken').checked;if(!S.watch.ended&&!broken){alert('请先播放完整个当前版本；播放异常可单独标记。');return;}const ratings={};
for(const item of C.items){const selected=document.querySelector(`input[name="${item.key}"]:checked`);if(!selected){alert('请回答全部三题；无法判断可选NA。');return;}ratings[item.key]=selected.value==='NA'?null:Number(selected.value);}
const tr=S.trials[S.trial],ch=activeChapter();document.getElementById('vid').pause();
S.ratings.push({scene_id:tr.scene_id,stage:tr.stage,version:ch.version,global_order:S.trial*3+S.clip+1,within_scene_order:S.clip+1,...ratings,playback_problem:broken,comment:document.getElementById('comment').value,watch:{...S.watch,clipOpenedAt:undefined},elapsed_on_page_s:(performance.now()-S.watch.clipOpenedAt)/1000,merged_video_file:tr.video_file,segment_start_s:ch.start_s,segment_pause_s:ch.pause_s});
if(++S.clip<3){setSegment(true);}else{preference();}}
'''


def create_web(public, forms, merged):
    source = base.WEB_TEMPLATE
    source = source.replace("你将观看2段练习和12段正式视频", "你将观看2段练习和4条正式场景合辑，每条包含3个版本")
    source = source.replace('src="clips/${id}_practice.mp4"', 'src="videos/${id}_practice.mp4"')
    source = source.replace("else{showClip();}", "else{showScene();}")
    source = replace_span(source, "function showClip(){", "function preference(){", NEW_PLAYER_JS)
    source = source.replace("if(++S.trial<4){showClip();}", "if(++S.trial<4){showScene();}")
    source = source.replace("已完成12段正式视频与4次总体偏好", "已完成4条场景合辑中的12个版本评价与4次总体偏好")
    source = source.replace("'playback_problem','ended'", "'merged_video_file','segment_start_s','segment_pause_s','playback_problem','ended'")
    payload = dict(schema_version="video_questionnaire_v3_merged", forms=forms,
        scenes={scene["id"]: {key: scene[key] for key in ("stage", "title", "current_floor", "target_floor") if key in scene}
                for scene in base.SCENES}, items=base.ITEMS)
    (public / "index.html").write_text(source.replace("__CONFIG__", json.dumps(payload, ensure_ascii=False)), encoding="utf-8")
    sections = []
    for scene in base.SCENES:
        sid = scene["id"]
        initial = merged[f"{sid}_ABC"]
        sections.append(f'<section><h2>{sid} {scene["title"]}</h2><label>播放顺序 '
            f'<select onchange="changeOrder(\'{sid}\',this.value)">' + "".join(
            f'<option>{"".join(order)}</option>' for order in itertools.permutations("ABC")) + '</select></label>'
            f'<video id="video-{sid}" controls preload="metadata" poster="stills/{sid}.jpg" src="{initial["file"]}"></video>'
            f'<p id="time-{sid}"></p></section>')
    gallery = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>乘梯行为场景合辑预览</title>
<style>body{font:16px/1.7 system-ui,sans-serif;max-width:1080px;margin:30px auto;padding:0 22px;background:#f5f7f9;color:#263d49}h1{font-size:27px}h2{font-size:22px}section{background:white;border:1px solid #dce4e9;border-radius:12px;padding:20px 26px;margin:24px 0}video{display:block;width:100%;margin-top:14px}select{font:inherit;padding:5px 12px}a{color:#417d83}</style>
<h1>乘梯行为场景合辑预览</h1><p>每条合辑包含同一场景的三个版本，切换处有场景、段号和版本文字提示。这里只预览，不收集评价；请勿让正式参与者提前看完全部场景。</p>
<p>每位参与者按分配问卷只观看4条合辑。<a href="index.html">进入分段自动暂停的问卷</a>。单独用播放器或本页观看时，请按片尾提示手动暂停评分。</p>
''' + "\n".join(sections) + '<script>const M=' + json.dumps(merged, ensure_ascii=False) + ''';
function changeOrder(sid,order){const item=M[sid+'_'+order];const video=document.getElementById('video-'+sid);video.pause();video.src=item.file;
document.getElementById('time-'+sid).textContent=item.segments.map(ch=>ch.version+'：'+ch.start_s.toFixed(1)+'–'+ch.end_s.toFixed(1)+'秒').join('；')+'。合辑总长 '+item.duration_s.toFixed(1)+' 秒。';}
for(const sid of Object.keys(M).filter(k=>k.endsWith('_ABC')).map(k=>k.slice(0,-4)))changeOrder(sid,'ABC');</script></html>'''
    (public / "gallery.html").write_text(gallery, encoding="utf-8")


def update_word(public, private, forms, timings, mapping):
    replacements = {
        "你将观看2段练习视频和12段正式视频": "你将观看2段练习视频和4条正式场景合辑，每条包含3个版本",
        "正式视频请按每页列出的顺序观看，允许重播。看完每段立即填写三项评分；看完同场景全部三段后再填写偏好。":
            "每个场景只打开一条合辑。切换提示卡会标明场景、段号与版本。每个版本结束请暂停，立即填写该版本三项评分，再继续；三个版本全部看完后填写总体偏好。网页会自动暂停，单独用播放器请手动暂停。",
        "每段看完立即填写该列。": "出现该版本的片尾评分提示时，请暂停并填写对应列。",
    }
    for form_name, trials in forms.items():
        document = Document(SOURCE / "受试者材料" / "word" / f"视频问卷_{form_name}.docx")
        count = 0
        for paragraph in document.paragraphs:
            if paragraph.text.startswith("播放顺序："):
                trial = trials[count]
                paragraph.clear()
                paragraph.add_run("场景合辑：")
                base.hyperlink(paragraph, trial["scene_id"] + "（" + "→".join(trial["codes"]) + "）",
                               "../" + trial["video_file"])
                paragraph.add_run("\n章节起点：" + "；".join(
                    f"版本{ch['version']} {timestamp(ch['start_s'])}" for ch in trial["segments"]) + "。")
                count += 1
            else:
                text = paragraph.text
                for old, new in replacements.items():
                    text = text.replace(old, new)
                if text != paragraph.text:
                    paragraph.text = text
        assert count == 4
        referenced = {element.get(base.qn("r:id")) for element in document._element.iter(base.qn("w:hyperlink"))}
        for relation_id, relation in list(document.part.rels.items()):
            if relation.is_external and relation.target_ref.startswith("../clips/"):
                if relation_id not in referenced:
                    del document.part.rels[relation_id]
                else:
                    relation._target = relation.target_ref.replace("../clips/", "../videos/")
        for shape in document.inline_shapes:
            ratio = shape.height / shape.width
            shape.width = Cm(15.5)
            shape.height = round(shape.width * ratio)
        document.core_properties.title = f"乘梯行为视频评价问卷 {form_name} 场景合辑版"
        document.save(public / "word" / f"视频问卷_{form_name}.docx")
    document = Document(SOURCE / "研究者材料" / "实验实施说明_研究者版.docx")
    updates = {
        "每人4个场景、12段正式视频。": "每人4个场景，每场景一条合辑，合辑内依次含3个版本，共12个行为版本。",
        "每段播放完再回答三题": "同一合辑逐版本播放，网页在评分卡自动暂停，回答三题后继续下一版本",
        "P03/P04在第8秒有一位乘客进入": "P03/P04在本版动作片段第5.4秒有一位乘客进入（上一版为第8秒）",
    }
    for paragraph in document.paragraphs:
        text = paragraph.text
        for old, new in updates.items():
            text = text.replace(old, new)
        if text != paragraph.text:
            paragraph.text = text
    document.add_heading("合辑版剪辑和播放规则", 1)
    for paragraph in (
        "本版保留上一版全部场景、策略选择、机器人轨迹和行走速度，不重新搜索权重，不按模型表现删镜头；video_questionnaire_v2及原论文结果均未修改。",
        "静态片段按机器人停稳后1.5秒结束，并向上取整到视频帧；后续进人场景按三版本中最晚机器人到位时间加0.8秒确定统一进人时刻，再保留最长进人过程与1.5秒终态。同一场景三版本进人时刻一致，乘客路径和速度不变；这是展示时序修改，不是新仿真性能成绩。",
        "每个版本前增加2秒提示卡，标明场景、版本和第几段；后增加2秒评分提示卡。受试者素材只显示A/B/C，不显示Ours或基线名称。具体对应沿用本说明中的映射表及policy_mapping.csv。",
        "为保留12种问卷的顺序平衡，8个场景各有6种合辑顺序，共48个正式合辑文件。这些是相同刺激的顺序变体，不是新增48个实验场景。每位参与者只按分配版本打开4个文件，另有2段练习。",
        "网页使用一个场景播放器连续播放三个版本，在每段评分卡起始后约0.2秒自动暂停；提交当前评分后继续同一文件下一段。Word写有匹配的合辑链接与章节时间，单独播放时必须手动暂停。",
        "本版评分量不变：每人36个单项评分和4次总体偏好。不同条件短片时长可因实际移动距离不同而不同，不强求16秒；不能将合辑长度解释为完整乘梯耗时。正式发放前仍需预测试及机构要求确认。",
        "旧版和本版的展示时序不同，应明确记录问卷版本；若已有旧版回答，不要不加区分地并入同一确认性分析。旧素材仅作历史留存，正式发放请使用同一选定版本。",
    ):
        document.add_paragraph(paragraph)
    document.add_heading("动作片段时长记录", 1)
    table = document.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, value in zip(table.rows[0].cells, ("片段", "机器人到位 秒", "本版动作 秒", "后续进人 秒")):
        cell.text = value
    for clip_id, entry in timings.items():
        cells = table.add_row().cells
        values = (clip_id, f"{entry['robot_arrival_s']:.2f}", f"{entry['action_duration_s']:.2f}",
                  "无" if entry["flow_start_s"] is None else f"{entry['flow_start_s']:.2f}")
        for cell, value in zip(cells, values):
            cell.text = value
    document.save(private / "实验实施说明_研究者版.docx")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "video_questionnaire_v3_merged")
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--documents-only", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    public, private = output / "受试者材料", output / "研究者材料"
    for path in (public / "videos", public / "stills", public / "word", private / "action_clips",
                 private / "frame_logs", private / "assembly"):
        path.mkdir(parents=True, exist_ok=True)
    source_private = SOURCE / "研究者材料"
    trajectories = read_json(source_private / "trajectories.json")
    by_id = {row["clip_id"]: row for row in trajectories}
    mapping = list(csv.DictReader((source_private / "policy_mapping.csv").open(encoding="utf-8-sig")))
    timing = timing_plan(trajectories)
    for filename in ("policy_mapping.csv", "candidate_inputs_and_terms.csv", "candidate_policy_scores.csv", "scenes.json"):
        shutil.copy2(source_private / filename, private / filename)
    for path in (SOURCE / "受试者材料" / "stills").glob("*.jpg"):
        shutil.copy2(path, public / "stills" / path.name)
    for clip_id, entry in timing.items():
        scene = base.BY_ID[clip_id.split("_")[0]]
        version = clip_id.split("_", 1)[1]
        path = private / "action_clips" / f"{clip_id}.mp4"
        if not args.documents_only and not (args.skip_existing and path.exists()):
            encode_action(path, scene, version, by_id[clip_id], entry, private / "frame_logs" / f"{clip_id}.csv")
        if version == "practice" and path.exists():
            shutil.copy2(path, public / "videos" / path.name)
        print(f"{clip_id}: {entry['action_duration_s']:.3f}s (was 16s), flow={entry['flow_start_s']}", flush=True)
    merged = {}
    if args.documents_only:
        merged = read_json(private / "merged_manifest.json")
    else:
        for scene in base.SCENES:
            for letters in itertools.permutations("ABC"):
                order = "".join(letters)
                entry = assemble(private, public, scene, order, timing, args.skip_existing)
                merged[f"{scene['id']}_{order}"] = entry
            print(f"Merged {scene['id']}: six balanced orders", flush=True)
    forms = read_json(source_private / "presentation_orders.json")
    for trials in forms.values():
        for trial in trials:
            entry = merged[f"{trial['scene_id']}_{''.join(trial['codes'])}"]
            trial.update(video_file=entry["file"], duration_s=entry["duration_s"], segments=entry["segments"])
    base.dump(private / "merged_manifest.json", merged)
    base.dump(private / "presentation_orders.json", forms)
    base.dump(private / "compact_trajectories.json", trajectories)
    base.csv_file(private / "timing_edits.csv", list(timing.values()))
    base.csv_file(private / "presentation_orders.csv", [dict(form=name, scene_order=index + 1,
        scene_id=trial["scene_id"], order="".join(trial["codes"]), merged_video_file=trial["video_file"],
        duration_s=trial["duration_s"]) for name, trials in forms.items() for index, trial in enumerate(trials)])
    base.csv_file(private / "response_template_empty.csv", [], fields=["participant_id", "form", "scene_id", "stage",
        "version", "global_order", "within_scene_order", *[item["key"] for item in base.ITEMS],
        "merged_video_file", "segment_start_s", "segment_pause_s", "preference", "playback_problem", "comment"])
    source_protocol = read_json(source_private / "protocol.json")
    source_protocol.update(schema_version="video_questionnaire_v3_merged", source_script=Path(__file__).name,
        previous_source="video_questionnaire_v2 (preserved unchanged)", unique_main_behavior_versions=24,
        unique_scenes=8, main_compilation_files=48, per_participant_compilations=4,
        intro_card_s=INTRO_FRAMES / FPS, rating_card_s=RATING_FRAMES / FPS,
        final_event_hold_s=FINAL_HOLD_S, unified_duration_s=None,
        flow_timing="ceil((latest robot arrival + 0.8) * fps)/fps; same across versions of a scene",
        no_refitting_or_policy_or_path_changes=True, template_word_render_not_verified_in_office=True,
        form_movie_duration_s={name: sum(trial["duration_s"] for trial in trials) for name, trials in forms.items()})
    source_protocol["parameters"] = {**source_protocol["parameters"], "flow_start_s": "scene-dependent: 5.4s for P03/P04", "duration_s": "event-based"}
    base.dump(private / "protocol.json", source_protocol)
    create_web(public, forms, merged)
    update_word(public, private, forms, timing, mapping)
    render_card(base.BY_ID["Q01"], "ABC", 1).save(output / "切换提示卡示例.png")
    render_card(base.BY_ID["Q01"], "ABC", 0, True).save(output / "评分提示卡示例.png")
    base.archive_folder(output / "受试者材料_合辑版.zip", public)
    base.archive_folder(output / "完整材料_合辑版_含研究者映射.zip", output)
    print(f"Output: {output}", flush=True)


if __name__ == "__main__":
    main()
