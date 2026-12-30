"""구강 케어 확인-2: 구강 케어 질문 5개와 지역 치과 질문 2개의 최신 답변을 저장한다."""

from genrank_client import connect, get

ORAL = {
    "oral-care-products-sensitive-teeth-ko": "시림",
    "beauty-oral-best-gum-care": "잇몸",
    "beauty-oral-best-mouthwash": "입냄새",
    "beauty-oral-best-whitening-toothpaste": "미백",
    "beauty-oral-best-toothbrush": "칫솔",
}
DENTAL = ["services-health-dental--busan-haeundae", "services-health-dental--gg-bundang"]


def fetch_all(db):
    slugs = list(ORAL) + DENTAL
    data = get(db, "/questions/results", {"language": "ko", "slugs": ",".join(slugs)}, cost=len(slugs))
    if data["missing"]:
        print("결과 없는 질문:", data["missing"])
    return data["results"]


if __name__ == "__main__":
    for r in fetch_all(connect()):
        names = {m["model_id"]: m["name"] for m in r["models"]}
        print("\n#####", r["question"]["slug"], "|", r["question"]["text"], "|", r["week_start"])
        for x in r["responses"]:
            print(f"\n=== {names.get(x['model_id'])} ({x['status']}) 개체:", [e["name"] for e in x["entities"]])
            print(x["response_text"])
