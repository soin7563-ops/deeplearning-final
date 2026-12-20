"""제출물이 요건과 검수 지적사항을 실제로 충족하는지 기계적으로 검사한다.

왜 필요한가

작업을 누가 하든(사람이든 다른 AI든) "고쳤다"는 말만으로는 믿을 수 없다.
특히 숫자는 그럴듯하게 지어내기 쉽다. 그래서 주장이 아니라 파일을 본다.

검사는 세 묶음이다.

1. 기본 정합성 - 깔때기, 개수, 근거 파일, 그림 파일
2. 검수 지적사항 10건 - 각각이 실제로 반영됐는지
3. 제출 요건 - 공지의 폴더 구조, 보고서 형식, 비밀 정보 유출

사용법

    python -I scripts/verify_submission.py

통과하지 못한 항목만 고치면 된다. 종료 코드는 실패 건수다.
"""
import os
import re
import sys

import pandas as pd

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
FIG = os.path.join(HERE, "figures")
REP = os.path.join(HERE, "report")
SKILL = os.path.join(HERE, "skill", "screening-report", "SKILL.md")

RESULTS = []


def check(group, name, ok, detail="", fatal=False):
    """검사 하나의 결과를 기록한다. ok가 None이면 '확인 불가'로 둔다."""
    RESULTS.append({"묶음": group, "항목": name, "결과": ok,
                    "설명": detail, "치명": fatal})


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def csv(path):
    p = path if os.path.isabs(path) else os.path.join(EXP, path)
    try:
        return pd.read_csv(p)
    except Exception:
        return None


# ---------------------------------------------------------------- 1. 정합성
def check_consistency():
    g = "1. 기본 정합성"

    f = csv("counts_funnel.csv")
    if f is None:
        check(g, "counts_funnel.csv 읽기", False, "파일 없음", fatal=True)
        return
    first = int(f.iloc[0]["남은 수"])
    check(g, "깔때기 첫 행 = 2,897,819", first == 2897819, f"{first:,}", fatal=True)

    vals = [int(v) for v in f["남은 수"] if str(v).strip() not in ("", "nan")]
    mono = all(a >= b for a, b in zip(vals, vals[1:]))
    bad = [r["단계"] for _, r in f.iterrows() if "!!" in str(r.get("비고", ""))]
    check(g, "깔때기가 단조 감소", mono and not bad,
          "증가한 단계: " + (", ".join(bad) if bad else "없음"), fatal=True)

    cf, fc = csv("counts_final.csv"), csv("final_candidates.csv")
    if cf is not None and fc is not None:
        n = int(cf[cf.stage == "최종 후보"].n.iloc[0])
        check(g, "최종 후보 수 == 표 행 수", n == len(fc), f"{n} vs {len(fc)}", fatal=True)
        check(g, "최종 후보 골격이 모두 다름", fc.scaffold.nunique() == len(fc),
              f"{fc.scaffold.nunique()}/{len(fc)}")

    mr = csv("model_registry.csv")
    if mr is not None:
        miss = []
        for s in mr["근거 파일"]:
            for p in str(s).split(","):
                p = p.strip()
                if not p:
                    continue
                q = p if p.startswith("experiment") else os.path.join("experiment", p)
                if not os.path.exists(os.path.join(HERE, q)):
                    miss.append(p)
        check(g, "model_registry의 근거 파일이 모두 실재", not miss, ", ".join(miss))

    fi = csv(os.path.join(FIG, "figure_index.csv"))
    if fi is not None:
        miss = [x for x in fi.file if not os.path.exists(os.path.join(FIG, x))]
        check(g, "figure_index의 PNG가 모두 실재", not miss, ", ".join(miss))

    # 학습에 쓴 분자가 최종 후보에 섞이면 안 된다
    ds = csv("activity_dataset.csv")
    if ds is not None and fc is not None and "chembl_id" in ds:
        leak = [i for i in fc.id if i in set(ds.chembl_id.astype(str))]
        check(g, "최종 후보에 학습 분자 혼입 없음", not leak, ", ".join(leak), fatal=True)


