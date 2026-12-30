"""구강 케어 확인-1: 구강 케어 질문 목록과, 치과 질문이 있는 지역을 찾는다."""

from genrank_client import connect, get

db = connect()
data = get(db, "/categories/products-beauty-oral/questions", {"language": "ko", "limit": 200})
for q in data["questions"]:
    print(q["slug"], "|", q["text"], "|", q["status"], "|", q.get("weeks_measured"), "주")

print("== 치과 질문이 있는 지역")
for region in get(db, "/regions", {"language": "ko"})["regions"]:
    for leaf in region["leaves"]:
        if "dental" in leaf["key"] and leaf["published"]:
            print(f"{leaf['key']}--{region['slug']}", region["name_ko"], leaf["weeks_measured"], "주")
