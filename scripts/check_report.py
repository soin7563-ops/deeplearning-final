"""보고서 본문(report/final.md)이 쓸 만한지 기계적으로 검사한다.

왜 따로 있나

  `verify_submission.py`는 저장소의 계산 결과가 서로 맞는지를 본다. 이 파일은
  **보고서 원고 자체**를 본다. 둘은 다른 것이 망가진다.

  원고에서 망가지는 것은 대개 조용하다. 표의 칸 수가 한 칸 어긋나면 변환기가
  경고 없이 칸을 버린다. 그림 캡션이 빠지면 뒤 그림의 번호가 밀려 본문의
  "그림 7"이 다른 그림을 가리킨다. 스킬의 지시문이 본문에 섞여 들어가도
  문법이 맞으니 아무도 멈추지 않는다. 전부 사람이 완성된 문서를 끝까지
  넘겨봐야만 발견되는 종류다.

  그래서 센다.

검사 묶음

  1. 구조      제목 하나, 절 번호와 제목이 스킬의 차례와 같은가
  2. 변환      파이프 표의 칸 수가 맞는가 (변환기가 조용히 버리는 지점)
  3. 그림      14장이 정해진 절에, 글보다 앞에, 캡션을 달고 있는가
  4. 분량      표·문단·열 수가 상한 안인가
  5. 말투      스킬의 지시문이 본문에 그대로 새어 나왔는가
  6. 내용      반드시 말해야 할 한계와 결론이 들어 있는가

사용법

    python -I scripts/check_report.py
    python -I scripts/check_report.py --input report/simulation.md

종료 코드는 실패 건수다.
"""
import argparse
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(HERE, "skill", "screening-report", "SKILL.md")

# 분량 상한. 글자 수가 아니라 셀 수 있는 것으로 정해 둔다. 아래 값으로 실제
# 변환해 Word에서 재 보니 15쪽이었다(상한 20쪽).
MAX_TABLES = 4
MAX_COLS = 7
MAX_PARAS = 55
PAGE_CAP = 20          # 과제 요구사항: 최대 20장

sys.path.insert(0, os.path.join(HERE, "scripts"))
try:
    from make_report_docx import count_pages      # Word에게 쪽수를 묻는다
except Exception:                                  # 변환기를 못 읽어도 멈추지 않는다
    def count_pages(_):
        return None

RESULTS = []


def check(group, name, ok, detail=""):
    RESULTS.append({"묶음": group, "항목": name, "결과": ok, "설명": detail})


def note(group, detail):
    """판정하지 않고 숫자만 알린다. 참고용이라 실패로 세지 않는다."""
    RESULTS.append({"묶음": group, "항목": "(참고)", "결과": True, "설명": detail})


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def cells(row):
    """파이프 표 한 줄의 칸 수. 양끝 파이프는 테두리이므로 빼고 센다."""
    return len(row.strip().strip("|").split("|"))


def skill_outline():
    """스킬의 차례 표에서 (절 번호 -> 제목)과 (절 번호 -> 그림들)을 읽는다.

    보고서가 재현됐다는 것은 같은 문장이 나왔다는 뜻이 아니라 **같은 구성이
    나왔다**는 뜻이다. 그래서 기대값을 여기 적어 두지 않고 스킬에서 읽는다.
    스킬을 고치면 검사도 따라 바뀐다.
    """
    titles, figs, budget, ntab = {}, {}, {}, {}
    for ln in read(SKILL).splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|", ln)
        if not m:
            continue
        n = int(m.group(1))
        if n in titles:
            continue
        titles[n] = m.group(2).strip()
        figs[n] = re.findall(r"(fig\d+_[A-Za-z0-9_]+\.png)", ln)
        # 같은 줄의 3·4번째 칸이 그 절의 산문 글자 예산과 표 개수다.
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) >= 4:
            try:
                budget[n] = int(cells[2].replace(",", ""))
                ntab[n] = int(cells[3])
            except ValueError:
                pass
    return titles, figs, budget, ntab


def section_prose(lines):
    """절마다 산문 글자 수를 센다(공백 제외).

    표 안의 글, 그림 캡션, 표 제목은 세지 않는다. 그것까지 세면 모델이
    분량을 맞추려고 그림이나 표를 지운다. 시각화가 배점인데 본말전도다.
    줄일 수 있는 것이 산문뿐이어야 한다.
    """
    out, cur = {}, None
    for ln in lines:
        m = re.match(r"^##\s+(\d+)\.", ln)
        if m:
            cur = int(m.group(1))
            out[cur] = 0
            continue
        s = ln.strip()
        if cur is None or not s:
            continue
        if (s.startswith(("|", "![", "자료:", "###", "---", "#", "```"))
                or re.match(r"^\*?\*?그림\s*\d+\.", s)):
            continue
        out[cur] += len(re.sub(r"\s", "", re.sub(r"[*`]", "", s)))
    return out


def section_tables(lines):
    """절마다 표가 몇 개인지 센다(구분선 줄을 센다)."""
    out, cur = {}, None
    for ln in lines:
        m = re.match(r"^##\s+(\d+)\.", ln)
        if m:
            cur = int(m.group(1))
            out.setdefault(cur, 0)
        elif cur is not None and re.match(r"^\|[-: |]+\|$", ln.strip()):
            out[cur] += 1
    return out


