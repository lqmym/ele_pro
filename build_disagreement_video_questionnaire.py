#!/usr/bin/env python3
"""Build v4 controlled policy-disagreement stimuli with corrected geometry.

Selection uses candidate-choice disagreement, never trip time or human ratings.
Learner checkpoints, formula responses and weights are frozen. Old versions stay.
"""
from __future__ import annotations
import argparse
import csv
from dataclasses import replace
import itertools
import json
import math
from pathlib import Path
import random
import shutil

import joblib
import numpy as np
import pandas as pd
from PIL import ImageDraw
from docx import Document

import generate_video_questionnaire as b
import revise_video_questionnaire_merged as m

ROOT = Path(__file__).resolve().parent
OLD = ROOT / "video_questionnaire_v3_merged"
POLICIES = ("ours", "learning", "heuristic")
ORIGINAL_RENDER, ORIGINAL_CARD, ORIGINAL_START = b.render, m.render_card, b.start_position


def configure():
    b.PARAM = replace(b.PARAM, cabin_button_x_m=.4)
    b.start_position = lambda scene: ((1.5 * b.PARAM.queue_door_pitch_m, 4.5)
                                    if scene["stage"] == "Q" else ORIGINAL_START(scene))
    b.observer_index = lambda scene: -1
    b.ITEMS = [dict(item) for item in b.ITEMS]
    b.ITEMS[1].update(text_q="如果与这样的机器人共同乘坐电梯，我会感到舒适。",
                      text_p="如果与这样的机器人共同乘坐电梯，我会感到舒适。")
    b.render = render_without_observer
    m.render_card = card_without_observer


def render_without_observer(scene, code, path, human_path, time):
    image = ORIGINAL_RENDER(scene, code, path, human_path, time)
    draw = ImageDraw.Draw(image)
    draw.rectangle((38, 201, 319, 249), fill=b.BG)
    b.label(draw, (46, 210), "请从观察者角度评价机器人行为", 17, b.MUTED)
    draw.rectangle((38, 352, 319, 398), fill=b.BG)
    return image


def card_without_observer(scene, order, index, ending=False):
    image = ORIGINAL_CARD(scene, order, index, ending)
    if not ending:
        draw = ImageDraw.Draw(image)
        draw.rectangle((165, 410, 1115, 456), fill="white")
        b.label(draw, (640, 432), "请根据当前场景评价机器人行为", 22, b.MUTED, "mm")
    return image


def raw_frame(scene):
    """Cheap proposal scoring; final candidates are rechecked with footprint A*."""
    if scene["stage"] == "Q":
        distances = [math.dist(b.start_position(scene), (c * b.PARAM.queue_door_pitch_m, 0)) for c in range(3)]
        desired = 1 if scene["target_floor"] > scene["current_floor"] else -1
        rows = []
        for c in range(3):
            delta = abs(scene["floors"][c] - scene["current_floor"]) / max(scene["current_floor"]-1, 12-scene["current_floor"])
            conflict = int((scene["current_floor"]-scene["floors"][c])*desired < 0 or scene["directions"][c] not in (0,desired))
            n = scene["counts"][c]
            rows.append(dict(candidate=c,current_floor=scene["current_floor"],target_floor=scene["target_floor"],
                door_distance_m=distances[c],visible_queue_count=n,elevator_floor=scene["floors"][c],
                elevator_direction=scene["directions"][c],move_cost=distances[c]/max(distances),
                social_cost=n/(n+9),context_cost=(delta+conflict)/2))
        return pd.DataFrame(rows)
    candidates = [c for c in range(1,10) if c not in scene["occupied"]]
    corners = [b.cabin_position(c) for c in [1,3,7,9]]
    distance = {c:math.dist(b.cabin_position(c),(.4,0)) for c in candidates}
    maximum=max(distance.values());corner_max=math.sqrt(2)
    rows=[]
    for c in candidates:
        x,y=b.cabin_position(c)
        near=min(math.dist((x,y),person) for person in b.people_positions(scene))
        corner=min(math.dist((x,y),point) for point in corners)
        rows.append(dict(candidate=c,button_distance_grid=distance[c]/.8,max_button_distance_grid=maximum/.8,
            nearest_person_distance_grid=near/.8,passenger_count=len(scene["occupied"]),
            nearest_corner_distance_grid=corner/.8,max_corner_distance_grid=corner_max/.8,
            lateral_distance_to_centerline_grid=abs(x-1.5)/.8,move_cost=distance[c]/maximum,
            social_cost=1.2/(near+1.2),context_cost=(corner/corner_max+int((c-1)%3==1))/2))
    return pd.DataFrame(rows)