# ------------------------------------------------------- 2. 검수 지적사항 10건
def check_audit_items():
    g = "2. 검수 지적사항"
    readme = read_text(os.path.join(HERE, "README.md"))
    skill = read_text(SKILL)
    figsrc = read_text(os.path.join(HERE, "scripts", "make_figures.py"))

    # 글로 적은 숫자는 계산을 다시 돌려도 따라오지 않는다. 가장 자주 어긋나는
    # 도킹 실행 건수만이라도 README가 결과 파일과 맞는지 본다.
    dk = csv("docking_results.csv")
    if dk is not None and "status" in dk:
        n_all, n_ok = len(dk), int((dk["status"] == "ok").sum())
        both = (f"{n_all}건" in readme) and (f"{n_ok}건" in readme)
        check(g, "README의 도킹 건수가 결과 파일과 일치", both,
              f"결과 파일: 총 {n_all}건·성공 {n_ok}건. README에 두 수가 다 있어야 한다",
              fatal=True)

    # (1) 깔때기 논리: '싼 것부터'라는 틀린 주장이 남아 있으면 안 된다
    b = csv("compute_budget.csv")
    if b is not None:
        sel = b[b["구분"] == "선별"]
        per = sel["분자 하나당 코어·초"].astype(float).tolist()
        not_mono = per[0] > max(per[1:4])
        wrong_claim = ("싼 모델부터" in readme) or ("갈수록 분자 하나가 비싸진다" in figsrc)
        check(g, "① 틀린 '싼 것부터' 주장이 제거됨", not (not_mono and wrong_claim),
              "1단계가 2~4단계보다 비싼데 그 주장이 남아 있다" if wrong_claim else "",
              fatal=True)

    # (2) 1단계의 역할을 설명했는가
    said = any(k in readme for k in ("관문", "전처리", "농축 장치가 아니"))
    check(g, "② 1단계가 농축 장치가 아님을 설명", said,
          "README에 1단계의 역할 설명이 없다")

    # (3) 표적 선정: ADRB2 연관도가 더 높다는 사실을 적었는가
    t = csv("target_selection.csv")
    if t is not None:
        ca = float(t[t.symbol == "CA2"].opentargets_assoc_score.iloc[0])
        ad = float(t[t.symbol == "ADRB2"].opentargets_assoc_score.iloc[0])
        need = ad > ca
        check(g, "③ SKILL이 ADRB2 연관도 우위를 명시", (not need) or ("ADRB2" in skill),
              f"CA2 {ca} < ADRB2 {ad}인데 SKILL에 언급이 없다", fatal=True)

    # (4) 블라인드 검증: 골격 기지 여부를 밝혔는가
    nv = csv("final_candidates_novelty.csv")
    has_col = nv is not None and any("골격" in c for c in nv.columns)
    check(g, "④ novelty 표에 골격 기지 여부 열", has_col,
          "열이 없으면 '처음 보는 분자'로 오해된다")
    check(g, "④ 시험 MAE와의 부당한 비교가 제거됨",
          not ("0.710과 같은 수준" in readme or "시험 집합 MAE 0.710과 같은 수준" in readme),
          "아는 골격의 오차를 처음 보는 골격의 MAE와 비교하면 안 된다")

    if nv is not None:
        tcol = next((c for c in nv.columns if "측정 종류" in c), None)
        mcol = next((c for c in nv.columns if "실측" in c and "출처" not in c), None)
        # 학습에서 뺀 척도(Kd)로 잰 값이 섞여 있으면, 그 사실을 SKILL이 짚어야
        # 한다. 짚지 않으면 다른 척도끼리 오차를 비교한 보고서가 나온다.
        if tcol is not None:
            has_kd = nv[tcol].astype(str).str.contains("Kd", case=False, na=False).any()
            check(g, "④ 학습에서 뺀 척도(Kd)의 한계를 SKILL이 명시",
                  (not has_kd) or ("Kd" in skill),
                  "Kd는 Ki와 55.8%만 일치해 학습에서 뺐다. 실측 비교에 그대로 쓸 수 없다",
                  fatal=True)
        # 사례 수를 SKILL에 글자로 박아 두면 후보가 바뀔 때마다 틀린 값이 남는다.
        if mcol is not None:
            n_blind = int(pd.to_numeric(nv[mcol], errors="coerce").notna().sum())
            words = {1: "한 건", 2: "두 건", 3: "세 건", 4: "네 건", 5: "다섯 건"}
            stale = [w for k, w in words.items() if k != n_blind and w in skill]
            check(g, "④ SKILL에 굳은 사례 수가 남아 있지 않음", not stale,
                  f"실제 블라인드 사례 {n_blind}건인데 SKILL에 {stale}", fatal=True)

    # (5) 용해도로 실제로 걸렀는가
    f = csv("counts_funnel.csv")
    in_funnel = f is not None and any(("용해" in s) or ("logS" in s) for s in f["단계"])
    check(g, "⑤ 깔때기에 용해도 단계가 있음", in_funnel,
          "공지 3번이 solubility로 거르라고 명시한다", fatal=True)

    cal = csv("solubility_threshold_calibration.csv")
    if cal is None:
        check(g, "⑤ 용해도 임계값을 승인약으로 검증", False, "보정 파일이 없다", fatal=True)
    else:
        # 기준을 정하는 데 쓴 약이 무엇인지 적혀 있어야 한다. 다른 기전의 약까지
        # 뭉뚱그려 넣으면 기준이 엉뚱하게 느슨해진다.
        ucol = next((c for c in cal.columns if "사용" in c), None)
        check(g, "⑤ 보정에 쓴 약과 뺀 약이 구분됨", ucol is not None,
              "어떤 약으로 기준을 정했는지 적혀 있어야 한다", fatal=True)

        pcol = next((c for c in cal.columns if c.lower() == "pass" or "통과" == c), None)
        if ucol is not None and pcol is not None:
            used = cal[cal[ucol].astype(str).isin(["1", "True", "true"])]
            ok = len(used) > 0 and used[pcol].astype(str).isin(["1", "True", "true"]).all()
            check(g, "⑤ 보정에 쓴 약이 모두 통과", ok,
                  f"{len(used)}종 중 통과 {int(used[pcol].astype(int).sum()) if len(used) else 0}종",
                  fatal=True)

            # 퇴화 검사. 기준이 한 분자에 좌우되면 안 된다. 보정 집합에서 가장
            # 낮은 한 종을 빼 봤을 때 기준이 1 log 넘게 움직이면, 그 한 종이
            # 기준을 혼자 정하고 있다는 뜻이다.
            v = sorted(pd.to_numeric(used["predicted_logS"], errors="coerce").dropna())
            if len(v) >= 3:
                swing = v[1] - v[0]
                check(g, "⑤ 기준이 한 분자에 좌우되지 않음", swing <= 1.0,
                      f"최저 {v[0]:.2f}, 그다음 {v[1]:.2f} (차이 {swing:.2f} log)",
                      fatal=True)

    # 용해도 단계가 실제로 걸러야 한다. 통과율이 90%를 넘으면 사실상 없는 단계다.
    if f is not None and in_funnel:
        s = f.reset_index(drop=True)
        idx = [i for i, x in enumerate(s["단계"]) if ("용해" in x) or ("logS" in x)]
        if idx and idx[0] > 0:
            i = idx[0]
            before, after = int(s.loc[i - 1, "남은 수"]), int(s.loc[i, "남은 수"])
            rate = after / before if before else 1.0
            check(g, "⑤ 용해도 단계가 실제로 걸러냄", rate <= 0.90,
                  f"{before:,} -> {after:,} (통과율 {rate:.0%})", fatal=True)

    fc = csv("final_candidates.csv")
    if fc is not None and in_funnel and "예측 logS" in fc and cal is not None \
            and "threshold_logS" in cal:
        threshold = float(cal["threshold_logS"].iloc[0])
        values = pd.to_numeric(fc["예측 logS"], errors="coerce")
        bad = int((values < threshold).sum())
        check(g, "⑤ 최종 후보가 용해도 기준을 통과", bad == 0,
              f"기준 {threshold:.3f}; 미통과 {bad}개")

    # SKILL이 계산 결과보다 늦게 갱신되는 일이 잦다. SKILL에 적힌 설명이 실제
    # 보정 파일과 어긋나면, 보고서를 쓰는 모델이 틀린 숫자를 그대로 옮겨 적는다.
    if cal is not None:
        ucol = next((c for c in cal.columns if "사용" in c), None)
        pcol = next((c for c in cal.columns if c.lower() == "pass" or c == "통과"), None)
        if ucol is not None:
            n_used = int(cal[ucol].astype(str).isin(["1", "True", "true"]).sum())
            n_all = len(cal)
            # 용해도를 말하는 대목에만 적용한다. SKILL 다른 곳의 "7종 중 2종"
            # (Brenk 필터)까지 끌어오면 엉뚱한 곳을 지적하게 된다.
            lines, block, take = skill.splitlines(), [], False
            for ln in lines:
                starts = ln.lstrip().startswith(("- ", "* ", "#"))
                if starts:
                    take = ("logS" in ln and ("하한" in ln or "보정" in ln))
                if take and ln.strip():
                    block.append(ln)
                elif not ln.strip():
                    take = False
            said = {int(x) for x in re.findall(r"(\d+)\s*종", "\n".join(block))}
            wrong = sorted(said - {n_used, n_all})
            check(g, "SKILL의 용해도 보정 종수가 파일과 일치", not wrong,
                  f"SKILL에 적힌 종수 {sorted(said)} / 실제 사용 {n_used}종·전체 {n_all}종"
                  + (f" -> 어긋남 {wrong}" if wrong else ""), fatal=True)

    # SKILL 1절의 표적 비교 표는 손으로 적은 숫자다. 틀리면 보고서가 그대로
    # 틀린다. target_selection.csv와 한 칸씩 맞춰 본다.
    ts = csv("target_selection.csv")
    if ts is not None and skill and "symbol" in ts.columns:
        t = ts.set_index("symbol")
        want = []
        for sym in ("CA2", "ADRB2"):
            if sym not in t.index:
                continue
            want.append(f"{float(t.at[sym, 'opentargets_assoc_score']):.4f}")
            for key in ("pchembl_activities", "pdb_holo_le_2.5A",
                        "approved_drugs_n"):
                want.append(f"{int(t.at[sym, key]):,}")
        miss = [v for v in want if v not in skill]
        check(g, "SKILL 1절의 표적 수치가 파일과 일치", not miss,
              f"파일에 있으나 SKILL에 없는 값: {miss}", fatal=True)

        # 배수로 적지 않기로 했다. 1,255 ÷ 10 = 125.5라서 125배로도 126배로도
        # 읽히고, 어느 쪽이든 반올림을 따지게 된다. 두 수를 나란히 적으면 된다.
        # 위 "표적 수치" 검사가 그 두 수를 이미 대조한다.
        if pcol is not None:
            n_fail = int((~cal[pcol].astype(str).isin(["1", "True", "true"])).sum())
            # 떨어진 약이 있는데 SKILL이 "모두 통과"라고 적으면 거짓이 된다.
            claims_all_pass = "모두 통과" in skill and "통과하지 못" not in skill
            check(g, "SKILL이 탈락 약물을 숨기지 않음",
                  (n_fail == 0) or (not claims_all_pass),
                  f"보정표에서 탈락 {n_fail}종. SKILL에 탈락 사실이 적혀 있어야 한다",
                  fatal=True)

    # (6) 컷 숫자의 근거. 존재만으로는 모자라다. 곱셈을 적어 놓고 근거라고
    # 하는 경우가 있어, 무엇을 얻고 무엇을 잃었는지가 들어 있는지 본다.
    cr = csv("stage_cut_rationale.csv")
    check(g, "⑥ 단계별 컷 근거 파일 존재", cr is not None and len(cr) >= 4,
          f"{0 if cr is None else len(cr)}행", fatal=True)
    if cr is not None:
        has_tradeoff = any("농축" in c for c in cr.columns) and \
                       any("놓친" in c or "활성" in c for c in cr.columns)
        check(g, "⑥ 컷 근거에 얻은 것과 잃은 것이 있음", has_tradeoff,
              "비용 곱셈만 있으면 왜 그 크기인지에 답하지 못한다", fatal=True)

    # (7) REINVENT 기록
    mn = csv("models_not_used.csv")
    hit = mn is not None and mn.iloc[:, 0].astype(str).str.contains("REINVENT", case=False).any()
    check(g, "⑦ models_not_used에 REINVENT", hit,
          "공지 5번이 명시한 도구다", fatal=True)

    # (8) 화합물 수 차이 설명
    check(g, "⑧ 공지 화합물 수(2,921,148) 차이 설명",
          "2,921,148" in readme or "2921148" in readme,
          "교수가 바로 비교할 숫자다")

    # (9) SKILL 7절 근거 파일
    check(g, "⑨ SKILL이 docking_verdict를 인용", "docking_verdict" in skill,
          "도킹 배제 근거 세 가지가 담긴 파일이다")

    # (10) SKILL 8절 지시와 결론 절
    check(g, "⑩ SKILL에 8절(구조 설명) 지시",
          bool(re.search(r"\*\*8절\.\*\*", skill)),
          "공지 필수 3번이 최종 후보 구조 설명이다", fatal=True)
    # '결론을 앞에 둔다' 같은 문체 지시에도 '결론'이 들어 있다. 차례 표의
    # 행으로 있는지를 봐야 한다. 표 행은 | 숫자 | 제목 | 쪽 | ... 꼴이다.
    has_concl = bool(re.search(r"^\|\s*\d+\s*\|[^|]*결론[^|]*\|", skill, re.M))
    check(g, "⑩ SKILL 차례에 결론 절", has_concl,
          "문체 지시의 '결론'이 아니라 차례의 한 절로 있어야 한다")

    # 자리표시자가 남아 있으면 안 된다
    check(g, "SKILL의 모델·추론수준 자리표시자 해소",
          "PLACEHOLDER" not in skill,
          "교수가 이 값대로 재현한다", fatal=True)

    # 모델 이름이 교수가 배포한 예시와 같아야 한다. 하이픈 하나가 달라도
    # 다른 설정을 가리켜 재현이 틀어진다.
    m = re.search(r"-\s*모델:\s*`([^`]+)`", skill)
    mid = m.group(1) if m else ""
    check(g, "SKILL의 모델 이름이 solar-pro4", mid == "solar-pro4",
          f"적힌 값: {mid or '없음'}", fatal=True)

    # 추론 수준이 Upstage가 받는 값이어야 한다.
    VALID = {"none", "minimal", "low", "medium", "high", "xhigh", "max"}
    r = re.search(r"reasoning_effort:\s*`([^`]+)`", skill)
    eff = r.group(1) if r else ""
    check(g, "SKILL의 reasoning_effort가 유효한 값", eff in VALID,
          f"적힌 값: {eff or '없음'} (가능: {', '.join(sorted(VALID))})", fatal=True)


