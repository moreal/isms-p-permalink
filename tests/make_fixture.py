"""테스트용 가짜 PDF를 만듭니다. 내용은 시험용으로 지어낸 문장이며 실제 인증기준이 아닙니다.

안내서와 비슷한 모양(목차의 점선, 머리글/쪽번호, 항목마다 '라벨 | 내용' 표,
표 아래 세부 설명/결함사례 본문, 본문 속 다른 항목 번호 언급)을 흉내 냅니다.
"""
import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_PATHS = [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]


def font():
    for p in FONT_PATHS:
        if Path(p).exists():
            pdfmetrics.registerFont(TTFont("K", p, subfontIndex=0) if p.endswith(".ttc") else TTFont("K", p))
            return "K"
    raise SystemExit("한글 글꼴이 없습니다")


def spec(variant: str):
    """(영역, 분야, 항목) 구조. variant='new'이면 항목 하나 바뀌고, 하나 빠지고, 하나 늘어납니다."""
    items = {
        "1": ("시험 영역 가", {
            "1.1": ("시험 분야 하나", ["1.1.1", "1.1.2"]),
            "1.2": ("시험 분야 둘", ["1.2.1"]),
        }),
        "2": ("시험 영역 나", {
            "2.1": ("시험 분야 셋", ["2.1.1", "2.1.2"] + (["2.1.3"] if variant == "new" else [])),
        }),
    }
    if variant == "new":
        items["1"][1]["1.2"] = ("시험 분야 둘", [])
        del items["1"][1]["1.2"]
    return items


def build(out: Path, variant: str):
    k = font()
    st = ParagraphStyle("b", fontName=k, fontSize=10, leading=15)
    h1 = ParagraphStyle("h1", fontName=k, fontSize=16, leading=22)
    h2 = ParagraphStyle("h2", fontName=k, fontSize=13, leading=18)
    story = [Paragraph("시험용 인증기준 문서", h1), PageBreak(), Paragraph("목 차", h1)]
    tree = spec(variant)
    for d, (dt, secs) in tree.items():
        story.append(Paragraph(f"{d}. {dt} " + "." * 40 + " 3", st))
        for s, (stt, its) in secs.items():
            story.append(Paragraph(f"{s} {stt} " + "." * 40 + " 4", st))
            for i in its:
                story.append(Paragraph(f"{i} 시험 항목 {i.replace(".", "-")} " + "." * 40 + " 5", st))
    for d, (dt, secs) in tree.items():
        story += [PageBreak(), Paragraph(f"{d}. {dt}", h1)]
        for s, (stt, its) in secs.items():
            story += [Spacer(1, 8), Paragraph(f"{s} {stt}", h2)]
            for i in its:
                crit = f"조직은 시험 항목 {i.replace(".", "-")}에 대한 절차를 수립하고 정기적으로 점검하여야 한다."
                if variant == "new" and i == "1.1.2":
                    crit = f"조직은 시험 항목 {i.replace(".", "-")}에 대한 절차를 수립하고 연 1회 이상 점검하여야 한다."
                long_crit = crit + " 이 문장은 표 안에서 여러 줄로 감기도록 일부러 길게 쓴 시험용 문장입니다."
                rows = [
                    [Paragraph("항목", st), Paragraph(f"{i} 시험 항목 {i.replace(".", "-")}", st)],
                    [Paragraph("인증기준", st), Paragraph(long_crit, st)],
                    [Paragraph("주요 확인사항", st), Paragraph(
                        f"○ 첫째 확인사항: {i} 절차 문서가 있는가?<br/>○ 둘째 확인사항: 점검 결과를 기록하고 있는가?", st)],
                    [Paragraph("관련 법규", st), Paragraph("• 시험법 제1조<br/>• 시험법 시행령 제2조", st)],
                ]
                t = Table(rows, colWidths=[90, 380])
                t.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, "black"),
                    ("VALIGN", (0, 0), (0, -1), "MIDDLE"),
                ]))
                story += [Spacer(1, 6), Paragraph(f"{i} 시험 항목 {i.replace(".", "-")}", h2), t, Spacer(1, 4),
                          Paragraph("세부 설명", h2),
                          Paragraph(f"이 항목은 2.1.1 시험 항목과 함께 보아야 합니다. {i} 설명 본문입니다.", st),
                          Paragraph("결함사례", h2),
                          Paragraph("- 절차 문서가 없는 경우", st),
                          Paragraph("- 점검 기록이 없는 경우", st)]

    def deco(c, doc):
        c.setFont(k, 8)
        c.drawString(40, A4[1] - 30, "시험용 인증기준 문서 머리글")
        c.drawString(A4[0] / 2, 25, str(doc.page))

    SimpleDocTemplate(str(out), pagesize=A4).build(story, onFirstPage=deco, onLaterPages=deco)


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "old")
