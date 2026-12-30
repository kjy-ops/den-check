"""웹 서버. 실행: python -m uvicorn app.main:app --reload"""

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.concerns import CONCERNS, EGEN_URL, EMERGENCY_SOURCE, EXAMPLE, MAP_URL, PAIN_SOURCE, SHOP_URL
from app.criteria import CRITERIA
from app.data import KIND_CLASS, answer_source, checked_numbers, find_permit, find_product, permit_names, permits_with, product_quotes, quote_line, same_permit
from app.judge import CONFIRMED, COUNTED_KINDS, NOT_FOUND, STATUSES, UNKNOWN, ai_results, concern_result, find_words, judge, mark, not_counted_usage
from app.names import norm
from app.search import find_name, kind_of, load_index, load_names, suggest

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "site.db"  # scripts/build_db.py가 만드는 읽기 전용 DB
GENRANK = "https://www.genrank.com/ko-kr"

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "app" / "templates")
# 상태 이름을 CSS 이름과 이어 준다.
templates.env.globals["CSS"] = {CONFIRMED: "ok", NOT_FOUND: "none", UNKNOWN: "unknown"}


def static_url(name):
    """내용으로 만든 짧은 값을 붙인 주소. 파일을 고치면 주소가 달라지므로 브라우저가 저장해 둔 예전 파일을 쓰지 않는다.

    고친 시각은 배포하는 서버에서 모두 같은 값이 될 수 있어 쓰지 않는다.
    """
    return f"/static/{name}?v={hashlib.sha256((ROOT / 'app' / 'static' / name).read_bytes()).hexdigest()[:10]}"


templates.env.globals["static_url"] = static_url


def item_url(item):
    """검색으로 찾은 제품의 주소. AI가 추천한 제품은 제품 상세로, 허가에만 있는 이름은 허가 내용으로 보낸다."""
    if item["slug"]:
        return f"/product/{quote(item['slug'])}?from=search"
    return f"/permit/{item['item_seq']}?name={quote(item['name'], safe='')}"


templates.env.globals["item_url"] = item_url


def find_url(effects, kind, page=1, picking=()):
    return "/find?" + urlencode([("effect", e) for e in effects] + [("kind", kind)] + ([("page", page)] if page > 1 else []) + list(picking))


def compare_url(a="", b=""):
    """비교 화면의 주소. a와 b는 item_key가 만든 값이다."""
    return "/compare?" + urlencode([(side, key) for side, key in (("a", a), ("b", b)) if key])


templates.env.globals["compare_url"] = compare_url


def item_key(item):
    """비교 화면의 주소에 쓰는 제품 구분 값. 허가 한 건에 이름이 여러 개라서 허가에만 있는 제품은 이름까지 적는다."""
    return item["slug"] or f"{item['item_seq']}:{item['name']}"


def picking(params):
    """비교할 제품을 목록에서 고르는 중이면 주소에 이어 붙일 값, 아니면 빈 목록.

    pick은 고르는 쪽(a 또는 b)이고, 이미 고른 반대쪽 제품을 함께 들고 다녀야 돌아왔을 때 사라지지 않는다.
    """
    side = params.get("pick")
    if side not in ("a", "b"):
        return []
    other = "b" if side == "a" else "a"
    return [("pick", side)] + ([(other, params[other])] if params.get(other) else [])


def pick_url(picked, key):
    """고르는 중에 key를 고르면 갈 비교 화면의 주소."""
    values = dict(picked)
    return compare_url(**{values.pop("pick"): key, **values})


def compare_button(request, key):
    """제품 화면의 비교 버튼 (글씨, 주소). 고르는 중에 연 화면이면 그 제품을 골라 비교로 돌아간다."""
    picked = picking(request.query_params)
    return ("이 제품으로 비교하기", pick_url(picked, key)) if picked else ("다른 제품과 비교하기", compare_url(key))


