"""시나리오 정의 — 2026 실적 형태(틀), 동시 실시 과목, 고정 배치."""
from __future__ import annotations

from core import Day, build_duties
from model import Scenario
from timetable import build_timetable

FULL = [2, 3, 4, 5, 6, 7]
SHORT = [2, 3, 4]


def form_a(sem: int):
    """2026 2학기 2차 형태: 4일(목·금·월·화), 1학년은 1일차 정상수업, 3학년 미실시."""
    fri2 = [2, 4, 7] if sem == 2 else [2, 4, 5, 7]  # 1학기는 2학년 선택이 1과목 많아 금5 추가
    return [
        Day("1일차(목)", "목", {2: [2, 4, 5, 7]}, normal_class=(1,), exam_count={2: (4, 4)}),
        Day("2일차(금)", "금", {1: [3, 7], 2: fri2}, exam_count={1: (2, 2), 2: (len(fri2),) * 2}),
        Day("3일차(월)", "월", {1: [3, 7], 2: [2, 4, 5, 7]}, exam_count={1: (2, 2), 2: (4, 4)}),
        Day("4일차(화)", "화", {1: [3, 4], 2: SHORT}, exam_count={1: (2, 2), 2: (3, 3)}),
    ]


def form_b(extra_day: bool = False):
    """2026 2학기 1차 형태: 4일(금·화·수·목), 1학년은 1일차 정상수업, 3학년 하루 최대 6과목.

    extra_day=True면 월요일을 하루 넣어 5일로 늘린 변형.
    """
    full = lambda: Day("", "", {1: FULL, 2: FULL, 3: FULL}, exam_count={1: (2, 2), 2: (1, 4), 3: (1, 6)})
    days = [Day("1일차(금)", "금", {2: FULL, 3: FULL}, normal_class=(1,), exam_count={2: (1, 4), 3: (1, 6)})]
    for wd in (["월"] if extra_day else []) + ["화", "수"]:
        d = full()
        d.wd = wd
        if extra_day and wd == "월":  # 추가한 날은 2·3학년만 시험, 1학년은 하루 더 정상수업
            d.periods = {2: FULL, 3: FULL}
            d.exam_count = {2: (1, 4), 3: (1, 6)}
            d.normal_class = (1,)
        days.append(d)
    days.append(Day("", "목", {1: SHORT, 2: SHORT, 3: SHORT}, exam_count={1: (2, 2), 2: (1, 3), 3: (1, 3)}))
    for i, d in enumerate(days):
        d.label = f"{i + 1}일차({d.wd})"
    return days


def form_c(first_grade_days: int = 3, last_period: int = 5, final_day_period: int | None = None):
    """5일 단축형: 금·월·화·수·목, 매일 2교시~last_period교시만 시험, 마지막 시험 뒤 하교.

    1학년은 뒤쪽 first_grade_days일만 시험을 보고 그 앞은 정상수업.
    final_day_period를 주면 마지막 날은 그 교시까지만 시험을 본다.
    """
    days = []
    for i, wd in enumerate(["금", "월", "화", "수", "목"]):
        ps = list(range(2, (final_day_period if (i == 4 and final_day_period) else last_period) + 1))
        has1 = i >= 5 - first_grade_days
        periods = {2: ps, 3: ps}
        count = {2: (1, len(ps)), 3: (1, len(ps))}
        if has1:
            periods[1] = ps
            count[1] = (2, 2) if first_grade_days == 3 else (1, 2)
        days.append(Day(f"{i + 1}일차({wd})", wd, periods, normal_class=() if has1 else (1,), exam_count=count, flex=True))
    return days


# 같은 교시에 함께 치르는 과목(수강생이 겹치지 않는 조합). 2학기 2학년은 2026 실적, 나머지는 제2외국어 양자택일.
PAIRS = {
    1: [(2, "일본어", "중국어"), (3, "일본 문화", "중국 문화")],
    2: [(2, "프로그래밍", "심화 중국어"), (2, "동아시아 역사 기행", "세포와 물질대사"), (3, "중국어 회화", "일본어 회화")],
}

# 형태 A의 고정 배치 (일차 번호는 0부터). 2학기는 2026 2학기 2차 실제 시간표 그대로.
FIXED_A = {
    2: {
        (1, "한국사2"): (1, 3), (1, "통합과학2"): (1, 7), (1, "통합사회2"): (2, 3), (1, "공통국어2"): (2, 7),
        (1, "공통수학2"): (3, 3), (1, "공통영어2"): (3, 4),
        (2, "독서와 작문"): (0, 2), (2, "화학 반응의 세계"): (0, 4), (2, "인문학과 윤리"): (0, 5),
        (2, "한국지리 탐구"): (0, 7), (2, "미적분Ⅰ"): (1, 2), (2, "프로그래밍"): (1, 4),
        (2, "동아시아 역사 기행"): (1, 7), (2, "확률과 통계"): (2, 2), (2, "인공지능 기초"): (2, 4),
        (2, "지구시스템과학"): (2, 5), (2, "경제"): (2, 7), (2, "영어Ⅱ"): (3, 2), (2, "심화 일본어"): (3, 3),
        (2, "역학과 에너지"): (3, 4),
    },
    # 1학기는 같은 자리의 1학기 과목으로 바꾸고(…2→…1, 독서와 작문→문학 등), 2학년 선택은 생성기가 배치.
    1: {
        (1, "한국사1"): (1, 3), (1, "통합과학1"): (1, 7), (1, "통합사회1"): (2, 3), (1, "공통국어1"): (2, 7),
        (1, "공통수학1"): (3, 3), (1, "공통영어1"): (3, 4),
        (2, "문학"): (0, 2), (2, "대수"): (1, 2), (2, "영어Ⅰ"): (3, 2),
    },
}


def make_scenario(sem, form, teachers, subjects, seed=1, block_cap=4, extra_day=False, log=print, tt_time=60):
    seats = [t for t in teachers if not t.merged_into]
    if form == "A":
        days = form_a(sem)
        subs = [s for s in subjects if s.grade in (1, 2)]
        fixed = FIXED_A[sem]
        title = f"2027학년도 {sem}학기 · 시나리오 A (1·2학년, 3학년 미실시)"
    else:
        days = form_b(extra_day)
        subs = subjects
        fixed = {}
        title = f"2027학년도 {sem}학기 · 시나리오 B (3학년 포함{', 5일안' if extra_day else ''})"
    exams, info = build_timetable(
        days, subs, PAIRS[sem], fixed, n_seats=len(seats),
        homerooms=[t.homeroom[0] for t in seats if t.homeroom],
        conv_total=sum(t.conv for t in seats), block_cap=4, time_limit=tt_time, seed=seed, log=log,
    )
    key = f"{sem}학기-{form}" + ("-5일" if extra_day else "")
    sc = Scenario(key=key, title=title, days=days, exams=exams, duties=build_duties(days, exams),
                  teachers=teachers, block_cap=block_cap)
    sc.tt_info = info
    return sc
