"""
pages.py — 시세(stats.py)와 비용 계산(cost.py)을 HTML 쪽으로 찍는다. 파일도 DB 도 모른다(build.py 가 부른다).

쪽
  /                      매매·전세·월세 비교 계산기(첫 화면)
  /서울/  /경기/  /인천/   시·도: 구(시·군)별 시세
  /서울/강남구/           구: 동 목록, 거래가 많은 단지 (/경기/수원시-영통구/)
  /서울/강남구/대치동/     동: 단지 목록
  /apt/11680-123/        단지: 면적별 시세, 살 때·빌릴 때 비용, 최근 실거래
  /전세가율/  /전월세전환율-계산기/  /계산-방법/
  /admin/                관리자(방문자 통계). 검색에 내놓지 않는다
  /주거-지원/             전세·월세·매매 대출과 지원사업(건수는 나라지원 DB, 자세한 내용은 나라지원으로 보낸다)

검색에 잡혀야 하는 글과 숫자는 모두 여기서 HTML 로 적는다(네이버 로봇은 자바스크립트를 거의 돌리지 않는다).
손님이 숫자를 바꿔 다시 세는 일만 site/app.js 가 한다.

화면은 글보다 그림과 숫자가 먼저 보이게 짠다: 결론 한 줄 → 큰 숫자 카드 → 그림 → 표. 긴 설명은 접어 둔다(글은 HTML 에 그대로 남는다).
이모지는 갈래를 알리는 그림으로만 쓴다(매매 🏠, 전세 🔑, 월세 📅). 꾸밈이라 화면 읽어 주는 프로그램에는 숨긴다.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
from collections import Counter, defaultdict
from html import escape as e
from typing import Iterator
from urllib.parse import quote

import blog
import cost
from stats import MIN_N, area_stats, complex_stats, months_back, type_conv

SITE = "https://jip.knowhow-it.com"
NAME = "내집셈"
SIDO = "서울"   # 메뉴의 '시세'가 여는 쪽
UNIT = {"서울": "구", "경기": "시·구", "인천": "구·군", "부산": "구·군", "대구": "구·군", "광주": "구", "대전": "구", "울산": "구·군", "세종": "지역",
        **dict.fromkeys(("강원", "충북", "충남", "전북", "전남", "경북", "경남"), "시·군"), "제주": "시"}          # 시·도 아래 한 칸을 부르는 말
METRO = ("서울", "경기", "인천")  # 수도권. 밖은 대출 기준이 다르다(jip_params 의 rest)
FULL = {"서울": "서울특별시", "경기": "경기도", "인천": "인천광역시", "부산": "부산광역시", "대구": "대구광역시", "광주": "전남광주통합특별시",
        "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "강원": "강원특별자치도", "충북": "충청북도", "충남": "충청남도",
        "전북": "전북특별자치도", "전남": "전남광주통합특별시", "경북": "경상북도", "경남": "경상남도", "제주": "제주특별자치도"}  # 나라지원 주소에 쓰는 정식 이름
JIWON = "https://jiwon.knowhow-it.com"
# 모든 쪽 아래에 두는 이웃 사이트. 주소, 그림, 이름, 한 줄 설명.
SISTERS = (
    (JIWON, "🎁", "나라지원", "받을 수 있는 정부지원금 찾기"),
    ("https://yakguk.knowhow-it.com", "💊", "문연약국", "지금 문 연 약국·병원 찾기"),
)
TOP = 30       # 구 쪽에 적는 단지 수
FOLD = 10      # 긴 목록은 이만큼만 보이고 나머지는 단추를 눌러 편다(style.css 의 .more-toggle 과 같은 수)
NEAR = 5       # 단지 쪽에 적는 같은 평수 주변 아파트 수(면적마다)
NEAR_TABS = 4  # 그 면적 단추의 수
NEAR_GAP = 3   # 전용면적이 이만큼(㎡) 안으로 다르면 같은 평수로 본다
SAME = 12  # 아파트 쪽에 보이는 이름이 같은 다른 아파트의 수
INDEX_MIN = 3  # 최근 1년 거래가 이보다 적은 단지는 검색에 내놓지 않는다(noindex)
HOT = 0.8      # 전세가율이 이보다 높으면 조심 표시를 단다(HUG 전세사기예방센터가 피하라고 하는 선)
OVER = 0.9     # 보증금과 앞선 빚이 집값의 이만큼을 넘으면 HUG 반환보증·안심대출보증에 들 수 없다(2027-01-01 확인. 80%로 내린다는 말이 있다)
HIGH = "전세가율-80-이상-아파트"
HIGH_GU = 30   # 전세가율이 높은 아파트 쪽에서 구마다 적는 수

LABEL = {"buy": "매매", "jeonse": "전세", "wolse": "월세"}
EMO = {"buy": "🏠", "jeonse": "🔑", "wolse": "📅"}
CLS = {"buy": "s1", "jeonse": "s2", "wolse": "s3"}  # 계열색(style.css). 어느 쪽에서나 매매 1, 전세 2, 월세 3
PYEONG = {59: "25평형", 84: "34평형"}  # 흔히 부르는 이름

# 구·시·군을 바둑판에 놓은 약도. 시·도 → 이름 → (줄, 칸). 이웃한 곳이 되도록 이웃하게, 북쪽이 위로 오게 놓았다.
GRID = {
    "서울": {
        "강북구": (1, 3), "도봉구": (1, 4),
        "은평구": (2, 2), "종로구": (2, 3), "성북구": (2, 4), "노원구": (2, 5),
        "서대문구": (3, 2), "중구": (3, 3), "동대문구": (3, 4), "중랑구": (3, 5),
        "강서구": (4, 1), "마포구": (4, 2), "용산구": (4, 3), "성동구": (4, 4), "광진구": (4, 5), "강동구": (4, 6),
        "양천구": (5, 1), "영등포구": (5, 2), "동작구": (5, 3), "서초구": (5, 4), "강남구": (5, 5), "송파구": (5, 6),
        "구로구": (6, 1), "금천구": (6, 2), "관악구": (6, 3),
    },
    "경기": {
        "연천군": (1, 5),
        "파주시": (2, 3), "양주시": (2, 4), "동두천시": (2, 5), "포천시": (2, 6),
        "김포시": (3, 1), "고양시 일산서구": (3, 2), "고양시 일산동구": (3, 3), "고양시 덕양구": (3, 4), "의정부시": (3, 5), "남양주시": (3, 6), "가평군": (3, 7),
        "부천시 오정구": (4, 1), "부천시 원미구": (4, 2), "구리시": (4, 6),
        "부천시 소사구": (5, 1), "광명시": (5, 2), "안양시 만안구": (5, 3), "과천시": (5, 4), "성남시 수정구": (5, 5), "하남시": (5, 6),
        "시흥시": (6, 2), "안양시 동안구": (6, 3), "의왕시": (6, 4), "성남시 중원구": (6, 5), "광주시": (6, 6), "양평군": (6, 7),
        "안산시 단원구": (7, 1), "안산시 상록구": (7, 2), "군포시": (7, 3), "용인시 수지구": (7, 4), "성남시 분당구": (7, 5), "이천시": (7, 6), "여주시": (7, 7),
        "수원시 권선구": (8, 2), "수원시 장안구": (8, 3), "수원시 영통구": (8, 4), "용인시 기흥구": (8, 5), "용인시 처인구": (8, 6),
        "화성시 만세구": (9, 1), "화성시 효행구": (9, 2), "수원시 팔달구": (9, 3), "화성시 병점구": (9, 4), "화성시 동탄구": (9, 5),
        "평택시": (10, 3), "오산시": (10, 4), "안성시": (10, 5),
    },
    "인천": {
        "강화군": (1, 1), "검단구": (1, 3),
        "서해구": (2, 3), "계양구": (2, 4),
        "영종구": (3, 1), "제물포구": (3, 2), "미추홀구": (3, 3), "부평구": (3, 4),
        "옹진군": (4, 1), "연수구": (4, 3), "남동구": (4, 4),
    },
    "부산": {
        "금정구": (1, 3), "기장군": (1, 4), "북구": (2, 2), "동래구": (2, 3), "해운대구": (2, 4), "강서구": (3, 1),
        "사상구": (3, 2), "연제구": (3, 3), "수영구": (3, 4), "사하구": (4, 1), "서구": (4, 2), "부산진구": (4, 3),
        "남구": (4, 4), "중구": (5, 2), "동구": (5, 3), "영도구": (6, 3),
    },
    "대구": {
        "군위군": (1, 2), "북구": (2, 2), "동구": (2, 3), "서구": (3, 1), "중구": (3, 2), "수성구": (3, 3),
        "달서구": (4, 1), "남구": (4, 2), "달성군": (5, 1),
    },
    "광주": {
        "북구": (1, 2), "광산구": (2, 1), "서구": (2, 2), "동구": (2, 3), "남구": (3, 2),
    },
    "대전": {
        "유성구": (1, 1), "대덕구": (1, 2), "서구": (2, 1), "중구": (2, 2), "동구": (2, 3),
    },
    "울산": {
        "북구": (1, 3), "울주군": (2, 1), "중구": (2, 2), "동구": (2, 3), "남구": (3, 2),
    },
    "강원": {
        "철원군": (1, 1), "화천군": (1, 2), "양구군": (1, 3), "고성군": (1, 4), "춘천시": (2, 2), "인제군": (2, 3),
        "속초시": (2, 4), "홍천군": (3, 2), "양양군": (3, 4), "횡성군": (4, 2), "평창군": (4, 3), "강릉시": (4, 4),
        "원주시": (5, 2), "영월군": (5, 3), "정선군": (5, 4), "동해시": (5, 5), "태백시": (6, 4), "삼척시": (6, 5),
    },
    "충북": {
        "제천시": (1, 4), "단양군": (1, 5), "진천군": (2, 1), "음성군": (2, 2), "충주시": (2, 3), "청주시 흥덕구": (3, 1),
        "청주시 청원구": (3, 2), "증평군": (3, 3), "괴산군": (3, 4), "청주시 서원구": (4, 1), "청주시 상당구": (4, 2), "보은군": (4, 3),
        "옥천군": (5, 2), "영동군": (5, 3),
    },
    "충남": {
        "태안군": (1, 1), "서산시": (1, 2), "당진시": (1, 3), "아산시": (1, 4), "천안시 서북구": (1, 5), "홍성군": (2, 2),
        "예산군": (2, 3), "천안시 동남구": (2, 5), "보령시": (3, 2), "청양군": (3, 3), "공주시": (3, 4), "서천군": (4, 2),
        "부여군": (4, 3), "논산시": (4, 4), "계룡시": (4, 5), "금산군": (5, 5),
    },
    "전북": {
        "군산시": (1, 1), "익산시": (1, 2), "완주군": (1, 3), "김제시": (2, 1), "전주시 덕진구": (2, 2), "진안군": (2, 3),
        "무주군": (2, 4), "부안군": (3, 1), "전주시 완산구": (3, 2), "임실군": (3, 3), "장수군": (3, 4), "고창군": (4, 1),
        "정읍시": (4, 2), "순창군": (4, 3), "남원시": (4, 4),
    },
    "전남": {
        "영광군": (1, 2), "장성군": (1, 3), "담양군": (1, 4), "곡성군": (1, 5), "구례군": (1, 6), "함평군": (2, 2),
        "나주시": (2, 3), "화순군": (2, 4), "순천시": (2, 5), "광양시": (2, 6), "신안군": (3, 1), "무안군": (3, 2),
        "영암군": (3, 3), "장흥군": (3, 4), "보성군": (3, 5), "여수시": (3, 6), "목포시": (4, 2), "강진군": (4, 3),
        "고흥군": (4, 5), "진도군": (5, 1), "해남군": (5, 2), "완도군": (5, 3),
    },
    "경북": {
        "영주시": (1, 3), "봉화군": (1, 4), "울진군": (1, 5), "울릉군": (1, 6), "문경시": (2, 2), "예천군": (2, 3),
        "안동시": (2, 4), "영양군": (2, 5), "영덕군": (2, 6), "상주시": (3, 2), "의성군": (3, 3), "청송군": (3, 4),
        "포항시 북구": (3, 5), "김천시": (4, 1), "구미시": (4, 2), "칠곡군": (4, 3), "영천시": (4, 4), "포항시 남구": (4, 5),
        "성주군": (5, 2), "경산시": (5, 4), "경주시": (5, 5), "고령군": (6, 2), "청도군": (6, 4),
    },
    "경남": {
        "함양군": (1, 1), "거창군": (1, 2), "합천군": (1, 3), "창녕군": (1, 4), "밀양시": (1, 5), "양산시": (1, 6),
        "산청군": (2, 1), "의령군": (2, 2), "함안군": (2, 3), "창원시 의창구": (2, 4), "김해시": (2, 5), "하동군": (3, 1),
        "진주시": (3, 2), "창원시 마산회원구": (3, 3), "창원시 성산구": (3, 4), "창원시 진해구": (3, 5), "남해군": (4, 1), "사천시": (4, 2),
        "고성군": (4, 3), "창원시 마산합포구": (4, 4), "통영시": (5, 3), "거제시": (5, 4),
    },
    "제주": {
        "제주시": (1, 1), "서귀포시": (2, 1),
    },
}
# 전국 약도. 시·도를 놓은 자리.
KOREA = {
    "인천": (1, 1), "서울": (1, 2), "경기": (1, 3), "강원": (1, 4),
    "충남": (2, 1), "세종": (2, 2), "충북": (2, 3), "경북": (2, 4),
    "전북": (3, 1), "대전": (3, 2), "대구": (3, 3), "울산": (3, 4),
    "광주": (4, 1), "전남": (4, 2), "경남": (4, 3), "부산": (4, 4),
    "제주": (5, 1),
}
# 약도에서 다른 시·도가 있는 빈자리: (이름, 줄, 첫 칸, 칸 수). 어디쯤인지 알아보게 이름만 적는다.
HOLES = {"경기": (("서울", 4, 3, 3), ("인천", 6, 1, 1))}

# (경로, 이모지, 아래 메뉴에 적는 짧은 이름, 위 메뉴·바로가기에 적는 이름, 바로가기의 덧말)
MENU = [
    ("", "🧮", "계산기", "비교 계산기", "살 때와 빌릴 때 드는 돈 견주기"),
    ("조건-검색", "🎯", "집 찾기", "갈 수 있는 매물 찾기", "내 돈과 한 달 예산에 맞는 아파트"),
    (SIDO, "🗺️", "시세", "지역별 시세", "구·동·아파트별 실거래가"),
    ("아파트-비교", "📊", "비교", "아파트 비교", "관심 아파트를 나란히 놓고 보기"),
    ("전세가율", "⚖️", "전세가율", "전세가율", "보증금이 집값의 몇 %인지"),
    (HIGH, "🚨", "80% 이상", "전세가율 80% 이상 아파트", "전세 계약 전에 확인할 아파트"),
    ("전월세전환율-계산기", "🔄", "전환율", "전환율 계산기", "전세 ↔ 월세 바꿔 보기"),
    (blog.PATH, "📘", "집 구하는 법", "집 구하는 법", "계약 전부터 이사까지 차례대로"),
    ("주거-지원", "🎁", "지원", "주거 지원사업", "전세·월세·매매 대출과 지원금"),
    ("계산-방법", "📘", "계산법", "계산 방법", "무엇을 넣고 뺐는지"),
]
NO_TAB = ("계산-방법", "주거-지원", "전월세전환율-계산기", HIGH, blog.PATH)  # 아래 메뉴는 다섯 칸까지만
NO_TOP = ("계산-방법", "전월세전환율-계산기")  # 위 메뉴에는 자리가 모자라 바로가기와 꼬리말에만 둔다
TOP_NAME = {"조건-검색": "매물 찾기", HIGH: "전세 80%↑"}  # 위 메뉴에서만 짧게 적는 이름

# 쪽마다 놓는 그림(site/img): 경로 → (파일, 화면을 못 보는 사람과 검색 로봇에게 읽어 줄 말, 공유할 때 뜨는 그림)
PICS = {
    "": ("apartment-compare", "아파트 단지와 집 앞에 매매·전세·월세 비용을 막대로 견준 카드가 떠 있는 그림", "og"),
    "조건-검색": ("find-apartment", "아파트 단지에서 돋보기로 예산에 맞는 집 한 채를 찾는 그림", "og-find"),
    SIDO: ("region-price-map", "값에 따라 색이 다른 지역별 아파트 시세 약도에 위치 핀을 꽂은 그림", "og-price"),
    "아파트-비교": ("apartment-versus", "아파트 두 곳을 나란히 세우고 시세와 비용을 막대로 견준 그림", "og-compare"),
    "전세가율": ("jeonse-ratio", "집값 기둥에서 전세보증금이 차지하는 비율, 전세가율을 나타낸 그림", "og-ratio"),
    "전월세전환율-계산기": ("jeonse-wolse-convert", "전세 열쇠와 월세 달력이 화살표로 서로 바뀌는 전월세전환율 그림", "og-convert"),
    "주거-지원": ("housing-support", "커다란 우산 아래 집과 가족이 있는 주거 지원사업 그림", "og-support"),
    "계산-방법": ("cost-breakdown", "취득세·이자·중개보수 같은 비용 항목을 적은 영수증과 계산기 그림", "og-method"),
}
PICS[blog.PATH] = ("find-apartment", "집 구하는 법: 돋보기로 아파트 단지에서 살 집을 찾는 그림", "og-find")
PICS[HIGH] = ("jeonse-ratio", "집값 기둥에서 전세보증금이 대부분을 차지하는, 전세가율이 높은 아파트를 나타낸 그림", "og-ratio")
PICS.update({s: PICS[SIDO] for s in FULL})
FONT = "https://cdn.jsdelivr.net/gh/wanteddev/wanted-sans@v1.0.3/packages/wanted-sans/fonts/webfonts/variable/split/WantedSansVariable.min.css"


# ── 글자 ──────────────────────────────────────────────────────────────────

def money(v: float) -> str:
    """12억 3,000만. 만 원 아래는 버린다."""
    man = int(abs(v) / 10_000 + 0.5)
    eok, rest = divmod(man, 10_000)
    sign = "-" if v < 0 and man else ""
    if eok and rest:
        return f"{sign}{eok:,}억 {rest:,}만"
    if eok:
        return f"{sign}{eok:,}억"
    return f"{sign}{rest:,}만" if rest else "0"


def won(v: float) -> str:
    return money(v) + "원"


def day_ko(d: dt.date) -> str:
    return f"{d.year}년 {d.month}월 {d.day}일"


def full_name(name: str) -> str:
    """사람들이 찾을 때 쓰는 이름: 신명 → 신명아파트, 래미안(1단지) → 래미안(1단지) 아파트. 이미 붙어 있으면 그대로."""
    if re.search(r"아파트|apt|오피스텔|빌라|빌딩|맨션|맨숀|주상복합|타운하우스", name, re.I):
        return name
    return name + ("아파트" if re.fullmatch(r"[가-힣0-9]{1,8}", name) else " 아파트")


def eok(v: float) -> str:
    """그림 눈금·약도에 쓰는 짧은 꼴: 27.5억, 8,000만, 0."""
    if abs(v) >= 1e8:
        return f"{v / 1e8:.1f}".rstrip("0").rstrip(".") + "억"
    return f"{int(v / 1e4 + 0.5):,}만" if v else "0"


def pct(x: float, d: int = 0) -> str:
    return f"{x * 100:.{d}f}%"


def rate(x: float) -> str:
    """요율: 0.13%, 0.4%, 17%. 뒤에 붙는 0 은 뗀다."""
    return f"{x * 100:.3f}".rstrip("0").rstrip(".") + "%"


def ymd(d: dt.date) -> str:
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def href(path: str) -> str:
    return "/" + quote(path) + "/" if path else "/"


def gu_path(sido: str, gu: str) -> str:
    return f"{sido}/{gu.replace(' ', '-')}"


def dong_path(sido: str, gu: str, dong: str) -> str:
    return f"{gu_path(sido, gu)}/{dong.replace(' ', '-')}"


def gu_title(sido: str, gu: str) -> str:
    """제목에 적는 이름. 광역시는 구 이름이 서로 겹쳐(중구·남구) 시 이름을 붙인다. 고성군은 강원과 경남에 있다."""
    return f"{sido} {gu}" if sido in ("인천", "부산", "대구", "광주", "대전", "울산") or gu == "고성군" else gu


def names_of(sidos) -> str:
    sidos = list(sidos)
    return "·".join(sidos) if len(sidos) <= 3 else "전국"


def local(p: dict, sido: str) -> dict:
    """그 지역에 맞는 기준값. 수도권 밖은 대출 기준(mortgage, loans)이 다르다."""
    return p if sido in METRO else {**p, **p.get("rest", {})}


def apt_path(seq: str) -> str:
    return f"apt/{seq}"


def js(v) -> str:
    """HTML 안에 넣는 JSON. </script> 로 끊기지 않게."""
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"), default=str).replace("</", "<\\/")


def attr(v) -> str:
    """작은따옴표로 감싼 속성 안에 넣는 JSON."""
    return js(v).replace("&", "&amp;").replace("'", "&#39;")


def band(prev, upto, over: str, under: str) -> str:
    """요율표의 구간 이름: 2억원 이상 9억원 미만."""
    if prev and upto:
        return f"{money(prev)}원 {over} {money(upto)}원 {under}"
    if upto:
        return f"{money(upto)}원 {under}"
    return f"{money(prev)}원 {over}" if prev else "모든 금액"


def month_marks(months: list[str]) -> set[int]:
    """가로축에 글자를 적을 자리: 해가 바뀌는 1월과 마지막 달. 첫 달은 1월 글자와 겹치지 않을 때만 적는다."""
    n = len(months)
    marks = {i for i, m in enumerate(months) if m.endswith("-01") and i <= n - 3} | {n - 1}
    if all(i >= 3 for i in marks):
        marks.add(0)
    return marks


def short_gu(gu: str) -> str:
    """약도 칸에 적는 이름: 마포구 → 마포, 수원시 영통구 → 영통. 중구는 그대로."""
    gu = gu.split()[-1]
    return gu if len(gu) <= 2 else gu[:-1].removeprefix("마산")  # 마산합포구는 네 글자라 칸을 넘는다


# ── 조각 ──────────────────────────────────────────────────────────────────

ICON = {
    "🏠": "home", "🔑": "key", "📅": "calendar", "🎁": "gift", "💊": "pill", "🧮": "calc", "🎯": "target", "🗺️": "map", "⚖️": "scale", "🔄": "swap",
    "📘": "book", "💡": "bulb", "🔍": "search", "🔎": "search", "⚠️": "warn", "📈": "up", "📉": "down", "🏦": "bank", "🗓️": "calendar", "🌡️": "thermo",
    "📍": "pin", "🏗️": "building", "🏢": "building", "🏘️": "building", "📊": "bars", "📦": "bars", "📐": "ruler", "📝": "doc", "🔥": "flame", "📋": "list",
    "🧾": "receipt", "💰": "wallet", "🙋": "user", "📌": "pin", "🇰🇷": "globe",
}


def emo(ch: str) -> str:
    """글자 옆에 붙이는 선 아이콘(site/icons.svg). 아이콘이 없는 것은 이모지 그대로. 꾸밈이라 화면 읽어 주는 프로그램은 건너뛴다."""
    if ch in ICON:
        return f'<svg class="e" aria-hidden="true"><use href="/icons.svg#{ICON[ch]}"/></svg>'
    return f'<span class="e" aria-hidden="true">{ch}</span>'


def picture(path: str, lazy: bool = True) -> str:
    """그 쪽의 그림. 첫 화면에 보이는 것은 미루지 않고 바로 받는다."""
    name, alt, _ = PICS[path]
    return f'<img src="/img/{name}.svg" alt="{e(alt)}" width="480" height="320"{" loading=\"lazy\"" if lazy else ""} decoding="async">'


def ico(ch: str, cls: str = "") -> str:
    """둥근 네모 안에 든 이모지(목록·카드의 머리 그림). cls 로 바탕색(s1~s3)이나 크기(big)를 고른다."""
    return f'<span class="ico{" " + cls if cls else ""}" aria-hidden="true">{ch}</span>'


def h2(icon: str, text: str) -> str:
    """text 는 이미 HTML 이다."""
    return f"<h2>{emo(icon)}{text}</h2>"


def card(inner: str, cls: str = "", sid: str = "") -> str:
    """sid 는 쪽 안 차례(jump)가 부르는 이름."""
    return f'<section class="card{" " + cls if cls else ""}"{' id="' + sid + '"' if sid else ""}>{inner}</section>'


def note(text: str) -> str:
    """알아 둘 것 한 줄. text 는 이미 HTML 이다."""
    return f'<p class="note">{emo("💡")}<span>{text}</span></p>'


def chips(items: list[tuple[str, str]], cls: str = "") -> str:
    """알약 모양 글자들. (이모지, 글)"""
    return f'<p class="chips{" " + cls if cls else ""}">' + "".join(f"<span>{emo(i) if i else ''}{e(t)}</span>" for i, t in items) + "</p>"


def head(main: str, rest: str, pills: list[tuple[str, str]], side: str = "", icon: str = "", lead: str = "", pic: str | None = None) -> str:
    """쪽 머리. main 과 rest 가 합쳐 h1 이다(rest 는 작게 적는다). side 는 오른쪽에 두는 그림. pic 은 PICS 의 경로로, 큰 그림을 곁들인다."""
    if pic is not None:
        return (f'<div class="head pic"><div><h1>{e(main)} <span>{e(rest)}</span></h1>{chips(pills) if pills else ""}'
                f'{'<p class="lead">' + lead + "</p>" if lead else ""}</div>{picture(pic, lazy=False)}</div>')
    return (f'<div class="head">{ico(icon, "big") if icon else ""}<div><h1>{e(main)} <span>{e(rest)}</span></h1>'
            f'{chips(pills) if pills else ""}</div>{side}</div>')


def quick(skip: str) -> str:
    """다른 쪽으로 가는 큰 단추 넷. 쪽 끝이 막다른 길이 되지 않게. skip 은 빼는 쪽(지금 있는 쪽)."""
    out = ""
    for path, icon, _, name, sub in MENU:
        if path != skip and (path != "계산-방법" or skip == "계산-방법"):
            out += f'<li><a href="{href(path)}">{ico(icon)}<span><b>{e(name)}</b><small>{e(sub)}</small></span></a></li>'
    return f'<ul class="quick">{out}</ul>'


def fold(icon: str, title: str, gist: str, inner: str, opened: bool = False) -> str:
    """접어 두는 긴 설명. 제목 줄에 한 줄 요약을 함께 적는다."""
    return (f'<details class="fold"{" open" if opened else ""}><summary>{ico(icon)}<span><b>{title}</b><small>{gist}</small></span></summary>'
            f'<div class="in">{inner}</div></details>')


def find_form(placeholder: str = "아파트·동 찾기", pick: bool = False) -> str:
    """아파트 찾기. 자바스크립트가 켜질 때만 보인다(app.js 가 hidden 을 푼다). pick 이면 쪽을 옮기지 않고 고르기만 한다(비교)."""
    return (f'<form class="find" role="search"{" data-pick" if pick else ""} hidden>{emo("🔍")}<input type="search" placeholder="{e(placeholder)}" '
            'aria-label="아파트 찾기" autocomplete="off"><ul hidden></ul></form>')


def tiles(items: list[tuple], cls: str = "") -> str:
    """숫자 하나가 답인 자리. (이모지, 이름, 값, 덧말[, 값 밑에 그릴 것])"""
    out = ""
    for icon, k, v, sub, *more in items:
        out += (f"<div><dt>{emo(icon) if icon else ''}{e(k)}</dt><dd>{e(v)}{more[0] if more else ''}</dd>"
                + (f'<dd class="sub">{e(sub)}</dd>' if sub else "") + "</div>")
    return f'<dl class="tiles{" " + cls if cls else ""}">{out}</dl>'


def meter(x: float) -> str:
    """0~1 의 비율을 가는 막대로. HOT 을 넘으면 색이 바뀐다(옆에 글자 표시도 함께 단다)."""
    return f'<i class="meter{" hot" if x >= HOT else ""}" style="--v:{min(1.0, x) * 100:.0f}%"></i>'


RISK = ' class="risk"'  # 전세가율이 높은 아파트의 이름과 숫자는 붉게 적는다


def risky(x: float | None) -> bool:
    return bool(x) and x >= HOT


def ratio_cell(x: float | None) -> str:
    """표 안의 전세가율: 숫자 + 가는 막대. 높으면 ⚠️."""
    if not x:
        return "–"
    warn = f'{emo("⚠️")}<span class="sr">높음 </span>' if x >= HOT else ""
    return f'{warn}<span{RISK if risky(x) else ""}>{pct(x)}</span>{meter(x)}'


def table(head_cells: list[str], rows: list[list[str]], cls: str = "", cols: list[str] | None = None) -> str:
    """칸 내용은 이미 HTML 이다(이름은 부르는 쪽에서 escape). cols 는 칸마다 붙일 class — "opt" 는 좁은 화면에서 숨긴다.

    cls 에 list 가 있으면 좁은 화면에서 줄마다 카드처럼 접힌다(이름 한 줄, 값 한 줄. style.css). 그때는 머리글이 보이지 않아
    칸마다 이름을 data-l 로 달고, 표라는 뜻이 사라지지 않게 role 을 적는다(display 를 바꾸면 브라우저가 표로 읽어 주지 않는다).
    """
    cols = cols or [""] * len(head_cells)
    as_list = "list" in cls.split()
    role = (lambda r: f' role="{r}"') if as_list else (lambda r: "")
    c = lambda i: f' class="{cols[i]}"' if cols[i] else ""

    def cell(i: int, x: str) -> str:
        if i == 0:
            return f'<th scope="row"{c(i)}{role("rowheader")}>{x}</th>'
        return f'<td{c(i)}' + (f' data-l="{e(head_cells[i])}"' if as_list else "") + f'{role("cell")}>{x}</td>'

    th = "".join(f'<th scope="col"{c(i)}{role("columnheader")}>{h}</th>' for i, h in enumerate(head_cells))
    tr = "".join(f'<tr{role("row")}>' + "".join(cell(i, x) for i, x in enumerate(r)) + "</tr>" for r in rows)
    return (f'<div class="scroll"><table class="{cls}"{role("table")}><thead{role("rowgroup")}><tr{role("row")}>{th}</tr></thead>'
            f'<tbody{role("rowgroup")}>{tr}</tbody></table></div>')


def folded(tbl: str, n: int, what: str, key: str) -> str:
    """줄이 많은 표는 앞의 FOLD 줄만 보이고 나머지는 단추를 눌러 편다. 글은 모두 HTML 에 있다(checkbox 로 펴서 자바스크립트가 필요 없다).
    key 는 한 쪽 안에서 겹치지 않는 id."""
    if n <= FOLD + 2:
        return tbl
    return (f'<input type="checkbox" id="{key}" class="more-toggle" aria-label="나머지 {n - FOLD:,}{what} 더 보기">{tbl}'
            f'<label for="{key}" class="btn more-btn">나머지 {n - FOLD:,}{what} 더 보기</label>')


def volume_bar(vol: dict) -> str:
    """최근 1년 거래가 매매·전세·월세로 어떻게 나뉘는지. 가는 띠 하나 + 건수."""
    parts = [("s1", "매매", vol["s"]), ("s2", "전세", vol["j"]), ("s3", "월세", vol["w"])]
    if not sum(n for _, _, n in parts):
        return ""
    bar = "".join(f'<i class="{c}" style="flex:{n}"></i>' for c, _, n in parts if n)
    keys = "".join(f'<span><i class="key box {c}"></i><span>{name} <b>{n:,}</b>건</span></span>' for c, name, n in parts)
    return f'<div class="volbar"><p class="legend"><span>최근 1년 거래</span>{keys}</p><div class="segbar" aria-hidden="true">{bar}</div></div>'


# ── 쪽 틀 ─────────────────────────────────────────────────────────────────

LOGO = ('<svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#257de0"/>'
        '<path d="M6 16 16 7l10 9v9a1 1 0 0 1-1 1h-6v-7h-6v7H7a1 1 0 0 1-1-1z" fill="#fff"/></svg>')


def items_ld(pairs) -> dict:
    """ItemList 스키마. (이름, 경로)를 쪽에 보이는 차례대로."""
    return {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "url": SITE + href(p)} for i, (n, p) in enumerate(pairs, 1)]}


def app_ld(name: str, path: str) -> dict:
    """계산기·찾기 도구의 스키마."""
    return {"@type": "WebApplication", "name": name, "url": SITE + href(path), "applicationCategory": "FinanceApplication", "operatingSystem": "Any",
            "inLanguage": "ko", "isAccessibleForFree": True, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"}}


def graph(title: str, desc: str, path: str, crumbs: list[tuple[str, str]], kind: str, main: dict | list | None, about: dict | None, day: dt.date) -> str:
    """검색 로봇이 읽는 스키마 한 묶음: 사이트(운영하는 곳) ← 이 쪽 ← 경로·그림·쪽의 알맹이. 쪽에 보이는 것만 적는다."""
    url = SITE + href(path)
    site = {"@type": "WebSite", "@id": SITE + "/#site", "name": NAME, "alternateName": ["매매·전세·월세 비교 사이트", "매매·전세·월세 비교 계산기"], "url": SITE + "/", "inLanguage": "ko",
            "publisher": {"@type": "Organization", "@id": SITE + "/#org", "name": NAME, "url": SITE + "/", "logo": SITE + "/apple-touch-icon.png"}}
    me = {"@type": kind, "@id": url + "#page", "url": url, "name": title.rsplit(" | ", 1)[0], "description": desc, "inLanguage": "ko",
          "isPartOf": {"@id": SITE + "/#site"}, "dateModified": day.isoformat()}
    if path in PICS:
        name, alt, _ = PICS[path]
        me["primaryImageOfPage"] = {"@type": "ImageObject", "url": f"{SITE}/img/{name}.svg", "caption": alt}
    if about:
        me["about"] = about
    if main:
        me["mainEntity"] = main
    nodes = [site, me]
    if crumbs:
        me["breadcrumb"] = {"@id": url + "#path"}
        nodes.append({"@type": "BreadcrumbList", "@id": url + "#path", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": SITE + href(p)} for i, (n, p) in enumerate(crumbs, 1)]})
    return f'<script type="application/ld+json">{js({"@context": "https://schema.org", "@graph": nodes})}</script>'


def page(title: str, desc: str, path: str, body: str, crumbs: list[tuple[str, str]] | None = None, noindex: bool = False,
         updated: dt.date | None = None, tab: str | None = None, search: bool = True, cls: str = "", kind: str = "WebPage",
         main: dict | list | None = None, about: dict | None = None, modified: dt.date | None = None, og: str = "", photo: tuple[str, str] | None = None) -> str:
    """tab 은 메뉴에서 불을 켤 자리(MENU 의 경로). 안 적으면 path. search 는 머리의 찾기 칸을 둘지. kind·main·about 은 스키마의 쪽 갈래와 알맹이.
    photo 는 공유할 때 보일 사진의 (경로, 설명). 없으면 PICS 의 그림을 쓴다.
    updated 가 없으면(404) 자기 주소(canonical)와 스키마를 적지 않는다."""
    url = SITE + href(path)
    trail = ""
    full = [(NAME, "")] + crumbs if crumbs else []
    if full:
        last = len(full) - 1
        trail = '<nav class="crumbs" aria-label="위치"><ol>' + "".join(
            f'<li><a href="{href(p)}">{e(n)}</a></li>' if i < last else f'<li aria-current="page">{e(n)}</li>' for i, (n, p) in enumerate(full)) + "</ol></nav>"
    robots = f'<meta name="robots" content="{"noindex,follow" if noindex else "index,follow,max-image-preview:large,max-snippet:-1"}">'
    here = path if tab is None else tab
    on = ' aria-current="page"'
    link = lambda p, inner: f'<a href="{href(p)}"{on if p == here else ""}{" data-count" if p == "아파트-비교" else ""}>{inner}</a>'
    top = "".join(link(p, e(TOP_NAME.get(p, name))) for p, _, _, name, _ in MENU[1:] if p not in NO_TOP)
    bottom = "".join(link(p, emo(icon) + e(short)) for p, icon, short, _, _ in MENU if p not in NO_TAB)
    foot = "".join(f'<a href="{href(p)}">{e(name)}</a>' for p, _, _, name, _ in MENU)
    sis = "".join(f'<a href="{u}/">{emo(icon)}<span><b>{e(name)}</b>{e(word)}</span></a>' for u, icon, name, word in SISTERS)
    _, alt, share = PICS.get(path) or PICS.get(og) or PICS[""]
    share, alt, tall = (*photo, 675) if photo else (share + ".png", alt, 630)
    day = f'<time datetime="{updated.isoformat()}">{updated.year}년 {updated.month}월 {updated.day}일</time> 기준이에요. ' if updated and cls != "blog" else ""
    canon = f'<link rel="canonical" href="{url}">' if updated else ""
    if updated and not path:  # 네이버 서치어드바이저 소유확인은 첫 화면만 본다. 지우면 소유확인이 풀린다
        canon += '<meta name="naver-site-verification" content="8711447ee3b310f5892a13c9e71a96d5744a6a9e">'
        canon += '<meta name="msvalidate.01" content="B13EE73930773CAF8A1185B6B91E3B72">'  # 빙 웹마스터 도구
    if here == blog.PATH:
        canon += f'<link rel="alternate" type="application/rss+xml" title="{NAME} 집 구하는 법" href="/rss.xml">'
    ld = graph(title, desc, path, full, kind, main, about, modified or updated) if updated else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">{canon}{robots}
<meta property="og:type" content="{"article" if cls == "blog" else "website"}"><meta property="og:site_name" content="{NAME}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:locale" content="ko_KR"><meta property="og:image" content="{SITE}/{share}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="{tall}"><meta property="og:image:alt" content="{e(alt)}"><meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="{"#0f1f3d" if cls == "home" else "#ffffff"}" media="(prefers-color-scheme: light)"><meta name="theme-color" content="{"#0e1a31" if cls == "home" else "#141b26"}" media="(prefers-color-scheme: dark)"><link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin><link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="{FONT}" media="print" onload="this.media='all'"><noscript><link rel="stylesheet" href="{FONT}"></noscript>
<script type="module" src="/app.js"></script><script type="module" src="/visit.js"></script>{ld}</head>
<body{' class="' + cls + '"' if cls else ""}><a class="skip" href="#main">본문 바로 가기</a><header class="top"><div class="in"><a class="logo" href="/">{LOGO}{NAME}</a><nav class="menu" aria-label="주요 메뉴">{top}</nav>{find_form() if search else ""}</div></header>
<main id="main">{trail}{body}</main>
<footer><div class="in"><p class="gos"><button type="button" class="act share" hidden>이 페이지 공유하기</button></p><nav class="sis" aria-label="함께 보면 좋은 사이트">{sis}</nav>
<p>실거래가는 국토교통부 실거래가 공개시스템 자료예요. {day}계약은 30일 안에 신고하면 되기 때문에 최근 한 달 치는 아직 덜 들어와 있어요.</p>
<p>이 사이트의 계산은 적어 둔 가정으로 비용을 견줘 본 것이에요. 집을 사거나 빌리라는 권유가 아니에요. 세금과 대출 조건은 사람마다 다르니 계약하기 전에 꼭 확인하세요.</p>
<nav aria-label="사이트 안내">{foot}</nav></div></footer>
<nav class="tabbar" aria-label="아래 메뉴">{bottom}</nav></body></html>
"""


