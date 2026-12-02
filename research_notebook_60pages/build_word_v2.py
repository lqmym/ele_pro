"""Build the revised Word-only notebook with topic selection and 16 literature notes."""
from pathlib import Path
from zipfile import ZipFile
import csv
import importlib.util
import json
import re
import xml.etree.ElementTree as ET

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
OUTPUT = ROOT / 'research_notebook_80pages_fixed.docx'


def load_original():
    spec = importlib.util.spec_from_file_location('original_notebook', ROOT / 'build_notebook.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.parse_records(), module.SOURCES


def parse_front():
    raw = (ROOT / 'front_matter_v2.txt').read_text(encoding='utf-8').strip()
    records = []
    for block in re.split(r'\n\s*\n(?=\d{2}｜)', raw):
        lines = block.splitlines()
        number, title = lines[0].split('｜', 1)
        meta = dict(part.split('：', 1) for part in lines[1].split('｜'))
        sections = dict(line.split('：', 1) for line in lines[2:])
        assert set(sections) == {'目的', '内容', '认识', '下一步'}
        records.append(dict(page=int(number), title=title, stage=meta['阶段'],
                            kind=meta['性质'], paper_id=meta.get('文献'), sections=sections))
    assert [r['page'] for r in records] == list(range(1, 27))
    return records


def set_font(run, size=12.5, bold=False, color=None):
    run.font.name = 'Noto Serif CJK SC'
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn('w:eastAsia'), 'Noto Serif CJK SC')
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def field(paragraph, instruction):
    item = OxmlElement('w:fldSimple')
    item.set(qn('w:instr'), instruction)
    # Keep a field result so Word/WPS can display it before updating fields.
    run = OxmlElement('w:r')
    properties = OxmlElement('w:rPr')
    size = OxmlElement('w:sz')
    size.set(qn('w:val'), '18')
    properties.append(size)
    run.append(properties)
    value = OxmlElement('w:t')
    value.text = '1'
    run.append(value)
    item.append(run)
    paragraph._p.append(item)


def reference_text(paper):
    authors = paper['authors'].split(';')
    short_author = '; '.join(a.strip() for a in authors[:2])
    if len(authors) > 2:
        short_author += ' et al.'
    # Use the repository's 2024 manuscript label without inventing final issue metadata.
    year = paper['year']
    if paper['id'] == 'DIEFENBACH2024':
        year = '本地2024年稿件'
    ref = f"{short_author}（{year}）. {paper['title']}. {paper['venue_or_type']}."
    identifier = paper['doi_or_id']
    if identifier:
        ref += f' DOI：{identifier}。'
    return ref


def make_document(records, sources, catalog):
    count = len(records)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.7)
    sec.left_margin, sec.right_margin = Cm(2.1), Cm(2.1)
    sec.header_distance, sec.footer_distance = Cm(0.8), Cm(0.8)
    normal = doc.styles['Normal']
    normal.font.name = 'Noto Serif CJK SC'
    normal.font.size = Pt(12.5)
    normal._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Noto Serif CJK SC')
    normal.paragraph_format.line_spacing = Pt(20)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.widow_control = True
    header = sec.header.paragraphs[0]
    set_font(header.add_run('研究生科研记录整理稿 · 电梯排队与轿厢站位统一决策'), 9, color='666666')
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_font(footer.add_run('日期待按实际情况填写  |  第 '), 9, color='666666')
    field(footer, 'PAGE')
    set_font(footer.add_run(f' 页 / 共{count}页'), 9, color='666666')
    update = OxmlElement('w:updateFields')
    update.set(qn('w:val'), 'true')
    # CT_Settings places updateFields before compat, rsids and mathPr.
    # Appending it after listSeparator/Word 2010 extensions violates the schema.
    doc.settings.element.insert_element_before(
        update, 'w:hdrShapeDefaults', 'w:footnotePr', 'w:endnotePr',
        'w:compat', 'w:docVars', 'w:rsids', 'm:mathPr',
        'w:themeFontLang', 'w:clrSchemeMapping', 'w:doNotAutoCompressPictures',
        'w:shapeDefaults', 'w:decimalSymbol', 'w:listSeparator',
    )
    doc.core_properties.title = '研究生科研记录：含选题过程、文献阅读与模型实验（80页）'
    doc.core_properties.subject = '依据项目资料整理；每页一条记录，实际日期待核对填写'
    doc.core_properties.author = ''
    doc.core_properties.comments = '新增26页前期研究，接续原稿54页模型与实验记录。文献阅读页据本地全文整理，不虚构个人阅读日期。'

    for i, r in enumerate(records):
        title = doc.add_paragraph()
        title.paragraph_format.page_break_before = bool(i)
        title.paragraph_format.keep_with_next = True
        title.paragraph_format.space_after = Pt(10)
        set_font(title.add_run(f"第{r['page']:02d}页  {r['title']}"), 15, True)
        p = doc.add_paragraph()
        set_font(p.add_run('日期：________年____月____日'), 11)
        p.paragraph_format.keep_with_next = True
        p = doc.add_paragraph()
        set_font(p.add_run(f"阶段：{r['stage']}    性质：{r['kind']}"), 9.5, color='555555')
        p.paragraph_format.keep_with_next = True
        if r['page'] == 1:
            p = doc.add_paragraph()
            set_font(p.add_run('编排：第1—5页方向筛选，第6—21页文献阅读，第22—26页课题确定，第27—80页模型与实验。前期条目为回顾整理，日期及个人经历按实际情况核对。'), 9, color='555555')
        if r.get('paper_id'):
            paper = catalog[r['paper_id']]
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = Pt(13)
            p.paragraph_format.space_after = Pt(9)
            set_font(p.add_run('阅读文献：'), 9.5, True)
            set_font(p.add_run(reference_text(paper)), 9.5)
        for label, body in r['sections'].items():
            p = doc.add_paragraph()
            label_text = label
            if r.get('paper_id'):
                label_text = {'目的': '阅读目的', '内容': '主要内容', '认识': '思考与启发', '下一步': '下一步'}.get(label, label)
            set_font(p.add_run(label_text + '：'), 12.5, True)
            set_font(p.add_run(body), 12.5)
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = Pt(12)
        p.paragraph_format.space_after = Pt(6)
        if r.get('paper_id'):
            source = '依据：项目文献库保存的该文全文。上列阅读顺序为主题编排，实际阅读时间据实填写。'
        elif r.get('source_ids'):
            names = []
            for key in r['source_ids']:
                path = PROJECT / sources[key]
                if key == 'H':
                    name = '“统一电梯排队与站位公式”聊天导出'
                elif path.suffix == '.md':
                    first = next((line for line in path.read_text(encoding='utf-8').splitlines() if line.startswith('#')), path.name)
                    name = first.lstrip('# ').strip()
                else:
                    name = path.name
                if name not in names:
                    names.append(name)
            source = '依据：' + '；'.join(names) + '。'
        else:
            source = '依据：项目聊天、现有数据及相关工作文献整理；选题和定题经过需结合本人实际经历核对。'
        set_font(p.add_run(source), 8.5, color='666666')
        p = doc.add_paragraph()
        set_font(p.add_run('补记：'), 9)
        p.paragraph_format.space_after = Pt(5)
        p = doc.add_paragraph()
        set_font(p.add_run('________________________________________________________________'), 9, color='888888')

    doc.save(OUTPUT)


