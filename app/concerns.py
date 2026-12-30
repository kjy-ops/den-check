"""고민마다 화면에 쓰는 문구와 주소. 화면 문구를 바꾸려면 이 파일과 templates를 고친다.

tip의 문장은 source에 적힌 페이지에서 확인한 내용만 쓴다.
"""

KDCA = "https://health.kdca.go.kr/healthinfo/biz/health/gnrlzHealthInfo/gnrlzHealthInfo/gnrlzHealthInfoView.do?cntnts_sn="

# slug는 주소(/concern/sensitive)에, topic은 DB와 판정 기준에 쓰는 이름이다.
CONCERNS = [
    {
        "slug": "sensitive", "topic": "시림",
        "choice": "이가 시려요", "target": "시린 이", "phrase": "시린 이",
        "tip": "옆으로 세게 닦는 습관을 줄이세요. 시린 증상이 계속되면 치과에서 확인하세요.",
        "source": "질병관리청", "source_url": KDCA + "5709",
    },
    {
        "slug": "gum", "topic": "잇몸",
        "choice": "잇몸이 불편해요", "target": "잇몸", "phrase": "잇몸",
        "tip": "치실로 치아 사이도 닦으세요. 잇몸이 붓거나 피가 나면 치과에서 확인하세요.",
        "source": "질병관리청", "source_url": KDCA + "5716",
    },
    {
        "slug": "breath", "topic": "입냄새",
        "choice": "입냄새가 나요", "target": "입냄새", "phrase": "입냄새",
        "tip": "칫솔이나 혀 클리너로 혀 뒤쪽도 닦으세요. 입냄새가 계속되면 치과에서 확인하세요.",
        "source": "질병관리청", "source_url": KDCA + "5841",
    },
    {
        "slug": "whitening", "topic": "미백",
        "choice": "하얗게 하고 싶어요", "target": "미백", "phrase": "미백",
        "tip": "입안에 상처가 있거나 충치, 잇몸병이 심하면 치아미백제는 쓰지 않는 것이 좋아요.",
        "source": "식품의약품안전처, 2013", "source_url": "https://www.korea.kr/news/policyNewsView.do?newsId=148766274",
    },
]

PAIN_SOURCE = {"name": "질병관리청", "url": KDCA + "6320"}
EMERGENCY_SOURCE = {
    "name": "서울대학교치과병원",
    "url": "https://www.snudh.org/portal/bbs/selectBoardArticle.do?bbsId=BBSMSTR_000000000258&nttId=239&menuNo=25000000",
}

# "많이 아플 때" 화면에서 치과를 찾는 곳. 사용자의 위치는 우리 서비스가 받지 않는다.
MAP_URL = "https://map.naver.com/p/search/치과"
EGEN_URL = "https://www.e-gen.or.kr/egen/search_hospital.do?searchType=general&trtPrtCod=D026"  # D026: 치과

# 제품 상세에서 제품 이름을 붙여 여는 네이버 쇼핑 검색. 제휴 링크가 아니다.
SHOP_URL = "https://search.shopping.naver.com/search/all?query="

# 첫 화면에 보여줄 실제 사례. 문장은 DB에서 꺼내고, 여기에는 어떤 것을 고를지만 적는다.
EXAMPLE = {
    "product": "센소다인-멀티케어-ex", "ai": "Naver AI Tab",
    "topic": "시림", "concern": "sensitive",
    "missing": "치은염",  # AI는 말했지만 허가 내용에는 없는 말
}