# ── 그림 ──────────────────────────────────────────────────────────────────
# 선은 2px, 끝점은 지름 8px 에 바탕색 테 2px, 눈금선은 가는 실선. 색은 style.css 의 --series-N 이 정한다
# (매매 1, 전세 2, 월세 3 — 어느 쪽에서나 같은 색). 글자는 계열색을 입지 않는다. 값은 "표로 보기"에도 있다.
# 그림은 너비 640 으로 그려 화면에 맞춰 줄어든다. 휴대전화에서는 절반쯤이 되므로 style.css 가 눈금 글자를 키운다 —
# 왼쪽·아래 여백(L, B)은 그 큰 글자가 들어갈 만큼 잡았다.

def ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    """lo~hi 를 덮는 깔끔한 눈금."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    first = math.floor(lo / step) * step
    out, v = [], first
    while v < hi + step * 0.999:
        out.append(v)
        v += step
    return out


def month_label(m: str) -> str:
    return f"{m[2:4]}.{m[5:]}"


def line_chart(trend: list[tuple[str, int | None, int | None]], area: int) -> str:
    """매매·전세 월별 중앙값. 거래가 없는 달은 비우고, 석 달 넘게 비면 선을 잇지 않는다."""
    series = [("매매", "s1", [t[1] for t in trend]), ("전세", "s2", [t[2] for t in trend])]
    series = [s for s in series if any(v is not None for v in s[2])]
    vals = [v for _, _, vs in series for v in vs if v is not None]
    if len(vals) < 2:
        return ""
    W, H, L, R, T, B = 640, 240, 56, 78, 12, 32
    tk = ticks(min(vals), max(vals))
    lo, hi = tk[0], tk[-1]
    x = lambda i: L + i * (W - L - R) / (len(trend) - 1)
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="전용 {area}㎡ 매매·전세 월별 실거래 중앙값">']
    for v in tk:
        out.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text class="tick" x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{eok(v)}</text>')
    marks = month_marks([t[0] for t in trend])
    for i, (m, _, _) in enumerate(trend):
        if i in marks:
            anchor = "start" if i == 0 else "end" if i == len(trend) - 1 else "middle"
            out.append(f'<text class="tick" x="{x(i):.1f}" y="{H - 10}" text-anchor="{anchor}">{month_label(m)}</text>')
    ends = []
    for name, cls, vs in series:
        pts = [(i, v) for i, v in enumerate(vs) if v is not None]
        runs, run = [], [pts[0]]
        for a, b in zip(pts, pts[1:]):
            if b[0] - a[0] > 3:
                runs.append(run)
                run = []
            run.append(b)
        runs.append(run)
        for run in runs:
            if len(run) > 1:
                out.append(f'<polyline class="line {cls}" points="' + " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in run) + '"/>')
            elif run[0] != pts[-1]:
                out.append(f'<circle class="dot {cls}" cx="{x(run[0][0]):.1f}" cy="{y(run[0][1]):.1f}" r="4"/>')
        i, v = pts[-1]
        out.append(f'<circle class="dot {cls}" cx="{x(i):.1f}" cy="{y(v):.1f}" r="4"/>')
        ends.append((x(i), y(v), f"{name} {eok(v)}"))
    if len(ends) == 1 or abs(ends[0][1] - ends[1][1]) >= 14:  # 끝 이름표가 겹치면 적지 않는다(범례와 표가 있다)
        out += [f'<text class="end" x="{ex + 8:.1f}" y="{ey + 4:.1f}">{e(label)}</text>' for ex, ey, label in ends]
    out.append("</svg>")
    legend = '<p class="legend">' + "".join(f'<span><i class="key {cls}"></i>{name}</span>' for name, cls, _ in series) + "</p>"
    rows = [[month_label(m), money(s) if s else "–", money(j) if j else "–"] for m, s, j in trend if s or j]
    data = {"g": [W, H, L, R, T, B], "m": [month_label(t[0]) for t in trend], "s": [[n, c, vs] for n, c, vs in series]}
    return (f'<figure class="chart" data-line=\'{attr(data)}\'>{legend}{"".join(out)}'
            f'<details><summary>표로 보기</summary>{table(["달", "매매", "전세"], rows[::-1], "num")}</details></figure>')


def column_chart(months: list[str], vals: list[int], label: str) -> str:
    """달마다 거래량. 한 계열이라 범례가 없다. 마지막 달은 아직 신고가 덜 들어와 흐리게 둔다."""
    if not any(vals):
        return ""
    W, H, L, R, T, B = 640, 200, 56, 8, 12, 32
    tk = ticks(0, max(vals))
    hi = tk[-1]
    step = (W - L - R) / len(vals)
    w = min(18, step * 0.72)
    y = lambda v: T + (hi - v) / hi * (H - T - B)
    base = H - B
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(label)}">']
    for v in tk:
        out.append(f'<line class="{"axis" if v == 0 else "grid"}" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text class="tick" x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{int(v):,}</text>')
    marks = month_marks(months)
    for i, (m, v) in enumerate(zip(months, vals)):
        cx = L + step * i + step / 2
        if i in marks:
            out.append(f'<text class="tick" x="{cx:.1f}" y="{H - 10}" text-anchor="middle">{month_label(m)}</text>')
        # 값 읽기는 막대보다 넓은 자리(그 달의 칸 전체)에서 받는다. 가는 막대를 손가락으로 맞히기 어렵다.
        tip = f"{month_label(m)} · {v:,}건"
        out.append(f'<rect class="hit" data-tip="{tip}" x="{L + step * i:.1f}" y="{T}" width="{step:.1f}" height="{base - T}"/>')
        if v <= 0:
            continue
        x0, top = cx - w / 2, y(v)
        r = min(4, w / 2, base - top)
        last = " soon" if i == len(months) - 1 else ""
        out.append(f'<path class="bar s1{last}" data-tip="{tip}" d="M{x0:.1f},{base} V{top + r:.1f} Q{x0:.1f},{top:.1f} {x0 + r:.1f},{top:.1f} H{x0 + w - r:.1f} Q{x0 + w:.1f},{top:.1f} {x0 + w:.1f},{top + r:.1f} V{base} Z"/>')
    out.append("</svg>")
    rows = [[month_label(m), f"{v:,}"] for m, v in zip(months, vals)]
    return (f'<figure class="chart">{"".join(out)}<figcaption>마지막 달은 신고가 아직 덜 들어왔어요.</figcaption>'
            f'<details><summary>표로 보기</summary>{table(["달", "거래(건)"], rows[::-1], "num")}</details></figure>')


def shade(i: int, k: int) -> int:
    """무리 i(0~k)를 다섯 단계 색(1~5)에 고르게 편다. 무리가 하나뿐이면 가운데 색."""
    return 1 + round(i * 4 / k) if k else 3


def tile_map(sido: str, gus: dict[str, dict], value, show, title: str, deeper: str, whole: bool = False) -> str:
    """시·도 약도. 값이 클수록 짙은 한 가지 색. 값은 칸 안에 글자로도 적는다(색만으로 읽히지 않게). 표는 따로 있다.

    색은 구를 같은 수씩 다섯 무리로 나눠 칠한다 — 몇 군데 비싼 구 때문에 나머지가 모두 같은 색이 되지 않게.
    무리의 아래끝은 범례에 적는다. whole 이면 전국 약도다(gus 는 시·도 → 값).
    """
    grid = KOREA if whole else GRID.get(sido, {})
    link = href if whole else lambda g: href(gu_path(sido, g))
    got = {g: value(a) for g, a in gus.items() if g in grid and value(a)}
    if not got:
        return ""
    vs = sorted(got.values())
    n = min(5, len(set(vs)))
    cuts = sorted({vs[len(vs) * i // n] for i in range(1, n)})
    k = len(cuts)
    cells = ""
    for g, (r, c) in grid.items():
        at = f'style="grid-area:{r}/{c}"'
        if g in got:
            b = shade(sum(got[g] >= x for x in cuts), k)
            cells += f'<a class="b{b}" {at} href="{link(g)}"><b>{e(short_gu(g))}</b><span>{show(got[g])}</span></a>'
        elif g in gus:
            cells += f'<a class="b0" {at} href="{link(g)}"><b>{e(short_gu(g))}</b><span>–</span></a>'
        else:
            cells += f'<span class="b0" {at}><b>{e(short_gu(g))}</b></span>'
    for name, r, c, n in HOLES.get(sido, ()):
        cells += f'<span class="hole" style="grid-area:{r}/{c}/auto/span {n}">{name}</span>'
    cols = max(c for _, c in grid.values())
    scale = "".join(f'<span><i class="b{shade(i, k)}"></i>{show(b)}부터</span>' for i, b in enumerate([vs[0]] + cuts))
    return (f'<figure class="map"><figcaption>{title}</figcaption><div class="tilemap c{cols}">{cells}</div>'
            f'<p class="scale"><span class="day">{deeper}</span><span class="night">{deeper.replace('짙을수록', '밝을수록')}</span>{scale}</p></figure>')


def locator(sido: str, gu: str) -> str:
    """시·도 약도에서 이 구가 어디쯤인지. 꾸밈 그림이다."""
    grid = GRID.get(sido, {})
    if gu not in grid:
        return ""
    rows, cols = max(r for r, _ in grid.values()), max(c for _, c in grid.values())
    S, G, on = (14 if rows <= 6 else 8), (3 if rows <= 6 else 2), ' class="on"'
    cells = "".join(f'<rect x="{(c - 1) * (S + G)}" y="{(r - 1) * (S + G)}" width="{S}" height="{S}" rx="3"{on if name == gu else ""}/>'
                    for name, (r, c) in grid.items())
    w, h = cols * (S + G) - G, rows * (S + G) - G
    return f'<svg class="locator" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{sido}에서 {e(gu)}의 자리">{cells}</svg>'


# ── 비용 견주기(미리 적어 두는 결과. app.js 의 view() 와 같은 모양이다) ─────

def monthly_text(total: float, years: float) -> str:
    m = total / (years * 12)
    return f"한 달 {won(m)}꼴" if m >= 0 else f"한 달 {won(-m)}씩 버는 셈"


def insight(icon: str, label: str, value: str, sub: str) -> str:
    """알아 둘 것 한 가지(머리 그림 + 작은 이름 + 굵은 한마디 + 풀이). 글은 이미 HTML 이다."""
    return f"<li>{ico(icon)}<div><small>{label}</small><b>{value}</b><p>{sub}</p></div></li>"


def result_html(p: dict, sc: dict, jeonse: float | None = None, wolse: tuple[float, float] | None = None, assume: str = "") -> str:
    """결론 한 줄 → 방식별 순위 → 알아 둘 숫자. 손님이 숫자를 바꾸면 app.js 의 view() 가 같은 모양으로 다시 그린다."""
    years, growth, costs, order, best = sc["inputs"]["years"], sc["inputs"]["growth"], sc["costs"], sc["ranking"], sc["best"]
    if not order:
        return ""
    if len(order) > 1:
        gaps = ", ".join(f"{LABEL[k]}보다 {won(costs[k]['total'] - costs[best]['total'])}" for k in order[1:])
        out = (f'<div class="verdict">{ico("🏆")}<div><strong>{years:g}년 산다면 <mark class="{CLS[best]}">{LABEL[best]}</mark>가 가장 덜 들어요</strong>'
               f"<p>{gaps} 덜 들어요.</p></div></div>")
    else:
        c = costs[best]["total"]
        out = (f'<div class="verdict">{ico(EMO[best])}<div><strong>{LABEL[best]}로 {years:g}년 살면 '
               f'{won(-c) + " 이익이에요" if c < 0 else won(c) + " 들어요"}</strong><p>{monthly_text(c, years)}이에요.</p></div></div>')

    top = max([costs[k]["total"] for k in order] + [1])
    rows = ""
    for i, k in enumerate(order):
        c = costs[k]
        loan = (f"대출 {won(c['loan'])}" if c["loan"] else "대출 없이") + (" · 한도 넘음" if k == "buy" and sc.get("short") else "")
        amount = f"{won(-c['total'])} 이익" if c["total"] < 0 else won(c["total"])
        li = '<li class="best"><span class="badge">가장 덜 들어요</span>' if i == 0 and len(order) > 1 else "<li>"
        rows += (f'{li}{ico(EMO[k], CLS[k])}<b>{LABEL[k]}</b><strong>{amount}</strong>'
                 f'<i class="bar {CLS[k]}" style="width:{max(0, c["total"]) / top * 100:.1f}%"></i>'
                 f'<p><span>{loan}</span><span>{monthly_text(c["total"], years)}</span></p></li>')
    out += f'<ol class="ranks">{rows}</ol>'

    facts = []
    for k in ("jeonse", "wolse"):
        g = sc["breakEven"].get(k)
        if g is None:
            continue
        if g > 0.0005:
            facts.append(("📈", f"매매가 {LABEL[k]}보다 덜 들려면", f"해마다 +{pct(g, 1)}",
                          f"집값이 이보다 더 올라야 해요({years:g}년 동안 +{pct((1 + g) ** years - 1, 1)})."))
        elif g < -0.0005:
            facts.append(("📉", f"매매가 {LABEL[k]}보다 덜 드는 집값", f"해마다 −{pct(-g, 1)}까지", "이만큼 떨어져도 매매가 덜 들어요."))
        else:
            facts.append(("⚖️", f"매매와 {LABEL[k]}", "비용이 거의 같아요", "집값이 그대로일 때예요."))
    th = sc["threshold"].get("jeonse")
    if th is not None and 0.001 < th < 0.2:
        when = "집값이 그대로여도" if growth == 0 else "집값이 가정대로 움직일 때"
        facts.append(("🎯", "대출 금리가 이보다 낮으면", pct(th, 1), f"{when} 매매가 전세보다 덜 들어요."))
    if jeonse and wolse and jeonse > wolse[0]:
        conv = cost.conversion_rate(jeonse, wolse[0], wolse[1])
        lease = p["rates"]["jeonse"]
        if conv:
            facts.append(("🔄", "전월세전환율", pct(conv, 1),
                          f"전세대출 금리({pct(lease, 2)})보다 {'높아 전세가' if conv > lease else '낮아 월세가'} 유리한 편이에요."))
    if sc.get("short"):
        facts.append(("🏦", f"대출 한도({p['mortgage']['basis']})", won(sc["limit"]), f"내 돈이 {won(sc['short'])} 더 있어야 살 수 있어요."))
    if "buy" in costs and costs["buy"]["loan"] > 0:
        pay = cost.monthly_payment(costs["buy"]["loan"], p["rates"]["mortgage"])
        facts.append(("🗓️", "30년 동안 나눠 갚으면", f"한 달 {won(pay)}", "매매 대출의 원금과 이자예요."))
        facts.append(("🌡️", "대출 금리가 1%p 오르면", f"+{won(costs['buy']['loan'] * 0.01 * years)}", f"{years:g}년 동안 매매 비용이 이만큼 늘어요."))
    if facts:
        out += tiles(facts, "facts")
    return out + assume


# ── 단지 ──────────────────────────────────────────────────────────────────

def stat_note(s: dict | None) -> str:
    return f"최근 {s['months']}개월 {s['n']:,}건" if s else ""


def last_note(s: dict) -> str:
    return f"{stat_note(s)} · 마지막 계약 {ymd(s['last'])}"


def when(s: dict | None) -> list | None:
    """계산기가 값 아래에 적는 것: 시세를 낸 기간(달), 거래 수, 마지막 계약일."""
    return [s["months"], s["n"], ymd(s["last"])] if s else None


def equity_for(t: dict) -> tuple[float, str]:
    """글로 적어 둘 계산의 자기자금. 전세가 있으면 전세보증금만큼, 없으면 매매가의 절반."""
    if t["jeonse"]:
        return t["jeonse"]["v"], "전세보증금만큼"
    if t["sale"]:
        return round(t["sale"]["v"] / 2, -7), "매매가의 절반쯤"
    return t["wolse"]["deposit"], "월세 보증금만큼"


def scenario_for(p: dict, t: dict) -> dict:
    equity, _ = equity_for(t)
    return cost.scenario(p, t["sale"] and t["sale"]["v"], t["exact"], t["jeonse"] and t["jeonse"]["v"],
                         (t["wolse"]["deposit"], t["wolse"]["monthly"]) if t["wolse"] else None, equity)


def growth_text(g: float) -> str:
    return "집값 변동 없음" if g == 0 else f"집값 해마다 {g * 100:+.1f}%"


def assume_html(p: dict, sc: dict, first: str, equity: float, how: str) -> str:
    """미리 적어 둔 결과가 어떤 가정인지. 알약 글자 + 한 줄."""
    r, costs = p["rates"], sc["costs"]
    bits = [("", first), ("", f"내 돈 {won(equity)}({how})")]
    if "buy" in costs:
        bits += [("", growth_text(sc["inputs"]["growth"])), ("", f"주택담보대출 {pct(r['mortgage'], 2)}")]
    bits += [("", f"전세·보증금 대출 {pct(r['jeonse'], 2)}"), ("", f"예금 {pct(r['depositNet'], 2)}(세금 뗀 뒤)")]
    into = (["취득세", "재산세"] if "buy" in costs else []) + ["중개보수"] + (["전세보증금 반환보증 보증료"] if "jeonse" in costs else [])
    return (f'<div class="assume"><p class="dim">이렇게 가정했어요</p>{chips(bits)}'
            f'<p class="dim">금리는 {e(r["source"])}, {e(r["month"])} 기준이에요. {"·".join(into)}를 넣었{"고 양도소득세는 뺐어요" if "buy" in costs else "어요"}. '
            f'<a href="{href("계산-방법")}">계산 방법 보기</a></p></div>')


def deal_tabs(st: dict) -> str:
    """최근 실거래. 매매·전세·월세를 단추로 바꿔 본다(자바스크립트 없이 radio 로 바뀐다. 글은 모두 HTML 에 있다)."""
    def tag(*on: tuple[bool, str]) -> str:
        return "".join(f' <i class="tag">{t}</i>' for ok, t in on if ok)
    tabs, panes = "", ""
    for k, name, heads in (("s", "매매", ["계약일", "전용", "층", "금액"]), ("j", "전세", ["계약일", "전용", "층", "보증금"]),
                           ("w", "월세", ["계약일", "전용", "층", "보증금 / 월세"])):
        got = st["recent"][k]
        if not got:
            continue
        rows = []
        for d in got:
            floor = f"{d.floor}층" if d.floor is not None else "–"
            if k == "s":
                val = money(d.price) + tag((d.cancelled, "해제"), (d.direct, "직거래"))
            elif k == "j":
                val = money(d.deposit) + tag((d.renewal, "갱신"))
            else:
                val = f"{money(d.deposit)} / {money(d.monthly)}" + tag((d.renewal, "갱신"))
            rows.append([ymd(d.day), f"{d.area:g}㎡", floor, val + (f' <i class="tag">{d.units}건</i>' if d.units > 1 else "")])
        key = {"s": "buy", "j": "jeonse", "w": "wolse"}[k]
        tabs += f'<input type="radio" name="deals" id="deals-{k}"{"" if panes else " checked"}><label for="deals-{k}">{emo(EMO[key])}{name}</label>'
        panes += f'<div class="pane">{table(heads, rows, "num")}</div>'
    return f'<div class="tabs">{tabs}{panes}</div>' if panes else ""


def type_rows(c: dict) -> str:
    rows = []
    for t in c["types"]:
        s, j, w = t["sale"], t["jeonse"], t["wolse"]
        cell = lambda x, text: f"{text}<small>{x['months']}개월 {x['n']}건</small>" if x else "–"
        rows.append([f"{t['area']}㎡", cell(s, s and money(s["v"])), cell(j, j and money(j["v"])), ratio_cell(t["ratio"]),
                     cell(w, w and f"{money(w['deposit'])} / 월 {money(w['monthly'])}"), pct(t["conv"], 1) if t["conv"] else "–"])
    return ('<p class="dim">작은 글씨는 시세를 낸 기간과 거래 건수예요.</p>'
            + table(["전용", "매매", "전세", "전세가율", "월세(보증금 / 월세)", "전월세전환율"], rows, "num types", ["", "", "", "", "opt", "opt"]))


def name_key(name: str) -> str:
    """이름 끝의 "아파트"는 있으나 없으나 같은 이름이다(신명아파트 = 신명). search.js 의 nameKey 와 같다."""
    return re.sub(r"(.)(아파트|apt)$", r"\1", re.sub(r"\s+", "", name).lower())


def near_card(c: dict, st: dict, near: dict[int, list[tuple[dict, dict]]]) -> str:
    """같은 평수의 주변 아파트. 면적마다 단추 하나(radio 라 자바스크립트가 없어도 바뀐다). near: 면적 → (단지, 면적별 시세)."""
    main = st["main"]
    if not main or not near:
        return ""
    vol = {t["area"]: sum(t["vol"].values()) for t in st["types"]}
    areas = sorted(sorted(near, key=lambda a: (a != main["area"], -vol[a]))[:NEAR_TABS])
    first = main["area"] if main["area"] in areas else areas[0]
    tabs = panes = ""
    for a in areas:
        rows = []
        for n, t in near[a]:
            s, j, w = t["sale"], t["jeonse"], t["wolse"]
            bits = [n["dong"], f"전용 {t['area']}㎡"] + ([f"{n['build_year']}년"] if n.get("build_year") else [])
            rows.append([f'<a href="{href(apt_path(n["apt_seq"]))}"{RISK if risky(t["ratio"]) else ""}>{e(n["name"])}</a><small>{e(" · ".join(bits))}</small>',
                         eok(s["v"]) if s else "–", eok(j["v"]) if j else "–", f"{eok(w['deposit'])} / {eok(w['monthly'])}" if w else "–"])
        tabs += f'<input type="radio" name="near" id="near-{a}"{" checked" if a == first else ""}><label for="near-{a}">전용 {a}㎡</label>'
        panes += f'<div class="pane">{table(["아파트", "매매", "전세", "보증금 / 월세"], rows, "num names list")}</div>'
    seqs = ",".join([c["apt_seq"]] + [n["apt_seq"] for n, _ in near[first][:3]])
    return card(h2("🏘️", "같은 평수의 주변 아파트") + f'<p class="dim">{e(c["dong"])}부터, 모자라면 {e(c["gu"])} 안에서 거래가 많은 곳을 골랐어요. <span class="risk">붉은 이름</span>은 전세가율이 80%를 넘는 곳이에요.</p>'
                f'<div class="tabs">{tabs}{panes}</div><p class="more gos"><a class="btn go" href="{href("아파트-비교")}#a={seqs}">나란히 비교하기</a>'
                f'<a class="btn" href="{href(dong_path(c["sido"], c["gu"], c["dong"]))}">{e(c["dong"])} 아파트 모두 보기</a></p>', sid="near")


def apt_page(c: dict, st: dict, p: dict, near: dict[int, list[tuple[dict, dict]]], dup: bool, updated: dt.date, same: list[tuple[dict, dict]] = ()) -> str:
    """same: 이름이 같은 다른 아파트(지역은 어디든)."""
    sido, gu, dong, name = c["sido"], c["gu"], c["dong"], c["name"]
    full = full_name(name)
    p = local(p, sido)
    t = st["main"]
    where = f"{sido} {gu} {dong}" + (f" {c['jibun']}" if c.get("jibun") else "")
    vol = st["vol"]
    pills = [("📍", where)] + ([("🏗️", f"{c['build_year']}년 준공")] if c.get("build_year") else [])
    q = quote(f"{sido} {gu} {dong} {full}")
    acts = (f'<div class="acts" data-seq="{e(c["apt_seq"])}" data-name="{e(name)}" data-where="{e(f"{gu} {dong}")}">'
            f'<button type="button" class="act heart" data-heart="{e(c["apt_seq"])}" aria-pressed="false" hidden>관심 아파트</button>'
            f'<button type="button" class="act share" hidden>공유</button>'
            f'<a class="act" href="https://map.kakao.com/link/search/{q}" target="_blank" rel="noopener nofollow">{emo("🗺️")}카카오맵</a>'
            f'<a class="act" href="https://map.naver.com/p/search/{q}" target="_blank" rel="noopener nofollow">{emo("🗺️")}네이버지도</a>'
            f'<a class="act tmap" href="tmap://search?name={q}" rel="nofollow" hidden>{emo("🗺️")}티맵</a></div>')
    twin = (f'<p class="twin"><a href="#same">이름이 같은 아파트가 {len(same)}곳 더 있어요. 찾는 곳이 맞는지 확인하세요</a></p>') if same else ""
    top, desc_bits, body = head(full, "실거래가·시세 - 매매·전세·월세", pills, icon="🏢") + twin + acts + volume_bar(vol), [], ""
    if t:
        s, j, w = t["sale"], t["jeonse"], t["wolse"]
        items = []
        if s:
            items.append(("🏠", "매매", won(s["v"]), last_note(s)))
            desc_bits.append(f"매매 {won(s['v'])}")
        if j:
            items.append(("🔑", "전세", won(j["v"]), last_note(j)))
            desc_bits.append(f"전세 {won(j['v'])}")
        if w:
            items.append(("📅", "월세", f"월 {won(w['monthly'])}", f"보증금 {won(w['deposit'])}" + (" 기준" if w["moved"] else "") + f" · {last_note(w)}"))
            desc_bits.append(f"월세 보증금 {money(w['deposit'])}에 월 {won(w['monthly'])}")
        if t["ratio"]:
            items.append(("⚖️", "전세가율", pct(t["ratio"]), "전세 ÷ 매매" + (" · 높은 편이에요" if t["ratio"] >= HOT else ""), meter(t["ratio"])))
            desc_bits.append(f"전세가율 {pct(t['ratio'])}")
        if t["conv"]:
            items.append(("🔄", "전월세전환율", pct(t["conv"], 1), "보증금을 월세로 바꾸는 비율"))
        inner = h2("📊", f"전용 {t['area']}㎡ 시세") + f'<p class="dim">{day_ko(updated)}에 확인한 {e(f"{sido} {gu} {dong}")} {e(full)}의 최근 실거래 중앙값이에요.</p>' + tiles(items)
        if st["jeonse_rare"]:
            inner += note("최근 1년 사이 새로 맺은 전세 계약이 3건이 안 돼요. 이 단지에서 전세는 구하기 어려울 수 있어요.")
        body += card(inner, sid="price")
        if s or j or w:
            sc = scenario_for(p, t)
            equity, how = equity_for(t)
            data = {"name": name, "types": [[x["area"], x["exact"], x["sale"] and x["sale"]["v"], x["jeonse"] and x["jeonse"]["v"],
                                             x["wolse"] and x["wolse"]["deposit"], x["wolse"] and x["wolse"]["monthly"],
                                             [when(x["sale"]), when(x["jeonse"]), when(x["wolse"])]] for x in st["types"]], "day": day_ko(updated),
                    "main": t["area"], **({} if sido in METRO else {"rest": 1})}
            shown = result_html(p, sc, j and j["v"], (w["deposit"], w["monthly"]) if w else None,
                                assume_html(p, sc, f"전용 {t['area']}㎡", equity, how))
            body += card(h2("🧮", "살 때·빌릴 때 얼마나 들까") + f'<div id="calc" data-apt=\'{attr(data)}\'><div class="controls"></div><div class="result">{shown}</div></div>', "calc", "cost")
        chart = line_chart(st["trend"], t["area"])
        if chart:
            body += card(h2("📈", f"전용 {t['area']}㎡ 실거래가 흐름") + chart, sid="trend")
    if len(st["types"]) > 1:
        body += card(h2("📐", "면적별 시세") + type_rows(st), sid="sizes")
    if not t:
        body += note("최근 1년 사이 시세를 낼 수 있는 거래가 없어요(직거래, 해제된 계약, 갱신 계약은 시세에서 빼요). 아래 거래 내역을 참고하세요.")
    body += card(h2("📝", f"{e(full)} 최근 실거래") + (deal_tabs(st) or '<p class="dim">최근 2년 사이 신고된 거래가 없어요.</p>'), sid="recent")
    if t and risky(t["ratio"]):
        over = t["ratio"] > OVER
        warn = ("90%를 넘어 전세보증금 반환보증과 그 보증을 끼는 저금리 전세대출이 막힐 수 있어요." if over else "집에 걸린 빚까지 더해 90%를 넘으면 전세보증금 반환보증에 들 수 없어요.")
        alert = (f'<div class="alert" role="note">{ico("🚨")}<div><b>전용 {t["area"]}㎡ 전세가율이 {pct(t["ratio"])}예요</b><p>{warn} 전세로 들어간다면 계약 전에 꼭 확인하세요. '
                 f'<a href="{href(HIGH)}">전세가율 80% 이상 아파트 보기</a></p></div></div>')
        body = alert + body
    body += near_card(c, st, near)
    if same:
        # 가까운 곳부터(같은 구 → 같은 시·도 → 나머지), 그 안에서는 거래가 많은 차례
        order = sorted(same, key=lambda x: ((x[0]["sido"], x[0]["gu"]) != (sido, gu), x[0]["sido"] != sido, -sum(x[1]["vol"].values())))
        li = ""
        for n, ns in order[:SAME]:
            m = ns["main"]
            price = f"<small>{m['area']}㎡ · {eok(m['sale']['v'])}</small>" if m and m["sale"] else ""
            spot = f"{n['sido']} {n['gu']} {n['dong']}" + (f" {n['jibun']}" if (n["sido"], n["gu"], n["dong"]) == (sido, gu, dong) and n.get("jibun") else "")
            li += f'<li><a href="{href(apt_path(n["apt_seq"]))}"><span><b>{e(n["name"])}</b><br><span class="dim">{e(spot)}</span></span>{price}</a></li>'
        more = f'<p class="dim">{len(same) - SAME}곳이 더 있어요. 위의 찾기 칸에 동네와 이름을 함께 넣으면 나와요.</p>' if len(same) > SAME else ""
        body += card(h2("📍", "이름이 같은 다른 아파트") + f'<ul class="links">{li}</ul>{more}', sid="same")
    jump = "".join(f'<a href="#{i}">{label}</a>' for i, label in (("price", "시세"), ("cost", "비용 비교"), ("trend", "가격 흐름"), ("sizes", "면적별"),
                                                              ("recent", "실거래"), ("near", "주변 아파트"), ("same", "같은 이름")) if f' id="{i}"' in body)
    body = f'{top}<nav class="jump" aria-label="이 쪽의 차례">{jump}</nav>{body}' + quick("계산-방법")

    total = vol["s"] + vol["j"] + vol["w"]
    title = f"{full} 실거래가·시세 ({gu_title(sido, gu)} {dong}{' ' + c['jibun'] if dup and c.get('jibun') else ''}) 매매·전세·월세 부동산 | {NAME}"
    built = f", {c['build_year']}년 준공" if c.get("build_year") else ""
    if t and desc_bits:
        desc = f"{updated.month}월 {updated.day}일 확인한 {gu_title(sido, gu)} {dong} {full}{built} 시세: 전용 {t['area']}㎡ {', '.join(desc_bits)}. "
        desc += "최근 부동산 실거래가와 같은 평수 주변 아파트, 매매·전세·월세 가운데 무엇이 덜 드는지 확인하세요."
    else:
        desc = f"{gu_title(sido, gu)} {dong} {full}{built} 매매·전세·월세 부동산 실거래가와 최근 거래 내역."
    crumbs = [(sido, sido), (gu, gu_path(sido, gu)), (dong, dong_path(sido, gu, dong)), (full, apt_path(c["apt_seq"]))]
    about = {"@type": "ApartmentComplex", "name": full, **({"alternateName": name} if full != name else {}), "url": SITE + href(apt_path(c["apt_seq"])), "address": {
        "@type": "PostalAddress", "addressCountry": "KR", "addressRegion": sido, "addressLocality": gu, "streetAddress": f"{dong} {c.get('jibun') or ''}".strip()}}
    return page(title, desc, apt_path(c["apt_seq"]), body, crumbs, noindex=total < INDEX_MIN, updated=updated, tab=SIDO, cls="apt",
                about=about, modified=st["last"], og=SIDO)


# ── 지역 ──────────────────────────────────────────────────────────────────

def apt_table(items: list[tuple[dict, dict]], with_dong: bool = False, ranked: bool = False) -> str:
    """단지마다 대표 면적 한 줄. 이름 밑에 동(구 쪽에서만)·준공 연도·면적을 적는다. ranked 면 순위를 단다(셋째까지는 메달).
    훑어보는 표라 값은 짧게 적는다(20.8억). 정확한 값은 단지 쪽에 있다."""
    rows = []
    for i, (c, st) in enumerate(items):
        t = st["main"]
        s, j, w = (t["sale"], t["jeonse"], t["wolse"]) if t else (None, None, None)
        bits = ([c["dong"]] if with_dong else []) + ([f"{c['build_year']}년"] if c.get("build_year") else []) + ([f"전용 {t['area']}㎡"] if t else [])
        rank = f'<span class="rank" aria-hidden="true">{("🥇", "🥈", "🥉")[i] if i < 3 else i + 1}</span>' if ranked else ""
        red = RISK if t and risky(t["ratio"]) else ""
        name = (f'<div class="nm">{rank}<div><a href="{href(apt_path(c["apt_seq"]))}"{red}>{e(c["name"])}</a>'
                f'<small>{e(" · ".join(bits))}</small></div></div>')
        rows.append([name, eok(s["v"]) if s else "–", eok(j["v"]) if j else "–", ratio_cell(t["ratio"] if t else None),
                     f"{eok(w['deposit'])} / {eok(w['monthly'])}" if w else "–", f"{sum(st['vol'].values()):,}건"])
    tbl = table(["아파트", "매매", "전세", "전세가율", "보증금 / 월세", "1년 거래"], rows, "num names list" + (" ranked" if ranked else ""),
                ["", "", "", "", "opt", "opt"])
    return folded(tbl, len(rows), "곳", "more-apts")


def area_tiles(a: dict) -> str:
    """값 네 칸(84㎡ 매매·전세, 59㎡ 매매·전세) + 비율 두 칸(전세가율, 전월세전환율)."""
    def level(key: str, size: int, icon: str, name: str):
        lv = a[key][size]
        return (icon, f"{size}㎡ {name}", won(lv["v"]), f"{PYEONG[size]} · {stat_note(lv)}") if lv else None
    prices = [x for x in (level("level", 84, "🏠", "매매"), level("level_j", 84, "🔑", "전세"),
                          level("level", 59, "🏠", "매매"), level("level_j", 59, "🔑", "전세")) if x]
    ratios = []
    if a["ratio"]:
        ratios.append(("⚖️", "전세가율", pct(a["ratio"]), "아파트·면적별 전세 ÷ 매매의 중앙값", meter(a["ratio"])))
    if a["conv"]:
        ratios.append(("🔄", "전월세전환율", pct(a["conv"], 1), "보증금을 월세로 바꾸는 비율"))
    if not prices and not ratios:
        return ""
    odd = [name for key, name in (("level", "매매"), ("level_j", "전세")) if a[key][59] and a[key][84] and a[key][59]["v"] > a[key][84]["v"]]
    why = note(f"59㎡ {'·'.join(odd)} 값이 84㎡보다 높게 나온 것은 최근에 거래된 59㎡ 집들이 더 비싼 아파트에 몰려 있어서예요. "
               "같은 아파트 안에서는 84㎡가 더 비싸요.") if odd else ""
    return card(h2("📊", "지금 시세") + '<p class="dim">전용면적별 최근 실거래의 중앙값이에요.</p>'
                + (tiles(prices, "four") if prices else "") + (tiles(ratios, "two") if ratios else "") + why)


def siblings(icon: str, title: str, names: list[str], path_of, current: str) -> str:
    """같은 구의 다른 동, 서울의 다른 구. 손님도 검색 로봇도 옆 쪽으로 건너갈 수 있게."""
    li = "".join(f'<a href="{href(path_of(n))}">{e(n)}</a>' for n in names if n != current)
    return card(h2(icon, e(title)) + f'<p class="chips go">{li}</p>') if li else ""


def facts(a: dict, conv: bool = False) -> str:
    """설명글에 넣는 숫자 한 문장. 없으면 빈 글."""
    bits = []
    for size in (84, 59):
        s, j = a["level"][size], a["level_j"][size]
        if s:
            bits.append(f"전용 {size}㎡ 매매 {won(s['v'])}" + (f"·전세 {won(j['v'])}" if j else "") + "(중앙값)")
            break
    if a["ratio"]:
        bits.append(f"전세가율 {pct(a['ratio'])}")
    if conv and a["conv"]:
        bits.append(f"전월세전환율 {pct(a['conv'], 1)}")
    return ", ".join(bits) + ". " if bits else ""


def by_volume(items: list[tuple[dict, dict]]) -> list[tuple[dict, dict]]:
    return sorted(items, key=lambda x: (-sum(x[1]["vol"].values()), x[0]["name"]))


def flow(steps: list[tuple[str, str]]) -> str:
    """차례대로 하는 일. (할 일, 풀이). 글은 이미 HTML 이다."""
    return '<ol class="flow">' + "".join(f"<li><b>{b}</b><p>{p}</p></li>" for b, p in steps) + "</ol>"


def high_type(st: dict) -> dict | None:
    """전세가율이 HOT 이상인 면적 하나(거래가 가장 많은 것). 매매와 전세가 각각 MIN_N 건은 있어야 믿을 만하다고 본다."""
    got = [t for t in st["types"] if risky(t["ratio"]) and t["sale"]["n"] >= MIN_N and t["jeonse"]["n"] >= MIN_N]
    return max(got, key=lambda t: sum(t["vol"].values())) if got else None


CHECK_FLOW = [("시세 다시 보기", "같은 평수 매매가와 전세가를 아파트 페이지에서 확인해요."),
              ("등기부등본 떼기", "집주인 이름, 근저당(빚), 압류가 있는지 봐요."),
              ("보증 되는지 묻기", "은행과 보증기관에 이 집이 되는지 먼저 물어요."),
              ("특약 넣기", "보증이나 대출이 안 되면 계약금을 돌려받는다고 적어요."),
              ("바로 신고하기", "이사한 날 전입신고와 확정일자를 받아요.")]


def high_rule(updated: dt.date) -> str:
    return card(h2("💡", "80%를 넘으면 무엇이 문제인가요") + '<ul class="insights">'
                + insight("📉", "집값이 조금만 내려도", "보증금이 위험해요", '주택도시보증공사(HUG)는 <a href="https://www.khug.or.kr/jeonse/web/s03/s030104.jsp" target="_blank" rel="noopener">보증금이 시세의 80%를 넘는 집은 피하라고</a> 안내해요.')
                + insight("🏦", "90%를 넘으면", "보증과 대출이 막힐 수 있어요", 'HUG <a href="https://www.khug.or.kr/hug/web/ig/dr/igdr000001.jsp" target="_blank" rel="noopener">반환보증</a>은 보증금과 집에 걸린 빚을 더한 돈이 집값의 90% 안이어야 들 수 있어요. 이 보증을 끼는 저금리 전세대출도 같아요.')
                + insight("🧾", "80%대라도", "빚이 있으면 달라져요", "여기 적은 비율에는 근저당 같은 빚이 들어 있지 않아요. 등기부등본을 꼭 떼어 보세요.")
                + f'</ul><p class="dim">{day_ko(updated)}에 확인한 기준이에요. 보증기관이 보는 집값은 실거래가와 다를 수 있으니 계약 전에 은행과 보증기관에 물어보세요.</p>')


def high_table(items: list[tuple[dict, dict]], with_gu: bool, key: str) -> str:
    rows = []
    for c, t in items:
        bits = ([f"{c['sido']} {c['gu']}"] if with_gu else []) + [c["dong"], f"전용 {t['area']}㎡"] + ([f"{c['build_year']}년"] if c.get("build_year") else [])
        over = '<small class="risk">보증 확인 꼭</small>' if t["ratio"] > OVER else ""
        gap = t["sale"]["v"] - t["jeonse"]["v"]
        rows.append([f'<a href="{href(apt_path(c["apt_seq"]))}"{RISK}>{e(full_name(c["name"]))}</a><small>{e(" · ".join(bits))}</small>',
                     eok(t["sale"]["v"]), eok(t["jeonse"]["v"]), ratio_cell(t["ratio"]) + over, eok(gap) if gap > 0 else "전세가 더 비싸요"])
    return folded(table(["아파트", "매매", "전세", "전세가율", "매매 − 전세"], rows, "num names list", ["", "", "", "", "opt"]), len(rows), "곳", key)


def high_page(high: dict[str, dict[str, list]], updated: dt.date) -> str:
    """전세가율이 높은 아파트 모음의 첫 쪽. high: 시·도 → 구 → [(단지, 면적 시세)]."""
    names = names_of(high)
    flat = {s: [x for got in gus.values() for x in got] for s, gus in high.items()}
    n, over = sum(map(len, flat.values())), sum(t["ratio"] > OVER for got in flat.values() for _, t in got)
    body = head("전세가율 80% 이상 아파트", f"{names} {n:,}곳", [("📅", f"{day_ko(updated)} 확인"), ("⚠️", f"90% 넘는 곳 {over:,}곳")], pic=HIGH,
                lead="전세보증금이 매매 시세의 80%를 넘는 아파트를 실거래가로 모았어요. 전세 계약 전에 살 집이 들어 있는지 확인해 보세요.")
    body += high_rule(updated)
    rows = [[f'<a href="{href(f"{HIGH}/{s}")}">{e(s)}</a>', f'<b class="risk">{len(got):,}곳</b>', f'{sum(t["ratio"] > OVER for _, t in got):,}곳'] for s, got in flat.items()]
    body += card(h2("🗺️", "지역별로 보기") + '<p class="dim">지역을 누르면 구와 동별 아파트 목록이 나와요.</p>' + table(["지역", "80% 이상", "90% 넘음"], rows, "num"))
    top = sorted((x for got in flat.values() for x in got), key=lambda x: -sum(x[1]["vol"].values()))[:TOP]
    body += card(h2("🔥", "그중 거래가 많은 아파트") + '<p class="dim">최근 1년 동안 매매와 전월세 거래가 많은 순서예요.</p>' + high_table(top, True, "more-high"))
    body += card(h2("📋", "그래도 이 집에 전세로 살고 싶다면") + flow(CHECK_FLOW))
    body += quick(HIGH)
    desc = f"전세가율 80%가 넘는 {names} 아파트 {n:,}곳을 {updated.month}월 {updated.day}일 실거래가로 확인했어요. 지역별 목록과 매매·전세 시세, 전세보증보험 기준, 깡통전세를 피하는 계약 순서까지."
    return page(f"전세가율 80% 이상 아파트 확인 - {names} 지역별 목록, 깡통전세 예방 | {NAME}", desc, HIGH, body, [("전세가율 80% 이상 아파트", HIGH)], updated=updated, kind="CollectionPage",
                main=items_ld((f"{s} 전세가율 80% 이상 아파트", f"{HIGH}/{s}") for s in high))


def high_sido_page(sido: str, gus: dict[str, list], sidos: list[str], updated: dt.date) -> str:
    n = sum(map(len, gus.values()))
    path = f"{HIGH}/{sido}"
    order = sorted(gus, key=lambda g: (-len(gus[g]), g))
    body = head(f"{sido} 전세가율 80% 이상 아파트", f"{n:,}곳", [("📅", f"{day_ko(updated)} 확인")],
                lead="") + '<p class="chips go sidos many">' + "".join(
        f'<a href="{href(f"{HIGH}/{s}")}"{" aria-current=\"page\"" if s == sido else ""}>{e(s)}</a>' for s in sidos) + "</p>"
    body += card(h2("📍", f"{e(sido)} 지역 고르기") + '<p class="chips go">' + "".join(f'<a href="#g{i}">{e(g)} <b>{len(gus[g]):,}</b></a>' for i, g in enumerate(order)) + "</p>")
    for i, gu in enumerate(order):
        got = sorted(gus[gu], key=lambda x: -x[1]["ratio"])
        cut = f"전세가율이 높은 {HIGH_GU}곳이에요." if len(got) > HIGH_GU else "전세가율이 높은 순서예요."
        body += card(h2("🏢", f'{e(gu)} <span class="now">{len(got):,}곳</span>') + f'<p class="dim">{cut} <a href="{href(gu_path(sido, gu))}">{e(gu)} 전체 시세 보기</a></p>'
                     + high_table(got[:HIGH_GU], False, f"more-g{i}"), sid=f"g{i}")
    body += high_rule(updated) + quick(HIGH)
    desc = f"{sido}에서 전세가율이 80%를 넘는 아파트 {n:,}곳({', '.join(f'{g} {len(gus[g])}곳' for g in order[:4])}). {updated.month}월 {updated.day}일 확인한 매매·전세 실거래가 시세와 전세보증보험 기준을 함께 보세요."
    return page(f"{sido} 전세가율 80% 이상 아파트 - 전세 시세 확인, 깡통전세 예방 | {NAME}", desc, path, body, [("전세가율 80% 이상 아파트", HIGH), (sido, path)],
                updated=updated, tab=HIGH, kind="CollectionPage", og=HIGH)


def by_area(items: list[tuple[dict, dict]]) -> dict[int, list[tuple[dict, dict]]]:
    """전용면적(㎡) → (단지, 그 면적의 시세). 거래가 많은 차례."""
    out: dict[int, list] = defaultdict(list)
    for c, st in items:
        for t in st["types"]:
            out[t["area"]].append((c, t))
    for got in out.values():
        got.sort(key=lambda x: (-sum(x[1]["vol"].values()), x[0]["name"]))
    return out


def near_same(c: dict, st: dict, *pools: dict[int, list[tuple[dict, dict]]]) -> dict[int, list[tuple[dict, dict]]]:
    """면적마다 평수가 같은 주변 아파트. pools 는 가까운 곳부터(동, 구)이고, 그 안에서는 거래가 많은 차례다."""
    out = {}
    for t in st["types"]:
        got: dict[int, tuple[dict, dict]] = {}
        for pool in pools:
            found = [x for d in range(-NEAR_GAP, NEAR_GAP + 1) for x in pool.get(t["area"] + d, ())[:NEAR + 2]]
            for x in sorted(found, key=lambda x: -sum(x[1]["vol"].values())):
                if x[0]["id"] != c["id"] and len(got) < NEAR:
                    got.setdefault(x[0]["id"], x)
        if got:
            out[t["area"]] = list(got.values())
    return out


def volume_chart(a: dict, today: dt.date, where: str) -> str:
    months = months_back(today)
    chart = column_chart(months, [a["vol_m"]["s"].get(m, 0) for m in months], f"{where} 아파트 매매 거래량")
    return card(h2("📦", f"{e(where)} 아파트 매매 거래량") + chart) if chart else ""


def dong_page(sido: str, gu: str, dong: str, items: list[tuple[dict, dict]], a: dict, updated: dt.date, dongs: list[str]) -> str:
    body = head(f"{dong} 아파트", "실거래가·시세 - 매매·전세·월세", [("📍", f"{sido} {gu}"), ("🏘️", f"아파트 {len(items):,}곳")]) + volume_bar(a["vol"])
    body += area_tiles(a)
    body += card(h2("🏢", f"{e(dong)} 아파트별 시세") + '<p class="dim">거래가 많은 순서예요. 이름을 누르면 면적별 시세와 살 때·빌릴 때 비용이 나와요. <span class="risk">붉은 이름</span>은 전세가율이 80%를 넘는 곳이에요.</p>'
                 + apt_table(by_volume(items), ranked=True))
    body += siblings("📍", f"{gu}의 다른 동", dongs, lambda d: dong_path(sido, gu, d), dong)
    body += quick("계산-방법")
    desc = f"{sido} {gu} {dong} 아파트 {len(items):,}곳의 매매·전세·월세 실거래가. {facts(a)}아파트별로 살 때와 빌릴 때의 비용을 견줘 보세요."
    return page(f"{gu_title(sido, gu)} {dong} 아파트 실거래가·시세 - 매매·전세·월세 부동산 | {NAME}", desc, dong_path(sido, gu, dong), body,
                [(sido, sido), (gu, gu_path(sido, gu)), (dong, dong_path(sido, gu, dong))], updated=updated, tab=SIDO, kind="CollectionPage", og=SIDO,
                main=items_ld((c["name"], apt_path(c["apt_seq"])) for c, _ in by_volume(items)[:FOLD]))


def gu_page(sido: str, gu: str, dongs: dict[str, list], dong_stats: dict[str, dict], a: dict, today: dt.date, updated: dt.date,
            gu_list: list[str]) -> str:
    items = [x for got in dongs.values() for x in got]
    body = head(f"{gu} 아파트", "실거래가·시세 - 매매·전세·월세", [("📍", sido), ("🏘️", f"아파트 {len(items):,}곳")], locator(sido, gu)) + volume_bar(a["vol"])
    body += area_tiles(a)
    rows = []
    order = sorted(dongs, key=lambda d: (-sum(dong_stats[d]["vol"].values()), d))
    for dong in order:
        d = dong_stats[dong]
        size = 84 if d["level"][84] or d["level_j"][84] or not (d["level"][59] or d["level_j"][59]) else 59  # 84㎡ 가 없는 동은 59㎡ 로 적는다
        mark = "<small>59㎡</small>" if size == 59 else ""
        cell = lambda x: eok(x["v"]) + mark if x else "–"
        rows.append([f'<a href="{href(dong_path(sido, gu, dong))}">{e(dong)}</a><small>아파트 {d["n"]:,}곳</small>', cell(d["level"][size]),
                     cell(d["level_j"][size]), ratio_cell(d["ratio"]), f"{d['vol']['s']:,}건"])
    body += card(h2("📍", f"{e(gu)} 동별 시세") + '<p class="dim">거래가 많은 동부터예요. 전용 84㎡ 아파트 시세의 중앙값이에요.</p>'
                 + folded(table(["동", "매매", "전세", "전세가율", "1년 매매"], rows, "num", ["", "", "", "", "opt"]), len(rows), "개 동", "more-dongs"))
    top = [x for x in by_volume(items) if x[1]["main"] and x[1]["main"]["sale"]][:TOP]  # 사고팔 수 있는 단지만(임대 전용은 동 쪽에 있다)
    if top:
        body += card(h2("🔥", f"{e(gu)}에서 거래가 많은 아파트") + apt_table(top, with_dong=True, ranked=True))
    body += volume_chart(a, today, gu)
    body += siblings("🗺️", f"{sido}의 다른 {UNIT[sido]}", gu_list, lambda g: gu_path(sido, g), gu)
    body += quick("계산-방법")
    desc = f"{sido} {gu} 아파트 {len(items):,}곳의 매매·전세·월세 실거래가. {facts(a, conv=True)}동별·아파트별 시세와 살 때·빌릴 때 비용을 견줘 보세요."
    return page(f"{gu_title(sido, gu)} 아파트 실거래가·시세 - 매매·전세·월세 부동산, 전세가율 | {NAME}", desc, gu_path(sido, gu), body,
                [(sido, sido), (gu, gu_path(sido, gu))], updated=updated, tab=SIDO, kind="CollectionPage", og=SIDO,
                main=items_ld((d, dong_path(sido, gu, d)) for d in order))


def gu_rows(sido: str, gus: dict[str, dict], key=None) -> list[list[str]]:
    rows = []
    v = lambda x: eok(x["v"]) if x else "–"
    for gu, a in sorted(gus.items(), key=key or (lambda x: -(x[1]["level"][84] or {"v": 0})["v"])):
        rows.append([f'<a href="{href(gu_path(sido, gu))}">{e(gu)}</a>', v(a["level"][84]), v(a["level_j"][84]), ratio_cell(a["ratio"]),
                     v(a["level"][59]), v(a["level_j"][59]), pct(a["conv"], 1) if a["conv"] else "–"])
    return rows


def gu_head(sido: str) -> list[str]:
    return [UNIT[sido], "84㎡ 매매", "84㎡ 전세", "전세가율", "59㎡ 매매", "59㎡ 전세", "전월세전환율"]


GU_COLS = ["", "", "", "", "opt", "opt", "opt"]


def price_map(sido: str, gus: dict[str, dict]) -> str:
    return tile_map(sido, gus, lambda a: (a["level"][84] or {}).get("v"), eok, "전용 84㎡(34평형) 매매 실거래 중앙값", "짙을수록 비싸요")


def switcher(sidos: list[str], here: str) -> str:
    """다른 시·도로 건너가는 알약."""
    if len(sidos) < 2:
        return ""
    on = ' aria-current="page"'
    many = len(sidos) > 5
    return (f'<p class="chips go sidos{" many" if many else ""}">'
            + "".join(f'<a href="{href(s)}"{on if s == here else ""}>{"" if many else emo("📍")}{e(s)}</a>' for s in sidos) + "</p>")


def sido_page(sido: str, gus: dict[str, dict], a: dict, today: dt.date, updated: dt.date, sidos: list[str]) -> str:
    unit = UNIT[sido]
    body = head(f"{sido} 아파트", "실거래가·시세 - 매매·전세·월세", [("🗺️", f"{len(gus)}개 {unit}"), ("🏘️", f"아파트 {a['n']:,}곳")], pic=sido if sido in PICS else SIDO,
                lead=f"{unit}{'를' if unit[-1] in '구시' else '을'} 고르면 동과 아파트까지 내려가며 시세를 볼 수 있어요. 아파트마다 살 때와 빌릴 때 드는 돈도 바로 견줘 드려요.")
    body += switcher(sidos, sido) + volume_bar(a["vol"])
    body += area_tiles(a)
    m = price_map(sido, gus)
    if m:
        body += card(h2("🗺️", f"{sido} {unit}별 아파트값 한눈에") + '<p class="dim">칸을 누르면 동과 아파트별 시세가 나와요.</p>' + m)
    body += card(h2("📋", f"{sido} {unit}별 시세") + '<p class="dim">전용 84㎡ 매매가가 높은 순서예요. 최근 실거래의 중앙값이에요. 이름을 누르면 동과 아파트별 시세가 나와요.</p>'
                 + table(gu_head(sido), gu_rows(sido, gus), "num", GU_COLS))
    body += volume_chart(a, today, sido)
    body += quick(SIDO)
    desc = f"{sido} {len(gus)}개 {unit} 아파트의 매매·전세·월세 실거래가를 한눈에. {facts(a)}{unit}·동·아파트별로 살 때와 빌릴 때의 비용을 견줘 보세요."
    return page(f"{sido} 아파트 실거래가·시세 - {unit}별 매매·전세·월세 부동산 확인 | {NAME}", desc, sido, body, [(sido, sido)], updated=updated, tab=SIDO,
                kind="CollectionPage", og=SIDO, main=items_ld((g, gu_path(sido, g)) for g in sorted(gus, key=lambda g: -(gus[g]["level"][84] or {"v": 0})["v"])))


def sido_map(by: dict[str, tuple[dict, dict]], value, show, name: str, title: str, deeper: str, chips: bool = True) -> str:
    """시·도를 한눈에 보는 전국 약도. 누르면 그 시·도 쪽으로 간다. chips 는 이 쪽 안의 시·도 자리로 가는 단추."""
    if len(by) < 4:
        return ""
    m = tile_map("", {s: a for s, (_, a) in by.items()}, value, show, title, deeper, whole=True)
    jump = '<p class="chips go sidos many under">' + "".join(f'<a href="#{s}">{e(s)}</a>' for s in by) + "</p>" if chips else ""
    return card(h2("🗺️", name) + '<p class="dim">칸을 누르면 그 지역의 시세가 나와요.</p>' + m + jump) if m else ""


def sido_card(sido: str, name: str, value: str, m: str, order: str, tbl: str) -> str:
    """시·도 하나의 약도와 표. 약도가 있으면 표는 접어 둔다(여러 시·도가 한 쪽에 길게 이어지지 않게)."""
    big = f' <span class="now">{value}</span>' if value else ""
    if not m:
        return card(h2("📋", e(name) + big) + f'<p class="dim">{order}</p>' + tbl, sid=sido)
    return card(h2("📋", e(name) + big) + m + f'<details class="panel"><summary>{emo("📋")}표로 보기</summary><p class="dim">{order}</p>{tbl}</details>', sid=sido)


def gauge(x: float) -> str:
    """전세가율이 어느 쯤인지 보여 주는 눈금자. 구간은 색과 글자로 함께 알린다."""
    return (f'<div class="gauge" role="img" aria-label="전세가율 {pct(x)}. 60% 아래는 낮은 편, 60~80%는 보통, 80% 위는 조심">'
            f'<div class="pin" style="left:{min(1.0, x) * 100:.0f}%"><b>{pct(x)}</b></div>'
            '<div class="zones"><i class="lo"></i><i class="mid"></i><i class="hi"></i></div>'
            f'<div class="names"><span>{emo("🙂")}낮은 편<small>60% 아래</small></span><span>{emo("😐")}보통<small>60~80%</small></span>'
            f'<span>{emo("⚠️")}조심<small>80% 위</small></span></div></div>')


def ratio_page(by: dict[str, tuple[dict, dict]], updated: dt.date, nation: dict | None = None) -> str:
    """by: 시·도 → (구별 값, 시·도 전체 값)."""
    names = names_of(by)
    unit = UNIT[next(iter(by))] if len(by) == 1 else "지역"
    body = head(f"{names} 아파트 전세가율", f"{unit}별 순위", [], pic="전세가율",
                lead="전세보증금이 집값의 몇 %인지예요. 높을수록 집값이 조금만 내려도 보증금을 다 돌려받지 못할 위험이 커져요.")
    said = [f"{sido} {pct(a['ratio'])}" for sido, (_, a) in by.items() if a["ratio"]]
    top = nation or next(iter(by.values()))[1]
    if top["ratio"]:
        body += card(h2("📍", f"지금 {names if nation else next(iter(by))} 아파트는 {pct(top['ratio'])}") + gauge(top["ratio"])
                     + '<p class="dim">같은 아파트·같은 면적의 최근 전세와 매매 실거래 중앙값으로 냈어요.</p>')
    body += sido_map(by, lambda x: x["ratio"], pct, "시·도별 전세가율", "아파트·면적별 전세 ÷ 매매의 중앙값", "짙을수록 높아요")
    for sido, (gus, a) in by.items():
        m = tile_map(sido, gus, lambda x: x["ratio"], pct, "아파트·면적별 전세 ÷ 매매의 중앙값", "짙을수록 높아요")
        body += sido_card(sido, f"{sido} {UNIT[sido]}별 전세가율", pct(a["ratio"]) if a["ratio"] else "", m, "전세가율이 높은 순서예요.",
                          table(gu_head(sido), gu_rows(sido, gus, key=lambda x: -(x[1]["ratio"] or 0)), "num", GU_COLS))
    body += card(h2("💡", "전세가율 보는 법") + '<ul class="insights">'
                 + insight("🏢", "같은 동네 안에서도", "아파트마다 달라요", "살 집을 정했다면 그 아파트 페이지에서 면적별 전세가율을 보세요.")
                 + insight("🛡️", "전세가율이 높은 집은", "보증보험 먼저", "전세보증금 반환보증에 들 수 있는지 계약 전에 확인하세요.")
                 + insight("🧮", "전세가율이 낮은 집은", "사려면 돈이 더 들어요", f'보증금은 안전한 편이에요. <a href="/">비교 계산기</a>로 살 때와 빌릴 때를 견줘 보세요.')
                 + "</ul>")
    body += quick("전세가율")
    n = sum(len(gus) for gus, _ in by.values())
    desc = f"{names} {n}개 {unit} 아파트 전세가율을 실거래가로 계산했어요." + (f" {', '.join(said[:5])}." if said else "") + f" {unit}별 순위와 전세가율 보는 법."
    return page(f"{names} 아파트 전세가율 확인 - {unit}별 순위와 전세 시세 | {NAME}", desc, "전세가율", body, [("전세가율", "전세가율")], updated=updated)


# ── 계산기와 설명 ──────────────────────────────────────────────────────────

def fee_table(rows: list, sale: bool) -> str:
    out, prev = [], 0
    for under, fee, cap in rows:
        out.append([band(prev, under, "이상", "미만"), pct(fee, 1), won(cap) if cap else "–"])
        prev = under
    return table(["매매가" if sale else "보증금(월세는 보증금 + 월세×100)", "상한 요율", "한도"], out, "num")


def parts_list() -> str:
    """방식마다 무엇을 더하고 빼는지. 문장 대신 알약 글자로."""
    rows = [("buy", ["취득세", "중개보수", "대출이자", "내 돈의 기회비용", "재산세"], "집값이 오른 만큼"),
            ("jeonse", ["전세대출 이자", "내 돈의 기회비용", "중개보수", "반환보증 보증료"], ""),
            ("wolse", ["월세", "보증금 이자·기회비용", "중개보수"], "월세 세액공제")]
    out = ""
    for k, plus, minus in rows:
        pills = "".join(f"<span>{e(x)}</span>" for x in plus) + (f'<span class="minus">− {e(minus)}</span>' if minus else "")
        out += f'<li>{ico(EMO[k], CLS[k])}<div><b>{LABEL[k]}</b><p class="chips">{pills}</p></div></li>'
    return f'<ul class="parts">{out}</ul>'


def home_page(p: dict, by: dict[str, tuple[dict, dict]], total: int, updated: dt.date, support: list[dict] | None = None, hot: list[dict] | None = None,
              posts: list[dict] = ()) -> str:
    """by: 시·도 → (구별 값, 시·도 전체 값). 보기 계산은 서울(없으면 첫 시·도) 값으로 한다."""
    r = p["rates"]
    home = SIDO if SIDO in by else next(iter(by))
    gus, a = by[home]
    names = names_of(by)
    sale = (a["level"][84] or {}).get("v")
    jeonse = (a["level_j"][84] or {}).get("v") or (round(sale * a["ratio"], -7) if sale and a["ratio"] else None)
    monthly = round((jeonse - 1e8) * a["conv"] / 12, -4) if jeonse and jeonse > 1e8 and a["conv"] else None
    wolse = (1e8, monthly) if monthly else None
    sample = {"name": f"{home} 전용 84㎡", "types": [[84, 84.9, sale, jeonse, 1e8 if monthly else None, monthly,
              [when(a["level"][84]), when(a["level_j"][84]), None]]], "main": 84, "day": day_ko(updated)}
    shown = ""
    if sale or jeonse:
        equity = jeonse or round(sale / 2, -7)
        sc = cost.scenario(p, sale, 84.9, jeonse, wolse, equity)
        shown = (f'<p class="dim">{home} 전용 84㎡ 아파트의 최근 실거래 중앙값으로 계산한 보기예요.</p>'
                 + result_html(p, sc, jeonse, wolse, assume_html(p, sc, "전용 84㎡", equity, "전세보증금만큼" if jeonse else "매매가의 절반쯤")))
    deals = sum(sum(x["vol"].values()) for _, x in by.values())
    chosen = "".join(f'<a href="{href(apt_path(c["apt_seq"]))}">{e(c["name"])}</a>' for c in hot or [])
    body = (f'<section class="hero"><div><p class="eyebrow">{names} 아파트 {total:,}곳 · 최근 1년 거래 {deals:,}건</p>'
            "<h1>매매·전세·월세 비교 계산기</h1>"
            '<p class="lead">살까, 전세로 살까, 월세로 살까? 같은 집에서 드는 돈을 한눈에 견줘 보세요.</p>'
            f'{find_form("아파트나 동 이름으로 찾기")}' + (f'<p class="hot"><span>거래 많은 아파트</span>{chosen}</p>' if chosen else "")
            + f'</div>{picture("", lazy=False)}</section>'
            f'<ul class="doors"><li><a href="{href("조건-검색")}">{ico("🎯")}<span><b>갈 수 있는 매물 찾기</b><small>내 돈과 한 달 예산에 맞는 아파트</small></span></a></li>'
            f'<li><a href="#calc">{ico("⚖️")}<span><b>매매·전세·월세 뭐가 유리한지 찾기</b><small>내 조건으로 바로 계산하기</small></span></a></li>'
            f'<li><a href="{href(HIGH)}">{ico("🚨")}<span><b>전세가율 80% 이상 아파트</b><small>전세 계약 전에 확인하기</small></span></a></li></ul>')
    body += card(h2("🧮", "내 조건으로 계산하기") + f'<div id="calc" data-home=\'{attr(sample)}\'><div class="controls"></div><div class="result">{shown}</div></div>', "calc")
    body += loans_card(p)
    body += support_card(support, list(by))
    body += card("<div><h2>집값이 얼마나 오를지는 아무도 몰라요</h2>"
                 '<p class="lead">그래서 <b>해마다 얼마 넘게 올라야 사는 쪽이 나은지</b>를 알려 드려요. 그 숫자가 내 생각보다 높으면 빌리는 쪽이, 낮으면 사는 쪽이 유리해요.</p></div>'
                 '<img src="/img/price-change.svg" alt="집값이 오르는 선이 전세 비용 선과 만나는 점, 손익분기 상승률을 나타낸 그림" width="480" height="320" loading="lazy" decoding="async">', "withpic")
    body += sido_map(by, lambda x: (x["level"][84] or {}).get("v"), eok, f"{names} 아파트값 한눈에", "전용 84㎡(34평형) 매매 실거래 중앙값", "짙을수록 비싸요", chips=False)
    others = "" if len(by) > 3 else "".join(f'<a class="btn" href="{href(s)}">{e(s)} 시세 보기</a>' for s in by if s != home)
    if home == SIDO:
        body += card(h2("🗺️", f"{SIDO} 구별 아파트값 한눈에") + '<p class="dim">구를 누르면 동과 아파트별 시세가 나와요.</p>' + price_map(home, gus)
                     + f'<p class="more gos"><a class="btn" href="{href(SIDO)}">구별 시세 표로 보기</a>{others}</p>')
    body += card(h2("🧾", "무엇을 더해서 견주나요") + parts_list()
                 + chips([("🏦", f"주택담보대출 {pct(r['mortgage'], 2)}"), ("🔑", f"전세·보증금 대출 {pct(r['jeonse'], 2)}"), ("💰", f"예금 {pct(r['depositNet'], 2)}(세금 뗀 뒤)")])
                 + f'<p class="dim">기본 금리는 {e(r["source"])}, {e(r["month"])} 기준이에요. 내가 받을 수 있는 금리로 바꿔서 계산할 수 있어요.</p>')
    if posts:
        me = sys.modules[__name__]
        body += card(h2("📘", "집 구하는 법") + '<p class="dim">많이들 하는 고민을 계약 전부터 이사까지 차례대로 풀었어요.</p><ul class="posts">' + "".join(blog.tile(x, me) for x in posts[::-1][:3])
                     + f'</ul><p class="more"><a class="btn" href="{href(blog.PATH)}">글 모두 보기</a></p>')
    faq = [("⚖️", "전세가율이 뭐예요?", "전세보증금 ÷ 매매가",
            "전세보증금이 집값의 몇 %인지예요. 높을수록 집값이 내릴 때 보증금을 돌려받지 못할 위험이 커져요."
            + (f" 지금 {home} 아파트는 {pct(a['ratio'])}예요." if a["ratio"] else ""), ("전세가율", "지역별 전세가율 보기")),
           ("🔄", "전월세전환율이 뭐예요?", "보증금을 월세로 바꾸는 비율",
            "전세를 월세로 바꿀 때 보증금 차이에 곱하는 비율이에요. 전세대출 금리보다 높으면 전세가, 낮으면 월세가 덜 들어요."
            + (f" 지금 {home} 아파트는 {pct(a['conv'], 1)}예요." if a["conv"] else ""), ("전월세전환율-계산기", "전환율 계산하기")),
           ("📈", "손익분기 상승률이 뭐예요?", "매매와 임차의 비용이 같아지는 집값 상승률",
            "집값이 해마다 이만큼 오르면 사는 비용과 빌리는 비용이 같아져요. 이보다 더 오를 것 같으면 사는 쪽이, 아니면 빌리는 쪽이 덜 들어요.", None),
           ("🧾", "계산에 넣지 않은 것은요?", "양도소득세, 이사비, 다시 계약할 때 오르는 보증금",
            "양도소득세(1세대 1주택 비과세로 봤어요), 이사비와 수리비, 계약을 다시 할 때 오르는 보증금·월세는 넣지 않았어요.", ("계산-방법", "계산 방법 자세히 보기"))]
    body += card(h2("🙋", "자주 묻는 것") + "".join(
        fold(icon, q, gist, f"<p>{ans}" + (f' <a href="{href(to[0])}">{to[1]}</a>' if to else "") + "</p>") for icon, q, gist, ans, to in faq))
    body += quick("")
    main = [app_ld(f"{NAME} 매매·전세·월세 비교 계산기", ""),
            {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for _, q, _, ans, _ in faq]}]
    return page(f"{NAME} - 매매·전세·월세 비교 사이트, 아파트 부동산 실거래가 확인",
                f"{names} 아파트 {total:,}곳의 매매·전세·월세 실거래가를 확인하고, 살 때와 빌릴 때 드는 돈을 비교하는 부동산 계산기예요. 대출 이자·취득세·중개보수까지 넣어 무엇이 유리한지 알려 드려요.",
                "", body, updated=updated, search=False, cls="home", main=main)


def conv_page(p: dict, by: dict[str, tuple[dict, dict]], updated: dt.date) -> str:
    cap = p["rates"]["base"] + p["conversionCap"]["add"]
    names = names_of(by)
    unit = UNIT[next(iter(by))] if len(by) == 1 else "지역"
    body = head("전월세전환율 계산기", f"{names} {unit}별 전환율", [], pic="전월세전환율-계산기",
                lead="전세를 월세로, 월세를 전세로 바꿀 때 쓰는 비율이에요. 보증금 차이를 월세로 바꾸면 한 해에 몇 %인지 계산해요.")
    body += '<div id="conv"></div><noscript>' + note("계산기를 쓰려면 자바스크립트를 켜 주세요.") + "</noscript>"
    body += card(h2("📐", "전월세전환율이란")
                 + '<div class="formula"><span>월세 × 12</span><i>÷</i><span>전세보증금 − 월세 보증금</span></div>'
                 + '<p class="dim">전세 5억인 집을 보증금 1억에 월 150만원으로 빌린다면 150만 × 12 ÷ 4억 = 4.5%예요.</p>'
                 + '<ul class="insights">'
                 + insight("🔑", "전환율이 전세대출 금리보다 높으면", "전세가 덜 들어요", "대출을 받아 전세로 사는 쪽이 유리해요.")
                 + insight("📅", "전환율이 전세대출 금리보다 낮으면", "월세가 덜 들어요", "보증금을 줄이고 월세를 내는 쪽이 유리해요.")
                 + insight("📜", "살던 집의 전세를 월세로 바꿀 때 상한", pct(cap, 2),
                           f"한국은행 기준금리 {pct(p['rates']['base'], 2)} + {pct(p['conversionCap']['add'], 0)}p예요. 법이 정한 값이라 이보다 높게 받을 수 없어요.")
                 + "</ul>")
    said = [f"{sido} {pct(a['conv'], 1)}" for sido, (_, a) in by.items() if a["conv"]]
    show = lambda v: pct(v, 1)
    body += sido_map(by, lambda x: x["conv"], show, "시·도별 전월세전환율", "같은 아파트·같은 면적의 전세와 월세 실거래로 낸 값", "짙을수록 높아요")
    for sido, (gus, a) in by.items():
        m = tile_map(sido, gus, lambda x: x["conv"], show, "같은 아파트·같은 면적의 전세와 월세 실거래로 낸 값", "짙을수록 높아요")
        body += sido_card(sido, f"{sido} {UNIT[sido]}별 전월세전환율", show(a["conv"]) if a["conv"] else "", m, "전환율이 높은 순서예요.",
                          table(gu_head(sido), gu_rows(sido, gus, key=lambda x: -(x[1]["conv"] or 0)), "num", ["", "opt", "opt", "", "opt", "opt", ""]))
    body += quick("전월세전환율-계산기")
    desc = ("전세를 월세로, 월세를 전세로 바꿀 때의 전월세전환율을 계산해요." + (f" 아파트 실거래로 본 전환율은 {', '.join(said[:5])}." if said else "")
            + f" {unit}별 전환율과 법정 상한도 함께.")
    return page(f"전월세전환율 계산기 - {names} {unit}별 전환율 | {NAME}", desc, "전월세전환율-계산기", body, [("전월세전환율 계산기", "전월세전환율-계산기")], updated=updated,
                main=app_ld("전월세전환율 계산기", "전월세전환율-계산기"))


def method_page(p: dict, updated: dt.date) -> str:
    r, a, m, pt = p["rates"], p["acquisition"], p.get("mortgage"), p["propertyTax"]
    t = a["tax"]
    caps = first = ""
    if m:
        prev, bits = 0, []
        for up_to, cap in m["caps"]:
            name = band(prev, up_to, "초과", "이하")
            bits.append(f"{name} {won(cap)}" if cap else f"{name} 한도 없음")
            prev = up_to
        caps = f"<li><b>대출 한도</b>: 집값의 {pct(m['ltv'])}까지, 그리고 집값에 따라 {', '.join(bits)}({e(m['basis'])}). {e(m['note'])}</li>"
        r2 = (p.get("rest") or {}).get("mortgage")
        if r2:
            caps += f"<li><b>지방의 대출 한도</b>: 수도권(서울·경기·인천) 밖은 집값의 {pct(r2['ltv'])}까지예요. {e(r2['note'])}</li>"
    if a.get("firstBuyer"):
        fb = a["firstBuyer"]
        first = f"<li>생애 처음 사는 집({money(fb['maxPrice'])}원 이하)은 취득세를 {won(fb['cut'])}까지 덜 내요. 계산에는 넣지 않았어요.</li>"
    body = head("계산 방법", "매매·전세·월세 비용을 이렇게 세요", [], pic="계산-방법",
                lead="같은 집에서 같은 기간을 살 때 드는 돈을 방식별로 더해 견줘요. 쓰는 숫자와 가정을 모두 적어 둡니다.")
    body += card(h2("🧾", "무엇을 더하고 빼나요") + parts_list())
    body += card(h2("🔎", "하나씩 자세히")
                 + fold("🏠", "매매에 드는 돈", "취득세·이자·기회비용·재산세, 그리고 집값 변동", f"""<ul>
