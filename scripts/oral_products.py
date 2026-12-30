"""구강 케어 확인-3: 사람이 정리한 제품명 목록(data/oral_products.csv)을 저장된 답변과 대조해 센다.

긴 이름부터 찾고, 찾은 자리는 지운다. "리스테린 쿨민트"가 "리스테린"으로 두 번 세지지 않게 하기 위해서다.
"""

import csv
import re
from collections import defaultdict
from pathlib import Path

from genrank_client import connect
from oral_fetch import ORAL, fetch_all

CSV = Path(__file__).resolve().parent.parent / "data" / "oral_products.csv"


def letters(text):
    """링크 주소를 빼고 글자와 숫자만 (글자, 원문에서의 위치)로 남긴다."""
    text = re.sub(r"\]\(https?:[^)]*\)", lambda m: " " * len(m.group()), text)
    return [(c.lower(), i) for i, c in enumerate(text) if re.match(r"[0-9a-z가-힣]", c.lower())]


def clean(text):
    return "".join(c for c, _ in letters(text))


def name_keys(products):
    """긴 이름부터 찾도록 (찾을 글자, 제품명)을 정렬한다."""
    keys = [(clean(a), p["name"]) for p in products for a in p["aliases"].split("|")]
    return sorted(keys, key=lambda k: -len(k[0]))


def find(text, keys):
    """답변에서 제품 이름이 나온 위치를 모두 찾는다. {제품명: [원문 위치]}"""
    pairs = letters(text)
    chars = "".join(c for c, _ in pairs)
    found = defaultdict(list)
    for key, name in keys:
        while (at := chars.find(key)) >= 0:
            found[name].append(pairs[at][1])
            chars = chars[:at] + "#" * len(key) + chars[at + len(key):]
    return found


def load():
    with open(CSV, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def mentions(db):
    """{제품명: {고민: {AI 이름}}}"""
    products = load()
    keys = name_keys(products)
    found = defaultdict(lambda: defaultdict(set))
    for r in fetch_all(db):
        concern = ORAL.get(r["question"]["slug"])
        if not concern:
            continue
        ai = {m["model_id"]: m["name"] for m in r["models"]}
        for x in r["responses"]:
            for name in find(x["response_text"] or "", keys):
                found[name][concern].add(ai[x["model_id"]])
    return products, found


if __name__ == "__main__":
    products, found = mentions(connect())
    print("답변에서 찾지 못한 이름:", [p["name"] for p in products if p["name"] not in found])
    for t in ("치약", "구강청결제", "의약품", "칫솔"):
        n = defaultdict(int)
        for p in products:
            if p["type"] == t and p["name"] in found:
                n[p["level"]] += 1
        print(t, dict(n))
    for c in ("시림", "잇몸", "입냄새", "미백", "칫솔"):
        names = [p["name"] for p in products if p["level"] == "제품" and p["type"] in ("치약", "구강청결제") and c in found[p["name"]]]
        print(f"\n[{c}] 정확한 치약·구강청결제 {len(names)}개")
        for n in names:
            print("  ", n, "|", ", ".join(sorted(found[n][c])))
