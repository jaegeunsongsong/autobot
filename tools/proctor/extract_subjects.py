"""2027 시수배당 엑셀(기초자료)에서 과목 목록을 뽑아 data/subjects_2027.csv 로 저장한다.

엑셀 왼쪽 표(A~F열)는 1학기, 오른쪽 표(H~M열)는 2학기다.
지필 대상 여부와 출제교사 수는 엑셀에 없으므로 아래 규칙으로 채운다(README의 가정 목록 참조).
"""
import csv
import math
import re
import sys

import openpyxl

# 지필평가를 치르지 않는 것으로 본 교과(군). 2026 2학기 실적 시간표에 없던 교과와 같다.
NO_EXAM_GROUPS = {"체육", "예술", "교양", "창체"}
NO_EXAM_NAMES = {"과학탐구실험1", "과학탐구실험2"}
HOURS_PER_EXAMINER = 16  # 출제교사 수 = ceil(주당 시수 / 16)


def rows(ws, cols, semester):
    for r in range(3, ws.max_row + 1):
        kind, group, name, rooms, units = (ws.cell(r, c).value for c in cols)
        if not name or not kind:
            continue
        m = re.match(r"(\d)학년\s*(.*)", str(kind))
        if not m:
            continue
        grade, sel = int(m.group(1)), m.group(2).strip()
        rooms, units = int(rooms), int(units)
        exam = not (group in NO_EXAM_GROUPS or name in NO_EXAM_NAMES)
        yield {
            "학기": semester,
            "학년": grade,
            "구분": sel,
            "교과군": group,
            "과목": str(name).strip(),
            "분반수": rooms,
            "단위수": units,
            "지필": "Y" if exam else "N",
            "출제교사수": max(1, math.ceil(rooms * units / HOURS_PER_EXAMINER)) if exam else 0,
        }


def main(xlsx, out):
    ws = openpyxl.load_workbook(xlsx, data_only=False).worksheets[0]
    data = list(rows(ws, (1, 2, 3, 4, 5), 1)) + list(rows(ws, (8, 9, 10, 11, 12), 2))
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    print(f"{len(data)} rows -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