# 어느 화면에서 제품을 열었는지 알려 주는 값. 뒤로 가기와 "같은 허가" 링크가 함께 쓴다.
TRAIL = ("from", "effect", "kind", "page", "pick", "a", "b")


def came_from(request):
    """(뒤로 갈 주소와 설명, 이어서 붙일 값). 모르는 값이면 뒤로 갈 곳은 None이다."""
    params = request.query_params
    trail = urlencode([(k, v) for k, v in params.multi_items() if k in TRAIL])
    back = None
    if params.get("from") == "search":
        back = ("/", "첫 화면으로")
    elif params.get("from") == "find":
        page = params.get("page", "")
        back = (find_url(params.getlist("effect"), params.get("kind", "치약"), int(page) if page.isdecimal() else 1, picking(params)), "찾은 결과로 돌아가기")
    elif params.get("from") == "ai":
        back = ("/ai", "AI별 결과로 돌아가기")
    elif params.get("from") == "compare":
        back = (compare_url(params.get("a"), params.get("b")), "비교로 돌아가기")
    return back, trail


def open_db():
    """화면은 읽기만 하므로 읽기 전용으로 연다. 파일이 없으면 오류가 난다."""
    return closing(sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True))


def db_version():
    """DB 파일을 고친 시각. 자료가 바뀌면 검색에 쓰는 이름도 다시 읽게 한다."""
    return DB_PATH.stat().st_mtime if DB_PATH.exists() else 0


def source_dates(db):
    """GenRank 측정 주와 식약처 자료를 받은 날."""
    week = db.execute("SELECT MAX(week_start) FROM answers").fetchone()[0]
    fetched = db.execute("SELECT MAX(fetched_at) FROM permits").fetchone()[0]
    return {"week": week, "fetched": fetched and fetched[:10], "genrank_url": f"{GENRANK}/c/products-beauty-oral"}


def home_example(db):
    """첫 화면의 실제 사례. 새 자료에서 AI의 말이나 허가 내용이 바뀌어 맞지 않게 되면 보여주지 않는다."""
    product = find_product(db, EXAMPLE["product"])
    line = quote_line(db, EXAMPLE["product"], EXAMPLE["ai"], EXAMPLE["missing"])
    text = product and product["efficacy_text"]
    if not line or not text or EXAMPLE["missing"] in text or judge(EXAMPLE["topic"], text) != CONFIRMED:
        return None
    concern = next(c for c in CONCERNS if c["slug"] == EXAMPLE["concern"])
    return {**EXAMPLE, "name": product["name"], "phrase": concern["phrase"], "said": mark(line, [EXAMPLE["missing"]]), "marked": mark(text, CRITERIA[EXAMPLE["topic"]]["counted"])}


def grouped_result(db, topic):
    """상태끼리 묶은 확인 결과. 같은 상태 안에서는 SQL이 정한 순서(추천한 AI가 많은 순, 같으면 가나다순)가 그대로 남는다."""
    result = concern_result(db, topic)
    result["products"].sort(key=lambda p: STATUSES.index(p["status"]))
    return result


def add_up(concerns):
    """네 고민의 확인 결과를 모두 더한다. 고민마다 세므로 한 제품이 여러 번 들어갈 수 있다."""
    products = [p for c in concerns for p in c["result"]["products"]]
    products.sort(key=lambda p: STATUSES.index(p["status"]))
    return {"total": len(products), "counts": {s: sum(p["status"] == s for p in products) for s in STATUSES}, "products": products}


@app.head("/")  # 주소가 열리는지만 확인하는 요청에도 답한다
@app.get("/")
def home(request: Request):
    with open_db() as db:
        concerns = [{**c, "result": grouped_result(db, c["topic"])} for c in CONCERNS]
        example, dates, numbers = home_example(db), source_dates(db), checked_numbers(db)
    return templates.TemplateResponse(request, "home.html", {
        "concerns": concerns, "example": example, "numbers": numbers, "overall": add_up(concerns), **dates,
    })


