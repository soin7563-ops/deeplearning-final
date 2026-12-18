"""질병에서 표적 단백질을 고른 과정을 공개 API 조회로 재현한다.

흐름
  1 Open Targets에서 녹내장(MONDO_0005041)과 연관된 표적 상위 목록을 받는다.
  2 그중 소분자 약물이 실제로 승인된 표적만 후보로 남긴다.
     (유전적 연관 점수가 높아도 약물로 조절할 수 있다는 뜻은 아니다)
  3 후보마다 ChEMBL 활성 데이터량과 RCSB PDB 구조 수를 센다.
     활성 데이터가 적으면 활성 예측 모델을 학습할 수 없고,
     공결정 구조가 없으면 도킹의 결합 자리를 정할 수 없다.
  4 수업 예시 표적 EGFR을 대조로 함께 센다.

출력: experiment/target_selection.csv, experiment/target_selection_sources.csv
"""
import csv, json, os, time, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
os.makedirs(EXP, exist_ok=True)
UA = {"User-Agent": "python-urllib/3 coursework-script"}
CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
DISEASE = "MONDO_0005041"   # glaucoma


def get(url, tries=5):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA),
                                        timeout=90) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            time.sleep(2 + 2 * i)
    raise RuntimeError(f"{url}: {last}")


