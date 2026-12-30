"""허가 내용으로 세 상태를 판정한다. 결과를 저장하지 않고 물을 때마다 계산한다."""

from app.criteria import CRITERIA

CONFIRMED = "효능 확인"
NOT_FOUND = "관련 효능 없음"
UNKNOWN = "이름 확인 안 됨"
STATUSES = [CONFIRMED, NOT_FOUND, UNKNOWN]

# "N개 중 M개"에 넣는 종류. 치아미백제와 의약품은 따로 보여준다.
COUNTED_KINDS = ["치약", "구강청결제"]


def find_words(text, words):
    """원문에서 words가 나온 자리 [(시작, 끝)]. 화면에서 그 자리를 칠할 때 쓴다."""
    spans = []
    for word in words:
        at = text.find(word)
        while at >= 0:
            spans.append((at, at + len(word)))
            at = text.find(word, at + len(word))
    return sorted(spans)


def mark(text, words):
    """원문을 [(조각, 칠할지)]로 나눈다. 글자는 바꾸지 않는다."""
    parts, at = [], 0
    for start, end in find_words(text, words):
        if start < at:  # 앞에서 칠한 자리와 겹친다
            continue
        parts += [(text[at:start], False), (text[start:end], True)]
        at = end
    return [p for p in [*parts, (text[at:], False)] if p[0]]


def judge(concern, efficacy_text):
    """efficacy_text가 None이면 이름이 같은 허가를 찾지 못한 제품이다."""
    if efficacy_text is None:
        return UNKNOWN
    return CONFIRMED if find_words(efficacy_text, CRITERIA[concern]["counted"]) else NOT_FOUND


def concern_result(db, concern):
    """고민 하나의 확인 결과. AI가 그 고민에 추천한 제품만 센다."""
    rows = db.execute(
        """
        SELECT p.slug, p.name, p.kind, e.efficacy_text, COUNT(DISTINCT a.ai_name)
        FROM mentions m
        JOIN answers a ON a.id = m.answer_id
        JOIN products p ON p.id = m.product_id
        LEFT JOIN permits e ON e.item_seq = p.item_seq
        WHERE a.topic = ?
        GROUP BY p.id
        ORDER BY COUNT(DISTINCT a.ai_name) DESC, p.name
        """,
        (concern,),
    ).fetchall()
    products, others = [], []
    for slug, name, kind, text, ai_count in rows:
        item = {"slug": slug, "name": name, "kind": kind, "ai_count": ai_count}
        if kind in COUNTED_KINDS:
            products.append({**item, "status": judge(concern, text)})
        else:
            others.append(item)
    counts = {s: sum(p["status"] == s for p in products) for s in STATUSES}
    return {"total": len(products), "counts": counts, "products": products, "others": others}


def ai_results(db):
    """AI마다 추천한 제품의 확인 결과. AI 이름순이다. 한 건은 "어느 고민에 추천한 제품 하나"다."""
    rows = db.execute(
        """
        SELECT DISTINCT a.ai_name, a.topic, p.slug, p.name, p.kind, e.efficacy_text
        FROM mentions m
        JOIN answers a ON a.id = m.answer_id
        JOIN products p ON p.id = m.product_id
        LEFT JOIN permits e ON e.item_seq = p.item_seq
        ORDER BY p.name
        """
    ).fetchall()
    results = []
    # 답변은 있지만 제품을 추천하지 않은 AI도 0건으로 보여준다.
    for (ai_name,) in db.execute("SELECT DISTINCT ai_name FROM answers ORDER BY ai_name"):
        products = [
            {"slug": slug, "name": name, "topic": topic, "status": judge(topic, text)}
            for ai, topic, slug, name, kind, text in rows if ai == ai_name and kind in COUNTED_KINDS
        ]
        products.sort(key=lambda p: STATUSES.index(p["status"]))
        counts = {s: sum(p["status"] == s for p in products) for s in STATUSES}
        results.append({"name": ai_name, "total": len(products), "counts": counts, "products": products})
    return results


def not_counted_usage(db, concern):
    """세지 않는 말이 얼마나 흔한지. (그 말이 있는 치약 수, 이름이 확인된 치약 수)"""
    texts = [t for (t,) in db.execute(
        "SELECT e.efficacy_text FROM products p JOIN permits e ON e.item_seq = p.item_seq WHERE p.kind = '치약'"
    )]
    words = CRITERIA[concern]["not_counted"]
    return sum(bool(find_words(t, words)) for t in texts), len(texts)
