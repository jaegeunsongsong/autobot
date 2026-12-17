"""2027 시험감독 편성 시뮬레이션 실행기.

사용법:
    python3 run.py --teachers data/private/teachers.csv --out ../../out/2027-시험감독-시뮬레이션

학기별로 3학년 미실시 4일안과 3학년 포함 4일·5일안을 풀고 마크다운·엑셀을 쓴다.
기본은 매일 7교시까지 남는 형태(원형)만 풀고, --flex를 주면 마지막 시험 뒤 하교하는 단축안도 함께 푼다.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import time

from core import load_subjects, load_teachers
from model import assign_examiners, capacity_check, solve
from report import (add_scenario_sheets, add_summary_sheet, dist_text, md_table, new_workbook,
                    print_setup, scenario_md)
from scenarios import make_scenario
from verify import load_excluded, stats, summary, verify

HERE = os.path.dirname(os.path.abspath(__file__))


def run_one(sc, excluded, limits, seed, log):
    cap_rows = capacity_check(sc, 4)
    res = solve(sc, limits=limits, seed=seed, log=log)
    out = dict(sc=sc, res=res, cap_rows=cap_rows, summ=None, checks=[])
    if res["status"] == "OK":
        out["checks"] = verify(sc, res["records"], excluded)
        out["summ"] = summary(sc, res["records"])
        out["summ"]["rows"] = stats(sc, res["records"])
    return out


def calibrate(args, excluded, log):
    """같은 모델로 2026 2학기 2차(실제 시간표·실제 분반·실제 출제 횟수)를 다시 풀어 기준선과 맞는지 본다."""
    from core import build_duties
    from model import Scenario
    from scenarios import FIXED_2026, PAIRS, form_2026
    from timetable import build_timetable
    classes = {1: 8, 2: 9, 3: 8}
    teachers, _ = load_teachers(args.teachers, classes)
    subjects = load_subjects(os.path.join(HERE, "data/subjects_2026_2-2.csv"), 2)
    seats = [t for t in teachers if not t.merged_into]
    days = form_2026()
    exams, _ = build_timetable(days, subjects, PAIRS[2], FIXED_2026, n_seats=len(seats),
                               homerooms=[t.homeroom[0] for t in seats if t.homeroom],
                               conv_total=sum(t.conv for t in seats), log=log)
    sc = Scenario(key="2026-2학기-2차", title="2026학년도 2학기 2차 재현", days=days, exams=exams,
                  duties=build_duties(days, exams), teachers=teachers)
    sc.examiners = assign_examiners(sc, seed=1)
    res = solve(sc, limits=(20, 20, 60, 30), log=log)
    summ = summary(sc, res["records"])
    checks = verify(sc, res["records"], excluded, classes=classes)
    return dict(duties=summ["duties"], exam=summ["exam"], corridor=summ["corridor"], study=summ["study"],
                attend=summ["attend"], total=summ["total"], dist=dist_text(summ), spread=summ["spread"],
                block4=summ["block4"], block5=summ["block5"], corridor_counts=summ["corridor_counts"],
                violations=sum(len(v) for _, _, v in checks))


# 3학년 포함 안: (키, 표시 이름, 일수, 1학년 시험 일수, 단축 여부)
B_VARIANTS = [
    ("B4원", "4일 원형", 4, 3, False),
    ("B4단", "4일 단축", 4, 3, True),
    ("B4단1", "4일 단축·1학년 4일", 4, 4, True),
    ("B5원", "5일 원형", 5, 3, False),
    ("B5단3", "5일 단축·1학년 3일", 5, 3, True),
    ("B5단4", "5일 단축·1학년 4일", 5, 4, True),
]


def shape(sc):
    """학년별 시험 일수, 하루 과목 수, 마지막 날 종료 교시."""
    out = {}
    for g in (1, 2, 3):
        per = [len([e for e in sc.exams if e.grade == g and e.day == d]) for d in range(len(sc.days))]
        last = [max([e.period for e in sc.exams if e.grade == g and e.day == d], default=0) for d in range(len(sc.days))]
        if any(per):
            out[g] = dict(days=sum(1 for n in per if n), per=per, last=last)
    return out


OVERVIEW_HEADER = ["안", "시험 일수 (1/2/3학년)", "하루 과목 수", "총 듀티", "총부담 합계", "총부담 분포", "폭",
                   "1인당 평균 총부담", "하루 평균 부담", "최다 부담자의 하루 평균", "하루 블록 4인 수", "하루 블록 5+", "하드 위반"]
BASE_ROW = ["2026 2학기 2차 (실적)", "3 / 4 / –", "1학년 0·2·2·2 / 2학년 4·3·4·3", "302 (230+30+42)", "366",
            "10회 32명 / 9회 4명 (+합석 자리 10)", "1", "9.9", "2.47", "2.50", "14", "0", "0"]


def overview_row(name, sh, n_days, s, viol):
    """비교표 한 줄. sh: shape() 결과, s: summary(없으면 배정 불가), viol: {제약: 위반 건수}.

    하루 평균 부담 = 1인당 평균 총부담 ÷ 시험 일수, 최다 부담자의 하루 평균 = 총부담 최댓값 ÷ 시험 일수."""
    sh = {int(g): v for g, v in sh.items()}  # digest(JSON)에서 읽으면 키가 문자열
    dtxt = " / ".join(str(sh[g]["days"]) if g in sh else "–" for g in (1, 2, 3))
    ptxt = " / ".join(f"{g}학년 " + "·".join(map(str, sh[g]["per"])) for g in sorted(sh))
    if s is None:
        return [name, dtxt, ptxt] + ["—"] * 9 + ["배정 불가"]
    bad = [(c, n) for c, n in viol.items() if n]
    vtxt = "0" if not bad else ", ".join(f"{c} {n}건" for c, n in bad)
    avg = s["total"] / s["seats"]
    return [name, dtxt, ptxt, f"{s['duties']} ({s['exam']}+{s['corridor']}+{s['study']})", s["total"], dist_text(s), s["spread"],
            f"{avg:.1f}", f"{avg / n_days:.2f}", f"{max(int(k) for k in s['dist']) / n_days:.2f}", s["block4"], s["block5"], vtxt]


def overview_rows(order, runs, names):
    """안을 행으로 놓은 비교표."""
    rows = [BASE_ROW]
    for k in order:
        if k in runs:
            o = runs[k]
            rows.append(overview_row(names[k], shape(o["sc"]), len(o["sc"].days), o["summ"],
                                     {c: len(v) for c, _, v in o["checks"]}))
    return OVERVIEW_HEADER, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teachers", default=os.path.join(HERE, "data/private/teachers.csv"))
    ap.add_argument("--subjects", default=os.path.join(HERE, "data/subjects_2027.csv"))
    ap.add_argument("--excluded", default=os.path.join(HERE, "data/private/excluded.txt"))
    ap.add_argument("--teachers3", default=os.path.join(HERE, "data/private/teachers_g3.csv"),
                    help="3학년 포함 시험에만 감독에 들어오는 교사(3학년 담임 등). 파일이 없으면 쓰지 않는다")
    ap.add_argument("--skip-a", default="", help="3학년 미실시 안을 풀지 않을 학기(예: 1)")
    ap.add_argument("--out", default=os.path.join(HERE, "../../out/2027-시험감독-시뮬레이션"))
    ap.add_argument("--sems", default="1,2")
    ap.add_argument("--seeds", type=int, default=5, help="가상 출제교사를 바꿔 보는 횟수(3학년 미실시 안)")
    ap.add_argument("--only", default="", help="풀 안의 키만 고른다(예: A,B5원). 비우면 전부")
    ap.add_argument("--flex", action="store_true", help="마지막 시험 뒤 하교하는 단축안도 함께 푼다(기본은 매일 7교시인 원형만)")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--no-calibrate", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    teachers, notes = load_teachers(args.teachers)
    excluded = load_excluded(args.excluded)
    n_seats = sum(1 for t in teachers if not t.merged_into)
    extra3 = load_teachers(args.teachers3)[0] if os.path.exists(args.teachers3) else []
    teachers_b = teachers + extra3
    excluded_b = [n for n in excluded if n not in {t.name for t in extra3}]
    n_seats_b = n_seats + len(extra3)
    skip_a = {int(x) for x in args.skip_a.split(",") if x}
    only = {k for k in args.only.split(",") if k}
    lim_a = (10, 10, 20, 20) if args.fast else (30, 30, 90, 90)
    lim_b = (15, 15, 25, 25) if args.fast else (45, 45, 100, 100)
    tt_time = 45 if args.fast else 120
    digest = {}
    if not args.no_calibrate:
        t00 = time.time()
        digest["calibration"] = calibrate(args, excluded, lambda s: print(f"[재현 {time.time() - t00:5.0f}s] {s}", flush=True))
        print("[재현]", digest["calibration"], flush=True)

    for sem in (int(s) for s in args.sems.split(",") if s):
        t0 = time.time()
        log = lambda s: print(f"[{sem}학기 {time.time() - t0:5.0f}s] {s}", flush=True)
        subjects = load_subjects(args.subjects, sem)
        runs, names, extras = {}, {}, {}
        order = []
        seed_rows = []

        if (not only or "A" in only) and sem not in skip_a:
            log("3학년 미실시 4일")
            sc = make_scenario(sem, "A", teachers, subjects, seed=1, log=log)
            sc.examiners = assign_examiners(sc, seed=1)
            runs["A"] = run_one(sc, excluded, lim_a, 1, log)
            names["A"] = "3학년 미실시 4일"
            extras["A"] = ["1~3일차는 2026 2학기 2차 시간표의 자리를 따르고, 마지막 날은 7교시까지 연 틀에서 생성기가 배치했다."]
            order.append("A")
            for seed in range(1, args.seeds + 1):
                if seed == 1:
                    o = runs["A"]
                else:
                    log(f"3학년 미실시 4일 — 가상 출제교사 시드 {seed}")
                    s2 = copy.copy(sc)
                    s2.examiners = assign_examiners(s2, seed=seed)
                    o = run_one(s2, excluded, (10, 10, 30, 10), seed, lambda s: None)
                if o["summ"]:
                    viol = sum(len(v) for _, _, v in o["checks"])
                    seed_rows.append([seed, o["summ"]["total"], dist_text(o["summ"]), o["summ"]["spread"],
                                      o["summ"]["block4"], o["summ"]["block5"], viol])
                else:
                    seed_rows.append([seed, "—", "배정 불가", "—", "—", "—", "—"])

        for key, label, n_days, fg, flex in B_VARIANTS:
            if (only and key not in only) or (flex and not args.flex and not only):
                continue
            log(f"3학년 포함 {label} (하루 블록 4)")
            order.append(key)
            names[key] = "3학년 포함 " + label
            try:
                sc = make_scenario(sem, "B", teachers_b, subjects, seed=1, n_days=n_days, first_grade_days=fg, flex=flex,
                                   log=log, tt_time=tt_time)
            except RuntimeError as e:
                log(f"  {e}")
                order.pop()
                continue
            sc.examiners = assign_examiners(sc, seed=1)
            o = run_one(sc, excluded_b, lim_b, 1, log)
            ex = []
            if o["res"]["status"] != "OK":
                why = o["res"].get("reason", "")
                log(f"  하루 블록 4 불가: {why} → 복도 듀티를 날마다 고르게 나눈 시간표로 다시 풂")
                o2 = None
                try:
                    sc2 = make_scenario(sem, "B", teachers_b, subjects, seed=1, n_days=n_days, first_grade_days=fg, flex=flex,
                                        log=log, tt_time=tt_time, corridor_balance=True)
                    sc2.examiners = assign_examiners(sc2, seed=1)
                    o2 = run_one(sc2, excluded_b, lim_b, 1, log)
                except RuntimeError as e:
                    log(f"  {e}")
                if o2 and o2["res"]["status"] == "OK":
                    o, sc = o2, sc2
                    ex.append(f"처음 만든 시간표로는 하루 블록 4에서 배정할 수 없었다({why}). "
                              "일차별 복도 듀티가 복도전담 4인의 하루 여유를 넘지 않게 시간표를 다시 짜서 푼 결과다.")
                else:
                    why2 = o2["res"].get("reason", "") if o2 else "복도 균형 시간표를 만들지 못함"
                    log(f"  복도 균형 시간표로도 불가: {why2} → 5까지 허용해 다시 풂")
                    s5 = copy.copy(sc)
                    s5.block_cap = 5
                    s5.title = sc.title + " — 하루 블록 5 허용"
                    o5 = run_one(s5, excluded_b, lim_b, 1, log)
                    if o5["res"]["status"] == "OK":
                        o = o5
                        names[key] += " (블록 5 허용)"
                        ex.append(f"하루 블록 상한 4로는 배정할 수 없어({why} / 복도 균형 시간표: {why2}) 5까지 허용한 결과다. "
                                  "H5 위반으로 표시되는 인원이 곧 블록 5를 맡는 사람이다.")
            ti = sc.tt_info
            ex.append(("마지막 시험이 끝난 학년은 바로 하교한다고 보았다(대기 자습 없음). " if flex else
                       "학년마다 매일 7교시에 시험이 있어 7교시까지 남는다. ")
                      + ("1학년 정상수업이 이틀이라 수업환산도 이틀치다. " if n_days - fg == 2 else "")
                      + ("1학년 정상수업일이 없어 수업환산이 붙지 않는다. " if n_days == fg else ""))
            ex.append(f"시간표 배치안은 생성기가 만든 것이다(용량 초과 최소화 {ti['status']}, 하루 블록 4 기준 일차별 초과분 {ti['over']}). "
                      + ("3학년 과목의 출제교사는 3학년 담당 교사 중에서 가상으로 배정하고 모자라는 인원만 명단 밖으로 보았다."
                         if extra3 else "3학년 과목의 출제교사는 명단 밖 교사로 보아 입회 부담을 넣지 않았다."))
            runs[key], extras[key] = o, ex

        header, rows = overview_rows(order, runs, names)

        # ── 마크다운 ──
        L = [f"# 2027학년도 {sem}학기 시험감독 편성 시뮬레이션", "",
             f"2인 감독 체제 · 가용 {n_seats}자리({len(teachers)}명, 합석 1쌍)"
             + (f", 3학년 포함 시험은 3학년 담임 등 {len(extra3)}명을 더해 {n_seats_b}자리" if extra3 else "")
             + " · 출제교사와 시험 시간표는 가정값(README 참조).",
             "기본 안은 마지막 날을 포함해 매일 7교시까지 남는 형태(원형)다.", ""]
        for n in notes:
            L.append(f"- {n}")
        L += ["", "## (3) 2026년 대비 비교표", "", md_table(header, rows), "",
              "- 총부담 분포·평균은 합석 자리를 1자리로 합친 자리 수 기준, 하루 블록 인원은 2026 표와 같이 사람 수 기준.",
              "- 총 듀티의 괄호는 시험 + 복도 + 자습. 하루 과목 수는 일차 순서.",
              "- 하루 평균 부담 = 1인당 평균 총부담 ÷ 시험 일수, 최다 부담자의 하루 평균 = 총부담 최댓값 ÷ 시험 일수.", ""]
        if seed_rows:
            L += ["### 가상 출제교사를 바꿔 본 결과 (3학년 미실시 4일)", "",
                  "출제교사가 확정되지 않아 무작위로 배정했으므로, 배정을 바꿔도 수준이 유지되는지 확인했다.", "",
                  md_table(["시드", "총부담 합계", "총부담 분포", "폭", "하루 블록 4인 수", "하루 블록 5+", "하드 위반"], seed_rows), ""]
        for k in order:
            o = runs[k]
            L.append(scenario_md(o["sc"], o["res"], o["summ"], o["checks"], o["cap_rows"], extras[k]))
        suffix = "" if not only else "-일부"
        with open(os.path.join(args.out, f"{sem}학기{suffix}.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(L))

        # ── 엑셀 ──
        wb = new_workbook()
        add_summary_sheet(wb, f"2027학년도 {sem}학기 시험감독 편성 시뮬레이션 — 2026년 대비 비교", header, rows,
                          notes=["※ 출제교사·시험 시간표는 가정값이다(README 참조). 기본 안은 매일 7교시까지 남는 형태다.",
                                 "※ 하루 평균 부담 = 1인당 평균 총부담 ÷ 시험 일수, 최다 부담자의 하루 평균 = 총부담 최댓값 ÷ 시험 일수."] + notes,
                          widths=[30, 14, 46, 20, 10, 48, 6, 10, 10, 12, 10, 10, 20])
        tags = {"A": "3학년미실시", "B4원": "4일원형", "B4단": "4일단축", "B4단1": "4일단축(1학년4일)", "B5원": "5일원형",
                "B5단3": "5일단축(1학년3일)", "B5단4": "5일단축(1학년4일)"}
        for k in order:
            o = runs[k]
            add_scenario_sheets(wb, tags[k], o["sc"], o["res"], o["summ"], o["checks"], o["cap_rows"])
        print_setup(wb)
        wb.save(os.path.join(args.out, f"{sem}학기{suffix}.xlsx"))

        digest[sem] = {k: dict(name=names[k], status=o["res"]["status"], reason=o["res"].get("reason"), block_cap=o["sc"].block_cap,
                               shape=shape(o["sc"]),
                               summ={kk: vv for kk, vv in (o["summ"] or {}).items() if kk not in ("rows", "seat_total")},
                               violations={c: len(v) for c, _, v in o["checks"]},
                               capacity=o["cap_rows"], tt=getattr(o["sc"], "tt_info", None),
                               stages=str(o["res"].get("block_stage")), soft=str(o["res"].get("soft")))
                       for k, o in runs.items()}
        digest[sem]["seeds"] = seed_rows
        digest[sem]["overview"] = [header] + rows
        log("완료")
        with open(os.path.join(args.out, f"digest-{sem}학기{suffix}.json"), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in digest.items() if k in (sem, "calibration")}, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