@app.get("/ai")
def ai_page(request: Request):
    """AI마다 추천한 제품 중 몇 건에서 관련 효능을 확인했는지 보여준다. 순위는 매기지 않는다."""
    with open_db() as db:
        ais, dates = ai_results(db), source_dates(db)
        overall = add_up([{"result": concern_result(db, c["topic"])} for c in CONCERNS])
    slugs = {c["topic"]: c["slug"] for c in CONCERNS}
    return templates.TemplateResponse(request, "ai.html", {"ais": ais, "overall": overall, "slugs": slugs, **dates})


@app.get("/concern")
def concerns_page(request: Request):
    with open_db() as db:
        concerns = [{**c, "result": grouped_result(db, c["topic"])} for c in CONCERNS]
        dates = source_dates(db)
    return templates.TemplateResponse(request, "concerns.html", {"concerns": concerns, **dates})


def check_all(text):
    """허가 내용 하나를 네 고민으로 모두 확인한다."""
    return [(c["topic"], judge(c["topic"], text)) for c in CONCERNS]


@app.get("/search")
def search_home():
    """검색 결과의 주소를 그대로 다시 열면 넣은 이름이 없으므로 첫 화면으로 보낸다."""
    return RedirectResponse("/")


# 넣은 이름이 주소에 남지 않도록 GET이 아니라 POST로 받는다. 주소는 서버와 브라우저 기록에 남는다.
@app.post("/search")
def search_page(request: Request, q: Annotated[str, Form(max_length=100)] = ""):
    # "치약"이나 "!!"처럼 다듬으면 남는 글자가 없는 말은 찾지 않는다.
    r = find_name(load_index(open_db, db_version()), q.strip()) if norm(q) else None
    if r and r["state"] == "same":  # 이름이 같으면 고를 것이 없으므로 바로 그 제품의 화면을 연다
        return RedirectResponse(item_url(r["item"]), status_code=303)
    with open_db() as db:
        dates = source_dates(db)
    return templates.TemplateResponse(request, "search.html", {"q": q, "r": r, **dates})


# 글자를 칠 때마다 부르는 자동 완성. 친 글자가 기록에 남지 않도록 여기도 POST로 받는다.
@app.post("/suggest")
def suggest_names(q: Annotated[str, Form(max_length=100)] = ""):
    version = db_version()
    found = suggest(load_names(open_db, version), load_index(open_db, version), q)
    labels = [(i["name"], i["company"]) for i in found]
    result = []
    for i in found:
        about = [i["company"] or ("" if i["kind"] == "의약품" else "이름 확인 안 됨"), "" if i["kind"] == "치약" else i["kind"]]
        if labels.count((i["name"], i["company"])) > 1:  # 이름과 업체까지 같은 허가는 번호로 구분한다
            about.append(f"품목기준코드 {i['item_seq']}")
        result.append({"name": i["name"], "url": item_url(i), "key": item_key(i), "in_ai": i["slug"] is not None, "about": " ".join(filter(None, about))})
    return result


@app.get("/concern/{slug}")
def concern_page(request: Request, slug: str):
    concern = next((c for c in CONCERNS if c["slug"] == slug), None)
    if concern is None:
        raise HTTPException(404)
    topic = concern["topic"]
    with open_db() as db:
        result = grouped_result(db, topic)
        source = answer_source(db, topic)
        usage = not_counted_usage(db, topic) if CRITERIA[topic]["not_counted"] else None
    return templates.TemplateResponse(request, "concern.html", {
        "concern": concern, "result": result, "criteria": CRITERIA[topic], "usage": usage,
        "week": source and source[1],
        "genrank_url": f"{GENRANK}/q/{source[0]}" if source else GENRANK,
    })


def truncate(words, size=160):
    return words if len(words) <= size else words[:size].rstrip() + "…"


