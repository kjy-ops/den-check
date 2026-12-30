"""식약처 허가 목록을 모두 받아 저장한다. 이미 받은 쪽은 다시 부르지 않는다. 실행: python scripts/permits_fetch.py"""

import time

from genrank_client import connect
from mfds_client import search

# 이름으로만 검색할 수 있어 치약과 구강청결제에 흔히 붙는 말로 나눠 받는다.
WORDS = ["치약", "가글", "마우스워시"]


def fetch_all_permits(db):
    items = {}
    for word in WORDS:
        page, got = 1, 0
        while True:
            body = search(db, item_name=word, pageNo=page)
            rows = [i.get("item", i) for i in body.get("items") or []]
            items.update({i["ITEM_SEQ"]: i for i in rows})
            got += len(rows)
            if not rows or got >= int(body["totalCount"]):
                break
            page += 1
            time.sleep(0.3)
        print(f"{word}: {got}건 / 전체 {body['totalCount']}건")
    return items


if __name__ == "__main__":
    print("겹치는 것을 뺀 허가:", len(fetch_all_permits(connect())))