# ------------------------------------------------------------------ 1. 구조
def check_structure(lines, body):
    g = "1. 구조"

    h1 = [i + 1 for i, ln in enumerate(lines) if ln.startswith("# ")]
    check(g, "'# ' 제목이 정확히 한 줄", len(h1) == 1,
          f"{len(h1)}개 ({h1}행) — 두 개면 Word 제목 서식이 두 번 찍힌다")

    titles, _, _, _ = skill_outline()
    got = {}
    for ln in lines:
        m = re.match(r"^##\s+(\d+)\.\s*(.+?)\s*$", ln)
        if m:
            got[int(m.group(1))] = m.group(2)

    check(g, "절 개수가 스킬의 차례와 같음", len(got) == len(titles),
          f"보고서 {len(got)}절 / 스킬 {len(titles)}절")

    missing = sorted(set(titles) - set(got))
    check(g, "빠진 절 없음", not missing, f"빠진 절 번호: {missing}")

    wrong = [f"{n}절 '{got[n]}' != '{titles[n]}'"
             for n in sorted(set(titles) & set(got)) if got[n] != titles[n]]
    check(g, "절 제목이 스킬과 일치", not wrong, "; ".join(wrong[:3]))

    order = [n for n in (int(re.match(r"^##\s+(\d+)\.", ln).group(1))
                         for ln in lines if re.match(r"^##\s+(\d+)\.", ln))]
    check(g, "절 번호가 차례대로", order == sorted(order), f"{order}")


# ------------------------------------------------------------------ 2. 변환
def check_tables(lines):
    """파이프 표가 변환기에서 조용히 깨지지 않는지 본다.

    변환기는 머리글의 칸 수만큼만 각 행을 읽는다. 행이 더 길면 뒤가 잘리고,
    짧으면 빈 칸이 남는다. 둘 다 경고가 나오지 않으므로 여기서 잡는다.
    """
    g = "2. 변환"
    faults, n_tab, widest, no_src = [], 0, 0, []

    i = 0
    while i < len(lines):
        if not lines[i].strip().startswith("|"):
            i += 1
            continue
        start = i
        block = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            block.append(lines[i])
            i += 1
        n_tab += 1

        head = cells(block[0])
        widest = max(widest, head)
        if len(block) >= 2:
            sep = block[1].strip()
            if re.match(r"^\|[\s:|-]*\|?$", sep) and "-" in sep:
                if cells(sep) != head:
                    faults.append(f"{start+1}행: 머리글 {head}칸 / "
                                  f"구분선 {cells(sep)}칸")
            else:
                faults.append(f"{start+1}행: 머리글 아래에 구분선이 없다")
        for k, row in enumerate(block[2:], start=start + 3):
            if cells(row) != head:
                faults.append(f"{k}행: 머리글 {head}칸 / 본문 {cells(row)}칸")

        # 표 제목은 표 바로 위에 온다.
        prev = [x.strip() for x in lines[max(0, start - 3):start] if x.strip()]
        if not (prev and re.match(r"^표\s*\d+\.", prev[-1])):
            no_src.append(start + 1)

    check(g, "표의 칸 수가 모든 행에서 같음", not faults, "; ".join(faults[:4]))
    check(g, f"표가 {MAX_TABLES}개 이하", n_tab <= MAX_TABLES, f"{n_tab}개")
    check(g, f"표의 열이 {MAX_COLS}개 이하", widest <= MAX_COLS,
          f"가장 넓은 표 {widest}열 — 칸마다 줄바꿈이 생겨 쪽수를 밀어낸다")
    check(g, "모든 표 위에 '표 N.' 제목", not no_src,
          f"제목이 없는 표: {no_src}행 — 붙이려면 모든 표에 붙인다")
    return n_tab


