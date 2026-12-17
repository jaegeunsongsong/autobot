"""배정 결과 검증과 통계 — 모델과 별개로, 배정 기록만 보고 처음부터 다시 센다."""
from __future__ import annotations

import os
from collections import Counter, defaultdict

from core import CLASSES_2027
from model import HOMEROOM_BONUS, partner_slot


def load_excluded(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def seat_blocks(sc, records):
    """자리별·일차별 하루 블록 = 감독 + 입회 + (정상수업일이면 수업환산) + (담임 1교시가 있으면 1)."""
    att = sc.attend()
    duty = Counter((r["seat"], r["day"]) for r in records)
    out = {}
    for t in sc.seats:
        for d in range(len(sc.days)):
            out[t.name, d] = (duty[t.name, d] + sum(1 for (dd, _) in att.get(t.name, ()) if dd == d)
                              + (t.conv if sc.normal_day(d) else 0) + int(sc.homeroom_day(t, d)))
    return out


def stats(sc, records):
    """교사별 통계 행(§8-3과 같은 열). 합석 자리는 두 사람으로 나눠 적는다."""
    att = sc.attend()
    n_normal = sum(sc.normal_day(d) for d in range(len(sc.days)))
    by_name = defaultdict(list)
    for r in records:
        by_name[r["name"]].append(r)
    rows = []
    for t in sc.teachers:
        rs = by_name.get(t.name, [])
        owner = not t.merged_into
        n_att = len(att.get(t.name, ())) if owner else 0
        conv = t.conv * n_normal if owner else 0
        day_max = 0
        for d in range(len(sc.days)):
            b = sum(1 for r in rs if r["day"] == d)
            if owner:
                b += (sum(1 for (dd, _) in att.get(t.name, ()) if dd == d) + (t.conv if sc.normal_day(d) else 0)
                      + int(sc.homeroom_day(t, d)))
            day_max = max(day_max, b)
        rows.append(dict(
            교사=t.name, 감독=len(rs), 시험=sum(r["kind"] in ("정", "부") for r in rs),
            정=sum(r["kind"] == "정" for r in rs), 부=sum(r["kind"] == "부" for r in rs),
            복도=sum(r["kind"] == "복도" for r in rs), 자습=sum(r["kind"] == "자습" for r in rs),
            출제=n_att, 담임=bool(t.homeroom), 수업환산=conv,
            총부담=len(rs) + (HOMEROOM_BONUS if t.homeroom else 0) + conv, 하루max=day_max,
            합석=t.merged_into, 총부담2026=t.stat2026.get("총부담"), 감독2026=t.stat2026.get("감독"),
        ))
    return rows


def summary(sc, records):
    rows = stats(sc, records)
    partner = sc.partner
    seat_total = {}
    for r in rows:
        seat_total[r["합석"] or r["교사"]] = seat_total.get(r["합석"] or r["교사"], 0) + r["총부담"]
    dist = Counter(seat_total.values())
    blocks = seat_blocks(sc, records)
    seat_max = {t.name: max(blocks[t.name, d] for d in range(len(sc.days))) for t in sc.seats}
    kinds = Counter(r["kind"] for r in records)
    att = sc.attend()
    corr_names = {t.name for t in sc.teachers if t.corridor}
    # S5: 3연속 교시(교시가 3개뿐인 날 제외), S6: 같은 시험실 반복
    busy = {(r["seat"], r["day"], r["period"]) for r in records}
    long_days = {d for d in range(len(sc.days)) if len({r["period"] for r in records if r["day"] == d}) > 3}
    triples = sum(1 for (s, d, p) in busy if d in long_days and (s, d, p + 1) in busy and (s, d, p + 2) in busy)
    room_cnt = Counter((r["seat"], r["grade"], r["place"]) for r in records if r["kind"] in ("정", "부"))
    repeats = sum(n - 1 for n in room_cnt.values() if n > 1)
    partner_note = ""
    for seat, p in partner.items():
        mine = sum(1 for r in records if r["name"] == seat)
        theirs = [r for r in records if r["name"] == p.name]
        tue = sum(1 for r in theirs if sc.days[r["day"]].wd == "화")
        partner_note = f"합석 자리: {seat} {mine}회 / {p.name} {len(theirs)}회(그중 화요일 {tue}회)"
    return dict(
        duties=len(records), exam=kinds["정"] + kinds["부"], corridor=kinds["복도"], study=kinds["자습"],
        rooms=kinds["정"], seats=len(sc.seats), attend=sum(len(v) for v in att.values()),
        homeroom_bonus=sum(HOMEROOM_BONUS for t in sc.seats if t.homeroom),
        total=sum(seat_total.values()), dist=dict(sorted(dist.items(), reverse=True)),
        spread=max(seat_total.values()) - min(seat_total.values()),
        hi=max(seat_total.values()), lo=min(seat_total.values()),
        block4=sum(1 for r in rows if r["하루max"] == 4), block5=sum(1 for r in rows if r["하루max"] >= 5),
        block3=sum(1 for r in rows if r["하루max"] <= 3),
        seat_block4=sum(v == 4 for v in seat_max.values()), seat_block5=sum(v >= 5 for v in seat_max.values()),
        corridor_counts=sorted(r["복도"] for r in rows if r["교사"] in corr_names),
        duty_range=(min(r["감독"] for r in rows if not r["합석"] and r["교사"] not in partner), max(r["감독"] for r in rows)),
        partner_note=partner_note, triples=triples, repeats=repeats,
        seat_total=seat_total,
    )


def verify(sc, records, excluded=(), classes=CLASSES_2027, h5_limit=4):
    """H1~H10을 다시 검사한다. 반환: [(코드, 설명, 위반 목록)]"""
    T = {t.name: t for t in sc.teachers}
    att = sc.attend()
    partner = sc.partner  # 자리 이름 -> 합석 상대
    partner_names = {p.name: seat for seat, p in partner.items()}
    day = lambda r: sc.days[r["day"]]
    where = lambda r: f"{day(r).label} {r['period']}교시 {r['grade']}학년 {r['kind']} {r['place']} {r['name']}"
    out = []

    # H1
    v = []
    slot_rooms = defaultdict(lambda: defaultdict(list))
    for r in records:
        if r["kind"] in ("정", "부"):
            slot_rooms[r["day"], r["period"], r["grade"]][r["place"]].append(r)
    for e in sc.exams:
        rooms = slot_rooms.get((e.day, e.period, e.grade), {})
        if len(rooms) != e.rooms:
            v.append(f"{sc.days[e.day].label} {e.period}교시 {e.grade}학년 {e.label}: 시험실 {len(rooms)}/{e.rooms}")
        for place, rs in rooms.items():
            kinds = sorted(r["kind"] for r in rs)
            if kinds != ["부", "정"] or len({r["seat"] for r in rs}) != 2:
                v.append(f"{sc.days[e.day].label} {e.period}교시 {e.grade}학년 {place}실: {[r['name'] for r in rs]}")
    if len(records) != len(sc.duties):
        v.append(f"듀티 {len(sc.duties)}개 중 {len(records)}개만 배정")
    out.append(("H1", "모든 시험실 정확히 2명(정 1 + 부 1)", v))

    # H2
    c = Counter((r["seat"], r["day"], r["period"]) for r in records)
    out.append(("H2", "동일 교사 동시간 중복", [f"{k}" for k, n in c.items() if n > 1]))

    # H3
    out.append(("H3", "출제교사 자기 과목 시간 감독",
                [where(r) for r in records if (r["day"], r["period"]) in att.get(r["seat"], ())]))

    # H4
    out.append(("H4", "담임 1교시 감독", [where(r) for r in records if r["period"] == 1 and T[r["seat"]].homeroom]))

    # H5
    blocks = seat_blocks(sc, records)
    out.append(("H5", f"하루 블록 {h5_limit + 1} 이상",
                [f"{n} {sc.days[d].label} 블록 {b}" for (n, d), b in sorted(blocks.items(), key=lambda kv: kv[0][1]) if b > h5_limit]))

    # H6
    out.append(("H6", "복도감독이 전담 외", [where(r) for r in records if r["kind"] == "복도" and not T[r["seat"]].corridor]))

    # H7
    out.append(("H7", "정감독 학년 자격 위반(1·2학년 시험실)",
                [where(r) for r in records if r["kind"] == "정" and r["grade"] != 3 and r["grade"] not in T[r["seat"]].grades]))

    # H8
    names = {r["name"] for r in records}
    out.append(("H8", "3학년 담임 등 제외 대상 배정",
                sorted(n for n in names if n in set(excluded) or n not in T)))

    # H9
    v = [f"{sc.days[e.day].label} {e.period}교시 {e.grade}학년: {e.rooms}실 > {classes[e.grade]}교실"
         for e in sc.exams if e.rooms > classes[e.grade]]
    out.append(("H9", "3학년 교실 타 학년 사용(학년별 시험실·자습실은 자기 학년 교실만 사용)", v))

    # H10
    v = []
    for r in records:
        ps = partner_slot(day(r).wd, r["period"])
        if r["name"] in partner_names and not ps:
            v.append("합석 상대가 지정 칸 밖: " + where(r))
        if r["name"] in partner and ps:
            v.append("합석 자리 본인이 상대 칸에: " + where(r))
    who = "·".join(f"{p.name}" for p in partner.values()) or "합석 상대"
    out.append(("H10", f"{who} 화요일·목요일 1~4교시 밖 배정 / 합석 자리 동시간 중복", v))
    return out
