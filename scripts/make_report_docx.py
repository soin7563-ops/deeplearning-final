"""보고서 마크다운을 Word 문서로 바꾼다.

왜 코드로 만드나
  본문 11 pt 고정, 그림 삽입, 표 서식, 자료 출처 표기 같은 형식 요구사항을
  글 쓰는 모델에게 맡기면 실행할 때마다 달라진다. 그래서 모델은 내용만 쓰고,
  형식은 이 스크립트가 늘 같은 방식으로 처리한다. 재현성이 올라간다.

입력 형식 (report/final.md)
  # 제목                     문서 제목 (한 번만)
  ## 1. 절 제목               절 제목
  ### 소제목                  소절 제목
  일반 문단                   본문
  - 항목                      글머리 기호
  ![](figures/fig07_funnel.png)   그림. 바로 다음 줄에 캡션을 쓴다
  그림 7. 단계별로 남은 후보 수      그림 캡션 ('그림'으로 시작하는 줄)
  자료: experiment/counts_funnel.csv   출처 (작은 글씨로 들어간다)
  | a | b |                   표 (마크다운 파이프 표)
  |---|---|

사용법
  python -I scripts/make_report_docx.py
  python -I scripts/make_report_docx.py --input report/final.md --output report/final.docx
"""
import argparse, os, re, sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY_PT = 11          # 과제 요구사항: 본문 11 pt 고정
FONT = "맑은 고딕"
INK_SOFT = RGBColor(0x66, 0x66, 0x66)
FIG_WIDTH_CM = 15.5


def set_font(run, size=BODY_PT, bold=False, color=None, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = FONT
    if color is not None:
        run.font.color.rgb = color
    # 한글은 동아시아 글꼴을 따로 지정해야 적용된다
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)


def add_para(doc, text, size=BODY_PT, bold=False, color=None, align=None,
             space_after=6, style=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.35
    if text:
        set_font(p.add_run(text), size, bold, color)
    return p


def add_table(doc, rows):
    header, body = rows[0], rows[1:]
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, cell in enumerate(t.rows[0].cells):
        cell.text = ""
        set_font(cell.paragraphs[0].add_run(header[i]), BODY_PT - 1, bold=True)
    for r in body:
        cells = t.add_row().cells
        for i, v in enumerate(r[:len(header)]):
            cells[i].text = ""
            set_font(cells[i].paragraphs[0].add_run(v), BODY_PT - 1)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def parse_table_block(lines, i):
    """마크다운 파이프 표를 읽어 (행 목록, 다음 줄 번호)를 돌려준다."""
    rows = []
    while i < len(lines) and lines[i].strip().startswith("|"):
        raw = lines[i].strip().strip("|")
        cells = [c.strip() for c in raw.split("|")]
        if not all(set(c) <= set("-: ") for c in cells):   # 구분선은 버린다
            rows.append(cells)
        i += 1
    return rows, i


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.path.join(HERE, "report", "final.md"))
    ap.add_argument("--output", default=os.path.join(HERE, "report", "final.docx"))
    a = ap.parse_args()

    if not os.path.exists(a.input):
        sys.exit(f"입력 파일이 없다: {a.input}\n"
                 f"보고서 본문을 마크다운으로 먼저 써야 한다.")

    with open(a.input, encoding="utf-8") as f:
        lines = f.read().splitlines()

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(BODY_PT)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(2.2)
        s.left_margin = s.right_margin = Cm(2.3)

    n_fig, n_tab, missing = 0, 0, []
    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()

        if not s:
            i += 1
            continue

        if s.startswith("|"):
            rows, i = parse_table_block(lines, i)
            if rows:
                add_table(doc, rows)
                n_tab += 1
            continue

        m = re.match(r"!\[.*?\]\((.+?)\)", s)
        if m:
            rel = m.group(1)
            path = rel if os.path.isabs(rel) else os.path.join(HERE, rel)
            if os.path.exists(path):
                doc.add_picture(path, width=Cm(FIG_WIDTH_CM))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                n_fig += 1
            else:
                missing.append(rel)
                add_para(doc, f"[그림 파일을 찾지 못했다: {rel}]",
                         size=BODY_PT - 1, color=INK_SOFT,
                         align=WD_ALIGN_PARAGRAPH.CENTER)
            i += 1
            continue

        if s.startswith("# "):
            add_para(doc, s[2:].strip(), size=18, bold=True, space_after=14)
        elif s.startswith("## "):
            add_para(doc, s[3:].strip(), size=13.5, bold=True, space_after=7)
        elif s.startswith("### "):
            add_para(doc, s[4:].strip(), size=11.5, bold=True, space_after=5)
        elif s.startswith(("- ", "* ")):
            add_para(doc, s[2:].strip(), style="List Bullet", space_after=3)
        elif re.match(r"^\d+\.\s", s):
            add_para(doc, re.sub(r"^\d+\.\s", "", s), style="List Number",
                     space_after=3)
        elif s.startswith(("자료:", "출처:")):
            add_para(doc, s, size=BODY_PT - 2, color=INK_SOFT,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
        elif s.startswith(("그림 ", "표 ")):
            add_para(doc, s, size=BODY_PT - 1, bold=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
        else:
            add_para(doc, s)
        i += 1

    os.makedirs(os.path.dirname(a.output), exist_ok=True)
    doc.save(a.output)

    print(f"저장: {a.output}")
    print(f"  본문 글자 크기 {BODY_PT} pt · 그림 {n_fig}장 · 표 {n_tab}개")
    if missing:
        print(f"  !! 찾지 못한 그림 {len(missing)}개: {missing}")
        print("     figures/ 안의 실제 파일 이름과 맞는지 확인해야 한다.")


if __name__ == "__main__":
    main()