<li><b>살 때</b>: 취득세({money(t["lowUpTo"])} 이하 {rate(t["low"])}, {money(t["highOver"])} 초과 {rate(t["high"])}, 그 사이는 값에 따라 오름) + 지방교육세(취득세의 {rate(a["eduShare"])}) + 농어촌특별세(전용 {a["ruralAreaOver"]}㎡ 초과만 {rate(a["ruralRate"])}) + 등기·채권·법무 비용(어림 {rate(a["registrationRate"])}) + 중개보수. 1주택 기준이에요.</li>{first}
<li><b>사는 동안</b>: 대출이자, 넣은 내 돈을 예금에 뒀다면 받았을 이자(기회비용), 재산세(공시가격을 시세의 {rate(pt["realization"])}로 보고 1세대 1주택 세율로 어림).</li>
<li><b>팔 때</b>: 중개보수. 그리고 집값이 오른 만큼은 빼고 내린 만큼은 더해요.</li>
<li>양도소득세는 넣지 않았어요(1세대 1주택 비과세로 봤어요. 2년을 채우지 못했거나 12억을 넘는 집은 세금이 생길 수 있어요).</li>{caps}</ul>""")
                 + fold("🔑", "전세·월세에 드는 돈", "대출이자·기회비용·중개보수·보증료·월세", f"""<ul>
