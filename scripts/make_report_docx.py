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
# 그림 13장이 본문 세로 공간을 많이 먹는다. 15.5 cm에서는 그림만으로 4.6쪽이다.
# 글씨가 작아 읽기 어려워지지 않는 선에서 줄였다.
FIG_WIDTH_CM = 12.0     # 좁게 그린 그림의 최소 폭
MAX_FIG_CM = 16.0       # 본문 폭. 이보다 넓게는 못 넣는다
MIN_SCALE = 0.62        # 원본 치수 대비 축척 하한. 축 글씨가 이 아래로 작아지면
                        # 처음 보는 사람이 읽지 못한다
# 표와 캡션, 자료 줄에 쓰는 크기. 과제가 고정하라고 한 것은 '본문' 11 pt이고,
# 표·캡션은 본문이 아니다. 열이 많은 표는 11 pt에서 칸마다 줄바꿈이 생겨
# 행 하나가 서너 줄로 불어난다. 한 단계 줄이면 그 줄바꿈이 사라진다.
TABLE_PT = 9.5
PAGE_CAP = 20         # 과제 요구사항: 최대 20장


def set_font(run, size=BODY_PT, bold=False, color=None, italic=False):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.name = FONT
    if color is not None:
        run.font.color.rgb = color
    # 한글은 동아시아 글꼴을 따로 지정해야 적용된다
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)


