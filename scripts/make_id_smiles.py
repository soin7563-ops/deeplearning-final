"""ChEMBL 37 배포본(chembl_37_chemreps.txt.gz)에서 수업 규격의 id-SMILES 파일을 만든다.

수업 실습 ZIP의 screen.py는 `chembl_37_id_smiles.zip` 안의
`chembl_37_id_smiles.txt`(탭 구분, 헤더 chembl_id/smiles)를 읽는다.
교수 배포본을 받지 못해 공개 원본에서 같은 규격으로 재구성한다.

출력: data/chembl_37_id_smiles.zip, data/chembl_37_id_smiles.sha256
"""
import csv, gzip, hashlib, io, os, sys, zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "data", "chembl_37_chemreps.txt.gz")
TXT_NAME = "chembl_37_id_smiles.txt"
OUT_ZIP = os.path.join(HERE, "data", "chembl_37_id_smiles.zip")


def main():
    if not os.path.exists(SRC):
        sys.exit(f"원본 없음: {SRC}")

    rows = 0
    blank = 0
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter="\t", lineterminator="\n")
    w.writerow(["chembl_id", "smiles"])

    with gzip.open(SRC, "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        print("원본 헤더:", header)
        try:
            i_id = header.index("chembl_id")
            i_smi = header.index("canonical_smiles")
        except ValueError:
            sys.exit(f"예상한 열이 없다: {header}")
        for rec in r:
            if len(rec) <= max(i_id, i_smi):
                continue
            cid, smi = rec[i_id].strip(), rec[i_smi].strip()
            if not smi:
                blank += 1
                continue
            w.writerow([cid, smi])
            rows += 1

    data = buf.getvalue().encode("utf-8")
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr(TXT_NAME, data)

    digest = hashlib.sha256(data).hexdigest()
    with open(os.path.join(HERE, "data", "chembl_37_id_smiles.sha256"), "w",
              encoding="utf-8") as f:
        f.write(f"{digest}  {TXT_NAME}\n")

    print(f"구조 보유 행: {rows:,}")
    print(f"SMILES 비어 제외: {blank:,}")
    print(f"저장: {OUT_ZIP} ({os.path.getsize(OUT_ZIP)/1024/1024:.1f} MB)")
    print(f"{TXT_NAME} sha256: {digest}")


if __name__ == "__main__":
    main()
