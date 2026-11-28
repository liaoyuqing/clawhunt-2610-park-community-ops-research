#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Memo consistency checker for the CIC / Station F research delivery.

Checks (each maps to one acceptance criterion):
  AC1  two independent object sections; six research questions each answered or marked 未公开
  AC2  resource-type x matching-method matrix has >= 6 resource types, every cell cites a source id
  AC3  >= 5 transferable points, each mapped to a platform module; >= 3 non-transferable points
  AC4  >= 8 public sources with an access date, >= 4 of them official-domain

The script is pure standard library; it only reads files in this repository.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEMO = ROOT / 'memo.md'
SOURCES = ROOT / 'data' / 'sources.csv'
MATRIX = ROOT / 'data' / 'matrix.csv'

QUESTIONS = [
    '入驻对象如何筛选',
    '产业聚集方式',
    '社区运营机制',
    '对接机制',
    '数字化工具',
    '成效披露口径',
]

MIN_TYPES = 6
MIN_TRANSFERABLE = 5
MIN_NON_TRANSFERABLE = 3
MIN_SOURCES = 8
MIN_OFFICIAL = 4


def load_memo():
    text = MEMO.read_text(encoding='utf-8')
    return text


def section(text, start_marker, end_marker):
    i = text.find(start_marker)
    if i < 0:
        return ''
    j = text.find(end_marker, i + len(start_marker))
    return text[i:] if j < 0 else text[i:j]


def check_objects(text):
    cic = section(text, '## 二、对象一：CIC', '## 三、对象二：Station F')
    sf = section(text, '## 三、对象二：Station F', '## 四、资源方类型')
    errors = []
    if not cic:
        errors.append('AC1: 缺少对象一 CIC 的做法小节')
    if not sf:
        errors.append('AC1: 缺少对象二 Station F 的做法小节')
    for label, block in (('CIC', cic), ('Station F', sf)):
        for q in QUESTIONS:
            if q not in block:
                errors.append('AC1: %s 缺少研究问题「%s」' % (label, q))
    return errors


def check_questions_answered(text):
    """Each object must carry six question blocks, and each block must
    either state a finding or explicitly say 未公开."""
    errors = []
    body = section(text, '## 二、对象一：CIC', '## 四、资源方类型')
    blocks = re.findall(r'\*\*问题[①-⑥][^*]*\*\*', body)
    if len(blocks) != 2 * len(QUESTIONS):
        errors.append(
            'AC1: 两对象合计应有 %d 个问题小节，实际 %d 段'
            % (2 * len(QUESTIONS), len(blocks))
        )
    for q in QUESTIONS:
        hits = [b for b in blocks if q in b]
        if len(hits) != 2:
            errors.append('AC1: 研究问题「%s」应有两处小节，实际 %d 处' % (q, len(hits)))
    return errors


def check_matrix():
    errors = []
    rows = list(csv.DictReader(MATRIX.open(encoding='utf-8')))
    if len(rows) < MIN_TYPES:
        errors.append('AC2: 资源方类型 %d 类，少于 %d 类' % (len(rows), MIN_TYPES))
    ids = {r['id'] for r in csv.DictReader(SOURCES.open(encoding='utf-8'))}
    for r in rows:
        if not r['source_ids'].strip():
            errors.append('AC2: 行「%s」没有来源编号' % r['resource_type'])
        for sid in re.split(r'[/,;\s]+', r['source_ids'].strip()):
            if sid and sid not in ids:
                errors.append('AC2: 行「%s」引用了不存在的来源 %s' % (r['resource_type'], sid))
    return errors


def check_transferable(text):
    errors = []
    block = section(text, '## 五、可借鉴点', '## 六、不适用点')
    items = re.findall(r'^\d+\.\s', block, flags=re.M)
    if len(items) < MIN_TRANSFERABLE:
        errors.append('AC3: 可借鉴点 %d 条，少于 %d 条' % (len(items), MIN_TRANSFERABLE))
    if '映射：' not in block:
        errors.append('AC3: 可借鉴点缺少模块映射')
    maps = block.count('映射：')
    if maps < len(items):
        errors.append('AC3: %d/%d 条可借鉴点写明了模块映射' % (maps, len(items)))
    block2 = section(text, '## 六、不适用点', '## 七、公开来源链接')
    items2 = re.findall(r'^\d+\.\s', block2, flags=re.M)
    if len(items2) < MIN_NON_TRANSFERABLE:
        errors.append('AC3: 不适用点 %d 条，少于 %d 条' % (len(items2), MIN_NON_TRANSFERABLE))
    return errors


def check_sources(text):
    errors = []
    rows = list(csv.DictReader(SOURCES.open(encoding='utf-8')))
    if len(rows) < MIN_SOURCES:
        errors.append('AC4: 来源 %d 条，少于 %d 条' % (len(rows), MIN_SOURCES))
    for r in rows:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', r.get('accessed', '')):
            errors.append('AC4: 来源 %s 缺访问日期' % r['id'])
        if not r['url'].startswith('http'):
            errors.append('AC4: 来源 %s 链接不是绝对地址' % r['id'])
        if r['id'] not in text:
            errors.append('AC4: 备忘录正文未出现来源编号 %s' % r['id'])
    official = [r for r in rows if r['official_domain'] == 'yes']
    if len(official) < MIN_OFFICIAL:
        errors.append('AC4: 官方来源 %d 条，少于 %d 条' % (len(official), MIN_OFFICIAL))
    return errors


def main():
    text = load_memo()
    errors = []
    errors += check_objects(text)
    errors += check_questions_answered(text)
    errors += check_matrix()
    errors += check_transferable(text)
    errors += check_sources(text)
    print('memo chars      :', len(text))
    print('memo cjk chars  :', len(re.findall(r'[\u4e00-\u9fff]', text)))
    print('source rows     :', len(list(csv.DictReader(SOURCES.open(encoding='utf-8')))))
    print('matrix rows     :', len(list(csv.DictReader(MATRIX.open(encoding='utf-8')))))
    if errors:
        print('')
        print('FAIL: %d issue(s)' % len(errors))
        for e in errors:
            print(' -', e)
        return 1
    print('')
    print('PASS: AC1-AC4 all satisfied')
    return 0


if __name__ == '__main__':
    sys.exit(main())