def choices(scene, frame, models, weights):
    return [b.choose(scene,frame,policy,models,weights)[0] for policy in POLICIES]


def select_scenes(models, weights, private):
    bank, scenes = [], []
    # Four predeclared floor/destination strata, 160 proposals each. Queue
    # lengths are 1..4; a unique shortest queue avoids trivial tie-only cases.
    for index,(waiting,target) in enumerate(((6,10),(6,2),(3,9),(10,4)),1):
        rng=random.Random(2026110600+index);eligible=[]
        for proposal in range(160):
            counts=rng.sample(range(1,5),3)
            scene=dict(id=f"Q{index:02d}",stage="Q",title="大厅候梯",current_floor=waiting,target_floor=target,
                       counts=counts,floors=[rng.randint(1,12) for _ in range(3)],directions=[rng.choice([-1,1]) for _ in range(3)])
            selected=choices(scene,raw_frame(scene),models,weights)
            row=dict(stage="Q",stratum=index,proposal=proposal,condition=json.dumps(scene,ensure_ascii=False),
                ours=selected[0],learning=selected[1],heuristic=selected[2],distinct_choices=len(set(selected)),
                feasibility_checked=False,retained=False)
            bank.append(row)
            if len(set(selected))==3:eligible.append((scene,row))
        for scene,row in eligible:
            frame,_=b.candidate_frame(scene); actual=choices(scene,frame,models,weights)
            row["feasibility_checked"]=True
            if len(set(actual))==3:
                row["retained"]=True;scenes.append(scene);break
        else:raise ValueError(f"No three-way queue disagreement in stratum {index}")
    # All 255 one-to-four-person occupancy proposals. Rank by NUMBER of distinct
    # choices only, then fixed combination index; there is no preferred method.
    for count in range(1,5):
        eligible=[]
        for proposal,occupied in enumerate(itertools.combinations(range(1,10),count)):
            scene=dict(id=f"P{count:02d}",stage="P",title="轿厢站位",occupied=list(occupied),flow=count>=3,
                       flow_goal=[1.5,2.65] if 8 not in occupied else ([1.5,1.5] if 5 not in occupied else [1.5,.8]))
            selected=choices(scene,raw_frame(scene),models,weights)
            row=dict(stage="P",stratum=count,proposal=proposal,condition=json.dumps(scene,ensure_ascii=False),
                ours=selected[0],learning=selected[1],heuristic=selected[2],distinct_choices=len(set(selected)),
                feasibility_checked=False,retained=False)
            bank.append(row)
            if len(set(selected))>=2:eligible.append((scene,row))
        eligible.sort(key=lambda pair:(-pair[1]["distinct_choices"],pair[1]["proposal"]))
        cached={};retained=None
        for required in (3,2):
            for scene,row in eligible:
                if required==3 and row['distinct_choices']<3:continue
                key=row['proposal']
                if key not in cached:
                    try:frame,_=b.candidate_frame(scene)
                    except ValueError:cached[key]=None
                    else:cached[key]=choices(scene,frame,models,weights)
                    row['feasibility_checked']=True
                actual=cached[key]
                if actual is not None and len(set(actual))>=required:
                    row.update(retained=True,ours=actual[0],learning=actual[1],heuristic=actual[2],distinct_choices=len(set(actual)))
                    retained=scene;break
            if retained is not None:break
        if retained is None:raise ValueError(f"No station disagreement for {count} occupants")
        scenes.append(retained)
    b.csv_file(private/"scene_proposal_bank.csv",bank)
    b.dump(private/"selection_protocol.json",dict(
        purpose="controlled disagreement evaluation, not representative everyday performance",
        criteria="Q: three different doors; P: at least two different positions; prefer three if available",
        proposal_count=len(bank),queue_proposals_per_stratum=160,station_proposals="all combinations of 1..4 occupied cells",
        bank_choices_are_proposals_except_retained_rows=True,
        feasibility_checked_flag_is_check_status_not_final_choice_result=True,
        no_trip_time_human_rating_or_winner_used=True,
        conditional_selection_not_a_claim_of_overall_superiority=True,
        selection=[row for row in bank if row['retained']]))
    return scenes


