# 적혀 있나요

AI가 추천한 치약, 그 효능이 정말 적혀 있는지 식약처 허가 내용으로 확인하는 웹 서비스입니다.

- 배포 주소: https://den-check-kr.vercel.app
- 시연 영상: 준비 중
- 출처: [GenRank.com](https://www.genrank.com/ko-kr/c/products-beauty-oral), 식품의약품안전처

## 누가 왜 쓰나요

AI에게 치약을 추천받고 사기 전에 확인하고 싶은 사람을 위해 만들었습니다. AI가 말한 효능과 식약처에 허가된 효능·효과 원문을 한 화면에서 나란히 비교합니다. GenRank.com의 AI 답변과 식약처 허가 자료를 합쳐야만 알 수 있는 내용입니다.

| 화면 | 하는 일 |
|---|---|
| 고민으로 보기 | 시림, 잇몸, 입냄새, 미백마다 AI가 추천한 제품의 확인 결과 |
| AI별로 보기 | AI마다 추천한 제품의 확인 결과를 개수로 표시. 순위는 매기지 않음 |
| 직접 찾아보기 | 고른 효능이 모두 적힌 식약처 허가 찾기 |
| 비교하기 | 두 제품의 허가 원문을 나란히 비교 |
| 제품 이름 검색 | 이름이 비슷하면 후보만 보여주고 추측해서 연결하지 않음 |
| 많이 아플 때 | 제품 대신 응급 증상과 치과 찾는 방법 안내 |

## 판정 기준

- 이름 확인: 띄어쓰기, 기호, 제형 이름("치약", "액")을 뺀 이름이 식약처 품목과 완전히 같고 종류도 같을 때만 확인된 것으로 봅니다.
- 효능 확인: 허가된 효능·효과 원문에 고민과 관련된 말이 있을 때입니다. 쓰는 말은 [app/criteria.py](app/criteria.py) 한 곳에 있습니다.
- "이를 희게 유지", "심미효과"는 거의 모든 치약에 있어 미백 효능으로 세지 않습니다.

## 데이터의 한계

- "이름 확인 안 됨"은 허가받지 않았다는 뜻도, AI가 틀렸다는 뜻도 아닙니다. 이름만으로 같은 제품인지 정할 수 없다는 뜻입니다.
- 효능 문구가 있다고 더 좋은 제품이라는 뜻은 아닙니다. 진단이나 치료를 대신하지 않습니다.
- AI 답변은 GenRank.com이 한 주에 한 번 측정한 것이라, 지금 AI에게 물으면 답이 다를 수 있습니다.
- 허가가 있어도 지금은 팔지 않는 제품이 있을 수 있습니다.

## 구조

Python FastAPI, Jinja2, SQLite, 기본 CSS와 최소한의 JavaScript로 만들었습니다.

```
GenRank API, 식약처 API
  -> scripts/   받은 원문을 data/genrank.db에 저장하고, 화면에 쓸 표만 data/site.db로 만듦
  -> app/       data/site.db를 읽기 전용으로 열어 화면을 만듦
```

- 방문자가 화면을 열 때는 외부 API를 부르지 않습니다. 배포한 서버에는 API 키가 없습니다.
- 확인 결과는 저장하지 않고 화면을 열 때마다 `app/criteria.py`의 기준으로 계산합니다.
- 검색에 넣은 글은 저장하지 않고, 주소에 남지 않도록 POST로 받습니다.

### 사용한 API

| 자료 | 경로 | 쓰는 곳 |
|---|---|---|
| [GenRank.com API](https://www.genrank.com/data/api) | `GET /api/v2/questions/results` | 질문마다 AI 답변 받기 |
| GenRank.com API | `GET /api/v2/categories`, `/categories/{key}/questions`, `/regions` | 쓸 질문을 고르는 조사 |
| [식약처 의약외품 제품 허가 정보](https://www.data.go.kr/data/15095679/openapi.do) | `getQdrgPrdtPrmsnInfoInq03` | 허가 제품명과 효능·효과 원문 받기 |

GenRank.com 데이터를 내려받게 하지 않으려고 DB는 저장소에 넣지 않았습니다.

## 실행 방법

Python 3.13에서 확인했습니다. 아래 명령은 Windows PowerShell 기준입니다.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

테스트는 가짜 DB를 쓰므로 API 키 없이 실행됩니다.

```powershell
python -m unittest
```

화면을 실제 데이터로 보려면 `.env.example`을 `.env`로 복사해 키 두 개를 넣고 차례로 실행합니다. 받은 응답은 저장해 두고 다시 부르지 않습니다.

```powershell
python scripts/oral_fetch.py
python scripts/permits_fetch.py
python scripts/build_db.py
python -m uvicorn app.main:app --no-access-log
```

브라우저에서 http://127.0.0.1:8000 을 엽니다.

## 배포

Vercel에 CLI로 올립니다. 올릴 파일은 `.vercelignore`에 적은 것뿐이라 `.env`와 받은 원문은 올라가지 않습니다. `data/site.db`를 먼저 만든 뒤 실행합니다.

```powershell
npx vercel@latest deploy --prod
```

## AI 도구 사용 범위

- Claude Code: 코드, 테스트, 화면 문구와 문서 작성, 데이터 조사에 사용했습니다.
- 개발자: 주제와 판정 기준, 넣을 기능과 뺄 기능, 디자인을 결정하고 화면을 직접 확인하며 고쳤습니다.
- 결정과 이유, 문제를 해결한 과정은 [docs/개발일지.md](docs/개발일지.md)에 있습니다.
