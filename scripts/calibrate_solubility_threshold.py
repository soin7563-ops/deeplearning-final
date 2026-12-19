"""?? ?? ????? logS ??? ????."""
import os, sys
import pandas as pd
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP=os.path.join(HERE,"experiment")
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from calibrate_admet_thresholds import CONTROLS
from build_final_candidates import predict_solubility
vals=predict_solubility([x[3] for x in CONTROLS])
if any(v is None for v in vals): raise SystemExit("??? ?? ?? ??")
threshold=min(vals)
df=pd.DataFrame([{"drug":x[0],"chembl_id":x[1],"predicted_logS":v,"threshold_logS":threshold,"pass":int(v>=threshold)} for x,v in zip(CONTROLS,vals)])
df.to_csv(os.path.join(EXP,"solubility_threshold_calibration.csv"),index=False,encoding="utf-8-sig")
print(df.to_string(index=False)); print("???:",threshold)
