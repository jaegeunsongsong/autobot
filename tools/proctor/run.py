"""2027 시험감독 편성 시뮬레이션 실행기.

사용법:
    python3 run.py --teachers data/private/teachers.csv --out ../../out/2027-시험감독-시뮬레이션

학기별로 시나리오 A(1·2학년), B(3학년 포함 4일), B 5일안을 풀고 마크다운·엑셀을 쓴다.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import time

from core import load_subjects, load_teachers
from model import assign_examiners, capacity_check, solve
from report import (add_scenario_sheets, add_summary_sheet, compare_rows, dist_text, md_table, new_workbook,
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
    from scenarios import FIXED_A, PAIRS, form_a
    from timetable import build_timetable
    classes = {1: 8, 2: 9, 3: 8}
    teachers, _ = load_teachers(args.teachers, classes)
    subjects = load_subjects(os.path.join(HERE, "data/subjects_2026_2-2.csv"), 2)
    seats = [t for t in teachers if not t.merged_into]
    days = form_a(2)
    exams, _ = build_timetable(days, subjects, PAIRS[2], FIXED_A[2], n_seats=len(seats),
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teachers", default=os.path.join(HERE, "data/private/teachers.csv"))
    ap.add_argument("--subjects", default=os.path.join(HERE, "data/subjects_2027.csv"))
    ap.add_argument("--excluded", default=os.path.join(HERE, "data/private/excluded.txt"))
    ap.add_argument("--out", default=os.path.join(HERE, "../../out/2027-시험감독-시뮬레이션"))
    ap.add_argument("--sems", default="1,2")
    ap.add_argument("--seeds", type=int, default=5, help="가상 출제교사를 바꿔 보는 횟수(시나리오 A)")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--no-calibrate", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    teachers, notes = load_teachers(args.teachers)
    excluded = load_excluded(args.excluded)
    n_seats = sum(1 for t in teachers if not t.merged_into)
    lim_a = (10, 10, 20, 20) if args.fast else (30, 30, 90, 90)
    lim_b = (20, 20, 30, 30) if args.fast else (60, 60, 120, 150)
    digest = {}
    if not args.no_calibrate:
        t00 = time.time()
        digest["calibration"] = calibrate(args, excluded, lambda s: print(f"[재현 {time.time() - t00:5.0f}s] {s}", flush=True))
        print("[재현]", digest["calibration"], flush=True)

    for sem in (int(s) for s in args.sems.split(",") if s):
        t0 = time.time()
        log = lambda s: print(f"[{sem}학기 {time.time() - t0:5.0f}s] {s}", flush=True)
        subjects = load_subjects(args.subjects, sem)
        runs = {}

        log("시나리오 A")
        sc = make_scenario(sem, "A", teachers, subjects, seed=1, log=log)
        sc.examiners = assign_examiners(sc, seed=1)
        runs["A"] = run_one(sc, excluded, lim_a, 1, log)

        seed_rows = []
        for seed in range(1, args.seeds + 1):
            if seed == 1:
                o = runs["A"]
            else:
                log(f"시나리오 A — 가상 출제교사 시드 {seed}")
                s2 = copy.copy(sc)
                s2.examiners = assign_examiners(s2, seed=seed)
                o = run_one(s2, excluded, (10, 10, 30, 10), seed, lambda s: None)
            if o["summ"]:
                viol = sum(len(v) for _, _, v in o["checks"])
                seed_rows.append([seed, o["summ"]["total"], dist_text(o["summ"]), o["summ"]["spread"],
                                  o["summ"]["block4"], o["summ"]["block5"], viol])
            else:
                seed_rows.append([seed, "—", "배정 불가", "—", "—", "—", "—"])

        log("시나리오 B (4일, 하루 블록 4)")
        sc = make_scenario(sem, "B", teachers, subjects, seed=1, log=log, tt_time=60 if args.fast else 150)
        sc.examiners = assign_examiners(sc, seed=1)
        runs["B4"] = run_one(sc, excluded, lim_b, 1, log)
        if runs["B4"]["res"]["status"] != "OK":
            log("시나리오 B (4일, 하루 블록 5 허용)")
            s5 = copy.copy(sc)
            s5.block_cap = 5
            s5.title = sc.title + " — 하루 블록 5 허용"
            runs["B5"] = run_one(s5, excluded, lim_b, 1, log)

        log("시나리오 B 5일안 (하루 블록 4)")
        sc = make_scenario(sem, "B", teachers, subjects, seed=1, extra_day=True, log=log, tt_time=60 if args.fast else 150)
        sc.examiners = assign_examiners(sc, seed=1)
        runs["B5일"] = run_one(sc, excluded, lim_b, 1, log)

        # ── 비교표 ──
        names = {"A": "시나리오 A", "B4": "시나리오 B (4일·블록 4)", "B5": "시나리오 B (4일·블록 5 허용)", "B5일": "시나리오 B 5일안 (블록 4)"}
        cols = []
        for k in ("A", "B4", "B5", "B5일"):
            if k not in runs:
                continue
            o = runs[k]
            note = ""
            if o["summ"] is None:
                note = "배정 불가"
            cols.append((names[k], o["summ"], o["checks"], note))
        header, rows = compare_rows(cols)

        # ── 마크다운 ──
        L = [f"# 2027학년도 {sem}학기 시험감독 편성 시뮬레이션", "",
             f"2인 감독 체제 · 가용 {n_seats}자리({len(teachers)}명, 합석 1쌍) · 출제교사와 시험 시간표는 가정값(README 참조).", ""]
        for n in notes:
            L.append(f"- {n}")
        L += ["", "## (3) 2026년 대비 비교표", "", md_table(header, rows), "",
              "- 총부담 분포·폭은 합석 자리를 1자리로 합쳐 37자리 기준, 하루 블록 인원은 2026 표와 같이 38명 기준.", ""]
        L += ["### 가상 출제교사를 바꿔 본 결과 (시나리오 A)", "",
              "출제교사가 확정되지 않아 무작위로 배정했으므로, 배정을 바꿔도 수준이 유지되는지 확인했다.", "",
              md_table(["시드", "총부담 합계", "총부담 분포", "폭", "하루 블록 4인 수", "하루 블록 5+", "하드 위반"], seed_rows), ""]
        for k in ("A", "B4", "B5", "B5일"):
            if k not in runs:
                continue
            o = runs[k]
            extra = []
            if k == "B5":
                extra.append("하루 블록 상한 4로는 배정이 불가능해 5까지 허용한 결과다. H5 위반으로 표시되는 인원이 곧 블록 5를 맡는 사람이다.")
            if k == "B5일":
                extra.append("2026 2학기 1차 형태에 월요일 하루(2·3학년만 시험, 1학년 정상수업)를 더한 변형. 정상수업이 이틀이라 수업환산도 이틀치다.")
            if k.startswith("B"):
                ti = o["sc"].tt_info
                extra.append(f"시간표 배치안은 생성기가 만든 것이다(용량 초과 최소화 {ti['status']}, 하루 블록 4 기준 일차별 초과분 {ti['over']}). "
                             "3학년 과목의 출제교사는 명단 밖 교사로 보아 입회 부담을 넣지 않았다.")
            L.append(scenario_md(o["sc"], o["res"], o["summ"], o["checks"], o["cap_rows"], extra))
        with open(os.path.join(args.out, f"{sem}학기.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(L))

        # ── 엑셀 ──
        wb = new_workbook()
        add_summary_sheet(wb, f"2027학년도 {sem}학기 시험감독 편성 시뮬레이션 — 2026년 대비 비교", header, rows,
                          notes=["※ 출제교사·시험 시간표는 가정값이다(README 참조)."] + notes)
        tags = {"A": "A", "B4": "B(블록4)", "B5": "B(블록5)", "B5일": "B5일안"}
        for k in ("A", "B4", "B5", "B5일"):
            if k in runs:
                o = runs[k]
                add_scenario_sheets(wb, tags[k], o["sc"], o["res"], o["summ"], o["checks"], o["cap_rows"])
        print_setup(wb)
        wb.save(os.path.join(args.out, f"{sem}학기.xlsx"))

        digest[sem] = {k: dict(status=o["res"]["status"], reason=o["res"].get("reason"),
                               summ={kk: vv for kk, vv in (o["summ"] or {}).items() if kk not in ("rows", "seat_total")},
                               violations={c: len(v) for c, _, v in o["checks"]},
                               capacity=o["cap_rows"], tt=getattr(o["sc"], "tt_info", None),
                               stages=str(o["res"].get("block_stage")), soft=str(o["res"].get("soft")))
                       for k, o in runs.items()}
        digest[sem]["seeds"] = seed_rows
        log("완료")
    with open(os.path.join(args.out, "digest.json"), "w", encoding="utf-8") as f:
        json.dump(digest, f, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
