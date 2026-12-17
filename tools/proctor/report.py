"""결과 출력 — 의뢰서 §11 형식의 마크다운과 엑셀."""
from __future__ import annotations

from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core import CLASSES_2027, FIRST_PERIOD, grade_span

BASE_2026 = {
    "총 듀티": "302", "총부담 합계": "366", "총부담 분포": "10회 32명 / 9회 4명 (+합석 자리 10)", "총부담 폭": "1",
    "하루 블록 4인 수": "14", "하루 블록 5+": "0", "하드 제약 위반": "0",
}


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def exam_label(e):
    """동시 실시 과목은 과목별 시험실 번호를 붙인다."""
    if len(e.subjects) == 1:
        return e.subjects[0].name
    parts, n = [], 0
    for s in e.subjects:
        rng = f"{n + 1}" if s.rooms == 1 else f"{n + 1}~{n + s.rooms}"
        parts.append(f"{s.name}[{rng}]")
        n += s.rooms
    return " · ".join(parts)


def examiner_label(sc, e):
    names = []
    for s in e.subjects:
        ns = list(sc.examiners.get((s.grade, s.name), []))
        if e.grade == 3 and len(ns) < s.n_ex:
            ns.append(f"(명단 밖 {s.n_ex - len(ns)}명)")
        names.append(", ".join(ns))
    return " / ".join(names)


def timetable_rows(sc):
    """일차 × 교시 격자에 학년별 과목(시험실 수)을 적는다."""
    grades = sorted({e.grade for e in sc.exams})
    header = ["일차", "교시"] + [f"{g}학년" for g in grades]
    rows = []
    by = {(e.day, e.period, e.grade): e for e in sc.exams}
    for d, day in enumerate(sc.days):
        last = max(e.period for e in sc.exams if e.day == d)
        for p in range(FIRST_PERIOD, last + 1):
            cells = []
            for g in grades:
                e = by.get((d, p, g))
                if e:
                    cells.append(f"{e.label} ({e.rooms}실)")
                elif g in day.normal_class:
                    cells.append("정상수업")
                elif p in grade_span(sc.exams, d, g):
                    cells.append("자습")
                else:
                    cells.append("")
            rows.append([day.label if p == FIRST_PERIOD else "", p] + cells)
    return header, rows


def grade_day_rows(sc, records, d, g, classes=CLASSES_2027):
    """한 일차·한 학년의 배정표 행. 반환: (머리글, 행 목록) 또는 None."""
    span = grade_span(sc.exams, d, g)
    if not span:
        return None
    n = classes[g]
    header = ["교시", "과목", "출제교사(가상)"] + [f"{i}반" for i in range(1, n + 1)] + ["복도(전반)", "복도(후반)", "자습(전반)", "자습(후반)"]
    hr = {t.homeroom[1]: t.name for t in sc.teachers if t.homeroom and t.homeroom[0] == g}
    rows = [[1, "담임시간", ""] + [hr.get(i, "3학년 담임" if g == 3 else "(담임 미정)") for i in range(1, n + 1)] + [""] * 4]
    by = {(e.day, e.period, e.grade): e for e in sc.exams}
    cell = defaultdict(dict)
    for r in records:
        if r["day"] == d and r["grade"] == g:
            cell[r["period"]][r["kind"], r["place"]] = r["name"]
    for p in span:
        e = by.get((d, p, g))
        c = cell[p]
        rooms = [f"{c['정', str(i)]} / {c['부', str(i)]}" if e and i <= e.rooms else "" for i in range(1, n + 1)]
        zones = [c.get(("복도", "전반"), ""), c.get(("복도", "후반"), ""), c.get(("자습", "전반"), ""), c.get(("자습", "후반"), "")]
        rows.append([p, exam_label(e) if e else "(자습)", examiner_label(sc, e) if e else ""] + rooms + zones)
    return header, rows


def stats_text(rows):
    """§8-3과 같은 열의 고정폭 표."""
    def pad(s, w):
        s = str(s)
        return s + " " * max(0, w - sum(2 if ord(ch) > 0x2E7F else 1 for ch in s))
    order = sorted((r for r in rows if not r["합석"]), key=lambda r: (-r["총부담"], -r["감독"], r["교사"]))
    partners = {r["합석"]: r for r in rows if r["합석"]}
    seq = []
    for r in order:
        if r["교사"] in partners:
            continue
        seq.append(r)
    for r in order:
        if r["교사"] in partners:
            seq += [r, partners[r["교사"]]]
    lines = [pad("교사", 8) + "감독 시험 복도 자습 출제 담임 수업환산 총부담 하루max  (2026 총부담)"]
    for r in seq:
        lines.append(
            pad(r["교사"], 8) + f"{r['감독']:>3}  {r['시험']:>3}  {r['복도']:>3}  {r['자습']:>3}  "
            + f"{(r['출제'] or '-'):>3}   {'○' if r['담임'] else '-'}    {r['수업환산']:>3}     {r['총부담']:>3}     {r['하루max']:>2}"
            + f"       ({r['총부담2026']})")
    return "\n".join(lines), seq