# ------------------------------------------------------------ 3. 제출 요건
def check_submission():
    g = "3. 제출 요건"

    for d in ("experiment", "skill", "report"):
        check(g, f"{d}/ 폴더 존재", os.path.isdir(os.path.join(HERE, d)), fatal=True)

    # 교수님은 "스킬 써서 보고서 써 줘" 한 줄을 보낸다. 스킬은 두 단계 안에
    # 있어서 모델이 못 찾을 수 있다. AGENTS.md는 Codex 계열이 묻지 않아도 읽는
    # 파일이므로, 여기에 길을 적어 두어야 재현이 시작된다.
    agents = os.path.join(HERE, "AGENTS.md")
    at = read_text(agents)
    check(g, "AGENTS.md 존재", bool(at), "에이전트가 스킬을 찾는 입구다", fatal=True)
    check(g, "AGENTS.md가 스킬 경로를 가리킴",
          "skill/screening-report/SKILL.md" in at,
          "경로가 없으면 모델이 스킬을 찾지 못한다", fatal=True)
    # 문지기 문단. 이것이 없으면 "ok" 한 마디에도 모델이 보고서를 끝까지 쓴다.
    flat = re.sub(r"[\s*`]+", "", at)      # 줄바꿈과 꾸밈을 지우고 본다
    check(g, "AGENTS.md에 문지기 문단",
          "일을설명한것이일을시킨것은아니다" in flat,
          "크레딧이 드는 일이므로 요청받았을 때만 시작해야 한다")
    check(g, "보고서 검사 스크립트 존재",
          os.path.exists(os.path.join(HERE, "scripts", "check_report.py")),
          "원고가 변환에서 조용히 깨지는 것을 잡는다", fatal=True)

    # 절대경로는 한 대의 컴퓨터에서만 맞는다. 재현이 거기서 끊긴다.
    # 드라이브 문자 뒤에 **폴더 한 칸과 구분자가 더** 있어야 경로로 친다.
    # `[A-Za-z]:\\?[\w\\/]+`처럼 느슨하게 쓰면 소스의 정규식 이스케이프까지
    # 걸린다. 실제로 `reasoning_effort:\s*`의 `t:\s`가 잡혔다.
    ap = re.compile(r"[A-Za-z]:[\\/](?:[\w .-]+[\\/])+|/home/\w+|/Users/\w+")
    for label, path in (("SKILL.md", SKILL), ("AGENTS.md", agents)):
        hit = sorted(set(ap.findall(read_text(path))))
        check(g, f"{label}에 절대경로 없음", not hit, ", ".join(hit[:3]), fatal=True)

    # 지시문만 보면 검사 범위가 좁다. 스크립트에 박힌 경로도 다음 컴퓨터에서
    # 똑같이 끊긴다. 저장소에 올라가는 우리 코드를 전부 본다
    # (tools/의 내려받은 원본은 .gitignore가 막고 있어 제출물이 아니다).
    sdir = os.path.join(HERE, "scripts")
    bad = []
    for fn in sorted(os.listdir(sdir)):
        if fn.endswith(".py") and ap.search(read_text(os.path.join(sdir, fn))):
            bad.append(fn)
    check(g, "scripts의 모든 .py에 절대경로 없음", not bad,
          ", ".join(bad[:3]), fatal=True)

    md = os.path.join(REP, "final.md")
    dx = os.path.join(REP, "final.docx")
    check(g, "report/final.md 존재", os.path.exists(md))
    check(g, "report/final.docx 존재", os.path.exists(dx))

    # 보고서가 참조한 그림이 실제로 있는가
    if os.path.exists(md):
        body = read_text(md)
        refs = re.findall(r"!\[\]\(([^)]+)\)", body)
        miss = [r for r in refs if not os.path.exists(os.path.join(HERE, r))]
        check(g, "보고서가 참조한 그림이 모두 실재", not miss, ", ".join(miss), fatal=True)
        check(g, "보고서에 그림이 충분히 들어감", len(refs) >= 12,
              f"{len(refs)}장")
        dup = [r for r in set(refs) if refs.count(r) > 1]
        check(g, "같은 그림을 두 번 넣지 않음", not dup, ", ".join(dup))
        # 출처를 한 줄로 몰았으므로, 본문에 파일 이름이 남으면 안 된다.
        csvs = [ln for ln in body.splitlines()
                if ".csv" in ln and "experiment/" not in ln]
        check(g, "보고서 본문에 파일 이름이 없음", not csvs,
              f"{len(csvs)}군데")

    # 본문 11 pt
    if os.path.exists(dx):
        try:
            import docx
            d = docx.Document(dx)
            sizes = set()
            for p in d.paragraphs:
                for r in p.runs:
                    if r.font.size is not None:
                        sizes.add(r.font.size.pt)
            body_ok = 11.0 in sizes
            check(g, "본문 11 pt 적용", body_ok,
                  "발견된 크기: " + ", ".join(f"{s:g}" for s in sorted(sizes)),
                  fatal=True)
            check(g, "문서에 그림이 삽입됨", len(d.inline_shapes) >= 10,
                  f"{len(d.inline_shapes)}장")
            check(g, "문서에 표가 삽입됨", len(d.tables) >= 3, f"{len(d.tables)}개")
        except ImportError:
            check(g, "본문 11 pt 적용", None, "python-docx 없음")

    # 비밀 정보와 개인 경로
    pat = re.compile(r"up_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}"
                     r"|soin7563@")
    # 이 검사기 자신은 빼야 한다. 찾으려는 문자열을 본문에 품고 있기 때문이다.
    me = os.path.abspath(__file__)
    hits = []
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [x for x in dirs if x not in (".git", "tools", "models", "data")]
        for fn in files:
            if not fn.endswith((".md", ".py", ".csv", ".json", ".ps1", ".toml")):
                continue
            p = os.path.join(root, fn)
            if os.path.abspath(p) == me:
                continue
            if pat.search(read_text(p)):
                hits.append(os.path.relpath(p, HERE))
    check(g, "API 키·개인 이메일 유출 없음", not hits, ", ".join(hits[:5]), fatal=True)

    # 스크립트에 사용자 이름이 박힌 경로가 없어야 한다
    sdir = os.path.join(HERE, "scripts")
    bad = [f for f in os.listdir(sdir)
           if f.endswith((".py", ".ps1"))
           and os.path.abspath(os.path.join(sdir, f)) != me
           and "csb75" in read_text(os.path.join(sdir, f))]
    check(g, "스크립트에 하드코딩된 개인 경로 없음", not bad, ", ".join(bad))


