"""도킹: AutoDock Vina(CPU)로 후보를 CA2 결합 자리에 넣고 점수를 매긴다.

GNINA는 NVIDIA GPU와 Docker가 필요하다. 이 PC에는 둘 다 없어 CPU에서 도는
AutoDock Vina 1.2.5를 쓴다. 두 프로그램 모두 점수는 실험 결합력이 아니다.

반드시 먼저 하는 것: 재도킹 검증(--redock).
  구조 4M2R에 원래 결합해 있던 브린졸아미드를 빼내 다시 도킹하고, 원래 자세와
  얼마나 겹치는지(RMSD) 잰다. CA2는 아연 금속효소라 점수함수의 신뢰도가 낮을 수
  있으므로, 이 검증을 통과하지 못하면 도킹 점수로 후보를 거르지 않는다.
  통상 RMSD 2.0 A 이하를 성공으로 본다.

사용법
  python dock_vina.py --redock
  python dock_vina.py --ligands experiment/stage4_for_docking.csv --out experiment/docking_results.csv
"""
import argparse, csv, json, os, re, shutil, subprocess, sys, tempfile, time

from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
STRUCT = os.path.join(HERE, "structures")
def _find(exe, env_var, hints):
    """실행파일을 찾는다. 다른 PC에서도 돌아가야 하므로 경로를 박아 두지 않는다.

    찾는 순서: 환경 변수 → 지금 쓰는 파이썬 옆 → PATH.
    """
    v = os.environ.get(env_var)
    if v and os.path.exists(v):
        return v
    base = os.path.dirname(sys.executable)
    for h in hints:
        p = os.path.normpath(os.path.join(base, h))
        if os.path.exists(p):
            return p
    found = shutil.which(exe)
    return found or exe


VINA = os.environ.get("VINA_EXE") or os.path.join(HERE, "tools", "vina.exe")
OBABEL = _find("obabel", "OBABEL_EXE",
               [r"Library\bin\obabel.exe", "obabel.exe", r"bin/obabel"])
PDB_ID = "4M2R"
EXHAUSTIVENESS = 16
SEED = 13


PER_LIGAND_TIMEOUT = 300  # 초. 이 시간을 넘긴 분자는 실패로 적고 넘어간다.


def run(cmd, timeout=1800, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          **kw)


