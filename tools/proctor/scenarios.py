"""시나리오 정의 — 시험 일정 형태(틀), 동시 실시 과목, 고정 배치."""
from __future__ import annotations

from core import Day, build_duties
from model import Scenario
from timetable import build_timetable

FULL = [2, 3, 4, 5, 6, 7]
SHORT = [2, 3, 4]


def form_2026():
    """2026 2학기 2차 실제 형태(목·금·월·화, 마지막 날 4교시 종료). 모델 보정(재현)에만 쓴다."""
    return [
        Day("1일차(목)", "목", {2: [2, 4, 5, 7]}, normal_class=(1,), exam_count={2: (4, 4)}),
        Day("2일차(금)", "금", {1: [3, 7], 2: [2, 4, 7]}, exam_count={1: (2, 2), 2: (3, 3)}),
        Day("3일차(월)", "월", {1: [3, 7], 2: [2, 4, 5, 7]}, exam_count={1: (2, 2), 2: (4, 4)}),
        Day("4일차(화)", "화", {1: [3, 4], 2: SHORT}, exam_count={1: (2, 2), 2: (3, 3)}),
    ]


def form_a(sem: int):
    """3학년 미실시: 4일(목·금·월·화), 1학년은 1일차 정상수업, 마지막 날도 7교시까지."""
    fri2 = [2, 4, 7] if sem == 2 else [2, 4, 5, 7]  # 1학기는 2학년 선택이 1과목 많아 금5 추가
    return [
        Day("1일차(목)", "목", {2: [2, 4, 5, 7]}, normal_class=(1,), exam_count={2: (4, 4)}),
        Day("2일차(금)", "금", {1: [3, 7], 2: fri2}, exam_count={1: (2, 2), 2: (len(fri2),) * 2}),
        Day("3일차(월)", "월", {1: [3, 7], 2: [2, 4, 5, 7]}, exam_count={1: (2, 2), 2: (4, 4)}),
        Day("4일차(화)", "화", {1: [3, 7], 2: [2, 4, 5, 7]}, exam_count={1: (2, 2), 2: (3, 3)}),
    ]


def form_b(n_days: int = 4, first_grade_days: int = 3, flex: bool = False):
    """3학년 포함: 4일(금·화·수·목) 또는 5일(금·월·화·수·목), 모든 날 2~7교시.

    1학년은 뒤쪽 first_grade_days일만 시험을 보고 그 앞은 정상수업.
    flex=False(원형)면 학년마다 매일 7교시에 시험이 있어 7교시까지 남고,
    flex=True(단축)면 그날 마지막 시험이 끝나면 하교한다.
    """
    wds = ["금", "화", "수", "목"] if n_days == 4 else ["금", "월", "화", "수", "목"]
    days = []
    for i, wd in enumerate(wds):
        has1 = i >= n_days - first_grade_days
        periods = {2: FULL, 3: FULL}
        count = {2: (1, 4), 3: (1, 6)}
        if has1:
            periods[1] = FULL
            count[1] = (2, 2) if first_grade_days * 2 == 6 else (1, 2)
        days.append(Day(f"{i + 1}일차({wd})", wd, periods, normal_class=() if has1 else (1,), exam_count=count, flex=flex))
    return days


# 같은 교시에 함께 치르는 과목(수강생이 겹치지 않는 조합). 2학기 2학년은 2026 실적, 나머지는 제2외국어 양자택일.
PAIRS = {
    1: [(2, "일본어", "중국어"), (3, "일본 문화", "중국 문화")],
    2: [(2, "프로그래밍", "심화 중국어"), (2, "동아시아 역사 기행", "세포와 물질대사"), (3, "중국어 회화", "일본어 회화")],
}

