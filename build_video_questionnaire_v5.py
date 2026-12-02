#!/usr/bin/env python3
"""Fresh controlled video scenarios with hard terminal-floor constraints.

Reuses frozen policies and common rendering, not prior scenario selections.
PDF is generated from the final Word's paragraphs and tables without retyping.
"""
from __future__ import annotations
import csv
import html
import itertools
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

import build_disagreement_video_questionnaire as d

b,m=d.b,d.m
ROOT=Path(__file__).resolve().parent
OUTPUT=ROOT/'video_questionnaire_v5_new_scenes'
ORIGINAL_CONFIGURE=d.configure
ORIGINAL_DOCUMENTS=d.documents
ORIGINAL_CANDIDATE_FRAME=b.candidate_frame


def configure():
    ORIGINAL_CONFIGURE()
    b.PRACTICE=[
        dict(id='Q00',stage='Q',title='大厅练习',current_floor=7,target_floor=3,
             floors=[5,9,8],directions=[1,-1,-1],counts=[1,2,1],practice_choice=1),
        dict(id='P00',stage='P',title='站位练习',occupied=[7],flow=False,practice_choice=4),
    ]
    def checked_candidates(scene):
        if not valid_directions(scene):
            raise ValueError('Impossible terminal-floor direction: '+scene['id'])
        return ORIGINAL_CANDIDATE_FRAME(scene)
    b.candidate_frame=checked_candidates


def signature(scene):
    if scene['stage']=='P':return ('P',tuple(sorted(scene['occupied'])))
    return ('Q',scene['current_floor'],scene['target_floor'],tuple(scene['floors']),
            tuple(scene['directions']),tuple(scene['counts']))


def previous_signatures():
    result=set()
    for folder in ('video_questionnaire_v2','video_questionnaire_v3_merged','video_questionnaire_v4_disagreement'):
        path=ROOT/folder/'研究者材料/scenes.json'
        if path.exists():
            result.update(signature(s) for s in json.loads(path.read_text()))
    result.update(signature(s) for s in b.PRACTICE)
    return result


def valid_directions(scene):
    if scene['stage']!='Q':return True
    return all(1<=floor<=12 and direction in (-1,0,1)
               and (floor!=1 or direction in (0,1))
               and (floor!=12 or direction in (0,-1))
               for floor,direction in zip(scene['floors'],scene['directions']))


def terminal_count(scene):
    return sum(floor in (1,12) for floor in scene.get('floors',[]))


