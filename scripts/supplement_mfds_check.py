"""영양제 확인-3: 지금 있는 공공데이터포털 키로 건강기능식품정보 API(15056760)를 쓸 수 있는지 한 번만 불러 본다.

키와 주소는 출력하지 않는다. 저장도 하지 않는다.
"""

import os

import httpx
from dotenv import load_dotenv

from genrank_client import ROOT

URL = "https://apis.data.go.kr/1471000/HtfsInfoService03/getHtfsList01"

if __name__ == "__main__":
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
    if "%" in key:
        key = str(httpx.QueryParams("k=" + key)["k"])
    try:
        r = httpx.get(URL, params={"serviceKey": key, "pageNo": 1, "numOfRows": 3, "type": "json"}, timeout=30)
    except httpx.HTTPError as e:
        raise SystemExit(f"연결 실패: {type(e).__name__}") from None
    print("HTTP", r.status_code)
    print(r.text[:1500].replace(key, "***"))
