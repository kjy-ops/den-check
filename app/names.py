"""제품 이름을 비교하기 좋게 다듬는다. 자료를 만드는 스크립트와 검색이 같은 규칙을 쓴다."""

import re


def same_spelling(text):
    """같은 뜻인데 다르게 적는 표기를 하나로 맞춘다."""
    text = text.lower().replace("&", "앤").replace("오리지널", "오리지날").replace("리스테린액", "리스테린")
    return re.sub(r"(멀티케어)\s*ex", r"\1엑스", text)


def norm(name):
    """표기를 맞추고 띄어쓰기, 기호, 제형 이름을 뺀다."""
    name = re.sub(r"[^0-9a-z가-힣]", "", same_spelling(name))
    return re.sub(r"치약|마우스워시|가글|액상|액$", "", name)


# 자판에서 두 번에 나눠 치는 글자. "과"는 ㄱㅗㅏ, "값"은 ㄱㅏㅂㅅ으로 푼다.
PAIRS = {"ㅘ": "ㅗㅏ", "ㅙ": "ㅗㅐ", "ㅚ": "ㅗㅣ", "ㅝ": "ㅜㅓ", "ㅞ": "ㅜㅔ", "ㅟ": "ㅜㅣ", "ㅢ": "ㅡㅣ",
         "ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ", "ㄽ": "ㄹㅅ", "ㄾ": "ㄹㅌ", "ㄿ": "ㄹㅍ",
         "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ"}
FIRST = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
MIDDLE = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
LAST = ["", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"]


def letters(text):
    """한글을 자판에서 치는 순서대로 자음과 모음으로 푼다.

    "소다"를 치는 중에는 화면에 "솓"이 보인다. 풀어서 비교하면 둘 다 ㅅㅗㄷ으로 시작해 바로 찾을 수 있다.
    """
    result = ""
    for char in re.sub(r"[^0-9a-z가-힣ㄱ-ㅎㅏ-ㅣ]", "", same_spelling(text)):
        code = ord(char) - ord("가")  # 완성된 글자는 첫소리, 가운뎃소리, 끝소리 순서로 번호가 매겨져 있다
        parts = [FIRST[code // 588], MIDDLE[code % 588 // 28], LAST[code % 28]] if 0 <= code < 11172 else [char]
        result += "".join(PAIRS.get(p, p) for p in parts)
    return result


def forms(permit_name):
    """괄호 안에 향이나 성분이 있기도 하고 제품명이 있기도 해서 두 가지로 비교한다."""
    return {norm(permit_name), norm(re.sub(r"\([^()]*\)", "", permit_name))}


def split_slash(text):
    """"가치약/나치약"은 나누고 "잇몸/구취치약"은 그대로 둔다. 조각이 모두 제형 이름으로 끝날 때만 나눈다."""
    parts = re.split(r"/(?![^()]*\))", text)
    kinds = ("치약", "가글", "액", "워시", "리퀴드")
    return parts if all(re.sub(r"\([^()]*\)", "", p).strip().endswith(kinds) for p in parts) else [text]


def split_names(item_name):
    """허가 한 건에 들어 있는 여러 제품명을 나눈다. 수출용과 삭제된 이름은 뺀다."""
    text = re.sub(r"\([^()]*수출명[^()]*\)", "", item_name)
    text = re.sub(r"\([^()]*\)", lambda m: m.group().replace(",", " "), text)  # 괄호 안 쉼표로 나누지 않게
    parts = re.split(r"(?:^|[\s,.]|(?<=\D))\d{1,2}(?:-\d{1,2})?\.(?=\s*\D|\s*2080|\s*\d)|[,\n]", text)
    names = [n.strip(" .,") for p in parts if p for n in split_slash(p)]
    return [n for n in names if len(n) > 1 and "수출" not in n and n != "삭제"]