def post(url, payload, tries=5):
    """RCSB 검색 API는 결과가 0건이면 204와 빈 본문을 돌려준다. 이때는 0건으로 읽는다."""
    body = json.dumps(payload).encode()
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(
                url, data=body, headers={**UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                raw = r.read().decode().strip()
            if not raw:
                return {"total_count": 0, "result_set": []}
            return json.loads(raw)
        except Exception as e:
            last = e
            time.sleep(2 + 2 * i)
    raise RuntimeError(f"{url}: {last}")


# --- 1. Open Targets 연관 표적 -----------------------------------------------
q = {"query": "query($id:String!){disease(efoId:$id){id name "
               "associatedTargets(page:{index:0,size:25}){count rows{score "
               "target{id approvedSymbol approvedName}}}}}",
     "variables": {"id": DISEASE}}
ot = post("https://api.platform.opentargets.org/api/v4/graphql", q)
dis = ot["data"]["disease"]
assoc = {r["target"]["approvedSymbol"]: round(r["score"], 4)
         for r in dis["associatedTargets"]["rows"]}
print(f"Open Targets: {dis['name']} · 연관 표적 {dis['associatedTargets']['count']:,}개")
print("상위 25개 중 소분자 약물 표적만 후보로 추린다")

# --- 2. 후보와 대조군 ---------------------------------------------------------
CANDIDATES = [
    ("CA2", "P00918", "CHEMBL205", "녹내장", "탄산무수화효소 II · 방수 생성 억제"),
    ("ROCK1", "Q13464", "CHEMBL3231", "녹내장", "Rho 결합 인산화효소 1 · 섬유주 유출"),
    ("ROCK2", "O75116", "CHEMBL2973", "녹내장", "Rho 결합 인산화효소 2 · 섬유주 유출"),
    ("PTGFR", "P43088", "CHEMBL1987", "녹내장", "프로스타글란딘 FP 수용체 · 포도막공막 유출"),
    ("ADRB2", "P07550", "CHEMBL210", "녹내장", "베타2 아드레날린 수용체 · 방수 생성 억제"),
    ("EGFR", "P00533", "CHEMBL203", "대조(수업 예시)", "상피성장인자 수용체"),
]


def act_count(tid, stype=None, pchembl=False):
    q = f"target_chembl_id={tid}&limit=1"
    if stype:
        q += f"&standard_type={stype}"
    if pchembl:
        q += "&pchembl_value__isnull=false"
    return get(f"{CHEMBL}/activity.json?{q}")["page_meta"]["total_count"]


def approved_drugs(tid):
    d = get(f"{CHEMBL}/mechanism.json?target_chembl_id={tid}&limit=200")
    names = []
    for m in d.get("mechanisms", []):
        try:
            mol = get(f"{CHEMBL}/molecule/{m['molecule_chembl_id']}.json")
        except Exception:
            continue
        try:
            ph = float(mol.get("max_phase"))
        except (TypeError, ValueError):
            continue
        if ph >= 4 and mol.get("pref_name"):
            names.append(mol["pref_name"])
    return sorted(set(names))


def pdb_counts(acc):
    def run(nodes):
        p = {"query": {"type": "group", "logical_operator": "and", "nodes": nodes},
             "return_type": "entry", "request_options": {"return_counts": True}}
        return post("https://search.rcsb.org/rcsbsearch/v2/query", p)["total_count"]

    base = [{"type": "terminal", "service": "text", "parameters": {
        "attribute": "rcsb_polymer_entity_container_identifiers."
                     "reference_sequence_identifiers.database_accession",
        "operator": "exact_match", "value": acc}}]
    holo = base + [
        {"type": "terminal", "service": "text", "parameters": {
            "attribute": "rcsb_entry_info.nonpolymer_entity_count",
            "operator": "greater_or_equal", "value": 1}},
        {"type": "terminal", "service": "text", "parameters": {
            "attribute": "rcsb_entry_info.resolution_combined",
            "operator": "less_or_equal", "value": 2.5}}]
    return run(base), run(holo)


rows = []
for sym, acc, tid, grp, note in CANDIDATES:
    print(f"  조회 중 {sym} ...", flush=True)
    ic50, ki, pch = act_count(tid, "IC50"), act_count(tid, "Ki"), act_count(tid, pchembl=True)
    drugs = approved_drugs(tid)
    n_all, n_holo = pdb_counts(acc)
    rows.append({
        "symbol": sym, "group": grp, "uniprot": acc, "chembl_target": tid,
        "opentargets_assoc_score": assoc.get(sym, ""),
        "pchembl_activities": pch, "IC50_records": ic50, "Ki_records": ki,
        "pdb_structures": n_all, "pdb_holo_le_2.5A": n_holo,
        "approved_drugs_n": len(drugs),
        "approved_drugs": "; ".join(drugs[:8]),
        "role": note,
    })

with open(os.path.join(EXP, "target_selection.csv"), "w", newline="",
          encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

SOURCES = [
    ("Open Targets Platform · 녹내장", f"https://platform.opentargets.org/disease/{DISEASE}"),
    ("UniProt P00918 (CA2)", "https://www.uniprot.org/uniprotkb/P00918/entry"),
    ("RCSB PDB 4M2R", "https://www.rcsb.org/structure/4M2R"),
    ("RCSB PDB 4M2V (대조: CA9 모방 변이체)", "https://www.rcsb.org/structure/4M2V"),
    ("ChEMBL target CHEMBL205 (CA2)", "https://www.ebi.ac.uk/chembl/target_report_card/CHEMBL205/"),
    ("ChEMBL 37 배포 파일",
     "https://ftp.ebi.ac.uk/pub/databases/chembl/ChEMBLdb/latest/chembl_37_chemreps.txt.gz"),
]
with open(os.path.join(EXP, "target_selection_sources.csv"), "w", newline="",
          encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["source", "url", "checked_on"])
    today = time.strftime("%Y-%m-%d")
    for name, url in SOURCES:
        w.writerow([name, url, today])

print(f"\n{'표적':<8}{'연관점수':>9}{'pChEMBL':>9}{'PDB':>7}{'공결정<=2.5A':>13}"
      f"{'승인약':>6}  설명")
for r in rows:
    print(f"{r['symbol']:<8}{str(r['opentargets_assoc_score']):>9}"
          f"{r['pchembl_activities']:>9}{r['pdb_structures']:>7}"
          f"{r['pdb_holo_le_2.5A']:>13}{r['approved_drugs_n']:>6}  {r['role']}")
print("\n저장: experiment/target_selection.csv, experiment/target_selection_sources.csv")