def headline(product, concern, status):
    if product["match_status"] == "대조 안 함":
        return "의약품이라 치약과 따로 보여줘요"
    return {
        CONFIRMED: f"{concern['phrase']} 관련 효능이 적혀 있어요",
        NOT_FOUND: f"{concern['phrase']} 관련 효능은 적혀 있지 않아요",
        UNKNOWN: "이름 확인이 안 됐어요",
    }[status]


@app.get("/product/{slug}")
def product_page(request: Request, slug: str, concern: str = ""):
    with open_db() as db:
        product = find_product(db, slug)
        if product is None:
            raise HTTPException(404)
        quotes = product_quotes(db, product["id"])
        # AI가 이 제품을 추천한 고민만 고를 수 있다. 주소에 없거나 틀리면 첫 번째 고민을 쓴다.
        asked = [c for c in CONCERNS if c["topic"] in quotes]
        current = next((c for c in asked if c["slug"] == concern), asked[0])
        topic, text = current["topic"], product["efficacy_text"]
        rule = CRITERIA[topic]
        status = judge(topic, text)
        source = answer_source(db, topic)
        twins = same_permit(db, product["item_seq"], product["id"])
        # 세지 않는 말 때문에 "관련 효능 없음"이 된 제품에는 이유를 보여준다.
        skipped = status == NOT_FOUND and find_words(text, rule["not_counted"])
        usage = not_counted_usage(db, topic) if skipped else None
        example = home_example(db)
    # 첫 화면의 사례로 들어온 제품에는, AI는 말했지만 허가에 없는 말을 여기서도 표시한다.
    back, trail = came_from(request)
    missing = example["missing"] if example and (slug, topic) == (example["product"], example["topic"]) else None
    shown = [(ai, mark(truncate(words), [missing] if missing else [])) for ai, words in quotes[topic]]
    return templates.TemplateResponse(request, "product.html", {
        "product": product, "concern": current, "status": status, "quotes": shown, "missing": missing,
        "back": back or (f"/concern/{current['slug']}", f"{current['phrase']} 결과로 돌아가기"), "trail": trail,
        "compare": compare_button(request, slug),
        "headline": headline(product, current, status),
        "marked": mark(text, rule["counted"]) if text else [],
        "skipped": sorted({text[a:b] for a, b in skipped}) if skipped else [], "usage": usage, "reason": rule["reason"],
        "others": [c for c in check_all(text) if c[0] != topic] if text else [],
        # 효능 결과와 상관없이, 이름이 확인된 치약과 구강청결제에만 쇼핑 버튼을 둔다.
        "shop_url": SHOP_URL + quote(product["name"]) if text and product["kind"] in COUNTED_KINDS else None,
        "twins": twins, "week": source[1], "genrank_url": f"{GENRANK}/q/{source[0]}",
    })


@app.get("/permit/{item_seq}")
def permit_page(request: Request, item_seq: str, name: str = ""):
    """AI 답변에는 나오지 않았지만 식약처 허가에는 있는 제품."""
    with open_db() as db:
        permit = find_permit(db, item_seq)
        if permit is None:
            raise HTTPException(404)
        names = permit_names(db, item_seq)
        twins, dates = same_permit(db, item_seq), source_dates(db)
    text, kind = permit["efficacy_text"], kind_of(permit["class_name"])
    # 허가에 있는 이름만 제목으로 쓴다. 주소에 아무 이름이나 적어도 화면에 나오지 않는다.
    title = name if name in names else names[0]
    back, trail = came_from(request)
    checks = check_all(text)
    written = [topic for topic, status in checks if status == CONFIRMED]
    return templates.TemplateResponse(request, "permit.html", {
        "written": written, "checks": checks, "back": back or ("/", "첫 화면으로"), "trail": trail or "from=search",
        "compare": compare_button(request, item_key({"slug": None, "item_seq": item_seq, "name": title})),
        "permit": permit, "name": title, "kind": kind, "names": [n for n in names if n != title], "twins": twins,
        "marked": mark(text, [w for rule in CRITERIA.values() for w in rule["counted"]]),
        "shop_url": SHOP_URL + quote(title) if kind in COUNTED_KINDS else None, **dates,
    })