# ------------------------------------------------------------------ 3. 그림
def check_figures(lines):
    g = "3. 그림"
    _, want, _, _ = skill_outline()

    n_fig_want = sum(len(v) for v in want.values()) if want else 14

    # 절마다 첫 그림 앞에 문단이 몇 개나 쌓였는지. 그림이 글보다 앞에 서야 한다.
    sec, seen, caps, bad_sec, lag = 0, [], [], [], {}
    par, first_done = 0, set()
    for i, ln in enumerate(lines):
        m = re.match(r"^##\s+(\d+)\.", ln)
        if m:
            sec, par = int(m.group(1)), 0
            continue
        s = ln.strip()
        m = re.match(r"^!\[.*?\]\((.+?)\)\s*$", s)
        if not m:
            if (s and not s.startswith(("|", "#", "```", "그림 ", "표 "))
                    and not re.match(r"^\|[\s:|-]+\|$", s)):
                par += 1
            continue
        if sec not in first_done:
            first_done.add(sec)
            if par > 1:
                lag[sec] = par
        rel = m.group(1)
        seen.append(rel)
        name = os.path.basename(rel)
        if want and name not in want.get(sec, []):
            owner = [k for k, v in want.items() if name in v]
            bad_sec.append(f"{name}: {sec}절에 있으나 스킬은 "
                           f"{owner[0] if owner else '어느 절에도'}절")
        # 캡션은 그림 바로 다음의 빈 줄 아닌 줄이다
        rest = [x.strip() for x in lines[i + 1:i + 6] if x.strip()]
        caps.append(rest[0] if rest else "")

    check(g, f"그림이 {n_fig_want}장", len(seen) == n_fig_want, f"{len(seen)}장")

    check(g, "절마다 그림이 첫 문단 바로 뒤에", not lag,
          "; ".join(f"{k}절은 문단 {v}개 뒤" for k, v in sorted(lag.items()))
          + " — 도입은 한 문장까지다")

    miss = [r for r in seen if not os.path.exists(os.path.join(HERE, r))]
    check(g, "그림 파일이 모두 실재", not miss, ", ".join(miss))

    dup = sorted({r for r in seen if seen.count(r) > 1})
    check(g, "같은 그림을 두 번 넣지 않음", not dup, ", ".join(dup))

    check(g, "그림이 스킬이 정한 절에 있음", not bad_sec, "; ".join(bad_sec[:3]))

    nums = [int(m.group(1)) for c in caps
            if (m := re.match(r"^그림\s*(\d+)\.", c))]
    check(g, "모든 그림에 '그림 N.' 캡션", len(nums) == len(seen),
          f"캡션 {len(nums)}개 / 그림 {len(seen)}장 — "
          "빠지면 뒤 그림의 번호가 밀린다")
    check(g, "그림 번호가 1부터 차례대로", nums == list(range(1, len(nums) + 1)),
          f"{nums}")

    short = [f"그림 {n}" for n, c in zip(nums, caps) if len(c) < 20]
    check(g, "캡션이 제목만으로 끝나지 않음", not short,
          f"{', '.join(short)} — 무엇을 재서 무엇을 알 수 있는지 한 문장을 붙인다")

    want_all = sorted({f for v in want.values() for f in v})
    got_all = sorted({os.path.basename(r) for r in seen})
    check(g, "스킬이 지정한 그림을 전부 씀", want_all == got_all,
          f"빠진 것: {sorted(set(want_all) - set(got_all))}")


# ------------------------------------------------------------------ 4. 분량
def check_volume(lines, a_input):
    g = "4. 분량"

    # 쪽수는 다 쓴 뒤에야 알 수 있다. 그때 넘치면 고쳐 쓰는 수밖에 없고,
    # 그 되풀이가 요금을 태운다. 그래서 **쓰면서 겨냥할 숫자**를 스킬의
    # 차례 표에서 읽어 절마다 대조한다.
    #
    # 다만 글자 예산은 쪽수를 맞히려는 대용품일 뿐이다. **문서가 이미 있고
    # 쪽수가 상한 안이면 예산 초과는 따지지 않는다.** 목적을 이미 이뤘는데
    # 대용품을 못 맞췄다고 글을 깎게 하면, 그것이 바로 요금을 태우는 길이다.
    # 3차 생성본이 13쪽인데도 예산 초과로 실패 판정을 받았다.
    pages_now = count_pages(os.path.join(HERE, "report", "final.docx")) \
        if a_input.endswith("final.md") else None
    within = pages_now is not None and pages_now <= PAGE_CAP

    _, _, budget, ntab = skill_outline()
    if budget:
        prose = section_prose(lines)
        over, under = [], []
        for n, want in sorted(budget.items()):
            got = prose.get(n, 0)
            if got > want * 1.15:
                over.append(f"{n}절 {got:,}/{want:,}자")
            elif got < want * 0.5:
                under.append(f"{n}절 {got:,}/{want:,}자")
        tot_want, tot_got = sum(budget.values()), sum(prose.values())
        if within:
            note(g, f"산문 글자 {tot_got:,}자 / 예산 {tot_want:,}자 "
                    f"— {pages_now}쪽이라 따지지 않는다")
        else:
            check(g, "절마다 산문 글자가 예산 안", not over,
                  "예산을 15% 넘김 — " + ", ".join(over[:4]))
            check(g, "산문 글자 합계가 예산 안", tot_got <= tot_want * 1.15,
                  f"{tot_got:,}자 / 예산 {tot_want:,}자")
        # 모자란 쪽은 쪽수와 무관하게 본다. 절을 통째로 빼먹어도 쪽수는 줄 뿐
        # 상한에 걸리지 않기 때문이다.
        check(g, "절마다 산문 글자가 예산의 절반 이상", not under,
              "너무 짧다(내용이 빠진 것으로 본다) — " + ", ".join(under[:4]))

    if ntab:
        tabs = section_tables(lines)
        bad = [f"{n}절 {tabs.get(n, 0)}개(계획 {w}개)"
               for n, w in sorted(ntab.items()) if tabs.get(n, 0) > w]
        check(g, "절마다 표 개수가 계획 안", not bad, ", ".join(bad[:5]))
    paras, inside = 0, False
    for ln in lines:
        s = ln.strip()
        plain = bool(s) and not s.startswith(("#", "|", "!", "-", "*", ">",
                                              "자료:", "출처:", "그림 ", "표 ",
                                              "```")) and not re.match(r"^\d+\.\s", s)
        if plain and not inside:
            paras += 1
        inside = plain
    # 분량의 진짜 조건은 쪽수다. 문단 수는 그것을 가늠하는 대용품일 뿐이므로,
    # 문서가 이미 만들어져 있으면 **문단을 세지 말고 쪽수를 직접 잰다.**
    # 대용품으로 판정하면, 쪽수가 상한 안인데도 글을 더 줄이라고 요구하게 된다.
    # 그 요구를 모델이 받으면 고치고 또 고치며 비용만 든다.
    docx = os.path.join(HERE, "report",
                        os.path.basename(a_input).replace(".md", ".docx"))
    pages = count_pages(docx) if os.path.exists(docx) else None
    if pages is None:
        check(g, f"본문 문단이 {MAX_PARAS}개 이하 (쪽수를 못 잴 때의 대용 기준)",
              paras <= MAX_PARAS,
              f"{paras}개. 문서를 만들어 쪽수를 재면 이 검사는 쪽수로 바뀐다")
    else:
        check(g, f"쪽수가 {PAGE_CAP}쪽 이하", pages <= PAGE_CAP,
              f"{pages}쪽")
        if pages > PAGE_CAP - 3:
            print(f"  (참고: {pages}쪽. 상한 {PAGE_CAP}쪽에 가깝다. 본문 문단 "
                  f"{paras}개. 동점 시 짧은 쪽에 가산점이 있으나 요건은 충족한다.)")


