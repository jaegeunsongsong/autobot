# -*- coding: utf-8 -*-
"""6차시 보충: 모집단·표본 용어를 숫자 하나로 보는 5장짜리 미니 슬라이드. make_slides.py의 부품을 그대로 쓴다.
사용: python3 make_terms_mini.py --out-dir <폴더> [--assets <dir>]"""
import argparse, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from make_slides import Deck, render, ul, ol, table, box, cols, BLUE, ORANGE, INK, MUTED

def people_svg():
    scores = [2, 4, 6, 8, 10]
    names = ["A", "B", "C", "D", "E"]
    picked = {1, 2, 3}
    W, H = 520, 230
    out = ['<svg class="fig" viewBox="0 0 %d %d" width="%d" height="%d" xmlns="http://www.w3.org/2000/svg">' % (W, H, W, H)]
    out.append('<rect x="8" y="30" width="504" height="120" rx="14" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="7 5"/>' % BLUE)
    out.append('<text x="18" y="22" font-size="19" font-weight="700" fill="%s">모집단 (5명 전체)</text>' % BLUE)
    for i, (nm, sc) in enumerate(zip(names, scores)):
        cx = 60 + i * 100
        col = ORANGE if i in picked else BLUE
        out.append('<circle cx="%d" cy="78" r="30" fill="%s" fill-opacity="%s"/>' % (cx, col, "1" if i in picked else "0.35"))
        out.append('<text x="%d" y="86" font-size="24" font-weight="700" fill="%s" text-anchor="middle">%d</text>' % (cx, "#fff" if i in picked else INK, sc))
        out.append('<text x="%d" y="135" font-size="17" fill="%s" text-anchor="middle">%s</text>' % (cx, MUTED, nm))
    out.append('<path d="M160 160 L260 192 L360 160" fill="none" stroke="%s" stroke-width="2"/>' % ORANGE)
    out.append('<text x="260" y="222" font-size="20" font-weight="700" fill="%s" text-anchor="middle">표본 (임의로 뽑은 3명) : 4, 6, 8</text>' % ORANGE)
    out.append("</svg>")
    return "".join(out)

