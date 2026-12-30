"""샤워용품 확인-2: 지금 키로 기능성화장품 API 두 개를 쓸 수 있는지 한 번씩만 불러 본다.

공식 문서의 개발계정 한도는 하루 10,000건이다. 키와 주소는 출력하지 않는다.
"""

import os

import httpx
from dotenv import load_dotenv

from genrank_client import ROOT

APIS = {
    "보고품목(15095680)": "https://apis.data.go.kr/1471000/FtnltCosmRptPrdlstInfoService01/getRptPrdlstInq01",
    "심사품목(15056939)": "https://apis.data.go.kr/1471057/FtnltCosmSrngPrdlstInfoService05/getSrngPrdlstInq05",
}

if __name__ == "__main__":
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
    if "%" in key:
        key = str(httpx.QueryParams("k=" + key)["k"])
    for name, url in APIS.items():
        try:
            r = httpx.get(url, params={"serviceKey": key, "pageNo": 1, "numOfRows": 3, "type": "json", "item_name": "샴푸"}, timeout=30)
        except httpx.HTTPError as e:
            print(name, "연결 실패:", type(e).__name__)
            continue
        print(name, "HTTP", r.status_code, r.text[:1500].replace(key, "***"))