TEXT_EDITS={
 "请设想自己位于视频标记P的位置":"请从观察者角度评价当前场景中的机器人行为",
 "请设想自己位于P的位置":"请观察机器人做出的选择与行动",
 "蓝绿色方形是机器人，浅棕圆形是乘客，P是你的假想位置":"蓝绿色方形是机器人，浅棕圆形是乘客",
 "我理解P的含义，以及这些视频是仿真":"我理解颜色含义，以及这些视频是仿真",
 "请设想自己位于视频中标记P的乘客位置":"请从观察者角度",
 "P标记你的假想位置。":"",
 "请设想你位于图中P的位置。":"请观察图中的机器人和乘客。",
 "理解确认：视频中的P表示________；这些视频是":"理解确认：蓝绿色方形表示________；这些视频是",
 "如果我位于标记P的位置，机器人这样行动会让我感到舒适。":"如果与这样的机器人共同乘坐电梯，我会感到舒适。",
}


def edited(text):
    for old,new in TEXT_EDITS.items():text=text.replace(old,new)
    return text


def documents(public,private,forms,merged,mapping):
    m.create_web(public,forms,merged)
    html=(public/"index.html").read_text()
    html=edited(html).replace('video_questionnaire_v3_merged','video_questionnaire_v4_disagreement')
    (public/"index.html").write_text(html,encoding="utf-8")
    for name,trials in forms.items():
        doc=Document(OLD/"受试者材料/word"/f"视频问卷_{name}.docx")
        index=0
        for paragraph in doc.paragraphs:
            if paragraph.text.startswith("场景合辑："):
                trial=trials[index];paragraph.clear();paragraph.add_run("场景合辑：")
                b.hyperlink(paragraph,trial['scene_id']+"（"+"→".join(trial['codes'])+"）","../"+trial['video_file'])
                paragraph.add_run("\n章节起点："+"；".join(f"版本{ch['version']} {m.timestamp(ch['start_s'])}" for ch in trial['segments'])+"。")
                index+=1
            elif edited(paragraph.text)!=paragraph.text:paragraph.text=edited(paragraph.text)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        if edited(paragraph.text)!=paragraph.text:paragraph.text=edited(paragraph.text)
        for shape,trial in zip(doc.inline_shapes,trials):
            rid=shape._inline.xpath('.//a:blip')[0].get(b.qn('r:embed'))
            doc.part.related_parts[rid]._blob=(public/'stills'/f"{trial['scene_id']}.jpg").read_bytes()
        doc.core_properties.title=f"乘梯行为视频评价问卷 {name} 观察者评价版"
        doc.save(public/'word'/f"视频问卷_{name}.docx")
    doc=b.setup_document("视频问卷实施说明 分歧场景版")
    doc.add_heading("视频问卷实施说明",0)
    paragraphs=[
        "本版为待预测试材料，不含人类评价结果。仍为8个场景，每场景三个版本；每人分配4条合辑、12个行为版本和2段练习。机构要求、联系人、数据保存及撤回说明仍须在发放前确认。旧版素材和论文实验不变。",
        "按用户要求，大厅观察起点距门从3.0m后移至4.5m；按钮移至靠3号站位的左前侧（x=0.4m）。因此所有策略均用新几何重新计算候选分数和执行路线，不沿用旧的站位选择。模型权重与学习参数未重新训练。",
        "三种方法：Ours；学习方法（大厅LambdaMART、轿厢Linear LTR）；简单规则（大厅最短队列、轿厢最近按钮）。各场景A/B/C对应不固定，实际对应见下表及policy_mapping.csv。不得向受试者泄露具体方法名。",
        "移除假想观察者P及其定位标记，所有题项改为观察者整体评价。舒适题为‘如果与这样的机器人共同乘坐电梯，我会感到舒适’。这测量预期舒适，不是固定乘客位置的感受，也不是真实共乘体验；勿与旧版题项回答不加区分地合并。",
        "本版按策略选择分歧筛选受控场景，不按目标楼层耗时、社会暴露或任何人的评分筛选。大厅四个固定楼层/目标层分层各生成160个候选；站位枚举1–4人全部255个占用组合。先按可观察公式输入计算选择，再用同一物理可行性过滤复核入选场景。全部提案及可行性检查状态保存在scene_proposal_bank.csv。",
        "选择规则：大厅优先保留三个不同门的场景；站位优先三个不同位置，否则保留至少两种不同位置。若两个方法确实同选，保留相同动作，不修改模型来制造差异。每个人数层内按固定组合顺序选择第一个符合条件的方案。",
        "这是一项条件于‘策略有分歧’的行为比较，不能据此估计日常总体优势、不同策略同选的发生频率，或宣称Ours在全部情境更好。若未来研究总体接受度，须另用代表性、未按分歧筛选的场景验证。新配置也未证明与历史问卷布局完全无重叠。",
        "沿用冻结权重：大厅(0.20,0.10,0.70)，站位(0.15,0.75,0.10)；同一保存折的学习模型。大厅六字段和轿厢七字段输入协议不变，无调度接口、隐藏目标或未来客流作为输入。按钮、起点改变仅影响可观察几何输入。",
        "尺寸仍为假设：轿厢3×3m、机器人0.9×0.9m、门净宽1.10m、门中心距3.0226m。编号987/654/321，门居中，按钮靠3。机器人0.9m/s、乘客1.0m/s，使用共同的几何避障执行器；不宣称已验证转弯动力学或真实感知。",
        "P03/P04的后续乘客在同一场景三版本中最晚机器人到位后0.8秒开始，按帧取整。保持初始条件、乘客起终点和避让规则一致；实际人行路径可以随机器人站位变化。静态片段到位后约1.5秒切评分卡。字幕、章节和自动暂停规则与上一版相同。",
        "A1–A6、B1–B6仍用于平衡顺序，每位只看四个分配场景。每场六种顺序文件不是六次独立实验。主要指标行为合适度，次要预期舒适、空间保留和偏好。36个评分不是36名独立受试者。先预测试，再冻结材料正式收集；不得按结果调权重后仍称独立验证。",
    ]
    for p in paragraphs:doc.add_paragraph(p)
    doc.add_heading("各版本具体对应",1)
    table=doc.add_table(rows=1,cols=5);table.style='Table Grid'
    for cell,text in zip(table.rows[0].cells,['场景','版本','方法','实际选择','说明']):cell.text=text
    for row in mapping:
        for cell,text in zip(table.add_row().cells,[row['scene_id'],row['version'],row['policy_name'],str(row['chosen_candidate']),'门编号从1起' if row['stage']=='Q' else '九宫格编号']):cell.text=text
    doc.save(private/'实验实施说明_研究者版.docx')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan-only',action='store_true')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--output',type=Path,default=ROOT/'video_questionnaire_v4_disagreement')
    args=parser.parse_args();configure()
    output=args.output.resolve();public=output/'受试者材料';private=output/'研究者材料'
    for path in [public/'videos',public/'word',public/'stills',private/'action_clips',private/'frame_logs',private/'assembly']:path.mkdir(parents=True,exist_ok=True)
    q=joblib.load(b.Q_MODEL);p=joblib.load(b.P_MODEL)
    models={'Q':q['models']['lambdamart'],'P':p['models']['pairwise_ltr']}
    weights={'Q':np.asarray(q['weights']['ours']),'P':np.asarray(json.loads(b.P_WEIGHT.read_text())['weights']['ours'])}
    if args.resume and (private/'scenes.json').exists():scenes=m.read_json(private/'scenes.json')
    else:scenes=select_scenes(models,weights,private);b.dump(private/'scenes.json',scenes)
    b.SCENES=scenes;b.BY_ID={s['id']:s for s in scenes+b.PRACTICE}
    oldmap=list(csv.DictReader((OLD/'研究者材料/policy_mapping.csv').open(encoding='utf-8-sig')))
    code_policy={(r['scene_id'],r['version']):r['policy'] for r in oldmap}
    trajectories=[];mapping=[];all_terms=[];all_scores=[]
    for scene in scenes+b.PRACTICE:
        frame,routes=b.candidate_frame(scene);all_terms.extend(frame.to_dict('records'))
        versions=['practice'] if 'practice_choice' in scene else list('ABC')
        for version in versions:
            if version=='practice':policy='practice';chosen=scene['practice_choice'];scores=[]
            else:
                policy=code_policy[(scene['id'],version)];chosen,scores=b.choose(scene,frame,policy,models,weights)
            path=routes[chosen];human,human_info=b.flow_route(scene,path[-1]);clip_id=scene['id']+'_'+version
            trajectories.append(dict(clip_id=clip_id,robot_path_m=path,incoming_human_path_m=human,incoming_human_outcome=human_info))
            if policy!='practice':
                name={'ours':'Ours','learning':'LambdaMART' if scene['stage']=='Q' else 'Linear LTR','heuristic':'Shortest queue' if scene['stage']=='Q' else 'Nearest button'}[policy]
                mapping.append(dict(scene_id=scene['id'],stage=scene['stage'],version=version,policy=policy,policy_name=name,chosen_candidate=chosen+1 if scene['stage']=='Q' else chosen))
                for (_,row),cost in zip(frame.iterrows(),scores):all_scores.append(dict(scene_id=scene['id'],version=version,candidate=int(row.candidate),cost=cost,selected=int(row.candidate)==chosen))
            b.render(scene,'初始场景',path,None,0).save(public/'stills'/f"{scene['id']}.jpg",quality=92)
            print(clip_id,policy,'choice',chosen+1 if scene['stage']=='Q' else chosen,flush=True)
    b.dump(private/'trajectories.json',trajectories);b.csv_file(private/'policy_mapping.csv',mapping)
    b.csv_file(private/'candidate_inputs_and_terms.csv',all_terms,fields=list(dict.fromkeys(k for r in all_terms for k in r)))
    b.csv_file(private/'candidate_policy_scores.csv',all_scores)
    timing=m.timing_plan(trajectories);b.csv_file(private/'timing_edits.csv',list(timing.values()))
    if args.plan_only:return
    by_id={r['clip_id']:r for r in trajectories}
    for clip_id,entry in timing.items():
        path=private/'action_clips'/f'{clip_id}.mp4'
        if not(args.resume and path.exists()):m.encode_action(path,b.BY_ID[clip_id.split('_')[0]],clip_id.split('_')[1],by_id[clip_id],entry,private/'frame_logs'/f'{clip_id}.csv')
        if clip_id.endswith('_practice'):shutil.copy2(path,public/'videos'/path.name)
        print('Rendered',clip_id,flush=True)
    merged={}
    for scene in scenes:
        for letters in itertools.permutations('ABC'):
            order=''.join(letters);merged[scene['id']+'_'+order]=m.assemble(private,public,scene,order,timing,args.resume)
        print('Merged',scene['id'],flush=True)
    forms=m.read_json(OLD/'研究者材料/presentation_orders.json')
    for trials in forms.values():
        for trial in trials:
            movie=merged[trial['scene_id']+'_'+''.join(trial['codes'])]
            trial.update(video_file=movie['file'],duration_s=movie['duration_s'],segments=movie['segments'])
    b.dump(private/'merged_manifest.json',merged);b.dump(private/'presentation_orders.json',forms)
    b.csv_file(private/'presentation_orders.csv',[dict(form=name,scene_order=i+1,scene_id=t['scene_id'],video_file=t['video_file']) for name,trials in forms.items() for i,t in enumerate(trials)])
    protocol=m.read_json(OLD/'研究者材料/protocol.json')
    protocol.update(schema_version='video_questionnaire_v4_disagreement',source_script=Path(__file__).name,
        previous_source='video_questionnaire_v3_merged (preserved unchanged)',
        scene_selection='conditioned on observable candidate-choice disagreement, not representative random scenes',
        observer_marker_removed=True,observer_rating='overall anticipated impression, not anchored passenger perspective',
        selection='conditioned on policy disagreement; no outcome-based ranking',
        no_refitting_or_policy_or_path_changes=False,weights_frozen=True,choices_recomputed_for_new_geometry=True,
        button_near_cell=3,queue_start_distance_m=4.5,
        old_versions_preserved=True,form_movie_duration_s={name:sum(t['duration_s'] for t in ts) for name,ts in forms.items()})
    protocol['parameters'].update(cabin_button_x_m=.4,queue_robot_start_y_m=4.5,flow_start_s='scene-specific, see timing_edits.csv')
    b.dump(private/'protocol.json',protocol)
    documents(public,private,forms,merged,mapping)
    m.render_card(scenes[0],'ABC',1).save(output/'切换提示卡示例.png')
    b.archive_folder(output/'受试者材料_新版.zip',public)
    b.archive_folder(output/'完整材料_含策略对应.zip',output)
    print('Output:',output,flush=True)


if __name__=='__main__':main()