def main():
    check_consistency()
    check_audit_items()
    check_submission()

    width = max(len(r["항목"]) for r in RESULTS) + 2
    group = None
    n_fail = n_unknown = 0
    for r in RESULTS:
        if r["묶음"] != group:
            group = r["묶음"]
            print(f"\n{group}")
            print("-" * (width + 30))
        if r["결과"] is None:
            mark, n_unknown = "확인불가", n_unknown + 1
        elif r["결과"]:
            mark = "통과"
        else:
            mark = "실패!!" if r["치명"] else "실패"
            n_fail += 1
        line = f"  {r['항목']:<{width}} {mark}"
        if r["설명"] and not r["결과"]:
            line += f"   <- {r['설명']}"
        elif r["설명"] and r["결과"]:
            line += f"   ({r['설명']})"
        print(line)

    total = len(RESULTS)
    print()
    print("=" * (width + 30))
    print(f"전체 {total}건 · 통과 {total - n_fail - n_unknown} · "
          f"실패 {n_fail} · 확인불가 {n_unknown}")
    fatal = [r["항목"] for r in RESULTS if r["결과"] is False and r["치명"]]
    if fatal:
        print("\n먼저 고쳐야 할 것 (치명):")
        for x in fatal:
            print(f"  - {x}")
    if n_fail == 0:
        print("\n모든 검사를 통과했다.")
    return n_fail


if __name__ == "__main__":
    sys.exit(main())
