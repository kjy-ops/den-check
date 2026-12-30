"""저장된 원문으로 화면에서 읽는 표 5개를 다시 만든다. 실행: python scripts/build_db.py

1. 모으기: 저장된 답변과 식약처 응답을 읽어 표에 넣을 줄을 만든다.
2. 넣기: 한 번에 넣는다. 도중에 실패하면 이전 표가 그대로 남는다.
3. 내보내기: 사이트가 읽을 표만 data/site.db로 옮긴다. 받은 원문과 AI 답변 전문은 배포할 파일에 넣지 않는다.
"""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from genrank_client import ROOT, connect
from oral_fetch import ORAL, fetch_all
from oral_match import CLASS_NO, effect, match, split_names
from oral_products import find, load, name_keys

SITE_DB = ROOT / "data" / "site.db"
SCHEMA = Path(__file__).with_name("schema.sql")
# 칫솔은 제품을 추천하지 않고 지역 치과 답변은 화면에서 쓰지 않으므로 옮기지 않는다.
TOPIC = {slug: concern for slug, concern in ORAL.items() if concern != "칫솔"}
KINDS = [*CLASS_NO, "의약품"]


def plain(line):
    """답변의 글자는 그대로 두고 굵은 글씨, 링크, 각주 번호 같은 꾸밈만 뺀다."""
    line = re.sub(r"\(\[[^\]]*\]\(https?:[^)]*\)\)", "", line)       # ([출처](주소))
    line = re.sub(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\(https?:[^)]*\)", r"\1", line)  # [글자](주소)
    line = re.sub(r"\[\d+(?:,\s*\d+)*\]", "", line)                  # [1, 2]
    line = re.sub(r"^\s*(?:(?:#+|[-*•]|\d+\.)\s+)+", "", line.replace("**", ""))
    return re.sub(r"\s+", " ", line).strip()


def indent(line):
    return len(line) - len(line.lstrip())


def excerpt(text, name, found):
    """제품을 말한 줄을 고른다. 그 제품만 말한 줄을 먼저 쓰고, 표 안의 줄은 마지막에 쓴다."""
    lines, start, spans = text.split("\n"), 0, []
    for line in lines:
        spans.append((start, start + len(line)))
        start += len(line) + 1

    def line_no(pos):
        return next(i for i, (a, b) in enumerate(spans) if a <= pos <= b)

    owners = {}
    for other, positions in found.items():
        for pos in positions:
            owners.setdefault(line_no(pos), set()).add(other)
    mine = sorted(i for i in owners if name in owners[i])
    i = min(mine, key=lambda i: (lines[i].lstrip().startswith("|"), len(owners[i]) > 1, i))
    parts = [plain(lines[i])]
    if lines[i].lstrip().startswith("|"):
        return parts[0].strip("| ")
    # 제목처럼 이름만 있는 줄이면 이어지는 설명 한 줄까지 붙인다. 다른 제품이나 상위 항목이 나오면 멈춘다.
    if len(parts[0]) > len(name) + 25:
        return parts[0]
    for k in range(i + 1, len(lines)):
        line = plain(lines[k])
        if not line.strip("-"):
            continue
        if indent(lines[k]) < indent(lines[i]) or not owners.get(k, set()) <= owners[i]:
            break
        if line != parts[-1]:
            parts.append(line)
        if name not in owners.get(k, set()):
            break
    return "\n".join(parts)


def make_slug(name):
    return re.sub(r"[^0-9a-z가-힣]+", "-", name.lower().replace("&", "앤")).strip("-")


def saved_permits(db):
    """저장된 식약처 응답에서 지금 유효한 허가만 모은다. {품목기준코드: (허가, 받은 때)}"""
    permits = {}
    for body, fetched_at in db.execute("SELECT body, fetched_at FROM mfds_responses ORDER BY fetched_at"):
        for i in json.loads(body)["body"].get("items") or []:
            i = i.get("item", i)
            if i["CANCEL_CODE_NAME"] == "정상" and i["CLASS_NO"] in CLASS_NO.values() and effect(i):
                permits[i["ITEM_SEQ"]] = (i, fetched_at)
    return permits


def collect(db):
    catalog = load()
    keys = name_keys(catalog)
    answers, said = [], []
    for r in fetch_all(db):
        q = r["question"]
        topic = TOPIC.get(q["slug"])
        if not topic:
            continue
        ai = {m["model_id"]: m["name"] for m in r["models"]}
        for x in r["responses"]:
            text = x["response_text"]
            if x["status"] != "ok" or not text:
                continue
            answer_id = len(answers) + 1
            answers.append((answer_id, x["week_start"], topic, q["slug"], q["text"], ai[x["model_id"]], text))
            found = find(text, keys)
            said += [(name, answer_id, excerpt(text, name, found)) for name in found]

    names = {name for name, _, _ in said}
    products, ids = [], {}
    for p in catalog:
        # 브랜드나 제품군만 말한 경우는 어느 제품인지 알 수 없어 넣지 않는다.
        if p["name"] not in names or p["level"] != "제품" or p["type"] not in KINDS:
            continue
        status, hits = match(db, p["name"], p["type"]) if p["type"] in CLASS_NO else ("대조 안 함", [])
        permit_name = item_seq = None
        if status == "확인됨":
            permit_name, item = hits[0]
            item_seq = item["ITEM_SEQ"]
        ids[p["name"]] = len(ids) + 1
        products.append((ids[p["name"]], make_slug(p["name"]), p["name"], p["type"], status, permit_name, item_seq))

    saved = saved_permits(db)
    permits = [(seq, i["ITEM_NAME"], i["ENTP_NAME"], i["CLASS_NO_NAME"], i["ITEM_PERMIT_DATE"], effect(i), fetched_at)
               for seq, (i, fetched_at) in saved.items()]
    permit_names = sorted({(seq, n) for seq, (i, _) in saved.items() for n in split_names(i["ITEM_NAME"])})
    mentions = [(ids[name], answer_id, words) for name, answer_id, words in said if name in ids]
    # 다른 표가 가리키는 표부터 넣는다.
    return {"answers": answers, "permits": permits, "products": products, "mentions": mentions,
            "permit_names": permit_names}


def save(db, tables):
    db.execute("PRAGMA foreign_keys = ON")
    with db:  # 끝까지 성공하면 저장하고, 오류가 나면 모두 되돌린다.
        db.execute("BEGIN")
        for statement in SCHEMA.read_text(encoding="utf-8").split(";"):
            db.execute(statement)
        for table, rows in tables.items():
            marks = ",".join("?" * len(rows[0]))
            db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)


def export(tables, path):
    """사이트용 DB를 새로 만든다. 다 만든 뒤에 이름을 바꾸므로 도중에 실패하면 이전 파일이 남는다."""
    answers = [(*row[:-1], "") for row in tables["answers"]]  # 마지막 칸은 AI 답변 전문
    part = path.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(part)) as db:
        save(db, {**tables, "answers": answers})
    part.replace(path)


if __name__ == "__main__":
    db = connect()
    tables = collect(db)
    save(db, tables)
    export(tables, SITE_DB)
    for table in ("answers", "permits", "products", "mentions", "permit_names"):
        print(table, db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], "줄")