<li><b>전세</b>: 전세대출 이자 + 보증금에 넣은 내 돈의 기회비용 + 중개보수 + 전세보증금 반환보증 보증료(한 해 {rate(p["guaranteeFeeRate"])}로 어림).</li>
<li><b>월세</b>: 월세 + 보증금의 이자·기회비용 + 중개보수 − 월세 세액공제(받을 수 있는 사람만, 한 해 월세 {won(p["taxCredit"]["maxRent"])}까지 {" 또는 ".join(rate(x[1]) for x in p["taxCredit"]["rates"])}).</li>
<li>계약을 다시 할 때 보증금과 월세가 오르는 것은 넣지 않았어요.</li></ul>""")
                 + fold("🏦", "금리", f"주택담보대출 {pct(r['mortgage'], 2)} · 전세대출 {pct(r['jeonse'], 2)} · 예금 {pct(r['depositNet'], 2)}", f"""
<p>기본값은 주택담보대출 {pct(r["mortgage"], 2)}, 전세·보증금 대출 {pct(r["jeonse"], 2)}, 예금 {pct(r["depositNet"], 2)}예요. {e(r["source"])}, {e(r["month"])} 기준이에요. 예금은 저축성수신금리 {pct(r["deposit"], 2)}에서 이자소득세 15.4%를 뗀 값이에요. 평균이라 내가 받는 금리와 다를 수 있으니 계산기에서 바꿔 넣으세요.</p>
<p>대출은 만기에 한꺼번에 갚는다고 보고 이자를 셌어요. 원금을 나눠 갚으면 이자가 조금 줄어요. 한 달에 내는 돈은 30년 동안 원금과 이자를 똑같이 나눠 갚는다고 보고 따로 보여 드려요.</p>""")
                 + fold("📈", "손익분기 상승률과 임계 금리", "사는 쪽이 유리해지는 집값 상승률과 대출 금리", """<ul>