# **굵게** 와 `코드` 를 집어내는 식. 둘 다 마크다운 표기이므로 Word에서는
# 표기 문자를 지우고 서식으로 바꿔야 한다. 그대로 두면 본문에 별표가 찍힌다.
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def add_runs(p, text, size=BODY_PT, bold=False, color=None):
    """한 문단에 글을 넣되 **굵게**와 `코드` 표기를 서식으로 바꾼다."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            set_font(p.add_run(part[2:-2]), size, True, color)
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            set_font(p.add_run(part[1:-1]), size, bold, color)
        else:
            set_font(p.add_run(part), size, bold, color)


def add_para(doc, text, size=BODY_PT, bold=False, color=None, align=None,
             space_after=6, style=None):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.35
    if text:
        add_runs(p, text, size, bold, color)
    return p


def place_width_cm(doc, path):
    """그림을 몇 cm로 넣을지 정한다.

    모든 그림을 같은 폭으로 넣으면, 원래 넓게 그린 그림일수록 많이 줄어들어
    축 글씨가 작아진다. 그래서 폭이 아니라 **축척의 하한**을 지킨다. 원본
    치수의 MIN_SCALE배 아래로는 줄이지 않고, 대신 본문 폭을 넘지 않게 한다.
    좁게 그린 그림은 너무 작아지지 않도록 최소 폭을 준다.
    """
    shape = doc.add_picture(path)          # 폭을 주지 않으면 원본 치수로 들어온다
    nominal = shape.width.cm
    probe = doc.paragraphs[-1]._element     # 재 본 뒤 임시 문단은 지운다
    probe.getparent().remove(probe)
    return min(MAX_FIG_CM, max(FIG_WIDTH_CM, nominal * MIN_SCALE))


def tighten(cell):
    """표 칸의 문단 여백을 없앤다.

    기본 문단 여백이 칸마다 들어가면 행 하나가 8 pt씩 두꺼워진다. 표가
    스무 개 가까이 되면 그것만으로 두 쪽이 늘어난다. 글자 크기는 그대로
    두고 빈 공간만 줄인다.
    """
    pf = cell.paragraphs[0].paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = 1.0


def add_table(doc, rows):
    header, body = rows[0], rows[1:]
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, cell in enumerate(t.rows[0].cells):
        cell.text = ""
        add_runs(cell.paragraphs[0], header[i], TABLE_PT, bold=True)
        tighten(cell)
    for r in body:
        cells = t.add_row().cells
        for i, v in enumerate(r[:len(header)]):
            cells[i].text = ""
            add_runs(cells[i].paragraphs[0], v, TABLE_PT)
            tighten(cells[i])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def count_pages_via_powershell(path):
    """pywin32가 없을 때 PowerShell로 같은 것을 물어본다.

    쪽수를 재는 데 필요한 것은 Word이지 파이썬 꾸러미가 아니다. 계산 환경에
    pywin32가 없다는 이유로 20쪽 상한 확인을 건너뛰지 않기 위한 우회로다.
    """
    if os.name != "nt":
        return None
    import subprocess
    ps = (
        "$w=New-Object -ComObject Word.Application; $w.Visible=$false; "
        f"$d=$w.Documents.Open('{os.path.abspath(path)}',$false,$true); "
        "$d.ComputeStatistics(2); $d.Close($false); $w.Quit()"
    )
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive",
                              "-Command", ps],
                             capture_output=True, text=True, timeout=180)
        nums = [int(x) for x in re.findall(r"\d+", out.stdout)]
        return nums[0] if nums else None
    except Exception:
        return None


def count_pages(path):
    """만들어진 문서가 몇 쪽인지 Word에게 물어본다.

    20쪽 상한은 과제의 하드 조건인데, 글자 수로는 가늠이 되지 않는다. 사람이
    문서를 열어 보지 않으면 조용히 넘어가므로 변환할 때마다 센다. Word가 없는
    환경(교수님 PC가 아닐 수 있다)에서는 None을 돌려주고 멈추지 않는다.
    """
    try:
        import win32com.client            # pywin32
    except ImportError:
        return count_pages_via_powershell(path)
    word = None
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        d = word.Documents.Open(os.path.abspath(path), ReadOnly=True)
        n = int(d.ComputeStatistics(2))   # 2 = wdStatisticPages
        d.Close(False)
        return n
    except Exception:
        return None
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass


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
    # Word 기본 서식은 줄 간격 1.08에 문단 뒤 8 pt를 더한다. 문단마다 붙는
    # 그 여백이 20쪽 제한을 밀어 올린다. 간격은 코드가 문단 종류별로 직접
    # 정하므로 기본값은 0으로 내린다. 글자 크기는 11 pt 그대로다.
    st.paragraph_format.line_spacing = 1.0
    st.paragraph_format.space_before = Pt(0)
    st.paragraph_format.space_after = Pt(0)
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(2.2)
        s.left_margin = s.right_margin = Cm(2.3)

    n_fig, n_tab, missing = 0, 0, []
    # 마크다운에서 문단을 나누는 것은 줄바꿈이 아니라 빈 줄이다. 줄마다 문단을
    # 만들면 한 문단이 네댓 개로 쪼개져 줄마다 여백이 붙고, 글이 들쭉날쭉해지며
    # 쪽수가 늘어난다. 그래서 빈 줄이나 다른 종류의 줄을 만날 때까지 모았다가
    # 한 문단으로 넣는다. 그림 캡션도 두 줄에 걸쳐 쓸 수 있게 같이 모은다.
    buf, buf_kind = [], None

    def flush():
        if not buf:
            return
        text = " ".join(buf)
        if buf_kind == "caption":
            add_para(doc, text, size=TABLE_PT, bold=True,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
        elif buf_kind == "bullet":
            add_para(doc, text[2:].strip(), style="List Bullet", space_after=3)
        elif buf_kind == "number":
            add_para(doc, re.sub(r"^\d+\.\s", "", text), style="List Number",
                     space_after=3)
        else:
            add_para(doc, text)
        buf.clear()

    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()

        if not s:
            flush()
            buf_kind = None
            i += 1
            continue

        if s.startswith("|"):
            flush()
            buf_kind = None
            rows, i = parse_table_block(lines, i)
            if rows:
                add_table(doc, rows)
                n_tab += 1
            continue

        m = re.match(r"!\[.*?\]\((.+?)\)", s)
        if m:
            flush()
            buf_kind = None
            rel = m.group(1)
            path = rel if os.path.isabs(rel) else os.path.join(HERE, rel)
            if os.path.exists(path):
                doc.add_picture(path, width=Cm(place_width_cm(doc, path)))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                n_fig += 1
            else:
                missing.append(rel)
                add_para(doc, f"[그림 파일을 찾지 못했다: {rel}]",
                         size=TABLE_PT, color=INK_SOFT,
                         align=WD_ALIGN_PARAGRAPH.CENTER)
            i += 1
            continue

        if s.startswith("# "):
            flush(); buf_kind = None
            add_para(doc, s[2:].strip(), size=18, bold=True, space_after=14)
        elif s.startswith("## "):
            flush(); buf_kind = None
            add_para(doc, s[3:].strip(), size=13.5, bold=True, space_after=7)
        elif s.startswith("### "):
            flush(); buf_kind = None
            add_para(doc, s[4:].strip(), size=11.5, bold=True, space_after=5)
        elif s.startswith(("- ", "* ")):
            # 항목이 여러 줄에 걸쳐 있으면 이어 붙인다. 끊어 버리면 두 줄에
            # 걸친 **굵게** 표기가 닫히지 않아 별표가 그대로 찍힌다.
            flush()
            buf_kind = "bullet"
            buf.append(s)
        elif re.match(r"^\d+\.\s", s):
            flush()
            buf_kind = "number"
            buf.append(s)
        elif s.startswith(("자료:", "출처:")):
            flush(); buf_kind = None
            add_para(doc, s, size=BODY_PT - 2, color=INK_SOFT,
                     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
        elif s.startswith(("그림 ", "표 ")):
            flush()
            buf_kind = "caption"
            buf.append(s)
        else:
            # 캡션이 이어지는 줄이면 캡션에, 아니면 본문 문단에 붙인다
            buf.append(s)
        i += 1

    flush()

    os.makedirs(os.path.dirname(a.output), exist_ok=True)
    doc.save(a.output)

    print(f"저장: {a.output}")
    print(f"  본문 글자 크기 {BODY_PT} pt · 그림 {n_fig}장 · 표 {n_tab}개")
    if missing:
        print(f"  !! 찾지 못한 그림 {len(missing)}개: {missing}")
        print("     figures/ 안의 실제 파일 이름과 맞는지 확인해야 한다.")

    pages = count_pages(a.output)
    if pages is None:
        print(f"  쪽수: 재지 못했다 (Word가 없는 환경). 상한 {PAGE_CAP}쪽을 "
              f"사람이 직접 확인해야 한다.")
    elif pages > PAGE_CAP:
        print(f"  !! {pages}쪽 — 상한 {PAGE_CAP}쪽을 넘었다. 글을 줄이거나 "
              f"표를 글로 바꿔야 한다.")
    else:
        print(f"  쪽수: {pages} (상한 {PAGE_CAP})")
    return 1 if (missing or (pages is not None and pages > PAGE_CAP)) else 0


if __name__ == "__main__":
    sys.exit(main())
