#!/usr/bin/env python3
"""Frozen-policy stimuli: no car at waiting floor, actual Ours/LTR disagreement."""
import itertools
import json
from pathlib import Path
import random
import sys

from docx import Document
import build_video_questionnaire_v5 as v

b,d=v.b,v.d
OUTPUT=v.ROOT/'video_questionnaire_v6_policy_contrast'
ORIGINAL_PEOPLE=b.people_positions


def queue_allowed_floors(waiting):
    return [f for f in range(1,13) if f!=waiting]


def queue_direction_options(floor):
    return (0,1) if floor==1 else ((0,-1) if floor==12 else (-1,0,1))


def configure():
    v.configure()
    b.people_positions=lambda scene: scene['people_xy'] if 'people_xy' in scene else ORIGINAL_PEOPLE(scene)
    original=b.candidate_frame
    def checked(scene):
        if scene['stage']=='Q' and scene['current_floor'] in scene['floors']:
            raise ValueError('Car already at waiting floor: '+scene['id'])
        return original(scene)
    b.candidate_frame=checked


def select_scenes(models,weights,private):
    bank=[];scenes=[];terminals=0
    for index,(waiting,target) in enumerate(((4,11),(8,2),(5,10),(9,3)),1):
        rng=random.Random(2026110950+index);selected=None
        for proposal in range(480):
            allowed=queue_allowed_floors(waiting)
            floors=rng.choices(allowed,weights=[.5 if f in (1,12) else .9 for f in allowed],k=3)
            directions=[rng.choice(queue_direction_options(f)) for f in floors]
            s=dict(id=f'Q{index:02d}',stage='Q',title='大厅候梯',current_floor=waiting,target_floor=target,
                floors=floors,directions=directions,counts=rng.sample(range(1,5),3))
            choices=d.choices(s,d.raw_frame(s),models,weights)
            row=dict(stage='Q',stratum=index,proposal=proposal,condition=json.dumps(s,ensure_ascii=False),
                ours=choices[0],learning=choices[1],heuristic=choices[2],feasibility_checked=False,retained=False)
            bank.append(row)
            if selected is None and len(set(choices))==3 and terminals+v.terminal_count(s)<=1:
                frame,_=b.candidate_frame(s);actual=d.choices(s,frame,models,weights);row['feasibility_checked']=True
                if len(set(actual))==3:row['retained']=True;selected=s;terminals+=v.terminal_count(s)
        if selected is None:raise ValueError('No queue contrast '+str(index))
        scenes.append(selected)
    for count in range(1,5):
        rng=random.Random(20261106+count);selected=None
        # Predeclared within-cell variation; no weights, outcomes or ratings changed.
        for proposal in range(1600):
            occupied=sorted(rng.sample(range(1,10),count))
            xy=[[round(x+rng.uniform(-.22,.22),3),round(y+rng.uniform(-.22,.22),3)]
                for x,y in map(b.cabin_position,occupied)]
            s=dict(id=f'P{count:02d}',stage='P',title='轿厢站位',occupied=occupied,people_xy=xy,
                flow=count>=3,flow_goal=[1.5,2.65] if 8 not in occupied else [1.5,1.5])
            choices=d.choices(s,d.raw_frame(s),models,weights)
            row=dict(stage='P',stratum=count,proposal=proposal,condition=json.dumps(s,ensure_ascii=False),
                ours=choices[0],learning=choices[1],heuristic=choices[2],feasibility_checked=False,retained=False)
            bank.append(row)
            if selected is None and choices[0]!=choices[1]:
                row['feasibility_checked']=True
                try:frame,_=b.candidate_frame(s)
                except ValueError:continue
                actual=d.choices(s,frame,models,weights)
                if actual[0]!=actual[1]:
                    row.update(ours=actual[0],learning=actual[1],heuristic=actual[2],retained=True);selected=s
        if selected is None:raise ValueError('No feasible Ours/LTR contrast for '+str(count))
        scenes.append(selected)
    assert all(v.valid_directions(s) for s in scenes+b.PRACTICE)
    assert all(s['current_floor'] not in s['floors'] for s in scenes if s['stage']=='Q')
    b.csv_file(private/'scene_proposal_bank.csv',bank)
    b.dump(private/'selection_protocol.json',dict(
        purpose='controlled disagreement study, not representative daily advantage',
        queue_no_car_at_waiting_floor=True,terminal_direction_constraints=True,terminal_budget=1,
        queue_proposals_per_task=480,station_proposals_per_occupancy=1600,
        station_offsets_uniform_m=[-.22,.22],station_ours_learning_disagreement_required=True,
        no_same_choice_fallback=True,no_refitting=True,no_outcome_or_human_rating_selection=True,
        selection=[r for r in bank if r['retained']]))
    return scenes


