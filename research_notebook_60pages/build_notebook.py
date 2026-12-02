"""Generate a 60-page research-notebook draft from traceable local materials."""
from pathlib import Path
import csv
import json
import re
from html import escape
from docx import Document
from docx.shared import Cm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
STEM = '科研记录_60页_日期待核对'
SOURCES = {
    'H': 'codex_history.md',
    'F': '电梯排队与轿厢站位统一成本模型.md',
    'D': 'training_dataset_merge_new_1102.csv',
    'L': 'literature_review/RELATED_WORKS_ANNOTATED_REVIEW.md',
    'S': 'station_three_term_results/REPORT.md',
    'R': 'fixed_layout_all_strategy_results_v1/REPORT.md',
    'B': 'integrated_queue_simulation_results_v11_single_robot_reset/REPORT.md',
    'T': 'test_elevator_simulation_mechanics.py',
    'TWO': '统一二项电梯排队与站位成本模型.md',
    'ML': 'learning_baseline_results_v1/REPORT.md',
    'PWR': 'power_calibrated_results_v1/REPORT.md',
    'MF': 'multifloor_learning_gap_results_v1/REPORT.md',
    'DP': 'direction_penalty_search_results_v1/REPORT.md',
    'CON': 'unified_constrained_results_v1/REPORT.md',
    'SM': 'small_data_three_term_results_v1/REPORT.md',
    'C80': 'queue_canonical_generalization_results_v1/REPORT.md',
    'C220': 'queue_canonical_generalization_220_v1/REPORT.md',
    'C350': 'queue_canonical_generalization_350_v1/REPORT.md',
    'CMP': 'queue_canonical_generalization_220_350_comparison/REPORT.md',
    'G': 'frozen_layout_transfer_results_v1/REPORT.md',
    'RCV': 'station_repeated_group_cv_results_v1/REPORT.md',
    'MAN': 'manufacturer_layout_transfer_results_v1/REPORT.md',
    'SEARCH': 'manufacturer_training_layout_search_results_v1/REPORT.md',
    'ALLSRC': 'manufacturer_all_source_model_comparison_v1/REPORT.md',
    'ME': 'manufacturer_m3_data_efficiency_results_v1/REPORT.md',
    'PAPER': 'iros_latex_template_2026/overleaf_ready/README.md',
}


def parse_records():
    text = (ROOT / 'records.txt').read_text(encoding='utf-8')
    blocks = re.split(r'\n\s*\n(?=\d{2}｜)', text.strip())
    records = []
    for block in blocks:
        lines = block.splitlines()
        n, title = lines[0].split('｜', 1)
        stage, kind, sources = lines[1].split('｜')
        sections = {}
        for line in lines[2:]:
            label, value = line.split('：', 1)
            sections[label] = value
        ids = re.findall(r'(?<![A-Z])[A-Z]+\d*(?![A-Z])', sources)
        assert all(k in SOURCES for k in ids), (n, ids)
        records.append(dict(page=int(n), title=title,
                            stage=stage.removeprefix('阶段：'),
                            kind=kind.removeprefix('性质：'),
                            source_note=sources.removeprefix('来源：'),
                            source_ids=ids, date=None, sections=sections))
    assert [r['page'] for r in records] == list(range(1, 61))
    assert all(set(r['sections']) == {'目的', '内容', '认识', '下一步'} for r in records)
    assert all((PROJECT / p).is_file() for p in SOURCES.values())
    return records


def font(run, size=12, bold=False):
    run.font.name = 'Noto Serif CJK SC'
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Noto Serif CJK SC')


