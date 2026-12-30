"""영양제 확인-1: GenRank의 '비타민 및 영양제' 분류에 어떤 질문이 있는지 본다."""

from genrank_client import connect, get

CATEGORIES = ["products-health-vitamins"]

if __name__ == "__main__":
    db = connect()
    for key in CATEGORIES:
        data = get(db, f"/categories/{key}/questions", {"language": "ko", "limit": 200})
        for q in data["questions"]:
            print({k: v for k, v in q.items() if not isinstance(v, (list, dict))})