<li><b>손익분기 상승률</b>: 집값이 해마다 이만큼 오르면 매매 비용이 전세(또는 월세) 비용과 같아져요. 이보다 더 오를 것 같으면 사는 쪽이, 아니면 빌리는 쪽이 덜 들어요.</li>
<li><b>임계 금리</b>: 넣은 집값 변동대로일 때, 주택담보대출 금리가 이보다 낮으면 사는 쪽이 덜 들어요.</li></ul>""")
                 + fold("📊", "시세를 내는 법", "국토교통부 실거래가의 최근 3~12개월 중앙값", """<ul>
<li>국토교통부 실거래가 공개시스템에 신고된 거래로 내요. 새로 신고된 거래는 날마다 더해요. 전용면적의 소수점을 버려 같은 면적끼리 묶어요(59.96㎡ → 전용 59㎡).</li>
<li>최근 3개월에 3건 이상이면 그 중앙값을, 모자라면 6개월, 12개월로 넓혀요. 몇 달·몇 건으로 냈는지 함께 적어요.</li>
<li>매매는 해제된 계약과 직거래를 빼고, 전월세는 갱신 계약을 빼고 내요. 최근 거래 목록에는 표시를 달아 그대로 보여 드려요.</li>
<li>월세는 보증금과 월세가 서로 바뀌기 때문에, 보증금 중앙값에 맞춰 다른 거래의 월세를 전월세전환율로 옮긴 다음 중앙값을 내요.</li>
<li>거래가 적은 아파트는 시세가 실제와 다를 수 있어요. 건수를 꼭 함께 보세요.</li></ul>""")
                 + fold("🤝", "중개보수 상한", "매매 0.4~0.7%, 전세·월세 0.3~0.6%",
                        f'<h3>매매</h3>{fee_table(p["brokerage"]["sale"], True)}<h3>전세·월세</h3>{fee_table(p["brokerage"]["lease"], False)}'
                        '<p class="dim">상한이라 실제로는 깎아서 내는 일이 많아요. 계산은 상한으로 했고 부가가치세는 넣지 않았어요.</p>'))
    body += quick("계산-방법")
    return page(f"계산 방법 - 매매·전세·월세 비용을 이렇게 셉니다 | {NAME}",
                "매매·전세·월세 비용에 무엇을 넣고 뺐는지, 금리와 세금은 어떤 값을 썼는지, 실거래가로 시세를 어떻게 냈는지 모두 적어 둡니다.",
                "계산-방법", body, [("계산 방법", "계산-방법")], updated=updated)


def rate_range(r: list) -> str:
    lo, hi = (f"{x * 100:.2f}".rstrip("0").rstrip(".") for x in r)
    return f"연 {lo}~{hi}%"


def checked_text(d: str) -> str:
    y, m, day = (int(x) for x in d.split("-"))
    return f"{y}년 {m}월 {day}일"


def out_link(url: str, text: str) -> str:
    """다른 사이트로 나가는 고리. text 는 이미 HTML 이다."""
    return f'<a href="{e(url)}" rel="noopener">{text}<span class="sr"> (새 사이트)</span></a>'


def loans_card(p: dict) -> str:
    """나라에서 싸게 빌려주는 대출(주택도시기금). 계산기와 집 찾기가 같은 값을 쓴다(params.js 의 loans)."""
    L = p.get("loans")
    if not L:
        return ""
    rows = ""
    far = {x["id"]: x for x in ((p.get("rest") or {}).get("loans") or {"items": []})["items"]}  # 지방 값이 다르면 칸 안에 작게 적는다
    for x in L["items"]:
        o = far.get(x["id"], x)
        also = lambda k, text: f"<small>지방 {text}</small>" if o[k] != x[k] else ""
        word = "보증금" if x["kind"] == "jeonse" else "집값"
        name = out_link(x["src"], e(x["name"])) if x.get("src") else e(x["name"])
        rows += (f'<tr><th scope="row">{emo(EMO[x["kind"]])}{name}<small>{e(x["who"])}</small></th>'
                 f'<td data-l="금리">{rate_range(x["rate"])}{also("rate", rate_range(o["rate"]))}</td><td data-l="한도">{eok(x["cap"])}{also("cap", eok(o["cap"]))}</td>'
                 f'<td data-l="{word}">{eok(x["maxPrice"])} 이하{also("maxPrice", eok(o["maxPrice"]) + " 이하")}</td><td data-l="소득">{e(x["income"])}</td></tr>')
    src = (f'<p class="dim src">{emo("📌")}{e(L["source"])} 안내를 {checked_text(L["checked"])}에 확인한 값이에요. 대출 이름을 누르면 공식 안내가 열려요.</p>'
           if L.get("source") and L.get("checked") else "")
    return card(h2("🏦", "나라에서 싸게 빌려주는 대출")
                + '<p class="lead">청년·신혼부부·아이를 낳은 집은 은행보다 낮은 이자로 빌릴 수 있어요. 계산기에서 대출 상품을 고르면 이 금리로 계산해요.</p>'
                + '<div class="scroll"><table class="num names list loans"><thead><tr>' + "".join(f'<th scope="col">{x}</th>' for x in ("대출", "금리", "한도", "집 조건", "소득")) + '</tr></thead>'
                + f"<tbody>{rows}</tbody></table></div>" + src + f'<p class="dim">{e(L["note"])}</p>'
                + f'<p class="more"><a class="btn" href="{href("주거-지원")}">{emo("🎁")}우리 지역 지원사업도 보기</a></p>')


# ── 주거 지원사업(건수는 나라지원 DB 의 housing_counts, 자세한 내용은 나라지원으로 보낸다) ──────────

WHO = {"newlywed": ("💍", "신혼부부", "혼인 7년 이내·예비부부"), "youth": ("🎓", "청년", "만 19~34세"), "nohouse": ("👪", "무주택 가구", "식구 모두 집이 없는 가구")}
KIND_WORD = {"jeonse": "전세자금 대출과 이자 지원", "wolse": "월세·주거비 지원", "buy": "집 살 때 대출과 지원"}
GOV = {("jeonse", "newlywed"): ["newlywed", "newborn"], ("jeonse", "youth"): ["youth"], ("jeonse", "nohouse"): ["butim"],
       ("buy", "newlywed"): ["didim", "newborn-buy"], ("buy", "youth"): ["didim"], ("buy", "nohouse"): ["didim"]}
WOLSE = {"youth": ("청년월세지원", "월세를 한 달 최대 20만원, 최대 24개월"),
         "newlywed": ("주거급여", "소득이 기준 중위소득 48% 이하인 가구의 월세"),
         "nohouse": ("주거급여", "소득이 기준 중위소득 48% 이하인 가구의 월세")}


def jiwon_url(kind: str, who: str, sido: str | None = None) -> str:
    return f"{JIWON}/housing/{kind}/{who}" + (f"/{quote(FULL[sido])}" if sido else "")


def support_count(support: list[dict] | None, kind: str | None = None, who: str | None = None, sido: str | None = "*") -> int:
    """sido: 시·도 이름, None(전국 사업), "*"(모두)."""
    return sum(int(c["n"]) for c in support or [] if (kind is None or c["kind"] == kind) and (who is None or c["who"] == who)
               and (sido == "*" or (c.get("sido") or None) == (FULL[sido] if sido else None)))


def same_gov(sidos: list[str]) -> dict[str, str]:
    """지원사업을 내는 지자체마다 하나: 적는 이름 → 시·도. 광주와 전남은 한 지자체라 사업도 함께 센다."""
    groups: dict[str, list[str]] = {}
    for s in sidos:
        groups.setdefault(FULL[s], []).append(s)
    return {"·".join(g): g[0] for g in groups.values()}


def support_card(support: list[dict] | None, sidos: list[str]) -> str:
    """첫 화면의 지원사업 바로가기. 갈래마다 큰 단추 하나."""
    li = ""
    for kind in ("jeonse", "wolse", "buy"):
        n = sum(support_count(support, kind, None, s) for s in [*same_gov(sidos).values(), None])  # 이 사이트가 다루는 지역 + 전국 사업
        li += (f'<li><a href="{href("주거-지원")}#{kind}">{ico(EMO[kind], CLS[kind])}<span><b>{LABEL[kind]} 지원</b>'
               f'<small>{e(KIND_WORD[kind])}{f" · {n:,}건" if n else ""}</small></span></a></li>')
    return card('<div>' + h2("🎁", "받을 수 있는 지원사업") + '<p class="lead">청년·신혼부부·무주택 가구가 받을 수 있는 대출과 지원금을 지역별로 모았어요.</p></div>'
                + picture("주거-지원") + f'<ul class="quick in">{li}</ul>', "withpic wide")


def support_page(p: dict, support: list[dict] | None, sidos: list[str], updated: dt.date) -> str:
    loans = {x["id"]: x for x in (p.get("loans") or {"items": []})["items"]}
    body = head("주거 지원사업", "전세·월세·매매 대출과 지원금", [], pic="주거-지원",
                lead="나라에서 싸게 빌려주는 대출과, 사는 지역에서 주는 이자·월세 지원을 한곳에 모았어요. 지역을 누르면 지금 신청할 수 있는 사업과 조건이 나와요.")
    body += '<p class="chips go">' + "".join(f'<a href="#{k}">{emo(EMO[k])}{LABEL[k]}</a>' for k in ("jeonse", "wolse", "buy")) + "</p>"
    for kind in ("jeonse", "wolse", "buy"):
        items = ""
        for who, (icon, label, cond) in WHO.items():
            gov = ""
            for i in GOV.get((kind, who), []):
                if i in loans:
                    x = loans[i]
                    gov += f'<li><b>{e(x["name"])}</b><span>{rate_range(x["rate"])} · 최대 {eok(x["cap"])}</span></li>'
            if kind == "wolse":
                gov += f"<li><b>{e(WOLSE[who][0])}</b><span>{e(WOLSE[who][1])}</span></li>"
            links = ""
            for spot, sido in same_gov(sidos).items():
                n = support_count(support, kind, who, sido)
                if n:
                    links += out_link(jiwon_url(kind, who, sido), f"{emo('📍')}{e(spot)} <b>{n:,}건</b>")
            n = support_count(support, kind, who, None)
            links += out_link(jiwon_url(kind, who), f"{emo('🇰🇷')}전국" + (f" <b>{n:,}건</b>" if n else " 조건 보기"))
            items += (f'<li>{ico(icon)}<div><h3>{label} {LABEL[kind]}<small>{e(cond)}</small></h3>'
                      + (f'<ul class="gov">{gov}</ul>' if gov else "") + f'<p class="chips go">{links}</p></div></li>')
        body += f'<section class="card" id="{kind}">' + h2(EMO[kind], f"{LABEL[kind]} 지원") + f'<p class="dim">{e(KIND_WORD[kind])}</p><ul class="parts supports">{items}</ul></section>'
    body += note("지역 건수는 그 지역에서만 받는 사업 수예요. 지역을 누르면 나라지원에서 사업별 조건과 신청 방법을 볼 수 있어요.")
    body += loans_card(p).replace(f'<p class="more"><a class="btn" href="{href("주거-지원")}">{emo("🎁")}우리 지역 지원사업도 보기</a></p>',
                                  f'<p class="more"><a class="btn" href="/#calc">{emo("🧮")}이 금리로 계산해 보기</a></p>')
    body += quick("주거-지원")
    total = support_count(support)
    desc = ("청년·신혼부부·무주택 가구가 받을 수 있는 전세·월세·매매 대출과 지원사업을 모았어요. 버팀목·디딤돌 금리와 한도, "
            + (f"{names_of(sidos)} 지역 사업 " if sidos else "") + (f"{total:,}건" if total else "지역별 지원") + "을 한눈에.")
    return page(f"주거 지원사업 - 청년·신혼부부 전세·월세·매매 대출과 지원금 | {NAME}", desc, "주거-지원", body, [("주거 지원사업", "주거-지원")], updated=updated)


def match_page(places: dict[str, list[str]], n: int, p: dict, updated: dt.date) -> str:
    """내 조건으로 집 찾기. 고르는 일은 site/find.js 가 한다(자료는 match.json). places: 시·도 → 구 이름들."""
    r = p["rates"]
    names = names_of(places)
    gus = "".join(f'<optgroup label="{e(s)}"><option value="{e(s)}">{e(s)} 전체</option>'
                  + "".join(f'<option value="{e(s)} {e(g)}">{e(g)}</option>' for g in got) + "</optgroup>" for s, got in places.items())
    def money_in(name: str, icon: str, label: str, value: int) -> str:
        return (f'<div class="field"><label for="m-{name}">{emo(icon)}{label}</label><div class="in"><input id="m-{name}" name="{name}" type="number" '
                f'inputmode="numeric" min="0" step="100" value="{value}"><i>만원</i></div><output data-for="{name}"></output></div>')
    form = ('<form><input type="hidden" name="kind" value="jeonse"><div class="seg">'
            + "".join(f'<button type="button" value="{k}">{emo(EMO[k])}{LABEL[k]}</button>' for k in ("buy", "jeonse", "wolse")) + "</div>"
            + '<div class="fields">' + money_in("equity", "💰", "보유 현금", 30000) + money_in("monthly", "🗓️", "한 달에 낼 수 있는 돈", 150)
            + f'<div class="field"><label for="m-gu">{emo("📍")}지역</label><select id="m-gu" name="gu"><option value="">모든 지역</option>{gus}</select></div>'
            + f'<div class="field"><label for="m-size">{emo("📐")}면적</label><select id="m-size" name="size"><option value="">모든 면적</option>'
              '<option value="s">소형(전용 60㎡ 미만)</option><option value="m">중형(60~85㎡)</option><option value="l">대형(85㎡ 초과)</option></select></div>'
            + f'<div class="field"><label for="m-loan">{emo("🏦")}대출 상품</label><select id="m-loan" name="loan"><option value="">일반 은행 대출</option>'
            + "".join(f'<option value="{e(x["id"])}">{e(x["name"])}</option>' for x in (p.get("loans") or {"items": []})["items"])
            + "</select></div>"
            + "</div></form>")
    body = head("갈 수 있는 매물 찾기", "내 돈과 한 달 예산에 맞는 아파트", [], pic="조건-검색",
                lead="가진 돈과 한 달에 낼 수 있는 돈을 넣으면, 그 조건으로 사거나 빌릴 수 있는 아파트를 실거래가로 골라 드려요.")
    body += card(h2("🙋", "내 조건") + f'<div id="match" hidden>{form}<div class="found"></div></div>'
                 + "<noscript>" + note("집을 찾으려면 자바스크립트를 켜 주세요.") + "</noscript>", "calc")
    body += card(h2("🧾", "이렇게 골라요") + '<ul class="insights">'
                 + insight("🏠", "매매", "집값 + 취득세·중개보수", f"내 돈을 뺀 나머지를 빌려요. 대출 한도(수도권은 집값의 {pct(p['mortgage']['ltv'])}와 금액 한도, 지방은 {pct(local(p, '').get('mortgage', p['mortgage'])['ltv'])}) 안이고, 30년 동안 나눠 갚는 돈(연 {pct(r['mortgage'], 2)})이 한 달 예산 안이면 골라요.")
                 + insight("🔑", "전세", "보증금 − 내 돈 = 대출", f"보증금의 80%까지 빌린다고 보고, 대출 이자(연 {pct(r['jeonse'], 2)})가 한 달 예산 안이면 골라요.")
                 + insight("📅", "월세", "월세 + 보증금 대출 이자", "보증금이 모자라면 빌린다고 보고, 월세와 이자를 더한 돈이 한 달 예산 안이면 골라요.")
                 + "</ul>" + f'<p class="dim">{names} 아파트 {n:,}곳의 대표 면적 시세(최근 실거래 중앙값)로 골라요. 관리비와 이사비는 넣지 않았어요.</p>')
    body += quick("조건-검색")
    body += '<script type="module" src="/find.js"></script>'
    return page(f"갈 수 있는 매물 찾기 - 내 예산에 맞는 {names} 아파트 매매·전세·월세 | {NAME}",
                f"가진 돈과 한 달에 낼 수 있는 돈을 넣으면 그 조건으로 매매·전세·월세가 되는 {names} 아파트를 실거래가로 찾아 드려요. 지역·면적별로 골라 보고 비용까지 바로 계산.",
                "조건-검색", body, [("갈 수 있는 매물 찾기", "조건-검색")], updated=updated,
                main=app_ld("갈 수 있는 매물 찾기", "조건-검색"))


def compare_page(updated: dt.date) -> str:
    """담은 아파트를 나란히. 표는 site/compare.js 가 그린다(담은 것은 손님 브라우저에만 있다)."""
    body = head("아파트 비교", "시세와 드는 돈을 나란히", [], pic="아파트-비교",
                lead="마음에 둔 아파트를 네 곳까지 담아 매매·전세·월세 시세와 전세가율, 살 때·빌릴 때 드는 돈을 표 하나에서 견줘 보세요.")
    body += card(h2("📊", "나란히 비교하기") + '<div id="compare" hidden>' + find_form("담을 아파트 이름을 넣어 보세요", pick=True)
                 + f'<div class="fields"><div class="field"><label for="v-equity">{emo("💰")}보유 현금</label><div class="in"><input id="v-equity" name="equity" type="number" '
                 'inputmode="numeric" min="0" step="1000" value="30000"><i>만원</i></div><output for="v-equity"></output></div>'
                 f'<div class="field"><label for="v-years">{emo("🗓️")}사는 기간<span class="val yr">4년</span></label><input id="v-years" name="years" type="range" min="1" max="20" value="4"></div></div>'
                 '<div class="versus-out" aria-live="polite"></div></div><noscript>' + note("비교표를 보려면 자바스크립트를 켜 주세요.") + "</noscript>")
    body += card(h2("💡", "비교할 때 볼 것") + '<ul class="insights">'
                 + insight("⚖️", "전세로 살 집이라면", "전세가율이 낮은 곳", f'집값이 내려도 보증금을 돌려받을 여유가 커요. <a href="{href("전세가율")}">지역별 전세가율 보기</a>')
                 + insight("📦", "나중에 팔 집이라면", "1년 거래가 많은 곳", "거래가 잦으면 시세가 믿을 만하고 팔 때도 수월해요.")
                 + insight("🧾", "값이 비슷하다면", "사는 동안 드는 돈", f'이자와 세금까지 더해 견줘 보세요. <a href="{href("계산-방법")}">무엇을 더하는지 보기</a>') + "</ul>")
    body += quick("아파트-비교") + '<script type="module" src="/compare.js"></script>'
    return page(f"아파트 비교 - 부동산 시세·전세가율·매매 전세 월세 비용을 나란히 | {NAME}",
                "관심 아파트를 네 곳까지 담아 매매·전세·월세 실거래가 시세, 전세가율, 1년 거래량과 살 때·빌릴 때 드는 돈을 표 하나에서 비교해 보세요. 회원가입 없이 바로 쓸 수 있어요.",
                "아파트-비교", body, [("아파트 비교", "아파트-비교")], updated=updated, main=app_ld("아파트 비교", "아파트-비교"))


def admin_page() -> str:
    """관리자. 손님 쪽 틀(머리말·메뉴·꼬리말·style.css)을 쓰지 않는 따로 선 화면이다. 내용은 site/admin.js 가 그린다.
    어디에서도 고리를 걸지 않고 검색에도 내놓지 않는다."""
    font = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>관리자 | {NAME}</title><meta name="description" content="{NAME} 운영 화면입니다."><link rel="canonical" href="{SITE}/admin/"><meta name="robots" content="noindex,nofollow">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="{font}"><link rel="stylesheet" href="/admin.css"><script type="module" src="/admin.js"></script></head>
<body><main id="admin"><h1>관리자</h1><noscript><p>자바스크립트를 켜 주세요.</p></noscript></main></body></html>
"""