def prepare_receptor():
    """수용체 PDB를 PDBQT로 바꾼다. 아연은 CA2 촉매에 필수라 남긴다.

    --partialcharge gasteiger를 함께 주면 Open Babel 3.1.0이 이 단백질을
    0분자로 내보낸다(빈 파일이 생긴다). PDBQT 출력기가 스스로 전하를 매기므로
    그 옵션 없이 변환한다.
    """
    src = os.path.join(STRUCT, f"{PDB_ID}_receptor.pdb")
    dst = os.path.join(STRUCT, f"{PDB_ID}_receptor.pdbqt")
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    r = run([OBABEL, src, "-O", dst, "-xr"])
    if not os.path.exists(dst) or os.path.getsize(dst) == 0:
        sys.exit(f"수용체 변환 실패 (빈 파일)\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    with open(dst, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    atoms = [ln for ln in lines if ln.startswith(("ATOM", "HETATM"))]
    if not atoms:
        sys.exit(f"수용체 PDBQT에 원자가 없다: {dst}")
    has_zn = any("ZN" in ln.upper() for ln in atoms)
    print(f"수용체 PDBQT 생성: 원자 {len(atoms):,}개 · "
          f"아연 {'있음' if has_zn else '없음'}")
    if not has_zn:
        print("  !! 경고: 아연이 빠졌다. CA2 촉매에 필수라 결과를 믿기 어렵다.")
    return dst


def box():
    with open(os.path.join(STRUCT, f"{PDB_ID}_box.json"), encoding="utf-8") as f:
        b = json.load(f)
    # 탐색 상자는 공결정 리간드 좌표를 기준으로 하되 최소 20 A는 확보한다
    size = [max(20.0, s) for s in b["size"]]
    return b["centre"], size


def smiles_to_pdbqt(smi, name, workdir):
    """SMILES -> 3D 좌표 -> PDBQT.

    Open Babel로 PDBQT를 만들면 ROOT 토막이 비어 있는 파일이 나오고, Vina가
    tree.h에서 내부 오류를 내며 죽는다. 그래서 리간드는 RDKit으로 3차원 구조를
    만들고 Meeko로 PDBQT를 쓴다. Meeko는 AutoDock 쪽에서 만든 공식 도구다.
    씨앗을 고정해 같은 분자는 늘 같은 구조가 나오게 한다.
    """
    from rdkit import Chem, RDLogger
    from rdkit.Chem import AllChem
    from meeko import MoleculePreparation, PDBQTWriterLegacy
    RDLogger.DisableLog("rdApp.*")

    out = os.path.join(workdir, f"{name}.pdbqt")
    try:
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            return None, "SMILES 해석 실패"
        mol = Chem.AddHs(mol)
        ps = AllChem.ETKDGv3()
        ps.randomSeed = SEED
        if AllChem.EmbedMolecule(mol, ps) != 0:
            ps.useRandomCoords = True
            if AllChem.EmbedMolecule(mol, ps) != 0:
                return None, "3차원 구조 생성 실패"
        AllChem.MMFFOptimizeMolecule(mol, maxIters=500)
        setups = MoleculePreparation()(mol)
        if not setups:
            return None, "Meeko 준비 실패"
        txt, ok, err = PDBQTWriterLegacy.write_string(setups[0])
        if not ok:
            return None, f"PDBQT 쓰기 실패: {err}"
        with open(out, "w", encoding="utf-8") as f:
            f.write(txt)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"[:200]
    if os.path.getsize(out) == 0:
        return None, "빈 PDBQT"
    return out, None


SCORE_RE = re.compile(r"^\s*(\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)")


def parse_vina(stdout, out_pdbqt):
    """Vina 결과에서 1순위 자세의 점수를 읽는다."""
    best = None
    for ln in stdout.splitlines():
        m = SCORE_RE.match(ln)
        if m and int(m.group(1)) == 1:
            best = float(m.group(2))
            break
    if best is None and os.path.exists(out_pdbqt):
        with open(out_pdbqt, encoding="utf-8", errors="replace") as f:
            for ln in f:
                if ln.startswith("REMARK VINA RESULT"):
                    best = float(ln.split()[3])
                    break
    return best


def dock_one(args):
    name, smi, receptor, centre, size, keep_dir, *rest = args
    exh = rest[0] if rest else EXHAUSTIVENESS
    t0 = time.time()
    work = keep_dir or tempfile.mkdtemp(prefix="dock_")
    try:
        lig, err = smiles_to_pdbqt(smi, name, work)
        if lig is None:
            return {"id": name, "smiles": smi, "status": "ligand_prep_failed",
                    "vina_score": "", "seconds": round(time.time() - t0, 1),
                    "note": err}
        out = os.path.join(work, f"{name}_out.pdbqt")
        try:
            r = run([VINA, "--receptor", receptor, "--ligand", lig, "--out", out,
                     "--center_x", str(centre[0]), "--center_y", str(centre[1]),
                     "--center_z", str(centre[2]),
                     "--size_x", str(size[0]), "--size_y", str(size[1]),
                     "--size_z", str(size[2]),
                     "--exhaustiveness", str(exh), "--seed", str(SEED),
                     "--cpu", "1", "--num_modes", "9"],
                    timeout=PER_LIGAND_TIMEOUT)
        except subprocess.TimeoutExpired:
            # 회전 가능한 결합이 많은 분자는 아주 오래 걸린다. 한 분자가 전체를
            # 붙잡지 않도록 끊고, 끊었다는 사실을 그대로 적는다.
            return {"id": name, "smiles": smi, "status": "timeout",
                    "vina_score": "", "seconds": round(time.time() - t0, 1),
                    "note": f"{PER_LIGAND_TIMEOUT}초를 넘겨 중단했다"}
        score = parse_vina(r.stdout, out)
        if score is None:
            return {"id": name, "smiles": smi, "status": "docking_failed",
                    "vina_score": "", "seconds": round(time.time() - t0, 1),
                    "note": (r.stderr or r.stdout)[-200:]}
        return {"id": name, "smiles": smi, "status": "ok",
                "vina_score": score, "seconds": round(time.time() - t0, 1),
                "note": ""}
    finally:
        if keep_dir is None:
            shutil.rmtree(work, ignore_errors=True)


def heavy_coords(path, fmt):
    """PDB/PDBQT에서 수소를 뺀 (원소, 좌표) 목록을 읽는다.

    PDBQT는 76-78칸에 Vina용 원자 유형(A, NA, OA 등)을 적으므로 원소 기호로
    그대로 쓸 수 없다. 첫 글자만 떼어 원소로 삼는다.
    """
    pts = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            # Vina 결과에는 자세가 여러 개 들어 있다. 1순위 자세만 읽는다.
            if ln.startswith("ENDMDL"):
                break
            if not ln.startswith(("ATOM", "HETATM")):
                continue
            raw = (ln[76:78].strip() or ln[12:16].strip())
            if not raw:
                continue
            el = raw[0].upper() if fmt == "pdbqt" else raw.capitalize()
            if el.upper().startswith("H"):
                continue
            if fmt == "pdbqt":
                el = {"A": "C"}.get(el, el)  # A는 방향족 탄소
            pts.append((el.upper()[:1],
                        (float(ln[30:38]), float(ln[38:46]), float(ln[46:54]))))
    return pts


# 브린졸아미드(ChEMBL220491)의 확인된 구조식.
# 공결정 리간드 PDB에는 CONECT 기록이 없어 Open Babel이 결합을 좌표로 추측하고,
# 그 결과 엉뚱한 구조식을 내놓는다. 그래서 구조식은 여기에 적어 두고,
# PDB 좌표는 '정답 자세'로만 쓴다.
BZ1_SMILES = "CCN[C@H]1CN(CCCOC)S(=O)(=O)c2sc(S(N)(=O)=O)cc21"


def rmsd_by_matching(ref_pts, out_pts):
    """원소별로 가장 잘 맞는 짝을 지어 RMSD를 구한다.

    도킹 결과 파일의 원자 순서는 결정 구조와 다르다. 그래서 순서대로 비교하면
    안 된다. 같은 원소끼리 거리가 최소가 되도록 짝지어 계산한다.
    이 값은 실제 RMSD보다 작게 나올 수 있는 낙관적인 값이다.
    """
    import math
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    if len(ref_pts) != len(out_pts):
        return None, f"원자 수 불일치 (기준 {len(ref_pts)} vs 도킹 {len(out_pts)})"
    el_ref = [e for e, _ in ref_pts]
    el_out = [e for e, _ in out_pts]
    if sorted(el_ref) != sorted(el_out):
        return None, "원소 구성이 다르다"
    A = np.array([p for _, p in ref_pts])
    B = np.array([p for _, p in out_pts])
    cost = ((A[:, None, :] - B[None, :, :]) ** 2).sum(-1)
    # 원소가 다른 짝은 고르지 못하게 막는다
    for i, ei in enumerate(el_ref):
        for j, ej in enumerate(el_out):
            if ei != ej:
                cost[i, j] = 1e9
    r, c = linear_sum_assignment(cost)
    total = cost[r, c].sum()
    if total >= 1e8:
        return None, "원소를 맞춰 짝지을 수 없었다"
    return round(math.sqrt(total / len(ref_pts)), 3), ""


def redock():
    """공결정 리간드를 다시 도킹해 원래 자세와 겹치는지 본다."""
    receptor = prepare_receptor()
    centre, size = box()
    ref = os.path.join(STRUCT, f"{PDB_ID}_ligand.pdb")
    work = os.path.join(STRUCT, "redock")
    os.makedirs(work, exist_ok=True)

    print(f"공결정 리간드(브린졸아미드) 구조식: {BZ1_SMILES}")
    res = dock_one(("redock_BZ1", BZ1_SMILES, receptor, centre, size, work))
    print(f"재도킹 결과: {res['status']} · 점수 {res['vina_score']} kcal/mol · "
          f"{res['seconds']}s")
    if res["status"] != "ok":
        print(f"  사유: {res['note']}")

    out = os.path.join(work, "redock_BZ1_out.pdbqt")
    rmsd, rmsd_note = "", ""
    if res["status"] == "ok" and os.path.exists(out):
        a = heavy_coords(ref, "pdb")
        b = heavy_coords(out, "pdbqt")
        rmsd, rmsd_note = rmsd_by_matching(a, b)
        if rmsd is None:
            rmsd = ""
            print(f"  RMSD를 계산하지 못했다: {rmsd_note}")
        else:
            verdict = "통과" if rmsd <= 2.0 else "실패"
            print(f"중원자 {len(a)}개 기준 RMSD = {rmsd} A → 재도킹 검증 {verdict}")
            if rmsd > 2.0:
                print("  도킹 점수를 탈락 기준으로 쓰지 않는다. 기록만 한다.")

    with open(os.path.join(EXP, "redocking_validation.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["pdb_id", "ligand_code", "ligand_smiles", "program", "version",
                    "exhaustiveness", "seed", "box_centre", "box_size",
                    "vina_score_kcal_mol", "heavy_atom_rmsd_A", "threshold_A",
                    "verdict", "status", "note"])
        verdict = ("통과" if isinstance(rmsd, float) and rmsd <= 2.0
                   else "실패" if isinstance(rmsd, float) else "계산 불가")
        w.writerow([PDB_ID, "BZ1", BZ1_SMILES, "AutoDock Vina", "1.2.5",
                    EXHAUSTIVENESS, SEED, centre, size, res["vina_score"], rmsd,
                    2.0, verdict, res["status"],
                    "RMSD는 같은 원소끼리 거리가 최소가 되도록 짝지어 계산했다. "
                    "실제 값보다 작게 나올 수 있는 낙관적인 값이다. " + rmsd_note])
    print("저장: experiment/redocking_validation.csv")


def redock_sweep():
    """재도킹이 실패했을 때, 설정을 바꾸면 되는지 확인한다.

    한 번 실패했다고 바로 포기하면 '설정을 잘못 준 것'과 '이 표적에 도킹이
    안 맞는 것'을 구별할 수 없다. 탐색량, 상자 크기, 점수함수를 바꿔 가며
    돌려 보고 결과를 전부 남긴다. 실패한 조합도 그대로 적는다.
    """
    receptor = prepare_receptor()
    centre, _ = box()
    ref = os.path.join(STRUCT, f"{PDB_ID}_ligand.pdb")
    a_ref = heavy_coords(ref, "pdb")
    work = os.path.join(STRUCT, "redock_sweep")
    os.makedirs(work, exist_ok=True)

    settings = [
        ("기본", 16, 20.0, "vina"),
        ("탐색량 2배", 32, 20.0, "vina"),
        ("탐색량 4배", 64, 20.0, "vina"),
        ("상자 좁힘", 32, 15.0, "vina"),
        ("상자 넓힘", 32, 26.0, "vina"),
        ("Vinardo 점수함수", 32, 20.0, "vinardo"),
        ("Vinardo·탐색량 4배", 64, 20.0, "vinardo"),
    ]
    rows = []
    for label, exh, cube, sf in settings:
        name = f"sweep_{len(rows)}"
        t0 = time.time()
        lig, err = smiles_to_pdbqt(BZ1_SMILES, name, work)
        out = os.path.join(work, f"{name}_out.pdbqt")
        score, rmsd, note = "", "", err or ""
        if lig:
            cmd = [VINA, "--receptor", receptor, "--ligand", lig, "--out", out,
                   "--center_x", str(centre[0]), "--center_y", str(centre[1]),
                   "--center_z", str(centre[2]),
                   "--size_x", str(cube), "--size_y", str(cube),
                   "--size_z", str(cube), "--exhaustiveness", str(exh),
                   "--seed", str(SEED), "--cpu", "6", "--num_modes", "9"]
            if sf != "vina":
                cmd += ["--scoring", sf]
            r = run(cmd)
            score = parse_vina(r.stdout, out)
            if score is None:
                score, note = "", (r.stderr or r.stdout)[-160:]
            elif os.path.exists(out):
                rmsd, note2 = rmsd_by_matching(a_ref, heavy_coords(out, "pdbqt"))
                note = note or note2
                if rmsd is None:
                    rmsd = ""
        ok = isinstance(rmsd, float) and rmsd <= 2.0
        rows.append({"설정": label, "탐색량": exh, "상자 한 변(A)": cube,
                     "점수함수": sf, "점수(kcal/mol)": score,
                     "RMSD(A)": rmsd, "판정": "통과" if ok else "실패",
                     "걸린 시간(s)": round(time.time() - t0, 1), "비고": note})
        print(f"  {label:<20} 점수 {score} · RMSD {rmsd} · "
              f"{'통과' if ok else '실패'}", flush=True)

    import pandas as pd
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(EXP, "redocking_sweep.csv"), index=False,
              encoding="utf-8-sig")
    passed = df[df["판정"] == "통과"]
    print(f"\n{len(settings)}가지 설정 중 통과 {len(passed)}개")
    if passed.empty:
        print("어떤 설정으로도 원래 자세를 재현하지 못했다.")
        print("→ 도킹 점수를 탈락 기준으로 쓰지 않고 기록만 한다.")
    print("저장: experiment/redocking_sweep.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--redock", action="store_true")
    ap.add_argument("--redock-sweep", action="store_true")
    ap.add_argument("--ligands")
    ap.add_argument("--out", default=os.path.join(EXP, "docking_results.csv"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--exhaustiveness", type=int, default=EXHAUSTIVENESS,
                    help="탐색량. 재도킹 검증에서 16·32·64 모두 같은 결과였으므로, "
                         "기록용 대량 도킹에는 낮춰도 된다")
    a = ap.parse_args()

    if not os.path.exists(VINA):
        sys.exit(f"Vina 실행파일이 없다: {VINA}")

    if a.redock:
        redock()
        return
    if a.redock_sweep:
        redock_sweep()
        return

    if not a.ligands:
        sys.exit("--redock 또는 --ligands 중 하나가 필요하다")

    receptor = prepare_receptor()
    centre, size = box()
    with open(a.ligands, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if a.limit:
        rows = rows[:a.limit]
    print(f"도킹 대상 {len(rows):,}개 · 작업자 {a.workers} · "
          f"상자 중심 {centre} 크기 {size}")

    jobs = [(r["id"], r["smiles"], receptor, centre, size, None,
             a.exhaustiveness) for r in rows]
    done, t0 = [], time.time()
    fields = ["id", "smiles", "status", "vina_score", "seconds", "note"]
    print(f"탐색량 {a.exhaustiveness} · 분자당 제한시간 {PER_LIGAND_TIMEOUT}초")

    # 결과를 끝에 한 번에 쓰면 중간에 멈췄을 때 전부 잃는다. 한 건씩 바로 적는다.
    partial = a.out + ".partial"
    with open(partial, "w", newline="", encoding="utf-8-sig") as pf:
        pw = csv.DictWriter(pf, fieldnames=fields)
        pw.writeheader()
        with ProcessPoolExecutor(a.workers) as ex:
            futs = {ex.submit(dock_one, j): j[0] for j in jobs}
            for i, fut in enumerate(as_completed(futs), 1):
                try:
                    res = fut.result()
                except Exception as e:
                    # 한 분자가 터져도 나머지는 계속 간다. 터진 사실을 적는다.
                    res = {"id": futs[fut], "smiles": "", "status": "worker_error",
                           "vina_score": "", "seconds": "",
                           "note": f"{type(e).__name__}: {e}"[:200]}
                done.append(res)
                pw.writerow(res)
                pf.flush()
                if i % 10 == 0 or i == len(jobs):
                    el = time.time() - t0
                    print(f"  {i}/{len(jobs)} · {el:.0f}s · 남은 예상 "
                          f"{el / i * (len(jobs) - i) / 60:.1f}분", flush=True)

    ok = [d for d in done if d["status"] == "ok"]
    done.sort(key=lambda d: (d["status"] != "ok",
                             d["vina_score"] if d["status"] == "ok" else 0))
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(done)
    os.remove(partial)

    from collections import Counter
    tally = Counter(d["status"] for d in done)
    print(f"\n성공 {len(ok)}개 / 전체 {len(done)}개")
    for st, n in tally.most_common():
        print(f"  {st}: {n}")
    print(f"저장 {a.out} · 실패와 시간 초과도 status 열에 그대로 남겼다")


if __name__ == "__main__":
    main()
