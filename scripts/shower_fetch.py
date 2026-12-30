"""샤워용품 확인-3: 샴푸와 바디워시 질문의 최신 답변을 저장하고 보여준다."""

from genrank_client import connect, get

SHOWER = {
    "beauty-scalp-best-general": "탈모 샴푸",
    "beauty-scalp-best-general-4": "여성 탈모 샴푸",
    "beauty-scalp-best-general-3": "탈모 샴푸 브랜드",
    "beauty-scalp-best-general-5": "지루성 두피염 샴푸",
    "beauty-haircare-best-general": "향 좋은 샴푸",
    "beauty-haircare-transactional-scalp-care": "약산성 샴푸",
    "volumizing-shampoos-flat-crown": "볼륨 샴푸",
    "beauty-bath-best-body-wash": "바디워시",
    "beauty-bath-best-body-scrub": "등드름 바디스크럽",
}


def fetch_all(db):
    data = get(db, "/questions/results", {"language": "ko", "slugs": ",".join(SHOWER)}, cost=len(SHOWER))
    if data["missing"]:
        print("결과 없는 질문:", data["missing"])
    return data["results"]


if __name__ == "__main__":
    for r in fetch_all(connect()):
        names = {m["model_id"]: m["name"] for m in r["models"]}
        print("\n#####", SHOWER[r["question"]["slug"]], "|", r["question"]["text"], "|", r["week_start"])
        for x in r["responses"]:
            print(f"\n=== {names.get(x['model_id'])} ({x['status']}) 개체:", [e["name"] for e in x["entities"]])
            print(x["response_text"])
