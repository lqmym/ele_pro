"""Expand every notebook entry and generate the Word-only deliverable."""
from pathlib import Path
import csv
import importlib.util
import json
import re
from zipfile import ZipFile

from docx import Document
from lxml import etree

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
OUTPUT = ROOT / 'research_notebook_80pages_expanded.docx'


def assemble():
    spec = importlib.util.spec_from_file_location('word_v2', ROOT / 'build_word_v2.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUTPUT = OUTPUT
    old, sources = module.load_original()
    front = module.parse_front()
    tail = old[6:]
    for number, r in enumerate(tail, 27):
        r['page'] = number
        r['sections'] = {k: v.replace('将后续90页', '将后续70页') for k, v in r['sections'].items()}
    records = front + tail
    blocks = re.split(r'\n\s*\n(?=\d{2}｜)', (ROOT / 'expansions_v3.txt').read_text(encoding='utf-8').strip())
    assert len(blocks) == len(records) == 80
    for r, block in zip(records, blocks):
        lines = block.splitlines()
        number, _ = lines[0].split('｜', 1)
        assert int(number) == r['page']
        extra = dict(line.split('：', 1) for line in lines[1:])
        assert set(extra) == {'分析过程', '核查思考'}
        previous = r['sections']
        r['sections'] = {
            '目的': previous['目的'],
            '内容': previous['内容'],
            '分析过程': extra['分析过程'],
            '认识': previous['认识'],
            '核查思考': extra['核查思考'],
            '下一步': previous['下一步'],
        }
        size = sum(map(len, r['sections'].values()))
        assert 500 <= size <= 650, (r['page'], size)
    with (PROJECT / 'literature_review/metadata/paper_catalog.csv').open(encoding='utf-8-sig') as f:
        catalog = {r['id']: r for r in csv.DictReader(f)}
    return module, records, sources, catalog


def verify(records):
    doc = Document(OUTPUT)
    body = '\n'.join(p.text for p in doc.paragraphs)
    assert len(re.findall(r'^第\d{2}页  ', body, re.M)) == 80
    assert body.count('日期：________年____月____日') == 80
    assert body.count('阅读文献：') == 16
    assert body.count('分析过程：') == 80
    assert body.count('核查思考：') == 80
    assert sum(bool(p.paragraph_format.page_break_before) for p in doc.paragraphs) == 79
    for record in records:
        for text in record['sections'].values():
            assert text in body, record['page']
    with ZipFile(OUTPUT) as z:
        assert z.testzip() is None
        for name in z.namelist():
            if name.endswith(('.xml', '.rels')):
                etree.fromstring(z.read(name))
    lengths = [sum(map(len, r['sections'].values())) for r in records]
    report = {
        'records': 80,
        'min_body_chars': min(lengths),
        'max_body_chars': max(lengths),
        'mean_body_chars': round(sum(lengths) / 80, 1),
        'total_body_chars': sum(lengths),
        'original_body_chars': 24911,
        'expansion_ratio': round(sum(lengths) / 24911, 3),
        'literature_notes': 16,
        'date_fields': 80,
        'new_analysis_sections': 160,
        'word_package_reopens': True,
        'output': str(OUTPUT),
    }
    (ROOT / 'expanded_records_v3.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    (ROOT / 'word_v3_validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    module, entries, source_files, papers = assemble()
    module.make_document(entries, source_files, papers)
    verify(entries)
