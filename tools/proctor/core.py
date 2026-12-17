"""시험감독 편성 시뮬레이터 — 자료 구조와 입력 읽기.

용어
- 자리(seat): 배정 단위. 교사 1명이 1자리지만, '합석' 표시가 있는 교사는 상대 자리에 합쳐진다.
- 듀티(duty): 교사 1명이 1교시 동안 맡는 자리 1개(시험 정/부, 복도, 자습).
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field

CLASSES_2027 = {1: 8, 2: 8, 3: 9}  # 기초자료의 학년별 공통과목 분반 수
CORRIDOR_SPLIT_ROOMS = 6  # 시험실이 이 수 이상이면 복도 2구역, 미만이면 복도 1 + 자습 1 (2026 실적 30/42 역산)
FIRST_PERIOD = 2  # 1교시는 담임시간


@dataclass
class Teacher:
    name: str
    grades: frozenset
    homeroom: tuple | None  # (학년, 반)
    hours: int  # 1학년 정상수업일의 수업시수(2026 목요일 값)
    corridor: bool
    no_subject: bool
    merged_into: str | None
    extra: bool  # 남들보다 1회(공정성이 좋아지면 2회) 더 맡는 교사
    ex2026: int
    stat2026: dict

    @property
    def conv(self) -> int:
        return math.ceil(self.hours / 2)


@dataclass
class Subject:
    sem: int
    grade: int
    kind: str
    group: str
    name: str
    rooms: int
    units: int
    exam: bool
    n_ex: int


@dataclass
class Day:
    label: str
    wd: str  # 요일
    periods: dict  # 학년 -> 시험 가능 교시 목록
    normal_class: tuple = ()  # 정상수업하는 학년
    exam_count: dict = field(default_factory=dict)  # 학년 -> (최소, 최대) 시험 수
    flex: bool = False  # True면 마지막 시험이 끝나는 대로 하교(재실 구간을 틀에 고정하지 않음)


@dataclass
class Exam:
    day: int
    period: int
    grade: int
    subjects: list  # Subject 목록 (동시 실시 과목은 2개)

    @property
    def rooms(self) -> int:
        return sum(s.rooms for s in self.subjects)

    @property
    def label(self) -> str:
        return "·".join(s.name for s in self.subjects)


@dataclass
class Duty:
    id: int
    day: int
    period: int
    grade: int
    kind: str  # 정 / 부 / 복도 / 자습
    place: str  # 시험실 번호(1..n) 또는 구역(전반/후반)
    exam: Exam | None


def load_teachers(path: str, classes=CLASSES_2027):
    """교사 명단을 읽는다. 학급이 없어진 담임반은 비담임으로 바꾸고 그 사실을 notes로 돌려준다."""
    teachers, notes = [], []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            grades = frozenset(int(g) for g in r["담당학년"].replace("·", ",").split(",") if g.strip())
            hr = None
            if r["담임반"]:
                g, c = (int(v) for v in r["담임반"].split("-"))
                if c <= classes[g]:
                    hr = (g, c)
                else:
                    notes.append(f"{r['이름']}: {r['담임반']} 담임 → 2027년 {g}학년은 {classes[g]}학급이라 비담임 처리")
            teachers.append(
                Teacher(
                    name=r["이름"],
                    grades=grades,
                    homeroom=hr,
                    hours=int(r["수업시수"] or 0),
                    corridor=r["복도전담"] == "Y",
                    no_subject=r["무과목"] == "Y",
                    merged_into=r["합석"] or None,
                    extra=r.get("추가") == "Y",
                    ex2026=int(r["출제2026"] or 0),
                    stat2026={k[:-4]: int(r[k] or 0) for k in r if k.endswith("2026") and k != "출제2026"},
                )
            )
    return teachers, notes


def load_subjects(path: str, sem: int):
    out = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if int(r["학기"]) != sem:
                continue
            out.append(
                Subject(
                    sem=sem,
                    grade=int(r["학년"]),
                    kind=r["구분"],
                    group=r["교과군"],
                    name=r["과목"],
                    rooms=int(r["분반수"]),
                    units=int(r["단위수"]),
                    exam=r["지필"] == "Y",
                    n_ex=int(r["출제교사수"]),
                )
            )
    return out


def grade_span(exams, day: int, grade: int):
    """그 학년이 그날 학교에 남아 있는 교시(2교시 ~ 마지막 시험 교시)."""
    ps = [e.period for e in exams if e.day == day and e.grade == grade]
    return list(range(FIRST_PERIOD, max(ps) + 1)) if ps else []


def build_duties(days, exams):
    """시간표에서 듀티 목록을 만든다.

    학년별로 2교시부터 그날 마지막 시험 교시까지 매 교시 2구역(전반/후반)이 열린다.
    - 시험실 6실 이상: 두 구역 모두 복도감독
    - 시험실 5실 이하: 전반 복도감독 + 후반 자습감독
    - 시험 없는 교시: 두 구역 모두 자습감독
    """
    duties = []

    def add(day, period, grade, kind, place, exam):
        duties.append(Duty(len(duties), day, period, grade, kind, place, exam))

    by_slot = {(e.day, e.period, e.grade): e for e in exams}
    for d in range(len(days)):
        for g in (1, 2, 3):
            for p in grade_span(exams, d, g):
                e = by_slot.get((d, p, g))
                if e:
                    for r in range(1, e.rooms + 1):
                        add(d, p, g, "정", str(r), e)
                        add(d, p, g, "부", str(r), e)
                    add(d, p, g, "복도", "전반", e)
                    add(d, p, g, "복도" if e.rooms >= CORRIDOR_SPLIT_ROOMS else "자습", "후반", e)
                else:
                    add(d, p, g, "자습", "전반", None)
                    add(d, p, g, "자습", "후반", None)
    return duties


def room_subject(exam: Exam, room: int) -> Subject:
    """동시 실시 과목의 시험실 번호를 과목에 대응시킨다(앞 과목부터 차례로)."""
    n = 0
    for s in exam.subjects:
        n += s.rooms
        if room <= n:
            return s
    raise ValueError(room)
