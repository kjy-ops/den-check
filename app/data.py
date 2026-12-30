"""화면에 보여줄 줄을 DB에서 꺼낸다. 판정은 judge.py가 한다."""

from app.criteria import CRITERIA


def answer_source(db, topic):
    """그 고민의 GenRank 질문 주소와 측정 주. 아직 답변이 없으면 None."""
    return db.execute(
        "SELECT question_slug, week_start FROM answers WHERE topic = ? ORDER BY week_start DESC LIMIT 1", (topic,)
    ).fetchone()


def find_product(db, slug):
    """제품 하나와 연결된 허가. 허가가 없으면 허가 쪽 값은 모두 None이다."""
    cur = db.execute(
        """
        SELECT p.id, p.slug, p.name, p.kind, p.match_status, p.permit_name, p.item_seq,
               e.company, e.permit_date, e.efficacy_text, e.fetched_at
        FROM products p LEFT JOIN permits e ON e.item_seq = p.item_seq
        WHERE p.slug = ?
        """,
        (slug,),
    )
    row = cur.fetchone()
    return row and dict(zip([c[0] for c in cur.description], row))


def product_quotes(db, product_id):
    """{고민: [(AI 이름, 그 제품을 말한 부분)]}"""
    quotes = {}
    for topic, ai_name, excerpt in db.execute(
        """
        SELECT a.topic, a.ai_name, m.excerpt
        FROM mentions m JOIN answers a ON a.id = m.answer_id
        WHERE m.product_id = ? ORDER BY a.ai_name
        """,
        (product_id,),
    ):
        quotes.setdefault(topic, []).append((ai_name, excerpt))
    return quotes


def quote_line(db, slug, ai_name, word):
    """그 AI가 제품을 두고 한 말에서 word가 들어 있는 줄. 없으면 None."""
    for (excerpt,) in db.execute(
        """
        SELECT m.excerpt
        FROM mentions m JOIN answers a ON a.id = m.answer_id JOIN products p ON p.id = m.product_id
        WHERE p.slug = ? AND a.ai_name = ? ORDER BY a.week_start DESC
        """,
        (slug, ai_name),
    ):
        for line in excerpt.split("\n"):
            if word in line:
                return line.strip()
    return None


def find_permit(db, item_seq):
    cur = db.execute("SELECT * FROM permits WHERE item_seq = ?", (item_seq,))
    row = cur.fetchone()
    return row and dict(zip([c[0] for c in cur.description], row))


def permit_names(db, item_seq):
    """허가 한 건에 올라 있는 제품명. 나눌 수 없었던 허가는 원래 품목명을 그대로 쓴다."""
    names = [n for (n,) in db.execute("SELECT name FROM permit_names WHERE item_seq = ? ORDER BY name", (item_seq,))]
    return names or [n for (n,) in db.execute("SELECT item_names FROM permits WHERE item_seq = ?", (item_seq,))]


def same_permit(db, item_seq, product_id=0):
    """같은 허가 한 건에 함께 올라 있는 (다른) 추천 제품."""
    return db.execute(
        "SELECT slug, name FROM products WHERE item_seq = ? AND id <> ? ORDER BY name",
        (item_seq, product_id),
    ).fetchall()


# 화면의 종류와 식약처 분류 이름. search.kind_of와 같은 기준이다.
KIND_CLASS = {"치약": "%치약%", "구강청결제": "%구중청량제%", "치아미백제": "%치아미백제%"}


def permits_with(db, topics, kind, page, size):
    """고른 효능이 허가 원문에 모두 적힌 허가. (전체 건수, 그중 AI가 추천한 이름이 있는 건수, 이번 쪽의 허가)

    고민 안의 말은 OR로, 고민끼리는 AND로 묶는다. 예: (시린이 또는 감수성...) 그리고 (치은염 또는 치주...)
    SQL에는 물음표만 이어 붙이고 값은 따로 넘긴다.
    """
    where, values = ["e.class_name LIKE ?"], [KIND_CLASS[kind]]
    for topic in topics:
        words = CRITERIA[topic]["counted"]
        where.append("(" + " OR ".join(["e.efficacy_text LIKE ?"] * len(words)) + ")")
        values += [f"%{w}%" for w in words]
    where = " AND ".join(where)
    total, in_ai = db.execute(
        f"""
        SELECT COUNT(*), COALESCE(SUM(EXISTS (SELECT 1 FROM products p WHERE p.item_seq = e.item_seq)), 0)
        FROM permits e WHERE {where}
        """,
        values,
    ).fetchone()
    rows = db.execute(
        f"""
        SELECT e.item_seq, e.company, e.permit_date, e.efficacy_text, COUNT(DISTINCT a.ai_name) AS ai_count
        FROM permits e
        LEFT JOIN products p ON p.item_seq = e.item_seq
        LEFT JOIN mentions m ON m.product_id = p.id
        LEFT JOIN answers a ON a.id = m.answer_id
        WHERE {where}
        GROUP BY e.item_seq
        ORDER BY ai_count DESC, e.permit_date DESC, e.item_seq
        LIMIT ? OFFSET ?
        """,
        [*values, size, (page - 1) * size],
    ).fetchall()
    return total, in_ai, [dict(zip(("item_seq", "company", "permit_date", "text", "ai_count"), r)) for r in rows]


def checked_numbers(db):
    """첫 화면에 적는 숫자. 대조하지 않은 의약품은 제품 수에서 뺀다."""
    row = db.execute(
        """
        SELECT (SELECT COUNT(DISTINCT a.ai_name) FROM mentions m JOIN answers a ON a.id = m.answer_id),
               (SELECT COUNT(*) FROM products WHERE match_status <> '대조 안 함'),
               (SELECT COUNT(*) FROM permits)
        """
    ).fetchone()
    return dict(zip(("ais", "products", "permits"), row))
