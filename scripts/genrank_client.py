"""GenRank API 호출 담당.

1. 저장된 응답이 있으면 API를 부르지 않는다.
2. 부르기 전에 호출 한도를 확인한다.
3. 받은 응답은 바로 SQLite에 저장한다.

API 키는 출력하거나 저장하지 않는다.
"""

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "genrank.db"
BASE_URL = "https://www.genrank.com/api/v2"
KST = timezone(timedelta(hours=9))

LIMIT_PER_MINUTE = 10
LIMIT_PER_DAY = 100
LIMIT_PER_MONTH = 1000
# 작업마다 쓸 수 있는 건수. 시작 시각 이후의 호출만 센다.
TASK_NAME = "샤워용품 데이터 확인"
TASK_START = datetime(2026, 12, 31, 0, 45, tzinfo=KST)
TASK_BUDGET = 25

LIMIT_HEADERS = [
    "X-RateLimit-Limit",
    "X-RateLimit-Remaining",
    "X-Quota-Limit",
    "X-Quota-Remaining",
    "X-Quota-Month-Limit",
    "X-Quota-Month-Remaining",
]


class LimitReached(Exception):
    """우리가 정한 호출 한도를 넘으려고 할 때 발생한다."""


def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS api_responses (
            request_key TEXT PRIMARY KEY,   -- 경로와 파라미터
            body        TEXT NOT NULL,      -- 응답 원문(JSON)
            fetched_at  TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS api_calls (
            id           INTEGER PRIMARY KEY,
            request_key  TEXT NOT NULL,
            cost         INTEGER NOT NULL,  -- 질문 하나를 1건으로 계산
            status       INTEGER,           -- HTTP 상태 코드, 응답이 없으면 NULL
            limit_header TEXT,              -- 한도 관련 헤더만 저장
            called_at    TEXT NOT NULL
        );
        """
    )
    return db


def used(db, since=None):
    """since 이후에 쓴 건수. since가 없으면 전체."""
    start = since.isoformat() if since else ""
    row = db.execute(
        "SELECT COALESCE(SUM(cost), 0) FROM api_calls WHERE called_at >= ?", (start,)
    ).fetchone()
    return row[0]


def check_limits(db, cost):
    now = datetime.now(KST)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    checks = [
        ("1분", used(db, now - timedelta(minutes=1)), LIMIT_PER_MINUTE),
        ("하루", used(db, today), LIMIT_PER_DAY),
        ("한 달", used(db, today.replace(day=1)), LIMIT_PER_MONTH),
        (TASK_NAME, used(db, TASK_START), TASK_BUDGET),
    ]
    for name, count, limit in checks:
        if count + cost > limit:
            raise LimitReached(f"{name} 한도 초과: {count}건 사용, {cost}건 요청, 한도 {limit}건")


def make_key(path, params):
    return path + "?" + json.dumps(params, ensure_ascii=False, sort_keys=True)


def load_saved(db, key):
    return db.execute("SELECT body FROM api_responses WHERE request_key = ?", (key,)).fetchone()


def is_saved(db, path, params):
    return load_saved(db, make_key(path, params)) is not None


def get(db, path, params, cost=1):
    """저장된 응답을 먼저 찾고, 없을 때만 API를 부른다."""
    key = make_key(path, params)
    row = load_saved(db, key)
    if row:
        print(f"[저장된 데이터] {key}")
        return json.loads(row[0])

    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    api_key = os.getenv("GENRANK_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(".env에 GENRANK_API_KEY 값이 없습니다.")

    check_limits(db, cost)

    # 응답이 오지 않아도 건수에 포함되도록 부르기 전에 기록한다.
    called_at = datetime.now(KST).isoformat()
    call_id = db.execute(
        "INSERT INTO api_calls (request_key, cost, called_at) VALUES (?, ?, ?)",
        (key, cost, called_at),
    ).lastrowid
    db.commit()

    response = httpx.get(
        BASE_URL + path,
        params=params,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    limits = {name: response.headers.get(name) for name in LIMIT_HEADERS}
    db.execute(
        "UPDATE api_calls SET status = ?, limit_header = ? WHERE id = ?",
        (response.status_code, json.dumps(limits), call_id),
    )
    if response.status_code == 200:
        db.execute(
            "INSERT INTO api_responses VALUES (?, ?, ?)", (key, response.text, called_at)
        )
    db.commit()

    print(f"[API {response.status_code}] {key} / 이번 작업 누적 {used(db, TASK_START)}건 / {limits}")
    if response.status_code != 200:
        error = response.json() if "json" in response.headers.get("content-type", "") else {}
        raise RuntimeError(f"API 오류 {response.status_code}: {error.get('code')} {error.get('error')}")
    return response.json()
