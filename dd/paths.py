# -*- coding: utf-8 -*-
"""저장소 기준 경로."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, 'assets')
FONTS = os.path.join(ASSETS, 'fonts')

BACK_ART = os.path.join(ASSETS, 'card-back.png')
FONT_SB = os.path.join(FONTS, 'Pretendard-SemiBold.otf')   # 명패·값 600
FONT_MD = os.path.join(FONTS, 'Pretendard-Medium.otf')     # 정보카드 라벨 500
FONT_BD = os.path.join(FONTS, 'Pretendard-Bold.otf')       # 질문카드 라벨 700
FONT_RG = os.path.join(FONTS, 'Pretendard-Medium.otf')     # 질문카드 보조 (피클 원본과 동일 파일)
FONT_Q = os.path.join(FONTS, 'NotoSerifKR-Bold-Q.ttf')     # 질문카드 '?'

ORDERS = os.path.join(ROOT, 'orders')   # 드라이브에서 받은 주문 폴더 (커밋 안 함)
OUT = os.path.join(ROOT, 'out')         # 생성물 (커밋 안 함)
