"""화면 테스트. 가짜 DB 파일로 주소마다 제대로 나오는지 확인한다."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main
from app.concerns import CONCERNS
from app.criteria import CRITERIA
from app.data import KIND_CLASS, permits_with
from app.judge import CONFIRMED, judge
from app.search import kind_of
from tests.test_judge import make_db


class PageTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        source, target = make_db(), sqlite3.connect(self.path)
        source.backup(target)
        source.close()
        target.close()
        patcher = patch.object(main, "DB_PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app, raise_server_exceptions=False)

    def test_고민으로_보기에_고민_4개와_센_숫자가_나온다(self):
        page = self.client.get("/concern")
        self.assertEqual(page.status_code, 200)
        for c in CONCERNS:
            self.assertIn(f'href="/concern/{c["slug"]}"', page.text)
        self.assertIn("AI 추천 4개", page.text)

    def test_확인_결과에_세_상태의_개수가_나온다(self):
        text = self.client.get("/concern/whitening").text
        for words in ("추천한 4개 중 <br><em>1개</em>", "효능 확인 1", "관련 효능 없음 1", "이름 확인 안 됨 2"):
            self.assertIn(words, text)

    def test_상태끼리_묶어_효능_확인부터_보여준다(self):
        text = self.client.get("/concern/whitening").text
        order = [text.index(f"<strong>{n} 치약") for n in "가나라다"]  # 라 치약은 AI 2곳, 다 치약은 1곳이 추천했다
        self.assertEqual(order, sorted(order))

    def test_출처와_측정_주와_주의_문구가_있다(self):
        text = self.client.get("/concern/whitening").text
        self.assertIn("https://www.genrank.com/ko-kr/q/white", text)
        self.assertIn("2026-12-27 측정", text)
        self.assertIn("더 좋은 제품이라는 뜻은 아니에요", text)

    def test_제품이_없는_고민은_안내를_보여준다(self):
        page = self.client.get("/concern/gum")
        self.assertEqual(page.status_code, 200)
        self.assertIn("아직 확인할 제품이 없어요", page.text)

    def test_없는_주소는_404_안내를_보여준다(self):
        for url in ("/concern/none", "/product/none", "/pain/none", "/none"):
            page = self.client.get(url)
            self.assertEqual(page.status_code, 404)
            self.assertIn("없는 페이지예요", page.text)

    def test_DB가_없으면_자세한_오류_대신_안내를_보여준다(self):
        with patch.object(main, "DB_PATH", self.path.with_name("missing.db")):
            page = self.client.get("/")
        self.assertEqual(page.status_code, 503)
        self.assertIn("불러올 수 없어요", page.text)
        self.assertNotIn("sqlite", page.text.lower())

    def test_제품_상세는_AI가_한_말과_허가_원문을_보여준다(self):
        text = self.client.get("/product/a?concern=whitening").text
        for words in ("미백 관련 효능이 적혀 있어요", "AI 1", "AI 2", "<mark>미백</mark>", "허가 이름"):
            self.assertIn(words, text)

    def test_확인_결과를_비교_칸보다_먼저_보여준다(self):
        for slug in "abcf":  # 효능 확인, 관련 효능 없음, 이름 확인 안 됨, 의약품
            text = self.client.get(f"/product/{slug}").text
            self.assertLess(text.index('class="result'), text.index('class="pair"'), slug)

    def test_고른_고민에_따라_결과가_달라진다(self):
        self.assertIn("미백 관련 효능은 적혀 있지 않아요", self.client.get("/product/b?concern=whitening").text)
        # 고민이 틀리거나 없으면 AI가 추천한 첫 번째 고민으로 보여준다.
        for url in ("/product/b", "/product/b?concern=gum", "/product/b?concern=x"):
            self.assertIn("시린 이 관련 효능은 적혀 있지 않아요", self.client.get(url).text)

    def test_세지_않는_말이_있으면_이유를_보여준다(self):
        self.assertIn("제품을 구분해 주지 못하는 말", self.client.get("/product/b?concern=whitening").text)
        self.assertNotIn("제품을 구분해 주지 못하는 말", self.client.get("/product/a?concern=whitening").text)

    def test_이름을_확인하지_못한_제품은_효능_결과를_말하지_않는다(self):
        for slug in "cd":
            text = self.client.get(f"/product/{slug}").text
            self.assertIn("허가 여부를 판단한 것은 아니에요", text)
            self.assertNotIn("관련 효능 없음", text)
            self.assertNotIn("다른 고민</dt>", text)

    def test_의약품은_이름_확인_안_됨으로_보여주지_않는다(self):
        text = self.client.get("/product/f").text
        self.assertIn("의약품이라 치약과 따로 보여줘요", text)
        self.assertNotIn("이름 확인", text)

    def test_같은_허가를_쓰는_제품을_알려준다(self):
        self.assertIn('href="/product/g"', self.client.get("/product/b").text)
        self.assertNotIn("같은 허가를 쓰는", self.client.get("/product/a").text)

    def test_쇼핑_버튼은_이름이_확인된_치약에_효능과_상관없이_나온다(self):
        # a 효능 확인, b 관련 효능 없음 / c, d 이름 확인 안 됨, e 치아미백제, f 의약품
        for slug, shown in {"a": True, "b": True, "c": False, "d": False, "e": False, "f": False}.items():
            text = self.client.get(f"/product/{slug}?concern=whitening").text
            self.assertEqual("네이버 쇼핑에서 찾기" in text, shown, slug)
            self.assertEqual("수수료를 받지 않아요" in text, shown, slug)

    def test_검색은_POST로만_받고_넣은_글을_결과에_보여준다(self):
        self.assertIn('value="아무거나"', self.client.post("/search", data={"q": "아무거나"}).text)
        self.assertNotIn("미백", self.client.get("/search?q=가 치약", follow_redirects=False).text)

    def test_이름이_같으면_바로_제품_화면을_연다(self):
        for q, url in [("가 치약", "/product/a?from=search"), ("허브나라치약", "/permit/400?name=")]:
            page = self.client.post("/search", data={"q": q}, follow_redirects=False)
            self.assertEqual(page.status_code, 303)
            self.assertTrue(page.headers["location"].startswith(url), page.headers["location"])

    def test_검색으로_연_제품은_뒤로_가면_첫_화면이다(self):
        self.assertIn('class="back" href="/"', self.client.get("/product/a?from=search").text)
        self.assertIn('class="back" href="/concern/', self.client.get("/product/a").text)
        self.assertIn('href="/product/g?from=search"', self.client.get("/product/b?from=search").text)
        for item in self.client.post("/suggest", data={"q": "가"}).json():
            self.assertTrue("from=search" in item["url"] or item["url"].startswith("/permit/"), item["url"])

    def test_허가_내용_화면에도_확인_결과_줄이_있다(self):
        text = self.client.get("/permit/400").text
        self.assertLess(text.index('class="result'), text.index('class="pair"'))

    def test_넣은_글의_태그는_글자로만_보여준다(self):
        self.assertNotIn("<script>", self.client.post("/search", data={"q": "<script>alert(1)</script>"}).text)

    def test_너무_긴_이름과_빈_이름도_안내를_보여준다(self):
        self.assertEqual(self.client.post("/suggest", data={"q": "가" * 101}).status_code, 422)
        page = self.client.post("/search", data={"q": "가" * 101})
        self.assertEqual(page.status_code, 422)
        self.assertIn("이름이 너무 길어요", page.text)
        for q in ("", "치약", "!!"):
            self.assertIn("찾은 제품이 없어요", self.client.post("/search", data={"q": q}).text)

    def test_AI가_추천하지_않은_허가도_볼_수_있다(self):
        text = self.client.get("/permit/400?name=허브나라치약").text
        self.assertIn("<h1 class=\"name\">허브나라치약</h1>", text)
        self.assertIn("AI 답변에는 나오지 않은", text)
        self.assertNotIn("없는이름", self.client.get("/permit/400?name=없는이름").text)
        self.assertEqual(self.client.get("/permit/999").status_code, 404)

    def test_사례가_자료와_맞지_않으면_첫_화면에_보여주지_않는다(self):
        self.assertNotIn("다른 사례", self.client.get("/").text)

    def test_많이_아플_때는_제품_없이_응급_증상부터_보여준다(self):
        text = self.client.get("/pain").text
        self.assertLess(text.index("바로 응급실로"), text.index("근처 치과 찾기"))
        self.assertIn('href="https://map.naver.com/p/search/', text)
        self.assertIn("응급의료포털", text)
        self.assertNotIn("/product/", text)

    def test_뒤로_가는_화살표가_어디로_가는지_알려준다(self):
        for url, href, label in [("/concern/whitening", "/concern", "다른 고민 고르기"), ("/concern", "/", "첫 화면으로"), ("/pain", "/", "첫 화면으로"), ("/none", "/", "첫 화면으로"),
                                 ("/permit/400", "/", "첫 화면으로"), ("/product/a?concern=whitening", "/concern/whitening", "미백 결과로 돌아가기")]:
            self.assertIn(f'class="back" href="{href}" title="{label}" aria-label="{label}"', self.client.get(url).text)

    def test_많이_아플_때는_첫_화면에서_갈_수_있다(self):
        for url in ("/", "/concern"):
            self.assertIn('href="/pain"', self.client.get(url).text)

    def test_모든_화면에_탭이_있고_지금_탭을_표시한다(self):
        for url, now in [("/", None), ("/concern", "/concern"), ("/concern/gum", "/concern"), ("/ai", "/ai"), ("/find", "/find"), ("/compare", "/compare"), ("/product/a", None)]:
            text = self.client.get(url).text
            for tab in ("/concern", "/ai", "/find", "/compare"):
                self.assertEqual(f'<a href="{tab}" aria-current="page">' in text, tab == now, (url, tab))
                self.assertIn(f'<a href="{tab}"', text)

    def test_첫_화면에_네_고민을_더한_결과가_나온다(self):
        # 미백 4건(가 효능 확인, 나 효능 없음, 다와 라 이름 확인 안 됨)과 시림 2건(나와 사 효능 없음)
        text = self.client.get("/").text
        self.assertIn("AI 추천 6건 중 <em>1건</em>", text)
        for words in ("효능 확인 1", "관련 효능 없음 3", "이름 확인 안 됨 2"):
            self.assertIn(words, text)

    def test_AI별_결과는_세_상태를_따로_보여주고_순위를_매기지_않는다(self):
        text = self.client.get("/ai").text
        self.assertLess(text.index("<h2>AI 1</h2>"), text.index("<h2>AI 2</h2>"))
        self.assertIn("추천 6건 중 <b>1건</b>", text)
        self.assertIn("추천 2건 중 <b>1건</b>", text)
        self.assertIn("AI가 틀렸다는 뜻이 아니에요", text)
        self.assertIn('href="/product/b?concern=sensitive&amp;from=ai"', text)
        self.assertNotIn("%", text.split("<main", 1)[1].split("</main>")[0].replace("%3A", ""))
        self.assertIn('class="back" href="/ai"', self.client.get("/product/b?concern=sensitive&from=ai").text)

    def test_첫_화면의_숫자는_자료에서_센다(self):
        self.assertIn("AI 서비스 2곳이 추천한 제품 6개를 식약처 허가 5건과", self.client.get("/").text)

    def test_붙여넣기_화면은_없다(self):
        for url in ("/", "/concern/whitening"):
            text = self.client.get(url).text
            self.assertNotIn('href="/search"', text)
            self.assertNotIn("<textarea", text)
        self.assertEqual(self.client.get("/search", follow_redirects=False).headers["location"], "/")

    def test_고른_효능이_모두_적힌_허가만_나온다(self):
        text = self.client.get("/find?effect=whitening&effect=breath").text
        self.assertIn("<em>1건</em>", text)  # 100번만 미백과 구취가 모두 있다
        self.assertIn(">가 치약</a>", text)
        self.assertIn("AI 서비스 2곳이 추천", text)
        self.assertIn("허가가 없어요", self.client.get("/find?effect=sensitive&effect=gum").text)

    def test_효능_찾기의_SQL은_화면의_판정과_같다(self):
        with main.open_db() as db:
            rows = db.execute("SELECT item_seq, efficacy_text FROM permits WHERE class_name LIKE '%치약%'").fetchall()
            for topics in (["시림"], ["미백"], ["입냄새"], ["입냄새", "미백"]):
                want = {seq for seq, text in rows if all(judge(t, text) == CONFIRMED for t in topics)}
                total, _, found = permits_with(db, topics, "치약", 1, 100)
                self.assertEqual(({f["item_seq"] for f in found}, total), (want, len(want)), topics)

    def test_효능을_고르지_않거나_모르는_값이면_고르라고_안내한다(self):
        for url in ("/find", "/find?effect=x", "/find?kind=x"):
            page = self.client.get(url)
            self.assertEqual(page.status_code, 200)
            self.assertIn("효능을 하나 이상 골라 주세요", page.text)
        page = self.client.get("/find?effect=gum&page=0")
        self.assertEqual(page.status_code, 422)
        self.assertIn("주소를 확인해 주세요", page.text)

    def test_찾은_제품에서_뒤로_가면_찾은_결과로_돌아간다(self):
        text = self.client.get("/product/a?concern=whitening&from=find&effect=whitening&kind=치약&page=2").text
        self.assertIn('class="back" href="/find?effect=whitening&amp;kind=%EC%B9%98%EC%95%BD&amp;page=2"', text)
        self.assertIn('class="back" href="/concern/', self.client.get("/product/a?from=https://x.com").text)

    def test_두_제품_중_한쪽에만_적힌_효능을_알려준다(self):
        text = self.client.get("/compare?a=a&b=b").text
        self.assertIn("미백 관련 효능은 가 치약에만 적혀 있어요", text)
        self.assertEqual(text.count("한쪽에만 적혀 있어요"), 1)
        text = self.client.get("/compare?a=b&b=g").text
        self.assertIn("네 고민의 확인 결과가 같아요", text)
        self.assertIn("같은 식약처 허가 한 건", text)

    def test_허가를_정하지_못한_제품은_비교하지_않는다(self):
        for slug, words in (("c", "허가 여부를 판단한 것은 아니에요"), ("f", "의약품이라")):
            text = self.client.get(f"/compare?a=a&b={slug}").text
            self.assertIn(words, text)
            self.assertNotIn("확인 결과</p>", text)

    def test_비교할_제품을_이름으로_고른다(self):
        send = lambda q: self.client.post("/compare", data={"side": "b", "a": "a", "q": q}, follow_redirects=False)
        page = send("허브나라골드치약")
        self.assertEqual(page.status_code, 303)
        self.assertIn("허브나라골드치약</h2>", self.client.get(page.headers["location"]).text)
        self.assertIn("이름이 같은 품목을 찾지 못했어요", send("아무거나").text)
        self.assertEqual(send("치약").status_code, 200)

    def test_목록에서_골라도_먼저_고른_제품이_남는다(self):
        self.assertIn('href="/find?kind=%EC%B9%98%EC%95%BD&amp;pick=b&amp;a=a"', self.client.get("/compare?a=a").text)
        self.assertIn('href="/find?kind=%EC%B9%98%EC%95%BD&amp;pick=a"', self.client.get("/compare").text)
        text = self.client.get("/find?pick=b&a=a").text
        self.assertIn("두 번째 제품을 골라 주세요", text)
        self.assertIn('<input type="hidden" name="a" value="a">', text)  # 효능으로 좁혀도 남는다
        self.assertIn('href="/compare?a=a&amp;b=b"', text)
        self.assertIn("이미 골랐어요", text)
        self.assertNotIn('href="/compare?a=a&amp;b=a"', text)
        self.assertIn('href="/compare?a=a&amp;b=400%3A', text)
        detail = self.client.get("/product/b?from=find&kind=치약&page=1&pick=b&a=a").text
        self.assertIn('href="/compare?a=a&amp;b=b">이 제품으로 비교하기', detail)
        self.assertIn("pick=b&amp;a=a", detail)  # 뒤로 가도 고르는 중이다
        self.assertEqual(self.client.get("/find?pick=b&a=none").status_code, 404)
        self.assertNotIn("골라 주세요</h1>", self.client.get("/find?pick=x").text)

    def test_없는_제품은_비교할_수_없다(self):
        for key in ("none", "400:없는이름", "999:가치약"):
            self.assertEqual(self.client.get(f"/compare?a={key}").status_code, 404)

    def test_CSS_주소에_고친_시각이_붙는다(self):
        self.assertRegex(self.client.get("/").text, r'/static/style\.css\?v=\d+')

    def test_종류를_나누는_기준이_검색과_같다(self):
        for name in ("[41400]치약제", "[41100]구중청량제(내복용제 및 양치제)", "[48400]치아미백제"):
            matched = [kind for kind, word in KIND_CLASS.items() if word.strip("%") in name]
            self.assertEqual(matched, [kind_of(name)])

    def test_화면의_고민과_판정_기준의_고민이_같다(self):
        self.assertEqual({c["topic"] for c in CONCERNS}, set(CRITERIA))


if __name__ == "__main__":
    unittest.main()