def build_docx(records):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.7)
    sec.left_margin, sec.right_margin = Cm(2.1), Cm(2.1)
    sec.header_distance, sec.footer_distance = Cm(0.8), Cm(0.8)
    normal = doc.styles['Normal']
    normal.font.name = 'Noto Serif CJK SC'
    normal.font.size = Pt(14)
    normal._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Noto Serif CJK SC')
    normal.paragraph_format.line_spacing = 1.3
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.widow_control = True
    hp = sec.header.paragraphs[0]
    font(hp.add_run('研究生科研记录整理稿 · 电梯排队与轿厢站位统一决策'), 9)
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(fp.add_run('日期与本人实际工作须核对  |  第 '), 9)
    fld = OxmlElement('w:fldSimple')
    fld.set(qn('w:instr'), 'PAGE')
    fp._p.append(fld)
    font(fp.add_run(' 页 / 共60页'), 9)
    for i, record in enumerate(records):
        if i:
            doc.add_page_break()
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(12)
        font(p.add_run(f"第{record['page']:02d}页  {record['title']}"), 15, True)
        p = doc.add_paragraph()
        font(p.add_run('日期：________年____月____日（实际日期待核对）'), 11)
        p.paragraph_format.space_after = Pt(8)
        p = doc.add_paragraph()
        font(p.add_run(f"阶段：{record['stage']}    性质：{record['kind']}"), 10)
        for label, body in record['sections'].items():
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Cm(0)
            font(p.add_run(label + '：'), 14, True)
            font(p.add_run(body), 14)
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(4)
        font(p.add_run('资料依据：' + record['source_note'] + '（代号见《使用说明与来源对照》）'), 9)
        p = doc.add_paragraph()
        font(p.add_run('本人补记／核实：'), 10)
        for _ in range(2):
            p = doc.add_paragraph('________________________________________________________________')
            p.paragraph_format.space_after = Pt(6)
            for run in p.runs:
                font(run, 9)
    doc.core_properties.title = '研究生科研记录整理稿：电梯排队与轿厢站位统一决策（60页）'
    doc.core_properties.subject = '基于项目聊天与报告整理；非60个真实日期的原始实验日志'
    doc.core_properties.author = ''
    doc.save(ROOT / (STEM + '.docx'))