def not_found() -> str:
    body = (f'<div class="lost">{ico("🧭", "big")}<h1>페이지를 찾지 못했어요</h1>'
            "<p>주소가 바뀌었거나 없는 페이지예요. 위 찾기 칸에 아파트 이름을 넣거나 아래에서 골라 보세요.</p></div>"
            + quick("계산-방법"))
    return page(f"페이지를 찾지 못했어요 | {NAME}", "주소가 바뀌었거나 없는 페이지예요. 아파트 이름으로 찾아보세요.", "", body, noindex=True, tab="-")


# ── 모두 ──────────────────────────────────────────────────────────────────

def render_all(complexes: list[dict], deals: dict[int, tuple[list, list]], p: dict, regions: dict[str, tuple[str, str]],
               today: dt.date, support: list[dict] | None = None, posts: list[dict] = ()) -> Iterator[tuple[str, str, dict]]:
    """(경로, 내용, 정보)를 차례로 낸다. 정보: {"index": 검색에 내놓는가, "lastmod": 날짜}.
    regions: 시군구 코드 → (시·도, 이름). 이름이 같은 코드는 한 지역으로 묶인다. support: 나라지원의 주거 지원사업 건수."""
    updated = today
    rows = [dict(c, sido=regions[c["sigungu_code"]][0], gu=regions[c["sigungu_code"]][1])
            for c in complexes if c["sigungu_code"] in regions and c["id"] in deals and c.get("dong")]

    conv: dict[tuple, list[float]] = defaultdict(list)
    for c in rows:
        conv[c["sido"], c["gu"]] += type_conv(*deals[c["id"]], today)
    fallback = {g: (sorted(v)[len(v) // 2] if len(v) >= MIN_N else None) for g, v in conv.items()}

    tree: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for c in rows:
        st = complex_stats(*deals[c["id"]], today, fallback.get((c["sido"], c["gu"])))
        if st["last"]:
            tree[c["sido"], c["gu"]][c["dong"]].append((c, st))
    names = Counter((c["sido"], c["gu"], c["dong"], full_name(c["name"])) for g in tree.values() for got in g.values() for c, _ in got)
    twins: dict[str, list] = defaultdict(list)
    for g in tree.values():
        for got in g.values():
            for x in got:
                twins[name_key(x[0]["name"])].append(x)
    order = list(dict.fromkeys(s for s, _ in regions.values()))  # 시·도는 표에 적힌 순서(서울 먼저)
    sidos = [s for s in order if any(k[0] == s for k in tree)]
    gu_lists = {s: sorted(g for x, g in tree if x == s) for s in sidos}

    info = lambda index=True, lastmod=today: {"index": index, "lastmod": lastmod}
    by: dict[str, tuple[dict, list]] = {s: ({}, []) for s in sidos}
    found, match = [], []
    high: dict[str, dict[str, list]] = {s: {} for s in sidos}
    for sido in sidos:
        for gu in gu_lists[sido]:
            dongs = tree[sido, gu]
            where = f"{sido} {gu}"
            dong_stats = {}
            in_gu = by_area([x for got in dongs.values() for x in got])
            for dong, items in dongs.items():
                a = dong_stats[dong] = area_stats([st for _, st in items], today)
                yield dong_path(sido, gu, dong) + "/index.html", dong_page(sido, gu, dong, items, a, updated, sorted(dongs)), info()
                in_dong = by_area(items)
                for c, st in items:
                    near = near_same(c, st, in_dong, in_gu)
                    total = sum(st["vol"].values())
                    yield (apt_path(c["apt_seq"]) + "/index.html", apt_page(c, st, p, near, names[sido, gu, dong, full_name(c["name"])] > 1, updated,
                                                                                    [x for x in twins[name_key(c["name"])] if x[0]["id"] != c["id"]]),
                           info(total >= INDEX_MIN, st["last"]))
                    found.append([c["apt_seq"], c["name"], where, dong])
                    m = st["main"]
                    if m and total:
                        match.append([c["apt_seq"], c["name"], where, dong, m["area"], m["sale"] and m["sale"]["v"], m["jeonse"] and m["jeonse"]["v"],
                                      m["wolse"] and m["wolse"]["deposit"], m["wolse"] and m["wolse"]["monthly"], total, c.get("build_year")])
            flat = [st for got in dongs.values() for _, st in got]
            risk = [(c, t) for got in dongs.values() for c, st in got if (t := high_type(st))]
            if risk:
                high[sido][gu] = risk
            by[sido][0][gu] = area_stats(flat, today)
            by[sido][1].extend(flat)
            yield gu_path(sido, gu) + "/index.html", gu_page(sido, gu, dongs, dong_stats, by[sido][0][gu], today, updated, gu_lists[sido]), info()

    stats_by = {s: (gus, area_stats(flat, today)) for s, (gus, flat) in by.items()}
    nation = area_stats([st for _, flat in by.values() for st in flat], today) if len(by) > 3 else None
    for sido, (gus, a) in stats_by.items():
        yield sido + "/index.html", sido_page(sido, gus, a, today, updated, sidos), info()
    if not stats_by:
        return
    total = sum(a["n"] for _, a in stats_by.values())
    hot = [c for c, _ in by_volume([x for g in tree.values() for got in g.values() for x in got])[:5]]
    yield "전세가율/index.html", ratio_page(stats_by, updated, nation), info()
    high = {s: gus for s, gus in high.items() if gus}
    yield f"{HIGH}/index.html", high_page(high, updated), info()
    for s, gus in high.items():
        yield f"{HIGH}/{s}/index.html", high_sido_page(s, gus, list(high), updated), info()
    yield "전월세전환율-계산기/index.html", conv_page(p, stats_by, updated), info()
    yield "계산-방법/index.html", method_page(p, updated), info()
    yield "주거-지원/index.html", support_page(p, support, sidos, updated), info()
    yield "index.html", home_page(p, stats_by, total, updated, support, hot, blog.live(list(posts), today)), info()
    shown = blog.live(list(posts), today)  # 날짜가 된 글만
    me = sys.modules[__name__]
    yield f"{blog.PATH}/index.html", blog.index_page(shown, today, me), info()
    yield "rss.xml", blog.feed(shown, me), info(False)
    for post in shown:
        yield f"{blog.path_of(post)}/index.html", blog.post_page(post, shown, me), info(lastmod=dt.date.fromisoformat(post.get("modified", post["date"])))
    yield "404.html", not_found(), info(False)
    yield "admin/index.html", admin_page(), info(False)
    yield "아파트-비교/index.html", compare_page(updated), info()
    yield "조건-검색/index.html", match_page(gu_lists, len(match), p, updated), info()
    yield "search.json", js(found), info(False)
    yield "match.json", js(match), info(False)


def sitemap(urls: list[tuple[str, dt.date]]) -> str:
    """그림이 있는 쪽은 그림 주소도 함께 적는다(이미지 검색)."""
    pic = lambda u: f"<image:image><image:loc>{SITE}/img/{PICS[u][0]}.svg</image:loc></image:image>" if u in PICS else ""
    body = "".join(f"<url><loc>{SITE}{href(u)}</loc><lastmod>{d.isoformat()}</lastmod>{pic(u)}</url>\n" for u, d in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n{body}</urlset>\n')


ROBOTS = f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n"