def verify(records, catalog):
    reopened = Document(OUTPUT)
    titles = [p.text for p in reopened.paragraphs if re.match(r'^第\d{2}页  ', p.text)]
    assert len(titles) == len(records) == 80
    for i, title in enumerate(titles, 1):
        assert title.startswith(f'第{i:02d}页  ')
    breaks = sum(bool(p.paragraph_format.page_break_before) for p in reopened.paragraphs)
    assert breaks == 79
    text = '\n'.join(p.text for p in reopened.paragraphs)
    assert text.count('日期：________年____月____日') == 80
    assert text.count('阅读文献：') == 16
    assert '将后续90页' not in text
    assert '将后续70页' in text
    assert '代号见《使用说明与来源对照》' not in text
    for r in records:
        for label, value in r['sections'].items():
            assert value in text
        if r.get('paper_id'):
            paper = catalog[r['paper_id']]
            assert paper['title'] in text
            assert (PROJECT / 'literature_review' / paper['local_file_or_official_url']).is_file()
            assert (PROJECT / 'literature_review' / paper['local_file_or_official_url']).with_suffix('.md').is_file()
    with ZipFile(OUTPUT) as z:
        assert z.testzip() is None
        for name in z.namelist():
            if name.endswith('.xml'):
                ET.fromstring(z.read(name))
    setting_tags = [element.tag for element in reopened.settings.element]
    assert setting_tags.index(qn('w:updateFields')) < setting_tags.index(qn('w:compat'))
    assert reopened.sections[0].footer._element.xpath('.//w:fldSimple/w:r/w:t')[0].text == '1'
    report = dict(records=80, front_research_pages=26, topic_selection_pages=10,
                  individual_paper_notes=16, original_model_experiment_pages=54,
                  date_fields=80, page_breaks=79, docx_reopens=True,
                  all_literature_fulltexts_exist=True,
                  body_chars=sum(len(s) for r in records for s in r['sections'].values()),
                  output=str(OUTPUT),
                  layout_note='逐条设置新页；Word页数依赖本机字体与排版，未使用缺少Writer组件的LibreOffice转换。')
    (ROOT / 'word_v2_validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    old, sources = load_original()
    front = parse_front()
    tail = old[6:]
    for number, record in enumerate(tail, 27):
        record['page'] = number
        record['sections'] = {k: v.replace('将后续90页', '将后续70页') for k, v in record['sections'].items()}
    entries = front + tail
    catalog = {r['id']: r for r in csv.DictReader((PROJECT / 'literature_review/metadata/paper_catalog.csv').open(encoding='utf-8-sig'))}
    assert sum(bool(r.get('paper_id')) for r in entries) == 16
    make_document(entries, sources, catalog)
    verify(entries, catalog)