# ------------------------------------------------------------------ 5. 말투
def check_voice(lines, body):
    """스킬의 지시가 본문에 그대로 새어 나왔는지 본다.

    어휘 겹침(n-gram)으로는 못 잡는다. 절 제목부터 스킬이 정해 주므로 겹치는
    것이 당연하다. 그래서 **문장 단위로 똑같은 줄**만 본다. 스킬의 지시문이
    통째로 옮겨졌을 때만 걸리므로 오탐이 없다.
    """
    g = "5. 말투"
    skill = read(SKILL)

    # 스킬에서 **지시문만** 추린다. 스킬에는 두 종류의 문장이 섞여 있다.
    #   (가) 지시 — "~를 적는다", "~하지 않는다". 본문에 나오면 샌 것이다.
    #   (나) 내용 — 확인된 사실과, 3절이 "반드시 쓰라"고 준 한계 문장.
    #        이쪽은 본문에 그대로 나와도 된다. 오히려 나와야 한다.
    # 둘을 가르는 것은 어휘가 아니라 문장이 끝나는 꼴이다.
    MANDATED = "# 3. 반드시 쓸 한계 문장"
    head, _, tail = skill.partition(MANDATED)
    tail = tail.partition("\n# ")[2]          # 3절 본문은 통째로 뺀다
    source = head + tail

    ORDER = re.compile(
        r"("
        r"적는다|적어\s*둔다|쓴다|밝힌다|인용한다|따른다|읽는다|센다|붙인다|"
        r"넣는다|보고한다|고친다|지어내지\s*않는다|빠뜨리지\s*않는다|"
        r"쓰지\s*않는다|하지\s*않는다|만들지\s*않는다|넣지\s*않는다|"
        r"해야\s*한다|하라|말아라"
        r")\s*\.?$")

    instr = set()
    for ln in source.splitlines():
        s = re.sub(r"[*`]", "", ln).strip().lstrip("-* ")
        for sent in re.split(r"(?<=다\.)\s+", s):
            sent = sent.strip()
            # 20자. 짧게 잡으면 흔한 상투구가 걸리고, 길게 잡으면 "후보 ID를
            # 본문에 줄줄이 나열하지 않는다."(24자) 같은 실제 지시를 놓친다.
            # 10자. 20자로 잡았더니 "세 가지를 함께 적는다."(12자),
            # "직접 계산하지 않는다."(12자) 같은 짧은 지시를 통째로 놓쳤다.
            if len(sent) >= 10 and ORDER.search(sent.rstrip(".") + "."):
                instr.add(sent)

    plain = re.sub(r"[*`]", "", body)
    leaked = sorted(x for x in instr if x in plain)
    check(g, "스킬의 지시문이 본문에 복사되지 않음", not leaked,
          f"{len(leaked)}건: " + " / ".join(x[:40] for x in leaked[:2]))

    # 글자가 똑같아야만 잡히는 검사는 바꿔 쓴 지시를 놓친다. 그래서 스킬과
    # 대조하지 않고, **본문에 있어서는 안 되는 말투**를 직접 본다. 아래는
    # 모두 쓰는 사람에게 시키는 말이라 보고서 문장이 될 수 없다.
    TELLS = (r"이 문장을|지어내지\s*않는다|꺼내지\s*않는다|직접\s*계산하지\s*않는다|"
             # "그대로 쓴다"는 뺀다. "이 구조를 7절 검증에 그대로 쓴다"처럼
             # 멀쩡한 보고서 문장일 수 있다. 옮긴다·인용한다만 남긴다.
             r"그대로\s*(옮긴다|인용한다)|(함께|같이)\s*적는다|"
             r"빠뜨리지\s*않는다|에서\s*읽(는다|어\s*쓴다)|혼동하지\s*않는다|"
             r"줄줄이\s*나열하지\s*않는다")
    tell_hits = []
    for ln in body.splitlines():
        s = re.sub(r"[*`]", "", ln).strip()
        if not s or s.startswith(("#", "|", "!", "자료:", "그림 ")):
            continue
        for sent in re.split(r"(?<=다\.)\s+", s):
            if re.search(TELLS, sent):
                tell_hits.append(sent.strip()[:44])
    check(g, "본문에 지시하는 말투가 없음", not tell_hits,
          f"{len(tell_hits)}건: " + " / ".join(tell_hits[:3]))

    # 한국어 보고서에 영어 문장이 섞이면 안 된다. 2차 생성본은 결론에
    # 영어 한 문장을 남겼다. 모델 이름·파일 이름은 영문이어도 되므로,
    # 영어 낱말이 다섯 개 넘게 이어질 때만 문장으로 본다.
    eng = []
    for ln in body.splitlines():
        s = re.sub(r"[*`]", "", ln).strip()
        if not s or s.startswith(("#", "|", "!", "자료:", "```")):
            continue
        for m in re.finditer(r"(?:[A-Za-z][A-Za-z'\-]*\s+){5,}[A-Za-z][A-Za-z'\-]*",
                             s):
            eng.append(m.group(0)[:48])
    check(g, "본문에 영어 문장이 없음", not eng,
          f"{len(eng)}건: " + " / ".join(eng[:2]))

    # 파일 이름은 본문에 적지 않는다. 출처는 제목 아래 한 줄이 밝힌다.
    # 4차 생성본은 48군데 적었다(자료 줄 17 + 문장 속 괄호 31).
    src_line = next((i for i, x in enumerate(lines)
                     if "experiment/" in x
                     and ("수치" in x or "계산 결과" in x)), None)
    hits = [i + 1 for i, x in enumerate(lines)
            if ".csv" in x and i != src_line]
    check(g, "본문에 파일 이름이 없음", not hits,
          f"{len(hits)}군데: {hits[:8]}행 — 출처는 제목 아래 한 줄이 맡는다")

    stray = [i + 1 for i, x in enumerate(lines)
             if x.strip().startswith(("자료:", "출처:"))]
    check(g, "자료 줄을 쓰지 않음", not stray,
          f"{len(stray)}개: {stray[:8]}행")

    check(g, "제목 아래에 출처 한 줄", src_line is not None,
          "'이 보고서의 모든 수치는 …experiment/… 에서 나왔다' 한 줄이 없다")

    # 영어 명령문. 보고서는 한국어이므로 영어 명령문이 있으면 지시가 샌 것이다.
    # 제목·표·그림 줄을 먼저 걷어내야 한다. 섞어 두면 문장이 "## 11. 결론
    # Report this ..."로 이어져 붙어, 문장 첫머리 검사가 헛돈다.
    prose = [re.sub(r"[*`]", "", x).strip() for x in lines
             if x.strip() and not x.strip().startswith(
                 ("#", "|", ">", "!", "자료:", "출처:", "그림 ", "표 ", "```"))]
    IMPER = (r"^(Report|Say|Write|Keep|Use|Treat|Delete|Cite|Put|Give|Make|"
             r"Read|Avoid|Prefer|Choose|Do not|Never|Always|Remember)\b")
    eng = [s for s in re.split(r"(?<=[.!?])\s+", " ".join(prose))
           if re.match(IMPER, s)]
    check(g, "영어 명령문이 남지 않음", not eng,
          "; ".join(s[:50] for s in eng[:2]))

    # 과장과 단정. 공지가 "문체가 자연스럽지 않으면 스킬을 고치라"고 했다.
    BAN = ["놀랍게도", "매우 유망", "혁신적", "획기적", "압도적으로 우수",
           "최고의", "완벽한", "확실한 치료", "치료제로 쓸 수 있"]
    hit = [w for w in BAN if w in plain]
    check(g, "과장 표현이 없음", not hit, ", ".join(hit))

    # 도킹 점수를 실험값처럼 말하면 안 된다. 이 연구는 재도킹에 실패했다.
    bad = []
    for sent in re.split(r"(?<=다\.)\s+", plain.replace("\n", " ")):
        if "도킹" in sent and re.search(r"결합\s*친화도|결합\s*자유\s*에너지", sent) \
                and not re.search(r"아니|않|못", sent):
            bad.append(sent.strip())
    check(g, "도킹 점수를 결합친화도로 말하지 않음", not bad,
          "; ".join(s[:60] for s in bad[:2]))

    # 절대경로. 다음 컴퓨터에서는 틀린 경로가 된다.
    abs_hit = re.findall(r"[A-Za-z]:\\\\?[\w\\/]+|/home/\w+|/Users/\w+", body)
    check(g, "절대경로가 없음", not abs_hit, ", ".join(sorted(set(abs_hit))[:3]))


