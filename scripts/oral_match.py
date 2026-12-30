"""구강 케어 확인-4: 정확한 제품명을 식약처 허가 품목과 대조한다.

확인됨: 이름이 완전히 같은 허가 품목이 1건
후보 여러 개: 이름이 같은 품목이 2건 이상이거나, 비슷한 이름만 있어 하나로 정할 수 없음
찾지 못함: 비슷한 이름도 없음 (허가 여부에 대한 판단이 아니다)
"""

import csv
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.criteria import CRITERIA
from app.judge import CONFIRMED, judge
from app.names import forms, norm, split_names
from genrank_client import connect
from mfds_client import search
from oral_products import load, mentions

# 허가 품목명에는 회사 이름이 붙지 않는 경우가 많아, 회사 이름은 검색할 때만 뺀다.
COMPANY = ["동국제약", "명약원", "리디에뜨", "큐라덴"]
# 식약처 검색어를 이름의 첫 단어와 다르게 쓸 제품
EXTRA = {"2080": ["닥터크리닉", "진지발리스"], "죽염": ["죽염"], "명약원": ["프리미엄잇몸"]}
# 답변에 "뷰센 28"과 "뷰센 28 치아미백제"가 함께 나와 같은 제품으로 본다
GENRANK_NAME = {"뷰센 28": "뷰센 28 치아미백제"}
# 식약처 분류 번호. 종류가 다르면 이름이 같아도 연결하지 않는다.
CLASS_NO = {"치약": "41400", "구강청결제": "41100", "치아미백제": "48400"}


def search_all(db, word):
    items, page = [], 1
    while True:
        body = search(db, item_name=word, pageNo=page)
        got = [i.get("item", i) for i in (body.get("items") or [])]
        items += got
        if not got or len(items) >= int(body["totalCount"]):
            return items
        page += 1


def match(db, name, kind):
    words = [w for w in re.split(r"[\s/&]+", name) if w]
    company = next((w for w in words if w in COMPANY), None)
    brand = next(w for w in words if w not in COMPANY)
    short = name.replace(company, "") if company else name
    wanted = {norm(name), norm(short), norm(GENRANK_NAME.get(name, name))}
    if company:  # "동국제약 덴트릭스"처럼 허가 이름에 회사 약칭이 붙은 경우. 아래에서 업체명도 확인한다.
        wanted.add(norm(company.replace("제약", "") + short))
    tokens = [norm(w) for w in words if w != company and norm(w)]
    exact, similar = {}, {}
    for q in EXTRA.get(words[0], [brand]):
        for item in search_all(db, q):
            if item["CANCEL_CODE_NAME"] != "정상" or item["CLASS_NO"] != CLASS_NO[kind]:
                continue
            for n in split_names(item["ITEM_NAME"]):
                same = forms(n) & wanted
                if same and (norm(name) in same or not company or company in item["ENTP_NAME"] or norm(company) in norm(n)):
                    exact.setdefault(item["ITEM_SEQ"], (n, item))
                elif all(t in norm(n) for t in tokens):
                    similar.setdefault(item["ITEM_SEQ"], (n, item))
    if len(exact) == 1:
        return "확인됨", list(exact.values())
    if exact or similar:
        return "후보 여러 개", list(exact.values()) + [v for k, v in similar.items() if k not in exact]
    return "찾지 못함", []


def effect(item):
    """효능·효과 원문에서 태그만 뺀다."""
    text = re.sub(r"<!\[CDATA\[|\]\]>", "", item.get("EE_DOC_DATA") or "")
    titles = re.findall(r'title="([^"]+)"', text)
    body = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(re.sub(r"\s+", " ", " ".join(t for t in titles if t != "효능효과") + " " + body)).strip()


def run(db):
    products, found = mentions(db)
    rows = []
    for p in products:
        if p["level"] != "제품" or p["type"] not in CLASS_NO:
            continue
        status, hits = match(db, p["name"], p["type"])
        text = effect(hits[0][1]) if status == "확인됨" else ""
        for concern in found[p["name"]]:
            rows.append({
                "고민": concern, "GenRank 이름": p["name"], "종류": p["type"], "상태": status,
                "식약처 이름": " / ".join(n for n, _ in hits[:4]),
                "품목기준코드": hits[0][1]["ITEM_SEQ"] if status == "확인됨" else "",
                "업체": hits[0][1]["ENTP_NAME"] if status == "확인됨" else "",
                "후보 수": len(hits),
                "관련 효능": ("있음" if judge(concern, text) == CONFIRMED else "없음") if text else "",
                "효능·효과 원문": text,
            })
    return rows


if __name__ == "__main__":
    rows = run(connect())
    out = Path(__file__).resolve().parent.parent / "data" / "oral_matches.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    rows = [r for r in rows if r["종류"] != "치아미백제"]  # 치아미백제는 치약 개수에 넣지 않는다
    unique = {r["GenRank 이름"]: r for r in rows}.values()
    for s in ("확인됨", "후보 여러 개", "찾지 못함"):
        print(s, sum(r["상태"] == s for r in unique), "/", len(unique))
    for c in CRITERIA:
        rs = [r for r in rows if r["고민"] == c]
        ok = [r for r in rs if r["상태"] == "확인됨"]
        print(c, len(rs), len(ok), sum(r["관련 효능"] == "있음" for r in ok), "| 관련 효능 없음:", [r["GenRank 이름"] for r in ok if r["관련 효능"] == "없음"])
    for r in sorted(unique, key=lambda r: r["상태"]):
        print(r["상태"], "|", r["GenRank 이름"], "|", r["식약처 이름"], "|", r["업체"], r["품목기준코드"], "|", r["후보 수"])
