#!/usr/bin/env python3
"""Moving-only cars at least two floors away; preserve v6 station stimuli."""
import json
import shutil
import sys
from docx import Document
import build_video_questionnaire_v6 as v

PREVIOUS=v.OUTPUT
OUTPUT=v.v.ROOT/'video_questionnaire_v7_moving_cars'
CONFIGURE=v.configure
DOCUMENTS=v.documents


def configure():
    CONFIGURE()
    v.b.PRACTICE[0].update(floors=[5,9,10],directions=[1,-1,-1])
    original=v.b.candidate_frame
    def checked(scene):
        if scene['stage']=='Q':
            assert all(direction in (-1,1) for direction in scene['directions']),scene
            assert all(abs(f-scene['current_floor'])>=2 for f in scene['floors']),scene
        return original(scene)
    v.b.candidate_frame=checked


def documents(public,private,forms,merged,mapping):
    DOCUMENTS(public,private,forms,merged,mapping)
    path=private/'实验实施说明_研究者版.docx';doc=Document(path)
    for p in doc.paragraphs:
        if p.text.startswith('本版重新生成4个排队与4个站位场景'):
            p.text=p.text.replace('本版重新生成4个排队与4个站位场景。','本版重新生成4个排队场景，4个站位场景及其视频沿用v6，不重新筛选。').replace('禁止任一电梯位于机器人等待楼层。','所有电梯均显示上行或下行，显示楼层与等待楼层至少相差2层；练习同样遵守。')
        elif p.text.startswith('补充硬约束：'):
            p.text='补充硬约束：正式及练习排队场景均不允许静止/未知方向；每部电梯与机器人等待楼层至少相差2层。1层仅允许上行，12层仅允许下行，保留端层低频约束。四个站位场景沿用v6，Ours与Linear LTR选择均不同；无同选回退。'
        elif p.text.startswith('本次新增硬校验：'):
            p.text='楼层与方向硬校验：1层只允许上行，12层只允许下行，其余楼层只允许上行或下行；所有轿厢距等待楼层至少2层。在生成候选及渲染前检查，包含练习。'
        elif p.text.startswith('端层采用低频展示采样：'):
            p.text='楼层抽样先排除距等待楼层不足2层的值，再以端层0.5、其他允许楼层0.9的相对权重抽样。四个正式排队场景中端层初始状态最多1个。这是受控素材设计，不是真实运行分布。'
    doc.save(path);v.v.export_docx_pdf(path)
    path=public/'index.html';path.write_text(path.read_text().replace(PREVIOUS.name,OUTPUT.name))
    path=private/'selection_protocol.json';p=json.loads(path.read_text());p.update(queue_min_floor_gap=2,queue_moving_only=True,station_scenes_preserved_from=PREVIOUS.name);v.b.dump(path,p)


def main():
    v.OUTPUT=OUTPUT;v.configure=configure;v.documents=documents
    v.queue_allowed_floors=lambda waiting:[f for f in range(1,13) if abs(f-waiting)>=2]
    v.queue_direction_options=lambda floor:(1,) if floor==1 else ((-1,) if floor==12 else (-1,1))
    if '--plan-only' not in sys.argv:
        for sub in ('受试者材料/videos','受试者材料/stills','研究者材料/action_clips','研究者材料/frame_logs','研究者材料/assembly'):
            dest=OUTPUT/sub;dest.mkdir(parents=True,exist_ok=True)
            for source in (PREVIOUS/sub).glob('P*'):
                if source.is_file():shutil.copy2(source,dest/source.name)
    v.main()
    if '--plan-only' in sys.argv:return
    private=OUTPUT/'研究者材料';path=private/'protocol.json';p=json.loads(path.read_text())
    p.update(queue_min_floor_gap=2,queue_moving_only=True,station_scenes_preserved_from=PREVIOUS.name)
    v.b.dump(path,p)
    v.b.archive_folder(OUTPUT/'受试者材料_新版.zip',OUTPUT/'受试者材料')
    v.b.archive_folder(OUTPUT/'完整材料_含策略对应.zip',OUTPUT)


if __name__=='__main__':main()