# ------------------------------------------------------------------ 6. 내용
def check_content(body):
    """스킬이 "반드시 쓰라"고 한 것이 실제로 들어 있는지 본다.

    문장이 아니라 **닻이 되는 수치와 낱말**로 센다. 문장은 다시 생성할 때마다
    달라져도 되지만, 이 수치들이 빠지면 다른 보고서다.
    """
    g = "6. 내용"
    plain = re.sub(r"[*`\s]", "", body)

    NEED = [
        ("표적 선정 근거 (ADRB2 연관도 우위)", ["ADRB2", "0.6284"]),
        # "1,255"만으로는 안 된다. 3절의 시험 집합 크기가 공교롭게 1,255라서
        # 그 숫자만 찾으면 1절을 안 써도 통과해 버린다. 해상도를 함께 본다.
        ("CA2를 고른 근거 (2.5 Å 이하 결합 구조 수)", ["2.5Å", "2.5 Å"]),
        ("ADRB2가 승인약에서 앞선다는 불리한 사실", ["36종", "36개"]),
        ("결정 구조 4M2R과 4M2V 제외 이유", ["4M2R", "4M2V"]),
        ("계산 자원 제약 (GPU·Docker 없음)", ["GPU", "Docker"]),
        # 파일 값은 116.58일이다. 반올림한 117도, 그대로 쓴 116.58도 맞다.
        # 117만 찾으면 더 정확하게 쓴 원고를 떨어뜨린다. 실제로 그랬다.
        ("전수 도킹 반사실 (117일 또는 116.58일)", ["117", "116.58", "116.6"]),
        ("총 계산량 34.2 코어·시간", ["34.2"]),
        ("GNINA를 쓰지 못한 사실", ["GNINA"]),
        ("두 활성 모델 성능 (MAE 0.710 / 0.725)", ["0.710", "0.725"]),
        ("용해도 하한 -3.880과 근거", ["3.880", "0.700"]),
        ("Brenk 폐기 (승인약 7종 중 2종)", ["Brenk"]),
        ("Kd 제외 (Ki와 55.8%)", ["55.8"]),
        ("ADMET 기준 보정 (8종 중 7종 탈락)", ["ADMET"]),
        ("농축 102배 (미학습 활성 기준)", ["102"]),
        ("재도킹 실패 RMSD", ["RMSD", "3.26"]),
        ("CA2가 아연 금속효소라는 점", ["아연"]),
        ("최종 후보 30개와 1차 설폰아미드 24개", ["설폰아미드"]),
        ("화학 공간 확장 (생성 979개, 새 골격 549)", ["979", "549"]),
        ("REINVENT를 쓰지 못한 사실", ["REINVENT"]),
        ("라타노프로스트 한계", ["라타노프로스트"]),
        ("모두 예측값이라는 한계", ["예측값"]),
        ("실패한 계산을 그대로 남겼다는 사실", ["시간초과", "실패", "상태"]),
    ]
    miss = []
    for name, anchors in NEED:
        if not any(a.replace(" ", "") in plain for a in anchors):
            miss.append(name)
    check(g, "반드시 쓸 내용이 모두 있음", not miss,
          f"{len(miss)}건 빠짐: " + "; ".join(miss[:4]))

    for name, anchors in NEED:
        check(g, f"  · {name}",
              any(a.replace(" ", "") in plain for a in anchors),
              f"닻: {', '.join(anchors)}")