def deck():
    d = Deck("6차시 보충", "모집단과 표본 — 용어를 숫자 하나로")
    d.slide("한 모둠 5명의 쪽지시험 점수로 용어 전부 보기", cols(
        ul(["어느 모둠 5명의 쪽지시험 점수(10점 만점): <b>2, 4, 6, 8, 10</b> → 이것이 <b>모집단</b>",
            "이 중 3명을 임의로 뽑았더니 <b>4, 6, 8</b> → 이것이 <b>표본</b> (크기 n = 3)",
            "같은 이름의 양이 <b>두 벌</b> 있다. 모집단 것은 $m,\\ \\sigma^2,\\ \\sigma,\\ p$, 표본 것은 $\\bar X,\\ S^2,\\ S,\\ \\hat p$"]) +
        box("계산을 눈으로 보려고 모집단을 5명으로 줄였다. 실제로는 모집단이 커서 다 잴 수 없을 때 표본을 뽑는다.", "gray"),
        people_svg(), ratio=(1.15, 1)), "상황")

    d.slide("① 평균 — 재료만 다르다", cols(
        box(r"<b>모평균</b> (5명 전체)<br>$m=\dfrac{2+4+6+8+10}{5}=6$", "blue") +
        box(r"<b>표본평균</b> (뽑힌 3명)<br>$\bar X=\dfrac{4+6+8}{3}=6$", ""),
        ul(["둘 다 \"더해서 개수로 나눈다\". 다른 점은 <b>재료</b>뿐: 전체 5개냐, 뽑힌 3개냐.",
            "다른 표본 (2, 4, 6)을 뽑았다면 $\\bar X=4$. 표본평균은 <b>표본마다 달라지는 확률변수</b>, 모평균은 (몰라도) <b>고정된 상수</b>.",
            "이번엔 우연히 $\\bar X=m=6$. 늘 같지는 않다."])), "평균")

    d.slide("② 분산·표준편차 — 분모가 다르다", cols(
        box(r"<b>모분산</b> (평균 6에서 잰 편차, 5로 나눔)<br><span class='small'>편차 −4, −2, 0, 2, 4 → 제곱 16, 4, 0, 4, 16</span><br>$\sigma^2=\dfrac{16+4+0+4+16}{5}=\dfrac{40}{5}=8$<br>"
            r"모표준편차 $\sigma=\sqrt8=2\sqrt2\approx2.8$", "blue") +
        box(r"<b>표본분산</b> (표본평균 6에서 잰 편차, <span class='ans'>3−1</span>로 나눔)<br><span class='small'>편차 −2, 0, 2 → 제곱 4, 0, 4</span><br>$S^2=\dfrac{4+0+4}{3-1}=\dfrac{8}{2}=4$<br>"
            r"표본표준편차 $S=\sqrt4=2$ <span class='muted'>(3으로 나눴다면 8/3 ≈ 2.7)</span>", ""),
        ul(["표본은 진짜 평균 m이 아니라 <b>표본 자신의 평균 $\\bar X$</b>에서 편차를 잰다. $\\bar X$는 편차 제곱합을 가장 작게 만드는 점이라 흩어짐이 <b>실제보다 작게</b> 잡힌다.",
            "그 손해를 메우려고 <b>n−1</b>로 나눈다. 그래야 여러 표본에서 평균을 내면 $S^2$이 $\\sigma^2$과 같아진다: $E(S^2)=\\sigma^2$.",
            "표본마다 값이 다르다: (2, 6, 10)이면 $S^2=16$, (2, 4, 6)이면 $S^2=4$. 하나하나는 8보다 크기도 작기도 하지만 <b>평균적으로 8</b>."]),
        ratio=(1.25, 1)), "분산")

    d.slide("③ 비율 — \"6점 이상이면 통과\"라고 하자", cols(
        box(r"<b>모비율</b> (5명 중 통과한 사람의 비율)<br>통과: 6, 8, 10 → $p=\dfrac{3}{5}=0.6$", "blue") +
        box(r"<b>표본비율</b> (뽑힌 3명 중 통과한 사람의 비율)<br>통과: 6, 8 → $X=2$, $\hat p=\dfrac{X}{n}=\dfrac{2}{3}$", ""),
        ul(["$X$는 \"표본 n명 중 그 특성을 가진 사람 수\". 표본비율은 그것을 n으로 나눈 것.",
            "다른 표본 (2, 4, 6)이면 $\\hat p=\\dfrac13$. 표본비율도 <b>표본마다 달라지는 확률변수</b>, 모비율은 고정된 상수.",
            "6차시 뒷부분: $X\\sim B(n,p)$ 이므로 $E(\\hat p)=p$, $V(\\hat p)=\\dfrac{pq}{n}$."])), "비율")

    d.slide("정리 — 같은 이름, 두 벌의 값", table(
        ["", "모집단 (2, 4, 6, 8, 10)", "표본 (4, 6, 8)", "성격"], [
        ["평균", "$m=6$", r"$\bar X=6$", "모집단 값은 <b>상수</b>"],
        ["분산", r"$\sigma^2=8$ <span class='muted'>(5로 나눔)</span>", r"$S^2=4$ <span class='muted'>(3−1로 나눔)</span>", "(모를 뿐 고정)"],
        ["표준편차", r"$\sigma=2\sqrt2$", "$S=2$", "표본 값은 <b>확률변수</b>"],
        ["비율", r"$p=\dfrac35$", r"$\hat p=\dfrac23$", "(표본마다 다름)"]], "left") +
        box("우리가 아는 것은 오른쪽(표본 값)뿐이고, 알고 싶은 것은 가운데(모집단 값)다. 표본 값으로 모집단 값을 추측하는 것이 <b>통계적 추정</b>. "
            "그러려면 먼저 \"표본평균은 얼마나 흔들리나?\"를 알아야 한다 → 다음 슬라이드(도입 ③)로.", "blue"), "정리")
    return d

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out-dir", required=True); ap.add_argument("--assets", default=None)
    a = ap.parse_args(); out = pathlib.Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    print(render(deck(), out / "보충슬라이드-모집단과-표본-용어-예시.html", a.assets), "slides")
