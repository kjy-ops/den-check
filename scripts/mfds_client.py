"""식약처 의약외품 제품 허가 정보 API(data.go.kr 15095679). 받은 응답은 DB에 저장하고 다시 부르지 않는다."""

import json
import os
from datetime import datetime

import httpx
from dotenv import load_dotenv

from genrank_client import KST, connect

URL = "https://apis.data.go.kr/1471000/QdrgPrdtPrmsnInfoService03/getQdrgPrdtPrmsnInfoInq03"


def search(db, **params):
    """검색 결과 body를 돌려준다. 오류 문구에는 주소가 들어가지 않게 한다(주소에 키가 있다)."""
    db.execute("CREATE TABLE IF NOT EXISTS mfds_responses(request_key TEXT PRIMARY KEY, body TEXT, fetched_at TEXT)")
    params = {"pageNo": 1, "numOfRows": 100, "type": "json", **params}
    key = json.dumps(params, ensure_ascii=False, sort_keys=True)
    row = db.execute("SELECT body FROM mfds_responses WHERE request_key=?", (key,)).fetchone()
    if row:
        return json.loads(row[0])["body"]
    load_dotenv()
    service_key = os.getenv("DATA_GO_KR_API_KEY", "").strip()
    if not service_key:
        raise SystemExit(".env에 DATA_GO_KR_API_KEY가 없습니다.")
    # 포털은 인코딩된 키와 디코딩된 키를 함께 준다. 인코딩된 키면 한 번 푼다.
    if "%" in service_key:
        service_key = str(httpx.QueryParams("k=" + service_key)["k"])
    try:
        r = httpx.get(URL, params={"serviceKey": service_key, **params}, timeout=30)
    except httpx.HTTPError as e:
        raise SystemExit(f"식약처 API 연결 실패: {type(e).__name__}") from None
    if r.status_code != 200:
        raise SystemExit(f"식약처 API 오류: HTTP {r.status_code} {r.text[:200].replace(service_key, '***')}")
    try:
        data = r.json()
    except ValueError:
        raise SystemExit("식약처 API가 JSON이 아닌 응답을 줌: " + r.text[:300].replace(service_key, "***")) from None
    if data["header"]["resultCode"] != "00":
        raise SystemExit(f"식약처 API 오류: {data['header']}")
    db.execute("INSERT INTO mfds_responses VALUES(?,?,?)", (key, json.dumps(data, ensure_ascii=False), datetime.now(KST).isoformat()))
    db.commit()
    return data["body"]
