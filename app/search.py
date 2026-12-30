"""사용자가 넣은 이름으로 제품을 찾는다. 넣은 이름은 저장하지 않는다.

이름이 같으면 허가를 연결하고, 비슷하기만 하면 후보로만 보여준다. 고르는 것은 사용자다.
"""

from difflib import SequenceMatcher
from functools import lru_cache

from app.names import forms, letters, norm

SIMILAR = 0.75      # 이 점수부터 "이걸 찾으시나요?" 후보로 보여준다
MAX_CANDIDATES = 3
MAX_SUGGESTIONS = 8  # 자동 완성에 보여주는 이름 수

# 넣은 이름에 종류가 적혀 있으면 그 종류의 허가하고만 비교한다.
KIND_WORDS = {"치약": "치약", "가글": "구강청결제", "마우스워시": "구강청결제", "구강청결제": "구강청결제", "미백제": "치아미백제"}


def kind_of(class_name):
    """식약처 분류 이름을 화면에 쓰는 종류로 바꾼다."""
    if "치약" in class_name:
        return "치약"
    return "치아미백제" if "미백" in class_name else "구강청결제"


@lru_cache(maxsize=1)
def load_index(open_db, version):
    """{다듬은 이름: [제품]}. 이름이 1만 개가 넘어 한 번만 읽고, DB 파일이 바뀌면(version) 다시 읽는다."""
    index = {}
    with open_db() as db:
        ai_products = db.execute(
            """
            SELECT p.name, p.kind, p.slug, p.item_seq, e.company, e.efficacy_text
            FROM products p LEFT JOIN permits e ON e.item_seq = p.item_seq
            """
        ).fetchall()
        permit_names = db.execute(
            """
            SELECT n.name, e.class_name, NULL, e.item_seq, e.company, e.efficacy_text
            FROM permit_names n JOIN permits e ON e.item_seq = n.item_seq
            """
        ).fetchall()
    for name, kind, slug, item_seq, company, text in ai_products + permit_names:
        item = {"name": name, "kind": kind if slug else kind_of(kind), "slug": slug, "item_seq": item_seq,
                "company": company, "text": text}
        for key in {norm(name)} if slug else forms(name):
            same = index.setdefault(key, [])
            # AI가 추천한 제품을 먼저 넣었으므로, 같은 허가의 같은 이름은 그쪽을 쓴다.
            if key and all(i["item_seq"] != item_seq for i in same):
                same.append(item)
    index.pop("", None)
    return index


def similarity(a, b):
    """0~1. 넣은 이름의 글자가 얼마나 들어 있는지(60%)와 전체가 얼마나 닮았는지(40%)를 더한다."""
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    cover = sum(m.size for m in matcher.get_matching_blocks() if m.size > 1) / len(a)
    return 0.6 * cover + 0.4 * matcher.ratio()


def candidates(index, key, kind):
    """이름이 비슷한 허가. 같은 허가는 가장 비슷한 이름 하나만 남긴다."""
    pairs = {key[i:i + 2] for i in range(len(key) - 1)}
    best = {}
    for name_key, items in index.items():
        if sum(p in name_key for p in pairs) * 2 < len(pairs):  # 두 글자 조각이 절반도 안 겹치면 계산하지 않는다
            continue
        score = similarity(key, name_key)
        if score < SIMILAR:
            continue
        for item in items:
            if item["text"] and kind in (None, item["kind"]) and score > best.get(item["item_seq"], (0,))[0]:
                best[item["item_seq"]] = (score, item)
    ranked = sorted(best.values(), key=lambda b: (-b[0], b[1]["slug"] is None, len(b[1]["name"]), b[1]["name"]))
    return [item for _, item in ranked[:MAX_CANDIDATES]]


@lru_cache(maxsize=1)
def load_names(open_db, version):
    """자동 완성에 쓰는 [(풀어 쓴 이름, 제품)]. 미리 순서대로 놓는다: AI 답변에 나온 제품 먼저, 짧은 이름 먼저."""
    items = {(i["name"], i["item_seq"]): i for same in load_index(open_db, version).values() for i in same}
    ordered = sorted(items.values(), key=lambda i: (i["slug"] is None, len(i["name"]), i["name"]))
    return [(letters(i["name"]), i) for i in ordered]


def suggest(names, index, typed):
    """치는 중인 글자로 시작하는 이름, 그 글자가 든 이름, 낱말이 모두 든 이름 순서. 하나도 없으면 비슷한 이름을 찾는다."""
    key = letters(typed)
    if not key:
        return []
    found = [item for name, item in names if name.startswith(key)]
    if len(key) > 2:  # 자음 하나만 쳤을 때는 이름 가운데까지 찾지 않는다
        words = [letters(word) for word in typed.split()]  # "메디안 치약"으로 "메디안 미백과학 치약"도 찾는다
        rest = [(name, item) for name, item in names if not name.startswith(key) and all(w in name for w in words)]
        found += [item for _, item in sorted(rest, key=lambda r: key not in r[0])]
    if not found and len(norm(typed)) > 1:
        kind = next((k for word, k in KIND_WORDS.items() if word in typed), None)
        found = candidates(index, norm(typed), kind)
    return found[:MAX_SUGGESTIONS]


def find_name(index, query):
    """이름 하나의 결과. state는 같음(same), 같은 이름이 여러 건(many), 비슷함(similar), 못 찾음(unknown),
    의약품(medicine)."""
    key = norm(query)
    kind = next((k for word, k in KIND_WORDS.items() if word in query), None)
    result = {"query": query, "state": "unknown", "item": None, "picks": []}
    same = [i for i in index.get(key, []) if kind in (None, i["kind"]) or i["kind"] == "의약품"]
    permits = [i for i in same if i["text"]]
    ai_item = next((i for i in same if i["slug"]), None)
    if ai_item and ai_item["kind"] == "의약품":
        return {**result, "state": "medicine", "item": ai_item}
    medicine = next((i for k, items in index.items() if len(key) > 1 and k.startswith(key) for i in items if i["kind"] == "의약품"), None)
    if medicine and not permits:
        return {**result, "state": "medicine", "item": medicine}
    if ai_item and ai_item["text"]:  # 자료를 만들 때 이미 허가 한 건으로 확인한 제품
        return {**result, "state": "same", "item": ai_item}
    if len(permits) == 1 and not ai_item:
        return {**result, "state": "same", "item": permits[0]}
    if len(permits) > 1:
        return {**result, "state": "many", "picks": permits}
    picks = candidates(index, key, kind) if len(key) > 1 else []
    return {**result, "state": "similar" if picks else "unknown", "item": ai_item, "picks": picks}
