"""판정 테스트. 실행: python -m unittest -v

작은 가짜 DB를 메모리에 만들어 시험하므로 실제 DB와 API를 건드리지 않는다.
"""

import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from app.criteria import CRITERIA
from app.judge import CONFIRMED, NOT_FOUND, UNKNOWN, concern_result, find_words, judge, mark, not_counted_usage

SCHEMA = Path(__file__).resolve().parent.parent / "scripts" / "schema.sql"
COMMON = "이를 희게 유지하고 튼튼하게 한다. 구취를 제거한다. 심미효과를 높인다."


def make_db():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA.read_text(encoding="utf-8"))
    db.executemany("INSERT INTO answers VALUES (?, '2026-12-27', ?, ?, '질문', ?, '답변')", [
        (1, "미백", "white", "AI 1"), (2, "미백", "white", "AI 2"), (3, "시림", "cold", "AI 1"),
    ])
    db.executemany("INSERT INTO permits VALUES (?, '이름', '업체', '[41400]치약제', '2020-01-01', ?, '2026-12-28')", [
        ("100", "치아미백, " + COMMON), ("200", COMMON), ("300", "치아미백"), ("400", "시린이 완화"), ("500", COMMON),
    ])
    db.executemany("INSERT INTO permit_names VALUES (?, ?)", [
        ("100", "가치약"), ("400", "허브나라치약"), ("400", "허브나라골드치약"), ("500", "허브나라치약골드민트"),
    ])
    db.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, NULL, ?)", [
        (1, "a", "가 치약", "치약", "확인됨", "100"),
        (2, "b", "나 치약", "치약", "확인됨", "200"),
        (3, "c", "다 치약", "치약", "후보 여러 개", None),
        (4, "d", "라 치약", "치약", "찾지 못함", None),
        (5, "e", "마 미백제", "치아미백제", "확인됨", "300"),
        (6, "f", "바 연고", "의약품", "대조 안 함", None),
        (7, "g", "사 치약", "치약", "확인됨", "200"),
    ])
    db.executemany("INSERT INTO mentions VALUES (?, ?, '말')", [
        (1, 1), (1, 2), (2, 1), (3, 1), (4, 1), (4, 2), (5, 1), (6, 1), (2, 3), (7, 3),
    ])
    db.commit()
    return db


class JudgeTest(unittest.TestCase):
    def test_관련_말이_있으면_효능_확인(self):
        self.assertEqual(judge("시림", "감수성이 강한 치아의 보호"), CONFIRMED)
        self.assertEqual(judge("잇몸", "치은염 예방"), CONFIRMED)
        self.assertEqual(judge("입냄새", "구강내 악취제거"), CONFIRMED)
        self.assertEqual(judge("미백", "치아미백, 충치예방"), CONFIRMED)

    def test_같은_뜻의_다른_말도_센다(self):
        for concern, text in (("잇몸", "충치 예방, 풍치 예방"), ("입냄새", "입냄새를 제거한다"), ("시림", "치아 과민증으로 인한 통증의 완화")):
            self.assertEqual(judge(concern, text), CONFIRMED)

    def test_희게_유지와_심미효과는_미백으로_세지_않는다(self):
        self.assertEqual(judge("미백", COMMON), NOT_FOUND)

    def test_허가를_찾지_못하면_효능_없음이_아니라_이름_확인_안_됨(self):
        self.assertEqual(judge("미백", None), UNKNOWN)

    def test_칠할_자리를_모두_찾는다(self):
        text = "구취제거, 구취예방"
        self.assertEqual([text[a:b] for a, b in find_words(text, ["구취"])], ["구취", "구취"])


    def test_칠해도_원문의_글자는_바뀌지_않는다(self):
        parts = mark("치아미백, 구취제거", ["미백", "치아미백"])
        self.assertEqual("".join(p for p, _ in parts), "치아미백, 구취제거")
        self.assertEqual([p for p, on in parts if on], ["치아미백"])


class ConcernResultTest(unittest.TestCase):
    def setUp(self):
        self.db = make_db()
        self.addCleanup(self.db.close)

    def test_세_상태의_합은_전체와_같다(self):
        r = concern_result(self.db, "미백")
        self.assertEqual(r["total"], 4)
        self.assertEqual(r["counts"], {CONFIRMED: 1, NOT_FOUND: 1, UNKNOWN: 2})

    def test_치아미백제와_의약품은_개수에_넣지_않는다(self):
        r = concern_result(self.db, "미백")
        self.assertEqual([p["name"] for p in r["others"]], ["마 미백제", "바 연고"])

    def test_여러_AI가_추천해도_제품은_한_번만_센다(self):
        first = concern_result(self.db, "미백")["products"][0]
        self.assertEqual((first["name"], first["ai_count"]), ("가 치약", 2))

    def test_그_고민에_추천된_제품만_센다(self):
        self.assertEqual([p["name"] for p in concern_result(self.db, "시림")["products"]], ["나 치약", "사 치약"])

    def test_데이터가_없어도_오류가_나지_않는다(self):
        self.assertEqual(concern_result(self.db, "잇몸")["total"], 0)

    def test_세지_않는_말이_얼마나_흔한지(self):
        self.assertEqual(not_counted_usage(self.db, "미백"), (3, 3))

    def test_기준을_바꾸면_DB를_고치지_않아도_결과가_바뀐다(self):
        with patch.dict(CRITERIA["미백"], {"counted": ["미백", "이를 희게 유지"]}):
            self.assertEqual(concern_result(self.db, "미백")["counts"][CONFIRMED], 2)
        self.assertEqual(concern_result(self.db, "미백")["counts"][CONFIRMED], 1)


class CriteriaTest(unittest.TestCase):
    def test_세지_않는_말에는_이유가_있고_세는_말과_겹치지_않는다(self):
        for concern, c in CRITERIA.items():
            self.assertTrue(c["counted"], concern)
            for phrase in c["not_counted"]:
                self.assertTrue(c["reason"], concern)
                self.assertFalse(find_words(phrase, c["counted"]), phrase)


if __name__ == "__main__":
    unittest.main()