def select_scenes(models,weights,private):
    excluded=previous_signatures();bank=[];scenes=[];used_terminals=0
    for index,(waiting,target) in enumerate(((4,11),(8,2),(5,10),(9,3)),1):
        rng=random.Random(2026110750+index);eligible=[]
        for proposal in range(160):
            floors=rng.choices(range(1,13),weights=[.5]+[.9]*10+[.5],k=3)
            directions=[rng.choices((0,1) if f==1 else ((0,-1) if f==12 else (-1,0,1)),
                weights=(.2,.8) if f in (1,12) else (.45,.1,.45))[0] for f in floors]
            scene=dict(id=f'Q{index:02d}',stage='Q',title='大厅候梯',current_floor=waiting,target_floor=target,
                       counts=rng.sample(range(1,5),3),floors=floors,directions=directions)
            assert valid_directions(scene)
            chosen=d.choices(scene,d.raw_frame(scene),models,weights)
            row=dict(stage='Q',stratum=index,proposal=proposal,condition=json.dumps(scene,ensure_ascii=False),
                ours=chosen[0],learning=chosen[1],heuristic=chosen[2],distinct_choices=len(set(chosen)),
                feasibility_checked=False,retained=False,excluded_historical=signature(scene) in excluded)
            bank.append(row)
            if len(set(chosen))==3 and not row['excluded_historical'] and used_terminals+terminal_count(scene)<=1:
                eligible.append((scene,row))
        for scene,row in eligible:
            frame,_=b.candidate_frame(scene);actual=d.choices(scene,frame,models,weights)
            row['feasibility_checked']=True
            if len(set(actual))==3:
                row['retained']=True;scenes.append(scene);used_terminals+=terminal_count(scene);break
        else:raise ValueError(f'No suitable fresh queue condition in stratum {index}')
    for count in range(1,5):
        occupied_lists=list(itertools.combinations(range(1,10),count))
        random.Random(2026110850+count).shuffle(occupied_lists)
        eligible=[]
        for proposal,occupied in enumerate(occupied_lists):
            scene=dict(id=f'P{count:02d}',stage='P',title='轿厢站位',occupied=list(occupied),flow=count>=3,
                flow_goal=[1.5,2.65] if 8 not in occupied else ([1.5,1.5] if 5 not in occupied else [1.5,.8]))
            old=signature(scene) in excluded
            chosen=['','',''] if old else d.choices(scene,d.raw_frame(scene),models,weights)
            distinct=0 if old else len(set(chosen))
            row=dict(stage='P',stratum=count,proposal=proposal,condition=json.dumps(scene,ensure_ascii=False),
                ours=chosen[0],learning=chosen[1],heuristic=chosen[2],distinct_choices=distinct,
                feasibility_checked=False,retained=False,excluded_historical=old)
            bank.append(row)
            if distinct>=2:eligible.append((scene,row))
        eligible.sort(key=lambda item:(-item[1]['distinct_choices'],item[1]['proposal']))
        cache={};retained=None
        pair=(0,1) if count in (1,3) else (0,2)
        for required,require_pair in ((3,True),(2,True),(3,False),(2,False)):
            for scene,row in eligible:
                if required==3 and row['distinct_choices']<3:continue
                key=row['proposal']
                if key not in cache:
                    try:frame,_=b.candidate_frame(scene)
                    except ValueError:cache[key]=None
                    else:cache[key]=d.choices(scene,frame,models,weights)
                    row['feasibility_checked']=True
                actual=cache[key]
                if actual is not None and len(set(actual))>=required and (not require_pair or actual[pair[0]]!=actual[pair[1]]):
                    row.update(retained=True,ours=actual[0],learning=actual[1],heuristic=actual[2],distinct_choices=len(set(actual)))
                    retained=scene;break
            if retained is not None:break
        if retained is None:raise ValueError(f'No fresh station disagreement for occupancy {count}')
        scenes.append(retained)
    assert len(scenes)==8 and all(signature(s) not in excluded for s in scenes)
    assert all(valid_directions(s) for s in scenes+b.PRACTICE)
    assert sum(terminal_count(s) for s in scenes if s['stage']=='Q')<=1
    b.csv_file(private/'scene_proposal_bank.csv',bank)
    b.dump(private/'selection_protocol.json',dict(
        purpose='fresh controlled disagreement stimuli, not representative random performance',
        excluded_versions=['v2','v3','v4','current practice'],excluded_by='Q full observable configuration; P occupied cell set',
        proposal_count=len(bank),queue_proposals_per_stratum=160,
        queue_floor_sampling_weights=[.5]+[.9]*10+[.5],
        terminal_floor_rule='1: idle/up only; 12: idle/down only',
        station_pair_coverage_targets='P01/P03 prefer ours vs learner disagreement; P02/P04 prefer ours vs heuristic disagreement; retain frozen outputs if unavailable',
        selected_queue_terminal_budget=1,selected_queue_terminal_actual=used_terminals,
        all_generated_directions_checked=True,
        bank_choices_are_proposals_except_retained_rows=True,
        no_trip_time_human_rating_or_winner_used=True,
        selection=[row for row in bank if row['retained']]))
    return scenes


def export_docx_pdf(path):
    """Preserve Word body order, headings and all strategy-table cell content."""
    doc=Document(path);blocks=[]
    for element in doc.element.body:
        if element.tag==b.qn('w:p'):
            paragraph=Paragraph(element,doc)
            tag='h1' if paragraph.style.name=='Title' else ('h2' if paragraph.style.name.startswith('Heading') else 'p')
            blocks.append(f'<{tag}>'+html.escape(paragraph.text)+f'</{tag}>')
        elif element.tag==b.qn('w:tbl'):
            table=Table(element,doc);rows=[]
            for index,row in enumerate(table.rows):
                tag='th' if index==0 else 'td'
                rows.append('<tr>'+''.join(f'<{tag}>'+html.escape(cell.text).replace('\n','<br>')+f'</{tag}>' for cell in row.cells)+'</tr>')
            blocks.append('<table><thead>'+rows[0]+'</thead><tbody>'+''.join(rows[1:])+'</tbody></table>')
    html_path=path.with_suffix('.html');pdf_path=path.with_suffix('.pdf')
    html_path.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>视频问卷实施说明及策略对应表</title>