def dist_text(s):
    return " / ".join(f"{k}회 {v}명" for k, v in s["dist"].items())


def compare_rows(cols):
    """cols: [(열 제목, summary dict 또는 None, 검증 결과, 비고)]"""
    keys = list(BASE_2026)
    rows = []
    for k in keys:
        row = [k, BASE_2026[k]]
        for _, s, checks, note in cols:
            if s is None:
                row.append(note if k == "하드 제약 위반" else "—")
                continue
            bad = [(c, len(v)) for c, _, v in checks if v]
            viol = "0" if not bad else ", ".join(f"{c} {n}건" for c, n in bad)
            if any(c == "H5" for c, _ in bad):
                viol += f" (하루 블록 5: {s['seat_block5']}자리)"
            row.append({
                "총 듀티": f"{s['duties']} (시험 {s['exam']} + 복도 {s['corridor']} + 자습 {s['study']})",
                "총부담 합계": s["total"], "총부담 분포": dist_text(s), "총부담 폭": s["spread"],
                "하루 블록 4인 수": s["block4"], "하루 블록 5+": s["block5"],
                "하드 제약 위반": viol,
            }[k])
        rows.append(row)
    return ["지표", "2026 2학기 2차"] + [c[0] for c in cols], rows


def verify_text(checks):
    lines = []
    for code, title, v in checks:
        lines.append(f"[{'x' if not v else ' '}] {code} {title}: " + ("위반 0건" if not v else f"위반 {len(v)}건"))
        lines += [f"      - {item}" for item in v[:40]]
        if len(v) > 40:
            lines.append(f"      - … 외 {len(v) - 40}건")
    return "\n".join(lines)


def capacity_table(rows):
    header = ["일차", "교시 수", "감독 듀티", "출제 입회", "수업환산", "담임 1교시", "블록 수요", "블록 용량", "여유"]
    body = [[r["day"], r["periods"], r["duties"], r["attend"], r["conv"], r["hr"], r["need"], r["cap"], r["cap"] - r["need"]] for r in rows]
    body.append(["합계", "", sum(r["duties"] for r in rows), sum(r["attend"] for r in rows), sum(r["conv"] for r in rows),
                 sum(r["hr"] for r in rows), sum(r["need"] for r in rows), sum(r["cap"] for r in rows),
                 sum(r["cap"] - r["need"] for r in rows)])
    return header, body


def scenario_md(sc, res, summ, checks, cap_rows, extra_notes=()):
    L = [f"## {sc.title}", ""]
    for n in extra_notes:
        L.append(f"> {n}")
    if extra_notes:
        L.append("")
    L += ["### 시험 시간표(배치안)", "", md_table(*timetable_rows(sc)), ""]
    L += ["### 하루 블록 수요와 용량", "", md_table(*capacity_table(cap_rows)), ""]
    if res.get("status") != "OK":
        L += [f"**배정 불가** — {res.get('reason', '')}", ""]
        return "\n".join(L)
    L += ["### (1) 감독 배정표", "",
          "시험실 칸은 `정감독 / 부감독`. 선택과목은 그 학년 1반 교실부터 분반 수만큼 쓴다. "
          "5실 이하 시험은 전반 구역에 모으고 후반 구역은 자습.", ""]
    for d, day in enumerate(sc.days):
        L += [f"#### {day.label}", ""]
        for g in (1, 2, 3):
            t = grade_day_rows(sc, res["records"], d, g)
            if t is None:
                if g in day.normal_class:
                    L += [f"**{g}학년** — 정상수업", ""]
                continue
            L += [f"**{g}학년**", "", md_table(*t), ""]
    text, _ = stats_text(summ["rows"])
    L += ["### (2) 교사별 부담 통계표", "", "```", text, "```", "",
          f"- 총부담 분포: {dist_text(summ)} (합석 자리는 두 사람을 합쳐 1자리로 셈) · 폭 {summ['spread']}",
          f"- 하루 최대 블록: 3 이하 {summ['block3']}명 / 4 {summ['block4']}명 / 5 이상 {summ['block5']}명",
          f"- 복도전담 복도 횟수: {summ['corridor_counts']}", f"- {summ['partner_note']}",
          f"- 3연속 교시(교시 3개뿐인 날 제외): {summ['triples']}건 · 같은 교사가 같은 교실에 다시 들어간 횟수: {summ['repeats']}건", ""]
    L += ["### (4) 검증 리포트", "", "```", verify_text(checks), "```", ""]
    return "\n".join(L)


