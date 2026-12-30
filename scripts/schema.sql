-- 화면에서 읽는 표 5개. scripts/build_db.py가 지우고 다시 만든다.
-- 받은 원문(api_responses, mfds_responses)은 건드리지 않는다.

DROP TABLE IF EXISTS permit_names;
DROP TABLE IF EXISTS mentions;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS permits;
DROP TABLE IF EXISTS answers;

-- 질문 하나에 대한 AI 하나의 답변
CREATE TABLE answers (
    id            INTEGER PRIMARY KEY,
    week_start    TEXT NOT NULL,      -- GenRank 측정 주
    topic         TEXT NOT NULL,      -- 시림, 잇몸, 입냄새, 미백
    question_slug TEXT NOT NULL,      -- GenRank 질문 페이지 주소의 끝부분
    question_text TEXT NOT NULL,
    ai_name       TEXT NOT NULL,
    answer_text   TEXT NOT NULL,
    UNIQUE (week_start, question_slug, ai_name)
);

-- 식약처 치약, 구강청결제, 치아미백제 허가 한 건. 한 허가에 제품명이 여러 개 있을 수 있다
CREATE TABLE permits (
    item_seq      TEXT PRIMARY KEY,   -- 품목기준코드
    item_names    TEXT NOT NULL,      -- 허가에 적힌 제품명 원문
    company       TEXT NOT NULL,
    class_name    TEXT NOT NULL,
    permit_date   TEXT NOT NULL,
    efficacy_text TEXT NOT NULL,      -- 효능·효과 원문
    fetched_at    TEXT NOT NULL       -- 식약처에서 받은 때
);

-- AI가 추천한 제품 하나와 이름 확인 결과
CREATE TABLE products (
    id           INTEGER PRIMARY KEY,
    slug         TEXT NOT NULL UNIQUE,  -- 제품 상세 주소에 쓰는 이름
    name         TEXT NOT NULL UNIQUE,
    kind         TEXT NOT NULL CHECK (kind IN ('치약', '구강청결제', '치아미백제', '의약품')),
    match_status TEXT NOT NULL CHECK (match_status IN ('확인됨', '후보 여러 개', '찾지 못함', '대조 안 함')),
    permit_name  TEXT,                  -- 허가에 적힌 이름 중 이 제품과 같은 이름
    item_seq     TEXT REFERENCES permits (item_seq),
    CHECK ((match_status = '확인됨') = (item_seq IS NOT NULL))  -- 확인된 제품에만 허가를 연결한다
);

-- 어느 답변이 그 제품을 어떻게 말했는지
CREATE TABLE mentions (
    product_id INTEGER NOT NULL REFERENCES products (id),
    answer_id  INTEGER NOT NULL REFERENCES answers (id),
    excerpt    TEXT NOT NULL,           -- 답변에서 그 제품을 말한 부분
    PRIMARY KEY (product_id, answer_id)
);

-- 허가에 적힌 제품명 하나. 이름으로 검색할 때 쓴다
CREATE TABLE permit_names (
    item_seq TEXT NOT NULL REFERENCES permits (item_seq),
    name     TEXT NOT NULL,             -- 허가에 적힌 그대로
    PRIMARY KEY (item_seq, name)
);
