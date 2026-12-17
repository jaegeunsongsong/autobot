"""시험 시간표 배치안 생성기 (CP-SAT).

기초자료에는 시험 일차·교시가 없으므로, 2026 실적 형태(틀)를 유지한 채 과목을 교시에 배치한다.
고정 배치(fixed)가 주어진 과목은 그대로 두고 나머지만 푼다.
"""
from __future__ import annotations

from ortools.sat.python import cp_model

from core import CORRIDOR_SPLIT_ROOMS, FIRST_PERIOD, Exam


def make_units(subjects, pairs):
    """동시 실시(같은 교시) 과목을 한 덩어리로 묶는다."""
    by_name = {(s.grade, s.name): s for s in subjects}
    used, units = set(), []
    for g, a, b in pairs:
        if (g, a) in by_name and (g, b) in by_name:
            units.append([by_name[g, a], by_name[g, b]])
            used |= {(g, a), (g, b)}
    for s in subjects:
        if (s.grade, s.name) not in used:
            units.append([s])
    return units


def build_timetable(days, subjects, pairs, fixed, n_seats, homerooms, conv_total, roster_grades=(1, 2),
                    block_cap=4, margin=1, time_limit=60, seed=1, log=print, corridor_caps=None):
    """과목을 (일차, 교시)에 배치한다.

    corridor_caps를 주면 일차별 복도 듀티 수를 그 값 이하로 묶는다(복도전담의 하루 블록 여유).
    하드: 학년·교시당 1덩어리 / 교시별 필요 인원 ≤ 가용 자리 / 동시 복도구역 ≤ 4 /
          학년별 하루 시험 수 범위 / 그날 마지막 허용 교시는 반드시 시험(재실 구간을 틀대로 고정) /
          2·3학년 전 학급 공통과목은 하루 1과목.
    목적: (1단계) 하루 블록 수요가 용량을 넘는 양 최소화
          (2단계) 그 수준을 지키면서 같은 학년·같은 교과군의 같은 날 겹침, 학년이 달라도 같은 교과군이
                  같은 교시에 겹치는 것, 공통과목이 2교시가 아닌 것을 감점해 최소화.
    """
    subjects = [s for s in subjects if s.exam]
    units = make_units(subjects, pairs)
    m = cp_model.CpModel()
    y = {}
    for ui, u in enumerate(units):
        g = u[0].grade
        fx = fixed.get((g, u[0].name))
        opts = []
        for d, day in enumerate(days):
            for p in day.periods.get(g, []):
                if fx and fx != (d, p):
                    continue
                y[ui, d, p] = m.NewBoolVar(f"y{ui}_{d}_{p}")
                opts.append(y[ui, d, p])
        if not opts:
            raise ValueError(f"배치할 교시가 없음: {u[0].name}")
        m.AddExactlyOne(opts)

    def at(g, d, p):
        return [(ui, y[ui, d, p]) for ui, u in enumerate(units) if u[0].grade == g and (ui, d, p) in y]

    rooms = lambda u: sum(s.rooms for s in u)
    n_ex = lambda u: sum(s.n_ex for s in u) if u[0].grade in roster_grades else 0
    over_terms, soft, spans = [], [], []
    gap = m.NewIntVar(-10000, 10000, "gap")
    for d, day in enumerate(days):
        day_load = []
        zone_terms = []
        day_corr = []
        for g, ps in day.periods.items():
            if not ps:
                continue
            for p in ps:
                m.AddAtMostOne(v for _, v in at(g, d, p))
            cnt = sum(v for p in ps for _, v in at(g, d, p))
            lo, hi = day.exam_count.get(g, (1, len(ps)))
            m.Add(cnt >= lo)
            m.Add(cnt <= hi)
            if day.flex:  # 마지막 시험 교시를 앞당길수록 자습 구역이 줄어든다
                last = m.NewIntVar(min(ps), max(ps), "")
                for p in ps:
                    for _, v in at(g, d, p):
                        m.Add(last >= p * v)
                spans.append(last)
                zone_terms.append(2 * (last - FIRST_PERIOD + 1))
            else:
                m.AddExactlyOne(v for _, v in at(g, d, max(ps)))  # 마지막 교시는 시험
                zone_terms.append(2 * (max(ps) - FIRST_PERIOD + 1))
            if g in (2, 3):
                m.Add(sum(v for p in ps for ui, v in at(g, d, p) if rooms(units[ui]) >= CORRIDOR_SPLIT_ROOMS) <= 1)
        all_p = sorted({p for ps in day.periods.values() for p in ps} | {FIRST_PERIOD})
        for p in range(FIRST_PERIOD, max(all_p) + 1):
            active = [g for g, ps in day.periods.items() if ps and p <= max(ps)]
            need, corr = [], []
            for g in active:
                for ui, v in at(g, d, p):
                    u = units[ui]
                    need.append((2 * rooms(u) + n_ex(u)) * v)
                    corr.append((2 if rooms(u) >= CORRIDOR_SPLIT_ROOMS else 1) * v)
                    day_corr.append(corr[-1])
                    day_load.append((2 * rooms(u) + n_ex(u)) * v)
            if need:
                m.Add(sum(need) + 2 * len(active) <= n_seats - margin)
                m.Add(sum(corr) <= 4)
        if corridor_caps:  # 그날 복도 듀티가 복도전담의 하루 여유를 넘지 않게
            m.Add(sum(day_corr) <= corridor_caps[d])
        # 하루 블록 수요와 용량
        n_per = max(all_p) - FIRST_PERIOD + 1
        zones = sum(zone_terms)
        hr = sum(1 for g in homerooms if day.periods.get(g))
        const = zones + hr + (conv_total if day.normal_class else 0)
        cap = n_seats * min(block_cap, n_per) + (hr if n_per < block_cap else 0)
        ov = m.NewIntVar(0, 10000, f"over{d}")
        m.Add(ov >= sum(day_load) + const - cap)
        over_terms.append(ov)
        m.Add(gap >= sum(day_load) + const - cap)  # 여유가 가장 적은 날의 여유를 키운다
        # 같은 학년 같은 교과군이 같은 날 2과목 이상이면 감점(선택과목만)
        for g, ps in day.periods.items():
            groups = {}
            for p in ps:
                for ui, v in at(g, d, p):
                    for s in units[ui]:
                        if s.rooms < CORRIDOR_SPLIT_ROOMS:
                            groups.setdefault(s.group, []).append(v)
            for vs in groups.values():
                if len(vs) > 1:
                    ex = m.NewIntVar(0, len(vs), "")
                    m.Add(ex >= sum(vs) - 1)
                    soft.append(30 * ex)
        # 학년이 달라도 같은 교과군이 같은 교시에 겹치면 감점(출제교사 겹침 방지의 대용)
        for p in all_p:
            groups = {}
            for g in day.periods:
                for ui, v in at(g, d, p):
                    for s in units[ui]:
                        groups.setdefault(s.group, []).append((g, v))
            for gv in groups.values():
                if len({g for g, _ in gv}) > 1:
                    ex = m.NewIntVar(0, len(gv), "")
                    m.Add(ex >= sum(v for _, v in gv) - 1)
                    soft.append(10 * ex)
        # 전 학급 공통과목은 2교시 선호
        for g, ps in day.periods.items():
            for p in ps:
                if p != FIRST_PERIOD:
                    for ui, v in at(g, d, p):
                        if rooms(units[ui]) >= CORRIDOR_SPLIT_ROOMS and (units[ui][0].grade, units[ui][0].name) not in fixed:
                            soft.append(1 * v)

    worst = m.NewIntVar(0, 10000, "worst")
    m.AddMaxEquality(worst, over_terms)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 4
    solver.parameters.random_seed = seed
    # 1단계: 용량 초과분만 줄인다. 2단계: 그 수준을 지키면서 배치 선호(소프트)를 맞춘다.
    m.Minimize(1000000 * worst + 10000 * sum(over_terms) + 100 * gap + sum(spans))
    solver.parameters.max_time_in_seconds = time_limit * 2 / 3
    st = solver.Solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("시간표 배치 실패: " + ("불가능" if st == cp_model.INFEASIBLE else "제한 시간 안에 해를 찾지 못함"))
    status1 = solver.StatusName(st)
    best_worst, best_sum = solver.Value(worst), sum(solver.Value(o) for o in over_terms)
    chosen = {k: solver.Value(v) for k, v in y.items()}
    over_val = [solver.Value(o) for o in over_terms]
    m.Add(worst <= best_worst)
    m.Add(sum(over_terms) <= best_sum)
    m.Add(gap <= solver.Value(gap))
    if spans:
        m.Add(sum(spans) <= sum(solver.Value(v) for v in spans))
    for k, v in y.items():
        m.AddHint(v, chosen[k])
    m.Minimize(sum(soft))
    solver.parameters.max_time_in_seconds = time_limit / 3
    st = solver.Solve(m)
    status2 = "1단계 해 사용"
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):  # 못 찾으면 1단계 해를 그대로 쓴다
        status2 = solver.StatusName(st)
        chosen = {k: solver.Value(v) for k, v in y.items()}
        over_val = [solver.Value(o) for o in over_terms]
    log(f"  시간표: 용량 초과 {status1} 합 {sum(over_val)} (일차별 {over_val}) · 배치 선호 {status2}")
    exams = [Exam(d, p, units[ui][0].grade, units[ui]) for (ui, d, p), val in chosen.items() if val]
    exams.sort(key=lambda e: (e.day, e.grade, e.period))
    info = dict(status=status1, over=over_val)
    return exams, info
