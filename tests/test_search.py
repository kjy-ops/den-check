"""검색 테스트. 비슷한 이름을 마음대로 연결하지 않는지를 가장 먼저 본다."""

import unittest
from contextlib import closing

from app.names import letters, split_names
from app.search import MAX_SUGGESTIONS, find_name, load_index, load_names, suggest
from tests.test_judge import make_db


class SearchTest(unittest.TestCase):
    def setUp(self):
        load_index.cache_clear()
        self.addCleanup(load_index.cache_clear)
        self.index = load_index(lambda: closing(make_db()), 0)

        load_names.cache_clear()
        self.addCleanup(load_names.cache_clear)
        self.names = load_names(lambda: closing(make_db()), 0)

    def typed(self, text):
        return [i["item_seq"] for i in suggest(self.names, self.index, text)]

    def one(self, text):
        return find_name(self.index, text)

    def test_띄어쓰기가_달라도_이름이_같으면_찾는다(self):
        r = self.one("허브 나라 치약")
        self.assertEqual((r["state"], r["item"]["item_seq"]), ("same", "400"))

    def test_비슷한_이름은_후보로만_보여준다(self):
        r = self.one("허브나라골드민투")
        self.assertEqual((r["state"], r["item"]), ("similar", None))
        self.assertIn("500", [p["item_seq"] for p in r["picks"]])

    def test_종류가_다르면_연결하지_않는다(self):
        self.assertEqual(self.one("허브나라 가글")["state"], "unknown")

    def test_전혀_다른_이름은_찾지_못한다(self):
        self.assertEqual(self.one("아무거나")["state"], "unknown")

    def test_의약품은_따로_알려준다(self):
        self.assertEqual(self.one("바 연고")["state"], "medicine")

    def test_치는_순서대로_글자를_푼다(self):
        self.assertEqual(letters("소다"), "ㅅㅗㄷㅏ")
        self.assertEqual(letters("값과"), "ㄱㅏㅂㅅㄱㅗㅏ")
        # "허브나"를 치는 동안 화면에 보이는 글자는 모두 "허브나라"의 앞부분이다.
        for typing in ["ㅎ", "허", "헙", "허브", "허븐", "허브나"]:
            self.assertTrue(letters("허브나라치약").startswith(letters(typing)), typing)

    def test_조합하는_중에도_이름을_띄운다(self):
        for typing in ["ㅎ", "헙", "허브 나", "허브나랄"]:
            self.assertIn("400", self.typed(typing), typing)

    def test_자동_완성은_빈칸에_아무것도_띄우지_않는다(self):
        for typing in ["", "  ", "!!", "전혀다른이름"]:
            self.assertEqual(self.typed(typing), [], typing)
        self.assertLessEqual(len(self.typed("ㅎ")), MAX_SUGGESTIONS)

    def test_빗금으로_이은_이름을_나눈다(self):
        self.assertEqual(split_names("가나치약(딸기/민트)/다라치약"), ["가나치약(딸기/민트)", "다라치약"])
        self.assertEqual(split_names("메디안잇몸/구취치약"), ["메디안잇몸/구취치약"])


if __name__ == "__main__":
    unittest.main()
