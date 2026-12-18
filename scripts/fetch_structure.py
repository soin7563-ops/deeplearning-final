"""도킹용 수용체·리간드 준비: RCSB에서 CA2 공결정 구조를 받아 분리한다.

기본 구조 4M2R = 사람 CA2 + 브린졸아미드(리간드 코드 BZ1, 승인된 녹내장 점안약).
출력(structures/):
  <PDB>.pdb              원본
  <PDB>_receptor.pdb     단백질 + 활성부위 Zn(아연은 CA2 촉매에 필수라 남긴다)
  <PDB>_ligand.pdb       공결정 리간드(재도킹 검증용 기준 자세)
  <PDB>_box.json         리간드 좌표로 계산한 탐색 상자
"""
import json, os, sys, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "structures")
UA = {"User-Agent": "python-urllib/3 coursework-script"}


def fetch(pdb_id):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{pdb_id}.pdb")
    if not os.path.exists(path):
        url = f"https://files.rcsb.org/download/{pdb_id}.pdb"
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    return path


def split(pdb_id, lig_code, keep_het=("ZN",)):
    path = fetch(pdb_id)
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    rec, lig = [], []
    het_seen = {}
    for ln in lines:
        tag = ln[:6].strip()
        if tag in ("ATOM", "HETATM"):
            resn = ln[17:20].strip()
            alt = ln[16]
            chain = ln[21]
            if tag == "HETATM":
                het_seen[resn] = het_seen.get(resn, 0) + 1
            if alt not in (" ", "A"):
                continue
            if tag == "ATOM":
                if chain == "A":
                    rec.append(ln)
            elif resn == lig_code:
                if chain == "A":
                    lig.append(ln)
            elif resn in keep_het:
                if chain == "A":
                    rec.append(ln)
        elif tag in ("TER", "END"):
            continue

    if not lig:
        print(f"  !! {pdb_id}: 리간드 {lig_code} 없음. 발견된 HETATM: {het_seen}")
        return None

    rp = os.path.join(OUT, f"{pdb_id}_receptor.pdb")
    lp = os.path.join(OUT, f"{pdb_id}_ligand.pdb")
    with open(rp, "w", encoding="utf-8") as f:
        f.writelines(rec)
        f.write("END\n")
    with open(lp, "w", encoding="utf-8") as f:
        f.writelines(lig)
        f.write("END\n")

    xs = [float(l[30:38]) for l in lig]
    ys = [float(l[38:46]) for l in lig]
    zs = [float(l[46:54]) for l in lig]
    centre = [round(sum(v) / len(v), 3) for v in (xs, ys, zs)]
    size = [round(max(8.0, (max(v) - min(v)) + 8.0), 1) for v in (xs, ys, zs)]
    box = {"pdb_id": pdb_id, "ligand_code": lig_code, "ligand_atoms": len(lig),
           "receptor_atoms": len(rec), "centre": centre, "size": size,
           "het_counts": het_seen}
    with open(os.path.join(OUT, f"{pdb_id}_box.json"), "w", encoding="utf-8") as f:
        json.dump(box, f, ensure_ascii=False, indent=2)

    print(f"  {pdb_id}: 수용체 {len(rec)}원자 · 리간드({lig_code}) {len(lig)}원자")
    print(f"    상자 중심 {centre} 크기 {size}")
    print(f"    HETATM 구성: {het_seen}")
    return box


if __name__ == "__main__":
    targets = [("4M2R", "BZ1"), ("4M2V", "BZ1"), ("3HS4", "AZM")]
    for pid, lig in targets:
        split(pid, lig)
