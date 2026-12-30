"""실제 DB로 고민별 판정 결과를 보여준다. 실행: python scripts/show_results.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.criteria import CRITERIA
from app.judge import NOT_FOUND, concern_result, not_counted_usage
from genrank_client import connect

db = connect()
for concern, c in CRITERIA.items():
    r = concern_result(db, concern)
    print(f"\n[{concern}] AI 추천 {r['total']}개:", ", ".join(f"{s} {n}" for s, n in r["counts"].items()))
    print("  관련 효능 없음:", [p["name"] for p in r["products"] if p["status"] == NOT_FOUND])
    if r["others"]:
        print("  개수에 넣지 않은 제품:", [f"{p['name']}({p['kind']})" for p in r["others"]])
    if c["not_counted"]:
        used, total = not_counted_usage(db, concern)
        print(f"  세지 않은 말 {c['not_counted']}: 이름이 확인된 치약 {total}개 중 {used}개에 있음")