def documents(public,private,forms,merged,mapping):
    for sid in ('P01','P02','P03','P04'):
        choices={r['policy']:r['chosen_candidate'] for r in mapping if r['scene_id']==sid}
        assert choices['ours']!=choices['learning'],sid
    v.documents(public,private,forms,merged,mapping)
    path=private/'实验实施说明_研究者版.docx';doc=Document(path)
    for p in doc.paragraphs:
        if p.text.startswith('本版重新生成排队和站位场景'):
            p.text='本版重新生成4个排队与4个站位场景。排队每个楼层任务提出480个候选，禁止任一电梯位于机器人等待楼层。站位按1–4名乘客分层，每层提出1600个配置；人员所属格内横纵坐标各均匀偏移±0.22m，未改变候选格、按钮位置或模型权重。位置变化同时用于可观察距离、避障与画面。全部提案见scene_proposal_bank.csv。'
        elif p.text.startswith('选择规则：'):
            p.text='选择规则：排队要求三种方法选择三个不同门；每个站位场景硬性要求Ours与Linear LTR选择不同候选，不再退回同选配置。仅按选择分歧和路径可行性筛选，不使用通行耗时、社会暴露、人的评分或预设胜者。简单规则可以与其中一种方法同选，保留真实动作。'
        elif p.text.startswith('这是一项条件于'):
            p.text='这是一项条件于策略有分歧的受控行为比较，不能估计日常总体优势或不同策略同选的频率。人员格内偏移是预先定义的场景变量，不是感知误差或针对某方法的输入扰动。该视频问卷不能替代代表性场景测试；新配置未声称与所有历史问卷几何完全无重叠。'
    doc.add_paragraph('补充硬约束：正式及练习排队视频中，所有轿厢显示楼层均不同于机器人等待楼层。四个正式站位场景均已用真实可达候选重算，Ours与Linear LTR选择不同；不存在同选回退。')
    doc.add_heading('站位乘客实际坐标',1)
    doc.add_paragraph('坐标单位为米，原点在轿厢左前角；x向右、y向后。候选站位仍为九宫格中心。占用格仅用于排除候选，社交距离与碰撞检查均使用下表的实际人员坐标；三种策略在同一场景中使用完全相同的位置。')
    table=doc.add_table(rows=1,cols=3);table.style='Table Grid'
    for cell,text in zip(table.rows[0].cells,['场景','乘客所属格（依次对应）','实际坐标 (x, y)']):cell.text=text
    for scene in b.SCENES:
        if scene['stage']=='P':
            for cell,text in zip(table.add_row().cells,[scene['id'],str(scene['occupied']),str(scene['people_xy'])]):cell.text=text
    doc.save(path);v.export_docx_pdf(path)
    path=public/'index.html';path.write_text(path.read_text().replace('video_questionnaire_v5_new_scenes','video_questionnaire_v6_policy_contrast'))


def main():
    d.configure=configure;d.select_scenes=select_scenes;d.documents=documents
    sys.argv=[sys.argv[0],*sys.argv[1:],'--output',str(OUTPUT)]
    d.main()
    if '--plan-only' in sys.argv:return
    path=OUTPUT/'研究者材料/protocol.json';protocol=json.loads(path.read_text())
    protocol.update(schema_version=OUTPUT.name,queue_no_car_at_waiting_floor=True,
        station_ours_learning_disagreement_required=True,station_people_within_cell_offset_m=.22)
    b.dump(path,protocol)
    b.archive_folder(OUTPUT/'受试者材料_新版.zip',OUTPUT/'受试者材料')
    b.archive_folder(OUTPUT/'完整材料_含策略对应.zip',OUTPUT)


if __name__=='__main__':main()
