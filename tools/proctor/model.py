"""감독 배정 모델 (CP-SAT) — 가상 출제교사 배정과 듀티 배정."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from core import FIRST_PERIOD

HOMEROOM_BONUS = 2


def partner_slot(wd: str, period: int) -> bool:
    """합석 자리에서 상대 교사가 들어가는 칸: 화요일 전부와 목요일 1~4교시."""
    return wd == "화" or (wd == "목" and period <= 4)


@dataclass
class Scenario:
    key: str
    title: str
    days: list
    exams: list
    duties: list
    teachers: list  # 전체 교사(합석 상대 포함)
    block_cap: int = 4
    examiners: dict = field(default_factory=dict)  # (학년, 과목) -> 자리 이름 목록
    notes: list = field(default_factory=list)

    @property
    def seats(self):
        return [t for t in self.teachers if not t.merged_into]

    @property
    def partner(self):
        return {t.merged_into: t for t in self.teachers if t.merged_into}

    def normal_day(self, d: int) -> bool:
        return bool(self.days[d].normal_class)

    def homeroom_day(self, t, d: int) -> bool:
        return bool(t.homeroom) and any(e.day == d and e.grade == t.homeroom[0] for e in self.exams)

    def attend(self):
        """자리 이름 -> 입회해야 하는 (일차, 교시) 집합."""
        out = defaultdict(set)
        for e in self.exams:
            for s in e.subjects:
                for n in self.examiners.get((s.grade, s.name), []):
                    out[n].add((e.day, e.period))
        return out


def assign_examiners(sc: Scenario, seed: int = 1, roster_grades=None):
    """출제교사가 정해지지 않았으므로 가상으로 배정한다.

    - 과목별 인원은 과목표의 출제교사수(=ceil(주당 시수/16))
    - 그 학년 담당 교사 중에서, 교사별 횟수는 2026 2학기 2차의 출제 횟수를 넘지 않게
    - 같은 교사의 두 과목이 같은 교시에 겹치지 않게
    - 복도구역 수만큼 복도전담이 남도록, 합석 자리는 자리 주인 칸의 과목만
    3학년 과목은 명단에 3학년 담당 교사가 있으면 그 안에서 채울 수 있는 만큼 배정하고,
    모자라는 인원은 명단 밖 교사로 본다(입회 부담 없음). 3학년 담당이 없으면 전부 명단 밖.
    """
    rnd = random.Random(seed)
    seats = sc.seats
    if roster_grades is None:
        roster_grades = (1, 2) + ((3,) if any(3 in t.grades and t.ex2026 for t in seats) else ())
    m = cp_model.CpModel()
    a = {}
    corr = defaultdict(int)
    for du in sc.duties:
        if du.kind == "복도":
            corr[du.day, du.period] += 1
    per_slot = defaultdict(lambda: defaultdict(list))
    obj = []
    for e in sc.exams:
        if e.grade not in roster_grades:
            continue
        for s in e.subjects:
            vs = []
            for ti, t in enumerate(seats):
                if e.grade not in t.grades or t.no_subject or t.ex2026 == 0:
                    continue
                if t.name in sc.partner and partner_slot(sc.days[e.day].wd, e.period):
                    continue
                v = m.NewBoolVar("")
                a[ti, s.grade, s.name] = v
                vs.append(v)
                per_slot[e.day, e.period][ti].append(v)
                obj.append(rnd.randint(0, 100) * v)
            if e.grade == 3:  # 채울 수 있는 만큼만
                short = m.NewIntVar(0, s.n_ex, "")
                m.Add(sum(vs) + short == s.n_ex)
                obj.append(100000 * short)
            else:
                m.Add(sum(vs) == s.n_ex)
    for ti, t in enumerate(seats):
        m.Add(sum(v for (i, _, _), v in a.items() if i == ti) <= t.ex2026)
    for slot, d in per_slot.items():
        for vs in d.values():
            m.AddAtMostOne(vs)
        m.Add(sum(v for ti, vs in d.items() if seats[ti].corridor for v in vs)
              <= sum(t.corridor for t in seats) - corr[slot])
    m.Minimize(sum(obj))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 20
    solver.parameters.random_seed = seed
    st = solver.Solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("가상 출제교사 배정 실패")
    out = defaultdict(list)
    for (ti, g, name), v in a.items():
        if solver.Value(v):
            out[g, name].append(seats[ti].name)
    return dict(out)


def eligible(t, du) -> bool:
    if du.kind == "복도":
        return t.corridor  # H6
    if t.corridor:
        return du.kind == "자습"  # 전담은 복도·자습만
    if du.kind == "정":
        return du.grade in t.grades or du.grade == 3  # H7 (3학년은 자격 정보가 없어 전원 허용)
    return True


def capacity_check(sc: Scenario, block_cap: int):
    """하루 블록 총수요와 총용량을 센다(용량 < 수요면 배정이 수학적으로 불가능)."""
    seats, att = sc.seats, sc.attend()
    rows = []
    for d, day in enumerate(sc.days):
        ps = sorted({du.period for du in sc.duties if du.day == d})
        n_per = len(ps)
        duties = sum(1 for du in sc.duties if du.day == d)
        attend = sum(1 for n in att for (dd, _) in att[n] if dd == d)
        conv = sum(t.conv for t in seats) if sc.normal_day(d) else 0
        hr = sum(1 for t in seats if sc.homeroom_day(t, d))
        cap = sum(min(block_cap, n_per + (t.conv if sc.normal_day(d) else 0) + sc.homeroom_day(t, d)) for t in seats)
        rows.append(dict(day=day.label, periods=n_per, duties=duties, attend=attend, conv=conv, hr=hr,
                         need=duties + attend + conv + hr, cap=cap))
    return rows


def solve(sc: Scenario, limits=(20, 20, 60, 60), seed: int = 1, log=print, workers: int = 4):
    """듀티를 자리에 배정한다. 반환: dict(status, records, hi, lo, ...) 또는 status가 INFEASIBLE."""
    T, D = sc.seats, sc.days
    att = sc.attend()
    busy = {(ti, d, p) for ti, t in enumerate(T) for (d, p) in att.get(t.name, ())}
    m = cp_model.CpModel()
    x = {}
    by_seat = defaultdict(list)
    by_slot = defaultdict(list)
    by_day = defaultdict(list)
    for du in sc.duties:
        vs = []
        for ti, t in enumerate(T):
            if (ti, du.day, du.period) in busy or not eligible(t, du):  # H3
                continue
            v = m.NewBoolVar(f"x{ti}_{du.id}")
            x[ti, du.id] = v
            vs.append(v)
            by_seat[ti].append(v)
            by_slot[ti, du.day, du.period].append((du, v))
            by_day[ti, du.day].append(v)
        if not vs:
            return dict(status="INFEASIBLE", reason=f"맡을 수 있는 교사가 없는 듀티: {du}")
        m.AddExactlyOne(vs)  # H1
    for vs in by_slot.values():
        m.AddAtMostOne(v for _, v in vs)  # H2

    # 하루 블록 (H5)
    cap = sc.block_cap
    fixed_block = {}
    for ti, t in enumerate(T):
        for d in range(len(D)):
            fixed_block[ti, d] = (sum(1 for (dd, _) in att.get(t.name, ()) if dd == d)
                                  + (t.conv if sc.normal_day(d) else 0) + int(sc.homeroom_day(t, d)))
            if fixed_block[ti, d] > cap:
                return dict(status="INFEASIBLE", reason=f"{t.name} {D[d].label} 고정 블록 {fixed_block[ti, d]} > {cap}")
            m.Add(sum(by_day[ti, d]) + fixed_block[ti, d] <= cap)

    # 총부담과 공정성
    n_normal = sum(sc.normal_day(d) for d in range(len(D)))  # 정상수업 병행 일수만큼 수업환산
    base = [HOMEROOM_BONUS * bool(t.homeroom) + t.conv * n_normal for t in T]
    total_b = len(sc.duties) + sum(base)
    n = len(T)
    hi = m.NewIntVar(math.ceil((total_b - 2) / n), 60, "hi")
    lo = m.NewIntVar(0, (total_b - 1) // n, "lo")
    extra = None
    for ti, t in enumerate(T):
        b = sum(by_seat[ti]) + base[ti]
        if t.extra:
            extra = m.NewIntVar(1, 2, "extra")
            m.Add(b - extra <= hi)
            m.Add(b - extra >= lo)
            over_hi = m.NewBoolVar("over_hi")
            m.Add(b <= hi + over_hi)
        else:
            m.Add(b <= hi)
            m.Add(b >= lo)

    # 하루 블록 상한에 닿는 인원 (S3)
    z = {}
    for L in range(cap, 3, -1):
        for ti in range(n):
            z[L, ti] = m.NewBoolVar(f"z{L}_{ti}")
            for d in range(len(D)):
                m.Add(sum(by_day[ti, d]) + fixed_block[ti, d] <= L - 1 + (cap - L + 1) * z[L, ti])

    # 소프트 항
    soft = []
    corr_cnt = []
    for ti, t in enumerate(T):
        if t.corridor:
            corr_cnt.append(sum(v for (i, did), v in x.items() if i == ti and sc.duties[did].kind == "복도"))
    if corr_cnt:  # S4
        cmax, cmin = m.NewIntVar(0, 99, "cmax"), m.NewIntVar(0, 99, "cmin")
        for c in corr_cnt:
            m.Add(c <= cmax)
            m.Add(c >= cmin)
        soft.append(20 * (cmax - cmin))
    for d in range(len(D)):  # S5
        ps = sorted({du.period for du in sc.duties if du.day == d})
        if len(ps) <= 3:
            continue
        for ti in range(n):
            for p in ps[:-2]:
                w = [v for q in (p, p + 1, p + 2) for _, v in by_slot.get((ti, d, q), [])]
                if len(w) >= 3:
                    tri = m.NewBoolVar("")
                    m.Add(sum(w) <= 2 + tri)
                    soft.append(3 * tri)
    room_vars = defaultdict(list)  # S6
    for (ti, did), v in x.items():
        du = sc.duties[did]
        if du.kind in ("정", "부"):
            room_vars[ti, du.grade, du.place].append(v)
    for vs in room_vars.values():
        if len(vs) > 1:
            ex = m.NewIntVar(0, len(vs), "")
            m.Add(ex >= sum(vs) - 1)
            soft.append(2 * ex)
    for ti, t in enumerate(T):  # 합석 자리: 화요일은 1회 이하, 자리 주인 : 상대 ≈ 5 : 2
        if t.name in sc.partner:
            k = sum(v for (i, did), v in x.items() if i == ti
                    and partner_slot(D[sc.duties[did].day].wd, sc.duties[did].period))
            tue = sum(v for (i, did), v in x.items() if i == ti and D[sc.duties[did].day].wd == "화")
            tue_ex = m.NewIntVar(0, 10, "tue_ex")
            m.Add(tue_ex >= tue - 1)
            dev = m.NewIntVar(0, 200, "dev")
            m.Add(dev >= 7 * k - 2 * sum(by_seat[ti]))
            m.Add(dev >= 2 * sum(by_seat[ti]) - 7 * k)
            soft += [10 * tue_ex, dev]

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = workers
    solver.parameters.random_seed = seed
    last = {}
    fail = []

    def run(expr, limit, name, maximize=False):
        (m.Maximize if maximize else m.Minimize)(expr)
        m.ClearHints()
        for key, val in last.items():
            m.AddHint(x[key], val)
        solver.parameters.max_time_in_seconds = limit
        st = solver.Solve(m)
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            fail.append(st)
            return None
        last.update({key: solver.Value(v) for key, v in x.items()})
        val = round(solver.ObjectiveValue())
        log(f"  {name}: {val} ({solver.StatusName(st)}, 한계 {round(solver.BestObjectiveBound())}, {solver.WallTime():.0f}s)")
        return val, solver.StatusName(st), round(solver.BestObjectiveBound())

    cap_rows = capacity_check(sc, cap)
    short = [r for r in cap_rows if r["need"] > r["cap"]]
    if short:
        return dict(status="INFEASIBLE", proven=True, reason="하루 블록 상한 %d에서는 수요가 용량을 넘음: " % cap
                    + ", ".join(f"{r['day']} 수요 {r['need']} > 용량 {r['cap']}" for r in short)
                    + f" (전체 수요 {sum(r['need'] for r in cap_rows)} / 용량 {sum(r['cap'] for r in cap_rows)})")
    r = run(hi, limits[0], "최대 총부담")
    if r is None:
        proven = fail[-1] == cp_model.INFEASIBLE
        return dict(status="INFEASIBLE", proven=proven,
                    reason=f"하루 블록 상한 {cap}에서 해 없음" + ("(풀이기가 불가능을 증명)" if proven else "(제한 시간 안에 해를 찾지 못함)"))
    m.Add(hi == r[0])
    hi_val = r[0]
    r = run(lo, limits[1], "최소 총부담", maximize=True)
    m.Add(lo >= r[0])
    lo_val = r[0]
    if hi_val - lo_val >= 2:  # 폭이 2 이상이면 최댓값에 닿는 자리 수를 줄인다
        tops = []
        for ti, t in enumerate(T):
            top = m.NewBoolVar(f"top{ti}")
            m.Add(sum(by_seat[ti]) + base[ti] <= hi_val - 1 + 2 * top)
            tops.append(top)
        r = run(sum(tops), limits[1], "최댓값 자리 수")
        m.Add(sum(tops) <= r[0])
    if extra is not None:  # 추가 횟수는 되도록 +1, 최댓값을 넘지 않게
        r = run(15 * (extra - 1) + 8 * over_hi, limits[1], "추가 횟수 교사 감점")
        m.Add(15 * (extra - 1) + 8 * over_hi <= r[0])
    stage = {}
    for L in range(cap, 3, -1):
        r = run(sum(z[L, ti] for ti in range(n)), limits[2], f"하루 블록 {L} 이상 인원")
        m.Add(sum(z[L, ti] for ti in range(n)) <= r[0])
        stage[L] = r
    r = run(sum(soft), limits[3], "소프트 감점")

    partner = sc.partner
    records = []
    for (ti, did), val in last.items():
        if not val:
            continue
        du, t = sc.duties[did], T[ti]
        name = t.name
        if t.name in partner and partner_slot(D[du.day].wd, du.period):
            name = partner[t.name].name
        records.append(dict(day=du.day, period=du.period, grade=du.grade, kind=du.kind, place=du.place,
                            exam=du.exam, seat=t.name, name=name))
    records.sort(key=lambda r: (r["day"], r["grade"], r["period"], r["kind"], r["place"]))
    return dict(status="OK", records=records, hi=hi_val, lo=lo_val, block_stage=stage, soft=r,
                fixed_block=fixed_block)