# ── 엑셀 ─────────────────────────────────────────────────────────────
THIN = Side(style="thin", color="999999")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="DDE6F0")
DAY_FILL = PatternFill("solid", fgColor="F3E9D2")


def _write_table(ws, r0, header, rows, widths=None):
    for j, h in enumerate(header, 1):
        c = ws.cell(r0, j, h)
        c.font, c.fill, c.border = Font(bold=True), HEAD_FILL, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(r0 + i, j, v)
            c.border = BORDER
            c.alignment = Alignment(vertical="center", wrap_text=True, horizontal="center")
    if widths:
        for j, w in enumerate(widths, 1):
            col = get_column_letter(j)
            ws.column_dimensions[col].width = max(ws.column_dimensions[col].width or 0, w)
    return r0 + len(rows) + 1


def add_scenario_sheets(wb, tag, sc, res, summ, checks, cap_rows):
    ws = wb.create_sheet(f"{tag} 시간표")
    ws.cell(1, 1, sc.title + " — 시험 시간표(배치안)").font = Font(bold=True, size=12)
    r = _write_table(ws, 3, *timetable_rows(sc), widths=[12, 6, 34, 34, 34])
    ws.cell(r + 1, 1, "하루 블록 수요와 용량").font = Font(bold=True)
    _write_table(ws, r + 2, *capacity_table(cap_rows))
    if res.get("status") != "OK":
        ws.cell(r + 10, 1, "배정 불가: " + res.get("reason", ""))
        return
    ws = wb.create_sheet(f"{tag} 배정표")
    ws.cell(1, 1, sc.title + " — 감독 배정표 (시험실 칸: 정감독 / 부감독)").font = Font(bold=True, size=12)
    r = 3
    for d, day in enumerate(sc.days):
        for g in (1, 2, 3):
            t = grade_day_rows(sc, res["records"], d, g)
            if t is None:
                continue
            c = ws.cell(r, 1, f"{day.label} · {g}학년")
            c.font, c.fill = Font(bold=True), DAY_FILL
            r = _write_table(ws, r + 1, *t, widths=[6, 30, 18] + [15] * (len(t[0]) - 7) + [11] * 4) + 1
    ws.freeze_panes = "D3"
    ws = wb.create_sheet(f"{tag} 통계")
    _, seq = stats_text(summ["rows"])
    header = ["교사", "감독", "시험", "(정)", "(부)", "복도", "자습", "출제", "담임", "수업환산", "총부담", "하루max", "2026 감독", "2026 총부담"]
    rows = [[x["교사"], x["감독"], x["시험"], x["정"], x["부"], x["복도"], x["자습"], x["출제"] or "-", "○" if x["담임"] else "-",
             x["수업환산"], x["총부담"], x["하루max"], x["감독2026"], x["총부담2026"]] for x in seq]
    r = _write_table(ws, 1, header, rows, widths=[10] + [8] * 13)
    ws.cell(r + 1, 1, f"총부담 분포: {dist_text(summ)} · 폭 {summ['spread']} · 하루 블록 4 {summ['block4']}명 / 5 이상 {summ['block5']}명")
    ws.cell(r + 3, 1, "검증 리포트").font = Font(bold=True)
    for i, line in enumerate(verify_text(checks).split("\n")):
        ws.cell(r + 4 + i, 1, line)


def print_setup(wb):
    """인쇄할 때 표가 잘리지 않게 가로 방향·폭 맞춤으로 둔다."""
    for ws in wb.worksheets:
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_options.horizontalCentered = True


def new_workbook():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def add_summary_sheet(wb, title, header, rows, notes=(), widths=None):
    ws = wb.create_sheet("요약", 0)
    ws.cell(1, 1, title).font = Font(bold=True, size=12)
    r = _write_table(ws, 3, header, rows, widths=widths or [20] + [34] * (len(header) - 1))
    for i, n in enumerate(notes):
        ws.cell(r + 1 + i, 1, n)