<style>@page{size:A4;margin:17mm 16mm}body{font-family:"Noto Sans CJK SC",sans-serif;font-size:10pt;line-height:1.7;color:#263d49}h1{font-size:20pt;margin:0 0 15pt}h2{font-size:13pt;break-after:avoid;margin-top:16pt}p{margin:0 0 8pt;orphans:3;widows:3}table{border-collapse:collapse;width:100%;font-size:9pt}td,th{border:1px solid #b8c6ce;padding:5pt;vertical-align:top}th{background:#eaf0f3;text-align:left}thead{display:table-header-group}tr{break-inside:avoid}</style>'''+''.join(blocks)+'</html>',encoding='utf-8')
    profile=Path(tempfile.mkdtemp(prefix='elevator-v5-pdf-'))
    result=subprocess.run(['google-chrome','--headless=new','--no-sandbox','--disable-gpu',
        '--no-pdf-header-footer','--user-data-dir='+str(profile),'--print-to-pdf='+str(pdf_path.resolve()),
        html_path.resolve().as_uri()],capture_output=True,text=True,timeout=50)
    if result.returncode or not pdf_path.exists():raise RuntimeError('PDF export failed: '+result.stderr[-1500:])
    print('Exported PDF:',pdf_path,flush=True)


def documents(public,private,forms,merged,mapping):
    ORIGINAL_DOCUMENTS(public,private,forms,merged,mapping)
    for name in forms:
        path=public/'word'/f'视频问卷_{name}.docx';doc=Document(path);sid=None
        for paragraph in doc.paragraphs:
            match=re.match(r'场景\d+\s+(Q\d\d|P\d\d)',paragraph.text)
            if match:sid=match.group(1)
            if sid and paragraph.text.startswith('机器人当前在'):
                scene=b.BY_ID[sid]
                paragraph.text=f"机器人当前在{scene['current_floor']}层，目标为{scene['target_floor']}层。请观察图中的机器人和乘客。"
        doc.core_properties.title=f'乘梯行为视频评价问卷 {name} 新场景版'
        doc.save(path)
    html_path=public/'index.html'
    html_path.write_text(html_path.read_text().replace('video_questionnaire_v4_disagreement','video_questionnaire_v5_new_scenes'),encoding='utf-8')
    path=private/'实验实施说明_研究者版.docx';doc=Document(path)
    for paragraph in doc.paragraphs:
        if paragraph.text.startswith('本版按策略选择分歧筛选受控场景'):
            paragraph.text=('本版重新生成排队和站位场景，排除v2、v3、v4的相同配置，且避开本版练习配置。大厅采用新的4→11、8→2、5→10、9→3楼层任务，每层任务提出160个候选；站位枚举1–4人占用组合，用固定随机顺序选择。仍只按策略选择分歧筛选，不按耗时、社会暴露或人的评分筛选。全部提案与检查状态见scene_proposal_bank.csv。')
        elif paragraph.text.startswith('选择规则：'):
            paragraph.text=('选择规则：大厅保留三个不同门。站位在排除历史布局后，P01/P03优先覆盖Ours与学习方法的分歧，P02/P04优先覆盖Ours与简单规则的分歧；同一优先级内先考虑三个不同位置，再考虑至少两个不同位置，按固定随机提案顺序选择。若该层没有对应分歧则退回一般分歧条件。筛选不涉及人的偏好或方法优劣；两个方法同选仍保留相同动作。')
    boundary_paragraphs=[
        '本次新增硬校验：1层的显示方向只允许0或+1（静止/上行）；12层只允许0或−1（静止/下行）。生成提案、入选配置与视频渲染前都检查，不只修正某一段字幕。',
        '端层采用低频展示采样：每次楼层抽样1层和12层各约5%，2–11层合计约90%；这是素材设计权重，不是真实电梯运行统计。四个正式排队场景共12个轿厢初始状态，端层合计最多保留1个。最终实际数量见下方场景表。',
        'PDF与Word由同一份最终正文和表格生成，内容一致，分页可能不同。视频与问卷均为本版新场景，不应把旧版人的回答不加区分地合并进本版分析。',
    ]
    doc.add_heading('楼层边界与新场景记录',1)
    for text in boundary_paragraphs:doc.add_paragraph(text)
    initial_floors=[floor for scene in b.SCENES if scene['stage']=='Q' for floor in scene['floors']]
    doc.add_paragraph(f"本版实际12个轿厢初始状态中，1层{initial_floors.count(1)}个，12层{initial_floors.count(12)}个，其他为2–11层。")
    table=doc.add_table(rows=1,cols=4);table.style='Table Grid'
    for cell,text in zip(table.rows[0].cells,['场景','等待→目标层 / 人数','电梯楼层 / 占用格','方向 / 后续客流']):cell.text=text
    for scene in b.SCENES:
        values=[scene['id'],f"{scene['current_floor']}→{scene['target_floor']}" if scene['stage']=='Q' else str(len(scene['occupied'])),
            str(scene['floors']) if scene['stage']=='Q' else str(scene['occupied']),
            str(scene['directions']) if scene['stage']=='Q' else ('有' if scene.get('flow') else '无')]
        for cell,text in zip(table.add_row().cells,values):cell.text=text
    doc.save(path);export_docx_pdf(path)


def main():
    d.configure=configure;d.select_scenes=select_scenes;d.documents=documents
    sys.argv=[sys.argv[0],*sys.argv[1:],'--output',str(OUTPUT)]
    d.main()
    private=OUTPUT/'研究者材料'
    if '--plan-only' in sys.argv:return
    protocol=json.loads((private/'protocol.json').read_text())
    protocol.update(schema_version='video_questionnaire_v5_new_scenes',source_script=Path(__file__).name,
        previous_source='video_questionnaire_v4_disagreement (preserved)',
        terminal_direction_hard_constraints=True,maximum_terminal_states_in_main_queue_scenes=1,
        formal_scenes_excluded_from_previous_versions=True,researcher_pdf_from_final_word=True)
    b.dump(private/'protocol.json',protocol)
    b.archive_folder(OUTPUT/'受试者材料_新版.zip',OUTPUT/'受试者材料')
    b.archive_folder(OUTPUT/'完整材料_含策略对应.zip',OUTPUT)


if __name__=='__main__':main()
