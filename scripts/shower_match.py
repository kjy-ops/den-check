"""샤워용품 확인-4: AI가 추천한 제품 이름이 기능성화장품 심사, 보고 자료에 있는지 표본으로 본다.

먼저 공공데이터포털에서 15056939(심사)와 15095680(보고)을 활용신청해야 한다.
개발계정 한도는 API마다 하루 10,000건이고, 이 스크립트는 API마다 60건 안쪽으로 부른다.
받은 응답은 data/shower_mfds.json에 저장해 다시 쓴다. 사이트가 쓰는 DB는 건드리지 않는다.
"""

import json
import os
import re
import time
from collections import Counter

import httpx
from dotenv import load_dotenv

from genrank_client import ROOT
from shower_mfds_check import APIS

CACHE = ROOT / "data" / "shower_mfds.json"

# 식약처 품목명에는 띄어쓰기가 없어 검색어에도 띄어쓰기를 넣지 않는다. 한 번에 100건까지만 본다.
# (종류, AI가 말한 이름, 검색어). 답변에서 추천한 것만 넣고, 브랜드만 말한 것과 의약품은 뺐다.
SAMPLE = [
    ("탈모 샴푸", "라보에이치 두피강화 클리닉 샴푸", "라보에이치"),
    ("탈모 샴푸", "라보에이치 탈모증상완화 샴푸 민감더마", "라보에이치"),
    ("탈모 샴푸", "더마프 샴푸", "더마프"),
    ("탈모 샴푸", "닥터포헤어 폴리젠 샴푸", "폴리젠"),
    ("탈모 샴푸", "닥터포헤어 폴리젠 플러스 샴푸", "폴리젠"),
    ("탈모 샴푸", "닥터포헤어 폴리젠 바이오3 샴푸", "폴리젠"),
    ("탈모 샴푸", "려 루트젠 여성 맞춤 탈모증상전문케어 샴푸", "루트젠"),
    ("탈모 샴푸", "려 자양윤모 탈모증상완화 샴푸", "자양윤모"),
    ("탈모 샴푸", "닥터그루트 탈모증상 집중케어 샴푸", "닥터그루트"),
    ("탈모 샴푸", "뉴프리미엄TS 샴푸", "뉴프리미엄"),
    ("탈모 샴푸", "알페신 카페인 샴푸 C1", "알페신"),
    ("탈모 샴푸", "아로마티카 로즈마리 스칼프 스케일링 샴푸", "아로마티카"),
    ("탈모 샴푸", "아베다 인바티 울트라 어드밴스드 엑스폴리에이팅 샴푸", "인바티"),
    ("탈모 샴푸", "트리코닉스 트리코엑스 탈모완화 볼륨 블랙 샴푸", "트리코엑스"),
    ("탈모 샴푸", "그래비티 헤어 리프팅 샴푸 엑스트라 스트롱", "그래비티"),
    ("탈모 샴푸", "나인밀라 카밍비어 탈모샴푸", "카밍비어"),
    ("탈모 샴푸", "블랙포레 루트파워 두피 쿨 앤 딥 클린 샴푸", "블랙포레"),
    ("탈모 샴푸", "트리셀 데이 콜라겐 샴푸", "트리셀"),
    ("탈모 샴푸", "루톤 알파에르겐 샴푸", "알파에르겐"),
    ("탈모 샴푸", "아토팜 매터니티 케어 스칼프 테라피 샴푸", "매터니티"),
    ("탈모 샴푸", "블랙빈 검은콩 비건 탈모 샴푸", "블랙빈"),
    ("탈모 샴푸", "다봉쓰 설페이트없는 탈모 샴푸", "다봉쓰"),
    ("탈모 샴푸", "실키허그 약산성 비오틴 탈모완화샴푸", "실키허그"),
    ("탈모 샴푸", "네쉬 석류바이옴 탈모 샴푸", "석류바이옴"),
    ("탈모 샴푸", "어게인미 바이오틴 맥주효모 탈모샴푸", "어게인미"),
    ("탈모 샴푸", "피토페시아 탈모 방지 예방 완화 플러스 샴푸", "피토페시아"),
    ("탈모 샴푸", "닥터난다 카픽실 탈모샴푸", "카픽실"),
    ("등드름 바디", "트리셀 바디 스무디 스크럽", "트리셀"),
    ("등드름 바디", "디어도어 브레이크 바디 스크럽", "디어도어"),
    ("등드름 바디", "플루 바디 밸런스 스크럽", "플루"),
    ("등드름 바디", "트리헛 시어 슈가 스크럽", "트리헛"),
    ("등드름 바디", "스킨유 결케어 리얼 슈가 스크럽", "스킨유"),
    ("등드름 바디", "일리윤 프레쉬 모이스춰 스크럽 워시", "일리윤"),
    ("등드름 바디", "일리윤 시카 아크네 클리어 바디워시", "일리윤"),
    ("등드름 바디", "일리윤 시카 아크네 클리어 필링 스크럽", "일리윤"),
    ("등드름 바디", "메르필 AC+ 바디스크럽", "메르필"),
    ("등드름 바디", "메디큐브 레드 아크네 바디필링샷", "바디필링샷"),
    ("등드름 바디", "마미케어 애사비 마데카나 스크럽 바디 워시", "마미케어"),
    ("등드름 바디", "메디핏 키위알로에 바디스크럽", "메디핏"),
    ("등드름 바디", "에이옵트 아크네 스크럽 바디워시", "에이옵트"),
    ("등드름 바디", "르비르 4HA 고마쥐 스크럽 바디워시", "르비르"),
    ("등드름 바디", "럽센트 스크럽 바디워시", "럽센트"),
]


def plain(name):
    return re.sub(r"[^0-9a-z가-힣]", "", name.lower())


def effect(item):
    """효능효과 원문. XML 안의 CDATA에 들어 있고, 비어 있으면 효능효과명을 쓴다."""
    parts = re.findall(r"<!\[CDATA\[(.*?)\]\]>", item.get("EE_DOC_DATA") or "", re.S)
    return " ".join((" ".join(parts) or item.get("EE_NAME") or "").split())


def search(api, url, word, key, cache):
    """이름에 word가 든 품목. 오류를 0건으로 세지 않도록 정상 응답만 저장하고 아니면 멈춘다."""
    name = f"{api}|{word}"
    if name not in cache:
        time.sleep(0.5)
        try:
            r = httpx.get(url, params={"serviceKey": key, "pageNo": 1, "numOfRows": 100, "type": "json", "item_name": word}, timeout=30)
            data = r.json()
            header = data.get("header") or data["response"]["header"]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            raise SystemExit(f"멈춤: {name} {type(e).__name__}") from None
        if header["resultCode"] != "00":
            raise SystemExit(f"멈춤: {name} {header}")
        body = data.get("body") or data["response"]["body"]
        cache[name] = {"total": body["totalCount"], "items": [i.get("item", i) for i in body.get("items") or []]}
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache[name]


if __name__ == "__main__":
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
    if "%" in key:
        key = str(httpx.QueryParams("k=" + key)["k"])
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    found, effects = Counter(), Counter()
    for kind, name, word in SAMPLE:
        items = [i for api, url in APIS.items() for i in search(api, url, word, key, cache)["items"]]
        same = [i for i in items if plain(i["ITEM_NAME"]) == plain(name)]
        found[kind, bool(same)] += 1
        effects.update((kind, effect(i)) for i in same)
        print(kind, "|", name, "|", [(i["ITEM_NAME"], effect(i)) for i in same] or "이름 확인 안 됨")
    print(found, effects, sep="\n")
