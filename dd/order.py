# -*- coding: utf-8 -*-
"""주문정보.txt 읽기 — 편집기(editor/assets/app.js buildInfoText) 형식.

지원 형식
- 현재 형식: '유형:' 줄이 있다 (같은 사진 찾기 (이름) / 같은 사진 찾기 (호칭) / 얼굴·정보 매칭).
- 12/13 이전 형식: '유형:' 줄이 없고 상품 줄에 '정보 카드'가 있으면 얼굴·정보 매칭.

사람 머리줄
- 이름형·매칭형: "1. 박이한 (나)"      → 이름=박이한, 호칭=나
- 호칭형:        "1. 할머니 (김복순)"  → 호칭=할머니, 이름=김복순
  괄호가 없을 수도 있다 ("1. 박여빈").
"""
import datetime as _dt
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional

KIND_NAME, KIND_REL, KIND_MATCH = 'name', 'rel', 'match'
KIND_LABEL = {KIND_NAME: '같은 사진 찾기 (이름)', KIND_REL: '같은 사진 찾기 (호칭)',
              KIND_MATCH: '얼굴·정보 매칭'}
SLOTS = 10


class OrderError(ValueError):
    """주문정보를 믿고 제작할 수 없는 상태 (사람이 확인해야 함)."""


@dataclass
class Person:
    idx: int                    # 편집기 칸 번호 1~10 (기본 그림 색도 이 번호로 정해진다)
    name: str = ''
    rel: str = ''
    birth: Optional[_dt.date] = None
    cal: str = '양'             # '양' | '음'
    job: str = ''
    trait: str = ''
    file: Optional[str] = None  # 사진 파일 이름, 없으면 기본 그림
    orig: Optional[tuple] = None
    saved: Optional[tuple] = None
    zoom: float = 1.0
    ox: float = 0.0
    oy: float = 0.0
    path: Optional[str] = None  # 실제 파일 경로 (load 후)

    @property
    def birth_text(self):
        return self.birth.strftime('%Y.%m.%d') if self.birth else ''

    def card_text(self, kind):
        """얼굴 카드 명패에 들어갈 글자 (매칭형은 없음)."""
        if kind == KIND_NAME:
            return self.name
        if kind == KIND_REL:
            return self.rel
        return ''


@dataclass
class Order:
    order_no: str
    kind: str
    submitted: str
    people: List[Person] = field(default_factory=list)
    folder: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    @property
    def q_pairs(self):
        return SLOTS - len(self.people)


def _kind(txt):
    m = re.search(r'^유형:\s*(.+)$', txt, re.M)
    if m:
        v = m.group(1).strip()
        if '호칭' in v:
            return KIND_REL
        if '이름' in v:
            return KIND_NAME
        if '매칭' in v:
            return KIND_MATCH
        raise OrderError(f'알 수 없는 유형: {v}')
    prod = re.search(r'^상품:\s*(.+)$', txt, re.M)
    if prod and '정보 카드' in prod.group(1):
        return KIND_MATCH
    raise OrderError('유형을 알 수 없음 (유형 줄 없음)')


def _date(s):
    y, m, d = (int(x) for x in s.split('.'))
    return _dt.date(y, m, d)


def parse_text(txt):
    order_no = re.search(r'^주문번호:\s*(\S+)', txt, re.M)
    if not order_no:
        raise OrderError('주문번호 줄이 없음')
    order_no = order_no.group(1)
    if not re.fullmatch(r'DD-\d{6}-\d{4}', order_no):
        raise OrderError(f'주문번호 형식이 다름: {order_no}')
    kind = _kind(txt)
    sub = re.search(r'^제출 시각:\s*(.+)$', txt, re.M)
    o = Order(order_no=order_no, kind=kind, submitted=sub.group(1).strip() if sub else '')

    for b in re.split(r'\n(?=\d{1,2}\. )', txt):
        m = re.match(r'(\d{1,2})\.\s+(.+?)\s*\n', b)
        if not m:
            continue
        idx, head = int(m.group(1)), m.group(2).strip()
        hm = re.fullmatch(r'(.+?)\s*\((.+)\)', head)
        first, second = (hm.group(1).strip(), hm.group(2).strip()) if hm else (head, '')
        p = Person(idx=idx)
        if kind == KIND_REL:
            p.rel, p.name = first, second
        else:
            p.name, p.rel = first, second
        bm = re.search(r'생일:\s*([\d.]+)\s*\((양|음)\)', b)
        if bm:
            p.birth, p.cal = _date(bm.group(1)), bm.group(2)
        for key, attr in (('직업', 'job'), ('특징', 'trait')):
            mm = re.search(rf'^\s*{key}:\s*(.+)$', b, re.M)
            if mm:
                setattr(p, attr, mm.group(1).strip())
        fm = re.search(r'사진 파일:\s*(.+?)\s*$', b, re.M)
        if fm:
            p.file = fm.group(1)
            om = re.search(r'사진 원본:\s*(\d+)×(\d+)px', b)
            sm = re.search(r'저장 파일 크기:\s*(?:원본 그대로\s*\()?\s*(\d+)×(\d+)', b)
            zm = re.search(r'확대\s*([\d.]+)배\s*·\s*위치 오프셋\s*\((-?[\d.]+),\s*(-?[\d.]+)\)', b)
            if not (om and sm and zm):
                raise OrderError(f'{idx}번 사진 정보(원본·저장 크기·확대·오프셋)가 빠짐')
            p.orig = (int(om.group(1)), int(om.group(2)))
            p.saved = (int(sm.group(1)), int(sm.group(2)))
            p.zoom, p.ox, p.oy = float(zm.group(1)), float(zm.group(2)), float(zm.group(3))
        elif '기본 그림' not in b:
            raise OrderError(f'{idx}번: 사진 파일도 기본 그림 표시도 없음')
        o.people.append(p)

    if not o.people:
        raise OrderError('입력된 가족이 없음')
    idxs = [p.idx for p in o.people]
    if len(set(idxs)) != len(idxs) or not all(1 <= i <= SLOTS for i in idxs):
        raise OrderError(f'칸 번호 이상: {idxs}')
    for p in o.people:
        if not p.card_text(kind) and kind != KIND_MATCH:
            raise OrderError(f'{p.idx}번: 카드에 넣을 {"이름" if kind == KIND_NAME else "호칭"}이 없음')
        if kind == KIND_MATCH and not (p.name and p.birth):
            raise OrderError(f'{p.idx}번: 매칭형인데 이름·생일이 없음')

    comp = re.search(r'^구성:.*?(\d+)명', txt, re.M)
    if comp and int(comp.group(1)) != len(o.people):
        raise OrderError(f'구성 줄 인원({comp.group(1)})과 실제 인원({len(o.people)})이 다름')
    return o


def load(folder):
    """주문 폴더(주문정보.txt + 사진)를 읽고 파일을 확인한다."""
    txt = open(os.path.join(folder, '주문정보.txt'), encoding='utf-8').read()
    o = parse_text(txt)
    o.folder = folder
    from PIL import Image
    for p in o.people:
        if not p.file:
            continue
        p.path = os.path.join(folder, p.file)
        if not os.path.exists(p.path):
            raise OrderError(f'{p.idx}번 사진 파일 없음: {p.file}')
        size = Image.open(p.path).size
        if size != p.saved:
            raise OrderError(f'{p.idx}번 사진 크기가 주문정보와 다름: 실제 {size}, 기록 {p.saved}')
    return o
