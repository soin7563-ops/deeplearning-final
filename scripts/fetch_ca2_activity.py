"""CA2(CHEMBL205) 활성 데이터를 ChEMBL REST API에서 내려받아 학습용 CSV로 저장한다.

출력: data/ca2_activity_raw.csv
    - 활성값이 pChEMBL로 환산된 레코드만 수집한다(IC50/Ki/Kd 혼합을 같은 척도로 다루기 위함).
    - 사람 CA2 단일 단백질 표적(CHEMBL205)에 한정한다.
"""
import csv, json, os, sys, time, urllib.request

BASE = "https://www.ebi.ac.uk/chembl/api/data"
TARGET = "CHEMBL205"
UA = {"User-Agent": "python-urllib/3 coursework-script"}
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "data", "ca2_activity_raw.csv")

FIELDS = ["molecule_chembl_id", "canonical_smiles", "standard_type", "standard_relation",
          "standard_value", "standard_units", "pchembl_value", "assay_chembl_id",
          "assay_type", "target_organism", "document_chembl_id", "data_validity_comment"]


def get(url, tries=6):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode())
        except Exception as e:  # 500/timeout 가 잦아 재시도한다
            last = e
            time.sleep(3 + 3 * i)
    raise RuntimeError(f"{url} 실패: {last}")


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    url = (f"{BASE}/activity.json?target_chembl_id={TARGET}"
           f"&pchembl_value__isnull=false&limit=1000")
    n = 0
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        while url:
            d = get(url)
            for a in d["activities"]:
                w.writerow({k: a.get(k) for k in FIELDS})
                n += 1
            meta = d["page_meta"]
            nxt = meta.get("next")
            print(f"  {n:>6} / {meta['total_count']}", flush=True)
            url = ("https://www.ebi.ac.uk" + nxt) if nxt else None
            time.sleep(0.2)
    print(f"저장 완료: {OUT} ({n}행)")


if __name__ == "__main__":
    main()
