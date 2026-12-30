"""영양제 확인-2: 영양제 질문 7개의 최신 답변을 저장하고 보여준다."""

from genrank_client import connect, get

SUPPLEMENT = {
    "health-vitamins-best-probiotics": "장 건강(유산균)",
    "health-vitamins-best-omega3": "오메가3",
    "health-vitamins-best-multivitamin-2": "종합비타민",
    "health-vitamins-best-red-ginseng": "홍삼",
    "health-vitamins-best-kids-supplement": "어린이",
    "supplement-brands-older-adults-ko": "중장년",
    "trusted-vitamins-supplements-ko": "믿을 수 있는",
}


def fetch_all(db):
    data = get(db, "/questions/results", {"language": "ko", "slugs": ",".join(SUPPLEMENT)}, cost=len(SUPPLEMENT))
    if data["missing"]:
        print("결과 없는 질문:", data["missing"])
    return data["results"]


if __name__ == "__main__":
    for r in fetch_all(connect()):
        names = {m["model_id"]: m["name"] for m in r["models"]}
        print("\n#####", SUPPLEMENT[r["question"]["slug"]], "|", r["question"]["text"], "|", r["week_start"])
        for x in r["responses"]:
            print(f"\n=== {names.get(x['model_id'])} ({x['status']}) 개체:", [e["name"] for e in x["entities"]])
            print(x["response_text"])