PAGE_SIZE = 20


@app.get("/find")
def find_page(request: Request, effect: Annotated[list[str], Query()] = [], kind: str = "치약", page: Annotated[int, Query(ge=1, le=1000)] = 1):
    """원하는 효능이 모두 적힌 허가를 찾는다. 비교할 제품을 고를 때(pick)도 이 화면을 쓴다."""
    picked = picking(request.query_params)
    other_key = picked[1][1] if len(picked) > 1 else None
    chosen = [c for c in CONCERNS if c["slug"] in effect]  # 모르는 값은 버린다
    kind = kind if kind in KIND_CLASS else "치약"
    topics, slugs = [c["topic"] for c in chosen], [c["slug"] for c in chosen]
    total, in_ai, rows = 0, 0, []
    with open_db() as db:
        dates = source_dates(db)
        other = compare_side(db, other_key, "") if other_key else None
        if chosen or picked:  # 고르러 왔을 때는 효능을 고르기 전에도 목록을 보여준다
            total, in_ai, rows = permits_with(db, topics, kind, page, PAGE_SIZE)
        for r in rows:
            trail = urlencode([("from", "find"), *[("effect", s) for s in slugs], ("kind", kind), ("page", page), *picked])
            want = f"concern={slugs[0]}&" if slugs else ""
            names = permit_names(db, r["item_seq"])
            r["links"] = [(name, f"/product/{quote(slug)}?{want}{trail}", slug) for slug, name in same_permit(db, r["item_seq"])]
            r["others"] = 0 if r["links"] else len(names) - 1
            r["links"] = r["links"] or [(names[0], f"/permit/{r['item_seq']}?name={quote(names[0], safe='')}&{trail}", item_key({"slug": None, "item_seq": r["item_seq"], "name": names[0]}))]
            if picked:
                r["take"] = {key: pick_url(picked, key) for _, _, key in r["links"] if key != other_key}
            r["written"] = [topic for topic, status in check_all(r["text"]) if status == CONFIRMED]
    pages = -(-total // PAGE_SIZE)  # 올림 나눗셈
    return templates.TemplateResponse(request, "find.html", {
        "concerns": CONCERNS, "kinds": list(KIND_CLASS), "effects": slugs, "kind": kind, "topics": topics,
        "picked": picked, "other": other, "cancel": compare_url(**dict(picked[1:])), "tab": "/compare" if picked else "",
        "total": total, "in_ai": in_ai, "rows": rows, "page": page, "pages": pages,
        "before": find_url(slugs, kind, page - 1, picked) if 1 < page <= pages else None,
        "after": find_url(slugs, kind, page + 1, picked) if page < pages else None,
        "notes": [CRITERIA[t] for t in topics if CRITERIA[t]["not_counted"]], **dates,
    })


def compare_side(db, key, trail):
    """비교할 제품 하나. key는 item_key가 만든 값이다. 없는 제품이면 404."""
    item_seq, _, name = key.partition(":")
    if name:
        permit = find_permit(db, item_seq)
        if permit is None or name not in permit_names(db, item_seq):
            raise HTTPException(404)
        side = {**permit, "name": name, "kind": kind_of(permit["class_name"]), "ai_count": 0,
                "url": f"/permit/{item_seq}?name={quote(name, safe='')}&{trail}"}
    else:
        side = find_product(db, key)
        if side is None:
            raise HTTPException(404)
        quotes = product_quotes(db, side["id"])
        side["ai_count"] = len({ai for said in quotes.values() for ai, _ in said})
        side["url"] = f"/product/{quote(key)}?{trail}"
    text = side["efficacy_text"]
    side["checks"] = check_all(text) if text else []
    side["marked"] = mark(text, [w for rule in CRITERIA.values() for w in rule["counted"]]) if text else []
    return side


def compare_result(request, a, b, asked=None):
    """asked는 이름으로 찾았지만 하나로 정하지 못한 쪽의 결과 {"side", "r"}."""
    trail = urlencode([("from", "compare"), ("a", a), ("b", b)])
    with open_db() as db:
        sides = [compare_side(db, key, trail) if key else None for key in (a, b)]
        dates = source_dates(db)
    # 빈 칸에서 목록으로 갈 때는 이미 고른 제품과 같은 종류부터 보여준다.
    kinds = [s["kind"] if s and s["kind"] in KIND_CLASS else "치약" for s in sides]
    lists = {"a": find_url([], kinds[1], 1, picking({"pick": "a", "b": b})), "b": find_url([], kinds[0], 1, picking({"pick": "b", "a": a}))}
    rows, only = [], []
    ready = all(s and s["efficacy_text"] for s in sides)
    if ready:
        for (topic, left), (_, right) in zip(sides[0]["checks"], sides[1]["checks"]):
            rows.append((topic, left, right))
            if left != right:
                only.append((topic, sides[0 if left == CONFIRMED else 1]["name"]))
    return templates.TemplateResponse(request, "compare.html", {
        "keys": {"a": a, "b": b}, "lists": lists, "sides": dict(zip("ab", sides)), "ready": ready, "rows": rows, "only": only,
        "same_permit": ready and sides[0]["item_seq"] == sides[1]["item_seq"], "asked": asked, **dates,
    })


@app.get("/compare")
def compare_page(request: Request, a: str = "", b: str = ""):
    return compare_result(request, a, b)


# 검색과 같은 이유로, 친 이름은 POST로 받는다.
@app.post("/compare")
def compare_pick(request: Request, side: Annotated[Literal["a", "b"], Form()], q: Annotated[str, Form(max_length=100)] = "",
                 a: Annotated[str, Form()] = "", b: Annotated[str, Form()] = ""):
    keys = {"a": a, "b": b}
    r = find_name(load_index(open_db, db_version()), q.strip()) if norm(q) else {"query": q.strip(), "state": "unknown", "item": None, "picks": []}
    if r["state"] == "same":
        return RedirectResponse(compare_url(**{**keys, side: item_key(r["item"])}), status_code=303)
    picks = [(i, compare_url(**{**keys, side: item_key(i)})) for i in r["picks"]]
    return compare_result(request, **{**keys, side: ""}, asked={"side": side, "r": r, "picks": picks})


@app.get("/pain")
def pain_page(request: Request):
    return templates.TemplateResponse(request, "pain.html", {
        "pain_source": PAIN_SOURCE, "emergency_source": EMERGENCY_SOURCE, "map_url": MAP_URL, "egen_url": EGEN_URL,
    })


def error_page(request, code, title, message):
    return templates.TemplateResponse(request, "error.html", {"title": title, "message": message}, status_code=code)


@app.exception_handler(StarletteHTTPException)
def http_error(request: Request, error):
    if error.status_code == 404:
        return error_page(request, 404, "없는 페이지예요", "주소를 다시 확인하거나 처음 화면에서 다시 시작해 주세요.")
    return error_page(request, error.status_code, "요청을 처리하지 못했어요", "처음 화면에서 다시 시작해주세요.")


@app.exception_handler(RequestValidationError)
def input_error(request: Request, error):
    if request.method == "GET":
        return error_page(request, 422, "주소를 확인해 주세요", "주소에 적힌 값이 맞지 않아요. 처음 화면에서 다시 시작해 주세요.")
    return error_page(request, 422, "이름이 너무 길어요", "제품 이름만 넣어 주세요.")


@app.exception_handler(sqlite3.Error)
def db_error(request: Request, error):
    print("DB 오류:", type(error).__name__, error)  # 자세한 내용은 서버 기록에만 남긴다.
    return error_page(request, 503, "지금은 확인 결과를 불러올 수 없어요", "잠시 후 다시 열어주세요.")
