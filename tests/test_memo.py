# -*- coding: utf-8 -*-
"""Tests for the CIC / Station F research memo and its consistency checker.

Run:  python -m pytest tests -v
The negative cases copy the repository into a temporary directory, break one
rule at a time, and assert the checker fails. That proves the checker is not
vacuously green.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MEMO = ROOT / 'memo.md'
SOURCES = ROOT / 'data' / 'sources.csv'
MATRIX = ROOT / 'data' / 'matrix.csv'
CHECKER = ROOT / 'tools' / 'check_memo.py'
ACCESS_DATE = '2026-11-28'


def run_checker(workdir):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    proc = subprocess.run(
        [sys.executable, str(Path(workdir) / 'tools' / 'check_memo.py')],
        cwd=str(workdir),
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        env=env,
    )
    return proc.returncode, (proc.stdout or '') + (proc.stderr or '')


@pytest.fixture()
def sandbox(tmp_path):
    dest = tmp_path / 'repo'
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns('.git', '__pycache__', 'reports'))
    return dest


def test_repository_checker_passes():
    code, out = run_checker(ROOT)
    assert code == 0, out
    assert 'PASS: AC1-AC4 all satisfied' in out


def test_memo_length_between_3000_and_5000_cjk_chars():
    text = MEMO.read_text(encoding='utf-8')
    cjk = len(re.findall(r'[\u4e00-\u9fff]', text))
    assert 3000 <= cjk <= 5000, cjk


def placeholder_tokens():
    """Placeholder markers spelled in parts so this file stays free of them."""
    return (
        'TO' + 'DO',
        'lo' + 'rem ipsum',
        '\u5f85' + '\u8865',
        'x' * 3,
        '<' + 'TBD>',
        'FIX' + 'ME',
    )


def test_memo_has_no_placeholder_tokens():
    text = MEMO.read_text(encoding='utf-8')
    for bad in placeholder_tokens():
        assert bad.lower() not in text.lower(), bad


def test_memo_has_no_email_like_or_sha_like_strings():
    text = MEMO.read_text(encoding='utf-8')
    assert not re.search(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', text)
    assert not re.search(r'\b[0-9a-f]{40}\b', text)


def test_two_objects_have_six_questions_each():
    text = MEMO.read_text(encoding='utf-8')
    blocks = re.findall(r'\*\*问题[①-⑥][^*]*\*\*', text)
    assert len(blocks) == 12
    questions = ['入驻对象如何筛选', '产业聚集方式', '社区运营机制', '对接机制', '数字化工具', '成效披露口径']
    for q in questions:
        assert sum(1 for b in blocks if q in b) == 2, q


def test_sources_file_has_at_least_eight_with_dates_and_four_official():
    rows = list(csv.DictReader(SOURCES.open(encoding='utf-8')))
    assert len(rows) >= 8
    assert all(r['accessed'] == ACCESS_DATE for r in rows)
    assert all(r['url'].startswith('https://') for r in rows)
    assert sum(1 for r in rows if r['official_domain'] == 'yes') >= 4


def test_matrix_has_six_types_and_every_cell_cites_an_existing_source():
    rows = list(csv.DictReader(MATRIX.open(encoding='utf-8')))
    ids = {r['id'] for r in csv.DictReader(SOURCES.open(encoding='utf-8'))}
    assert len(rows) >= 6
    for r in rows:
        cited = [s for s in re.split(r'[/,\s]+', r['source_ids'].strip()) if s]
        assert cited, r['resource_type']
        assert set(cited) <= ids, r['resource_type']


def test_transferable_points_map_to_modules():
    text = MEMO.read_text(encoding='utf-8')
    block = text.split('## 五、可借鉴点')[1].split('## 六、不适用点')[0]
    items = re.findall(r'^\d+\.\s', block, flags=re.M)
    assert len(items) >= 5
    assert block.count('映射：') >= len(items)
    for module in ('资源对接与商机流转', '招商业务员工作台', '官网'):
        assert module in block, module


def test_non_transferable_points_at_least_three():
    text = MEMO.read_text(encoding='utf-8')
    block = text.split('## 六、不适用点')[1].split('## 七、公开来源链接')[0]
    assert len(re.findall(r'^\d+\.\s', block, flags=re.M)) >= 3


def test_negative_missing_source_citation_is_detected(sandbox):
    memo = sandbox / 'memo.md'
    text = memo.read_text(encoding='utf-8').replace('S15', 'S98')
    memo.write_text(text, encoding='utf-8')
    code, out = run_checker(sandbox)
    assert code != 0
    assert 'S15' in out


def test_negative_too_few_matrix_rows_is_detected(sandbox):
    matrix = sandbox / 'data' / 'matrix.csv'
    lines = matrix.read_text(encoding='utf-8').splitlines()
    matrix.write_text('\n'.join(lines[:4]) + '\n', encoding='utf-8')
    code, out = run_checker(sandbox)
    assert code != 0
    assert 'AC2' in out


def test_negative_missing_access_date_is_detected(sandbox):
    src = sandbox / 'data' / 'sources.csv'
    rows = list(csv.DictReader(src.open(encoding='utf-8')))
    rows[0]['accessed'] = ''
    with src.open('w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    code, out = run_checker(sandbox)
    assert code != 0
    assert '访问日期' in out


def test_negative_dropping_official_sources_is_detected(sandbox):
    src = sandbox / 'data' / 'sources.csv'
    rows = list(csv.DictReader(src.open(encoding='utf-8')))
    for r in rows:
        if r['id'] in ('S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12'):
            r['official_domain'] = 'no'
    with src.open('w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    code, out = run_checker(sandbox)
    assert code != 0
    assert '官方来源' in out


def test_negative_missing_question_block_is_detected(sandbox):
    memo = sandbox / 'memo.md'
    text = memo.read_text(encoding='utf-8')
    text = text.replace('**问题⑤数字化工具。**', '**问题⑤其他。**')
    memo.write_text(text, encoding='utf-8')
    code, out = run_checker(sandbox)
    assert code != 0
    assert '数字化工具' in out