def write_supporting(records):
    (ROOT / 'records.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    with (ROOT / '页码与来源对照.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['页码', '主题', '阶段', '性质', '实际日期', '来源文件'])
        for r in records:
            w.writerow([r['page'], r['title'], r['stage'], r['kind'], '',
                        '；'.join(SOURCES[k] for k in r['source_ids'])])
    note = '''使用说明与来源对照

一、成稿范围
本稿共60条研究记录，Word和PDF均按每条独立一页排版，无封面占页。
用于150页科研记录本的前60页内容整理，其余90页可继续记录后续真实工作。
整理日期：2026年11月3日（北京时间）。此日期不是各项实验发生日期。
采用A4纸排版；抄入实际记录本时可根据每页行数调整字数。

二、日期与记录性质
本地同名会话可核对的讨论日期为2026年8月31日、9月8日、9月10日、
9月11日、9月14日、9月15日、9月16日、9月17日、9月18日、10月21日。
这些是聊天发生日期，不一定等于实验、选题或阅读真正发生的日期。
60页是按研究逻辑拆分的整理条目，不代表原始材料证明了60个不同工作日。
因此每页只设一个独立日期空栏，由本人核对真实日程后填写；当前没有编造日期。
如果一天完成多项工作，可在当天原记录中合并；不要为凑60个日期虚构工作经历。
第1—6页为依据后续材料形成的选题、定题回顾拟稿，没有伪造开题通过或导师意见。
后续条目整理已存在的讨论、模型和报告；第60页中真实机器人验证属于后续计划。
旧聊天的提出、生成或运行说明不自动代表本人亲自执行，签署前需核对本人工作。

三、版本与结果
1. 原201场单机器人结果、350场总体实验的150场同布局子实验，以及M3探索实验
   属于不同数据与协议；成稿分别记录，不将其混成一组统一成绩。
2. 原模型权重(0.10,0.20,0.70)是特定开发方案的推荐值；固定布局与M3实验
   各训练重复独立拟合，不能写成始终采用相同最优权重。
3. 站位固定7组留出与全部38布局重复分组验证属于两种协议，成绩较高不代表算法提升。
4. 原13服务层、后续1—12层及不同速度设定按报告版本区分，未重新跑仿真统一参数。
5. 保留学习方法更优、跨布局下降、二项退化、幂校准无明确收益等不利结果。
6. 均值接近或区间跨零不等于统计等效；相同客流的几何复用不增加独立客流样本数。
7. 社交暴露为仿真代理指标，不能替代问卷舒适度或真实用户满意度。
8. M3来源布局是在看过结果后追加的探索，不写成预先验证选出的确认性方案。

四、文件
科研记录_60页_日期待核对.docx：可编辑、可填写真实日期的正文。
科研记录_60页_日期待核对.pdf：固定分页的阅读和打印版本。
records.txt：60条原始文字，便于检索、修改和复制。
records.json：结构化正文，date字段为空。
页码与来源对照.csv：每页对应的项目资料，可用表格软件查看。
build_notebook.py：从records.txt重新生成Word和配套文件的脚本。

五、资料代号（均相对于项目根目录）
'''
    for k, p in SOURCES.items():
        note += f'{k}：{p}\n'
    note += '''
六、会话依据
项目导出文件：codex_history.md，标题“统一电梯排队与站位公式”。
本地同名会话ID：01a055bd-def0-7881-86cd-0a32cc11c71e。
本次同时核对了本地会话时间信息、导出的主要研究过程及相关项目报告。
来源对照不意味着把各文献在现存目录中的时间，倒填为选题初期已读。
本稿未新增网页检索结论，未重新执行已有仿真、问卷拟合或实机实验。
'''
    (ROOT / '使用说明与来源对照.txt').write_text(note, encoding='utf-8')
    summary = {
        'records': len(records),
        'min_body_chars': min(sum(len(t) for t in r['sections'].values()) for r in records),
        'max_body_chars': max(sum(len(t) for t in r['sections'].values()) for r in records),
        'total_body_chars': sum(len(t) for r in records for t in r['sections'].values()),
        'missing_dates': sum(r['date'] is None for r in records),
        'sources_exist': all((PROJECT / p).is_file() for p in SOURCES.values()),
        'docx_explicit_page_breaks': 59,
    }
    (ROOT / 'validation.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


def build_pdf(records):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    pdfmetrics.registerFont(TTFont('NotebookCJK', '/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf'))
    pdfmetrics.registerFont(TTFont('NotebookLatin', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
    cjk_chars = pdfmetrics.getFont('NotebookCJK').face.charToGlyph
    latin_chars = pdfmetrics.getFont('NotebookLatin').face.charToGlyph

    def markup(text):
        groups = []
        for ch in text:
            name = 'NotebookCJK' if ord(ch) in cjk_chars else 'NotebookLatin'
            assert ord(ch) in cjk_chars or ord(ch) in latin_chars, repr(ch)
            if groups and groups[-1][0] == name:
                groups[-1][1] += ch
            else:
                groups.append([name, ch])
        return ''.join(f'<font name="{name}">{escape(chars)}</font>' for name, chars in groups)

    styles = {
        'title': ParagraphStyle('title', fontName='NotebookCJK', fontSize=15, leading=24, spaceAfter=13, wordWrap='CJK'),
        'meta': ParagraphStyle('meta', fontName='NotebookCJK', fontSize=10, leading=17, spaceAfter=9, wordWrap='CJK'),
        'body': ParagraphStyle('body', fontName='NotebookCJK', fontSize=14, leading=23, spaceAfter=12, wordWrap='CJK'),
        'source': ParagraphStyle('source', fontName='NotebookCJK', fontSize=9, leading=15, spaceAfter=10, wordWrap='CJK'),
    }
    story = []
    for i, r in enumerate(records):
        if i:
            story.append(PageBreak())
        story.append(Paragraph(markup(f"第{r['page']:02d}页  {r['title']}"), styles['title']))
        story.append(Paragraph(markup('日期：________年____月____日（实际日期待核对）'), styles['meta']))
        story.append(Paragraph(markup(f"阶段：{r['stage']}    性质：{r['kind']}"), styles['meta']))
        for key, body in r['sections'].items():
            story.append(Paragraph(markup(key + '：' + body), styles['body']))
        story.append(Paragraph(markup('资料依据：' + r['source_note'] + '（代号见《使用说明与来源对照》）'), styles['source']))
        story.append(Paragraph(markup('本人补记／核实：'), styles['meta']))
        for _ in range(2):
            story.append(Paragraph(markup('____________________________________________________________'), styles['source']))
            story.append(Spacer(1, 5))

    def decorations(canvas, doc):
        canvas.saveState()
        header_style = ParagraphStyle('header', fontName='NotebookCJK', fontSize=9, leading=13, textColor='#555555')
        footer_style = ParagraphStyle('footer', parent=header_style, alignment=1)
        width = A4[0] - 119
        header = Paragraph(markup('研究生科研记录整理稿 · 电梯排队与轿厢站位统一决策'), header_style)
        header.wrap(width, 30)
        header.drawOn(canvas, 59.5, A4[1] - 30)
        footer = Paragraph(markup(f'日期与本人实际工作须核对  |  第 {doc.page} 页 / 共60页'), footer_style)
        footer.wrap(width, 30)
        footer.drawOn(canvas, 59.5, 24)
        canvas.restoreState()

    pdf = SimpleDocTemplate(str(ROOT / (STEM + '.pdf')), pagesize=A4,
                            leftMargin=59.5, rightMargin=59.5,
                            topMargin=51, bottomMargin=48,
                            title='研究生科研记录整理稿（60页，日期待核对）', author='')
    pdf.build(story, onFirstPage=decorations, onLaterPages=decorations)


if __name__ == '__main__':
    entries = parse_records()
    build_docx(entries)
    write_supporting(entries)
    build_pdf(entries)
