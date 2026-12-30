"""샤워용품 확인-1: GenRank에 샴푸, 바디워시 분류와 질문이 있는지 찾는다."""

import time

from genrank_client import connect, get, is_saved

WORDS = ["샴푸", "바디워시", "탈모", "비누"]

if __name__ == "__main__":
    db = connect()
    keys = {}
    for word in WORDS:
        for c in get(db, "/categories", {"q": word, "language": "ko", "limit": 30})["categories"]:
            keys[c["key"]] = (c["name_ko"], c["questions"])
            print("  ", word, c["key"], c["name_ko"], c["questions"], c["match"])
    print(keys)
    for key in ["products-beauty-scalp", "products-beauty-haircare", "products-beauty-bath"]:
        data = get(db, f"/categories/{key}/questions", {"language": "ko", "limit": 200})
        for q in data["questions"]:
            if q["status"] == "active":
                print("  질문", key, q["slug"], q["text"], q["weeks_measured"])