# ------------------------------------------------------------ 7. 파일 대조
def check_against_files(lines, body):
    """본문이 말하는 것과 계산 파일이 실제로 맞는지 본다.

    앞의 검사들은 "셀 수 있는 것"을 센다. 그것만으로는 본문이 표와 다른 분자를
    말하거나, 범위를 잘못 옮겨 적거나, 같은 문단을 두 번 싣는 것을 잡지 못한다.
    전부 완성된 문서를 사람이 끝까지 읽어야만 보이는 종류이고, 실제로 그렇게
    해서 찾아낸 것들이다. 그래서 센다.
    """
    g = "7. 파일 대조"
    plain = re.sub(r"[*`]", "", body)

    # (가) 같은 문단을 두 번 싣지 않는다. 고쳐 쓰기를 되풀이하면 잘 생긴다.
    paras, buf = [], []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith(("#", "|", "!", "자료:", "출처:", "그림 ", "표 ")):
            if buf:
                paras.append(" ".join(buf))
                buf = []
            continue
        buf.append(s)
    if buf:
        paras.append(" ".join(buf))
    seen, dup = set(), []
    for p in paras:
        key = re.sub(r"\s+", "", p)[:60]
        if len(key) >= 40 and key in seen:
            dup.append(p[:45])
        seen.add(key)
    check(g, "같은 문단을 두 번 싣지 않음", not dup,
          f"{len(dup)}건: " + " / ".join(dup[:2]))

    # (나) 최종 후보의 물성 범위가 파일과 같은가. 옮겨 적다 틀리기 쉽다.
    fc = os.path.join(HERE, "experiment", "final_candidates.csv")
    if os.path.exists(fc):
        import csv as _csv
        # 일부 CSV에 BOM이 들어 있다. utf-8로 읽으면 첫 열 이름 앞에 보이지
        # 않는 글자가 붙어 열을 못 찾는다.
        with open(fc, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
        wrong = []
        for col in ("MW", "cLogP", "TPSA", "예측 logS"):
            vals = [float(r[col]) for r in rows
                    if r.get(col, "").strip() not in ("", "nan")]
            if not vals:
                continue
            for v in (min(vals), max(vals)):
                # 본문 어딘가에 그 값이 있어야 한다. 소수 자릿수는 줄여도 된다.
                # 본문이 반올림해서 쓰는 것은 괜찮다("분자량 251~423"). 다만
                # 그냥 부분 문자열로 찾으면 "47"이 다른 숫자 속에 걸려 헛통과
                # 한다. 그래서 **숫자 경계**를 보고 찾는다.
                forms = {f"{v:.1f}", f"{v:.2f}", f"{v:.3f}",
                         f"{v:.1f}".rstrip("0").rstrip("."), str(round(v))}
                forms |= {x.replace("-", "−") for x in forms}
                found = any(
                    re.search(r"(?<![\d.,])" + re.escape(x) + r"(?![\d])", plain)
                    for x in forms)
                if not found:
                    wrong.append(f"{col} {v}")
        check(g, "최종 후보 물성 범위가 파일과 일치", not wrong,
              "본문에서 찾지 못한 값: " + ", ".join(wrong[:4]))

    # (다) 본문이 꺼낸 화합물 번호가 실제 후보인가. 다른 분자를 끌어오면 안 된다.
    nv = os.path.join(HERE, "experiment", "final_candidates_novelty.csv")
    if os.path.exists(nv):
        import csv as _csv
        with open(nv, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
        measured = {r["chembl_id"] for r in rows
                    if r.get("실측 pChEMBL", "").strip() not in ("", "nan")}
        cited = set(re.findall(r"CHEMBL\d+", plain))
        known = {r["chembl_id"] for r in rows}
        outside = sorted(cited - known)
        check(g, "본문의 화합물 번호가 모두 최종 후보", not outside,
              ", ".join(outside))
        # 활성 기록이 있는 분자를 말하는 대목에 기록 없는 분자를 섞지 않는다
        for s in re.split(r"(?<=다\.)\s+", plain.replace("\n", " ")):
            if "학습 골격" not in s and "골격은 학습에" not in s:
                continue
            ids = set(re.findall(r"CHEMBL\d+", s))
            bad = sorted(ids - measured)
            check(g, "골격 서술이 실측값 있는 분자만 다룸", not bad,
                  f"실측값이 없는 분자를 끌어왔다: {', '.join(bad)}")
            break

        # 각 분자의 '학습 골격 포함' 값을 본문이 뒤집어 말하지 않았는가
        flag = {r["chembl_id"]: str(r.get("학습 골격 포함", "")).strip()
                for r in rows}
        flipped = []
        # 쉼표에서도 끊는다. 한 문장이 "A는 있었고(1), B와 C는 없었다(0)"처럼
        # 분자마다 다른 값을 말할 수 있는데, 문장 통째로 보면 A에 B의 서술이
        # 붙어 멀쩡한 원고를 뒤집혔다고 잡는다. 실제로 그렇게 오탐이 났다.
        for s in re.split(r"(?<=다\.)\s+|,", plain.replace("\n", " ")):
            for cid in re.findall(r"CHEMBL\d+", s):
                if cid not in flag:
                    continue
                said_in = "골격은 학습에 있" in s or "골격이 학습에 있" in s
                said_out = "골격도 학습에 없" in s or "골격이 학습에 없" in s
                if said_in and flag[cid] == "0":
                    flipped.append(f"{cid}(파일 0=없음)")
                if said_out and flag[cid] == "1":
                    flipped.append(f"{cid}(파일 1=있음)")
        check(g, "'학습 골격 포함'을 뒤집어 말하지 않음", not flipped,
              ", ".join(sorted(set(flipped))[:4]))

    # (다-2) 단위. compute_budget.csv는 코어·초, compute_counterfactual.csv는
    # 코어·시간이다. 두 파일을 한 표로 합치면 머리글 하나에 두 단위가 들어간다.
    # 1차 생성본이 그렇게 해서, 전수 도킹 39,172 코어·시간을 '코어·초'라 적었다.
    cf = os.path.join(HERE, "experiment", "compute_counterfactual.csv")
    if os.path.exists(cf):
        import csv as _csv
        with open(cf, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
        hours = [r["전수로 돌렸다면 코어·시간"] for r in rows]
        big = max(hours, key=lambda x: float(x))
        # 표에서는 머리글과 값이 다른 줄에 있으므로 값 옆을 보는 것으로는
        # 잡히지 않는다. '전수'와 '코어·초'가 한 줄에 같이 있으면 그 자체로
        # 틀렸다. 전수 수치는 파일에 코어·시간으로만 들어 있다.
        # 둘이 한 줄에 있기만 해서는 안 된다. "전수를 채점할 수 있어 … 분자당
        # 0.00354 코어·초"처럼 서로 무관하게 같은 줄에 놓이는 일이 흔하다.
        # 표 머리글(| 로 시작)이거나, 두 낱말이 열다섯 자 안에 붙어 있을 때만
        # 단위를 잘못 적은 것으로 본다.
        bad = []
        for ln in plain.splitlines():
            s = ln.strip()
            if "전수" not in s or "코어·초" not in s:
                continue
            if s.startswith("|") or re.search(r"전수.{0,15}코어·초", s):
                bad.append(s[:50])
        check(g, "전수 계산량의 단위를 코어·시간으로 씀", not bad,
              f"{big}은 코어·시간이다. 코어·초라고 적은 줄: " + " / ".join(bad[:2]))

    # (다-3) 분자당 비용은 파일에 적힌 자릿수 그대로 옮긴다. 1차 생성본은
    # 0.00006을 0.0006으로, 0.00242를 0.013(다른 열의 값)으로 적었다.
    cr = os.path.join(HERE, "experiment", "stage_cut_rationale.csv")
    if os.path.exists(cr):
        import csv as _csv
        with open(cr, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
        ok_vals = set()
        for r in rows:
            v = r.get("다음 단계 분자당 코어·초", "").strip()
            if v and v != "nan":
                ok_vals |= {v, f"{float(v):g}", str(float(v))}
        # 분자당 비용은 compute_budget.csv에도 있다. 그쪽만 빠뜨리면 본문이
        # 바르게 쓴 값(2단계 0.00354)을 틀렸다고 잡는다. 실제로 그랬다.
        cb = os.path.join(HERE, "experiment", "compute_budget.csv")
        if os.path.exists(cb):
            with open(cb, encoding="utf-8-sig") as f:
                for r in _csv.DictReader(f):
                    v = (r.get("분자 하나당 코어·초") or "").strip()
                    if v and v != "nan":
                        ok_vals |= {v, f"{float(v):g}", str(float(v))}
        said = re.findall(r"(?:분자당|다음 단계가|단계는)\s*([\d.]+)\s*코어·초",
                          plain)
        wrong = [s for s in said
                 if not any(abs(float(s) - float(v)) < 1e-9
                            for v in ok_vals if v)]
        check(g, "분자당 코어·초가 파일의 값과 일치", not wrong,
              f"파일에 없는 값: {', '.join(wrong)} "
              f"(파일: {', '.join(sorted(ok_vals, key=float))})")

    # (라) ChEMBL 전체 화합물 수를 '표적 관련 분자 수'로 바꿔 말하면 안 된다.
    bad = []
    for s in re.split(r"(?<=다\.)\s+", plain.replace("\n", " ")):
        if "2,897,819" in s and re.search(r"CA2\s*(관련|에 대한)\s*(분자|화합물)", s):
            bad.append(s.strip()[:70])
    check(g, "ChEMBL 전체 수를 CA2 관련 분자 수로 쓰지 않음", not bad,
          "; ".join(bad[:2]))

    # (마) 표적 비교표에 수업 예시 대조군을 녹내장 후보로 섞지 않는다.
    ts = os.path.join(HERE, "experiment", "target_selection.csv")
    if os.path.exists(ts):
        import csv as _csv
        with open(ts, encoding="utf-8-sig") as f:
            rows = list(_csv.DictReader(f))
        ctrl = [r["symbol"] for r in rows
                if "대조" in str(r.get("group", ""))]
        n_disease = len(rows) - len(ctrl)
        said_n = re.search(r"단백질\s*(\d+)\s*종", plain)
        ok = (not said_n) or int(said_n.group(1)) == n_disease
        check(g, "표적 후보 종수가 질환 후보 수와 일치", ok,
              f"본문 {said_n.group(1) if said_n else '?'}종 / "
              f"녹내장 후보 {n_disease}종 (대조군 {', '.join(ctrl)} 제외)")
        mixed = [c for c in ctrl
                 if re.search(rf"^\|\s*{c}\s*\|", plain, re.M)]
        check(g, "대조군을 표에 섞지 않음 (섞었다면 대조로 밝힘)",
              (not mixed) or ("대조" in plain),
              f"{', '.join(mixed)}이 표에 있는데 대조군이라는 설명이 없다")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=os.path.join(HERE, "report", "final.md"))
    a = ap.parse_args()

    if not os.path.exists(a.input):
        print(f"원고가 없다: {a.input}")
        print("보고서를 먼저 써야 한다. skill/screening-report/SKILL.md를 읽어라.")
        return 1

    body = read(a.input)
    lines = body.splitlines()

    check_structure(lines, body)
    check_tables(lines)
    check_figures(lines)
    check_volume(lines, a.input)
    check_voice(lines, body)
    check_content(body)
    check_against_files(lines, body)

    width = max(len(r["항목"]) for r in RESULTS) + 2
    group, n_fail = None, 0
    for r in RESULTS:
        if r["묶음"] != group:
            group = r["묶음"]
            print(f"\n{group}")
            print("-" * (width + 24))
        ok = r["결과"]
        n_fail += 0 if ok else 1
        line = f"  {r['항목']:<{width}} {'통과' if ok else '실패'}"
        if r["설명"] and not ok:
            line += f"   <- {r['설명']}"
        print(line)

    print()
    print("=" * (width + 24))
    print(f"{os.path.relpath(a.input, HERE)} · 전체 {len(RESULTS)}건 · "
          f"통과 {len(RESULTS) - n_fail} · 실패 {n_fail}")
    if n_fail == 0:
        print("원고가 모든 검사를 통과했다.")
    else:
        print("그림·캡션·파일 이름·표 칸 수·번호·말투는 한 바퀴만 고친다.")
    print("글의 양과 내용에 관한 실패는 고치지 말고 보고만 한다 "
          "(SKILL.md를 고쳐야 하는 일이고, 그것은 사람이 정한다).")
    return n_fail


if __name__ == "__main__":
    sys.exit(main())
