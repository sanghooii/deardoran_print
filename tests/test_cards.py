# -*- coding: utf-8 -*-
"""카드 생성 자동 점검 (합성 사진 사용, 고객 사진 불필요).

    python3 tests/test_cards.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf  # noqa: E402

from dd import cardparts, cards, order  # noqa: E402
from tests import fixtures  # noqa: E402


def main():
    cardparts.selftest()  # 편집기 실측 좌표 대조
    with tempfile.TemporaryDirectory() as tmp:
        fixtures.make_all(tmp)
        expect = {'DD-000000-0001': ('rel', 4, ['3번 명패']),
                  'DD-000000-0002': ('name', 1, []),
                  'DD-000000-0003': ('match', 3, [])}
        for no, (kind, n, warn_keys) in expect.items():
            s, out = cards.build(os.path.join(tmp, no), os.path.join(tmp, 'out'))
            doc = pymupdf.open(os.path.join(out, s['PDF']))
            assert len(doc) == 40, (no, len(doc))
            assert s['입력인원'] == n and s['질문카드쌍'] == 10 - n, s
            for k in warn_keys:
                assert any(k in w for w in s['경고']), (no, s['경고'])
            print('ok', no, kind, s['경고'])
        # 주문정보 오류는 멈춰야 한다
        bad = os.path.join(tmp, 'DD-000000-0002')
        os.remove(os.path.join(bad, '01_한새벽.jpg'))
        try:
            cards.build(bad, os.path.join(tmp, 'out'))
            raise AssertionError('사진 없는 주문이 통과됨')
        except order.OrderError as e:
            print('ok 사진 누락 감지:', e)
    print('전체 통과')


if __name__ == '__main__':
    main()