# 2026 2학기 2차 실제 시간표 (일차 번호는 0부터). 모델 보정용.
FIXED_2026 = {
    (1, "한국사2"): (1, 3), (1, "통합과학2"): (1, 7), (1, "통합사회2"): (2, 3), (1, "공통국어2"): (2, 7),
    (1, "공통수학2"): (3, 3), (1, "공통영어2"): (3, 4),
    (2, "독서와 작문"): (0, 2), (2, "화학 반응의 세계"): (0, 4), (2, "인문학과 윤리"): (0, 5),
    (2, "한국지리 탐구"): (0, 7), (2, "미적분Ⅰ"): (1, 2), (2, "프로그래밍"): (1, 4),
    (2, "동아시아 역사 기행"): (1, 7), (2, "확률과 통계"): (2, 2), (2, "인공지능 기초"): (2, 4),
    (2, "지구시스템과학"): (2, 5), (2, "경제"): (2, 7), (2, "영어Ⅱ"): (3, 2), (2, "심화 일본어"): (3, 3),
    (2, "역학과 에너지"): (3, 4),
}

# 형태 A의 고정 배치. 2학기는 2026 실제표에서 1~3일차와 마지막 날 첫 과목만 그대로 두고,
# 마지막 날 나머지 과목은 7교시까지 열린 틀 안에서 생성기가 배치한다.
_LAST_DAY_FREE = {(1, "공통영어2"), (2, "심화 일본어"), (2, "역학과 에너지")}
FIXED_A = {
    2: {k: v for k, v in FIXED_2026.items() if k not in _LAST_DAY_FREE},
    # 1학기는 같은 자리의 1학기 과목으로 바꾸고(…2→…1, 독서와 작문→문학 등), 2학년 선택은 생성기가 배치.
    1: {
        (1, "한국사1"): (1, 3), (1, "통합과학1"): (1, 7), (1, "통합사회1"): (2, 3), (1, "공통국어1"): (2, 7),
        (1, "공통수학1"): (3, 3),
        (2, "문학"): (0, 2), (2, "대수"): (1, 2), (2, "영어Ⅰ"): (3, 2),
    },
}


def corridor_day_caps(days, seats, block_cap=4, reserve=1):
    """복도전담이 하루에 맡을 수 있는 복도 듀티 수(담임 1교시·수업환산을 빼고, 출제 입회 몫으로 reserve를 남김)."""
    caps = []
    for day in days:
        n = 0
        for t in seats:
            if t.corridor:
                hr = 1 if t.homeroom and day.periods.get(t.homeroom[0]) else 0
                conv = t.conv if day.normal_class else 0
                n += max(0, block_cap - hr - conv)
        caps.append(n - reserve)
    return caps


def make_scenario(sem, form, teachers, subjects, seed=1, block_cap=4, n_days=4, first_grade_days=3, flex=False,
                  log=print, tt_time=60, corridor_balance=False):
    """form "A": 1·2학년만(3학년 미실시). form "B": 3학년 포함, n_days·first_grade_days·flex로 형태 지정.

    corridor_balance=True면 일차별 복도 듀티가 복도전담의 하루 여유를 넘지 않는 시간표만 만든다."""
    seats = [t for t in teachers if not t.merged_into]
    if form == "A":
        days = form_a(sem)
        subs = [s for s in subjects if s.grade in (1, 2)]
        fixed = FIXED_A[sem]
        key = f"{sem}학기-A"
        title = f"2027학년도 {sem}학기 · 3학년 미실시 4일 (1학년 3일, 2학년 4일)"
    else:
        days = form_b(n_days, first_grade_days, flex)
        subs = subjects
        fixed = {}
        kind = "단축" if flex else "원형"
        key = f"{sem}학기-B{n_days}{kind}-1학년{first_grade_days}일"
        title = f"2027학년도 {sem}학기 · 3학년 포함 {n_days}일 {kind} (1학년 {first_grade_days}일)"
    exams, info = build_timetable(
        days, subs, PAIRS[sem], fixed, n_seats=len(seats),
        homerooms=[t.homeroom[0] for t in seats if t.homeroom],
        conv_total=sum(t.conv for t in seats), block_cap=4, time_limit=tt_time, seed=seed, log=log,
        corridor_caps=corridor_day_caps(days, seats) if corridor_balance else None,
        roster_grades=(1, 2) + ((3,) if any(3 in t.grades and t.ex2026 for t in seats) else ()),
    )
    sc = Scenario(key=key, title=title, days=days, exams=exams, duties=build_duties(days, exams),
                  teachers=teachers, block_cap=block_cap)
    sc.tt_info = info
    return sc
