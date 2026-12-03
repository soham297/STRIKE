"""Read-only STRIKE dataset audit. Run from project root or any directory."""
import argparse, hashlib, json, platform, sys
from pathlib import Path
import pandas as pd
import numpy as np
import sklearn

FEATURES = ['temperature','vibration','acoustic','current']
REQUIRED = FEATURES + ['label']
p = argparse.ArgumentParser()
p.add_argument('--root', type=Path, default=Path.cwd())
a = p.parse_args()
root = a.root.resolve()
out = root / 'research_results'; out.mkdir(exist_ok=True)
report = {'environment': {'python': sys.version, 'platform': platform.platform(), 'pandas': pd.__version__, 'numpy': np.__version__, 'sklearn': sklearn.__version__}, 'datasets': {}}
for name in ['industrial_dataset.csv','selected_dataset.csv','live_sensor_data.csv']:
    path = root / 'dataset' / name
    if not path.exists():
        report['datasets'][name] = {'status':'missing'}; continue
    df = pd.read_csv(path)
    r = {'rows':len(df),'columns':list(df.columns),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'missing_values':{str(k):int(v) for k,v in df.isna().sum().items()},'duplicate_full_rows':int(df.duplicated().sum()),'missing_required_columns':[c for c in REQUIRED if c not in df]}
    if 'label' in df:
        r['label_counts']={str(k):int(v) for k,v in df.label.value_counts(dropna=False).items()}
    for c in ['machine_id','production_line']:
        if c in df: r[c+'_counts']={str(k):int(v) for k,v in df[c].value_counts(dropna=False).items()}
    if 'timestamp' in df:
        t=pd.to_datetime(df.timestamp,errors='coerce'); r['timestamp']={'invalid_or_missing':int(t.isna().sum()),'min':str(t.min()),'max':str(t.max())}
    if all(c in df for c in FEATURES):
        x=df[FEATURES].apply(pd.to_numeric,errors='coerce'); x=x.replace([np.inf,-np.inf],np.nan)
        r['invalid_or_missing_numeric']={k:int(v) for k,v in x.isna().sum().items()}
        r['duplicate_feature_rows']=int(x.duplicated().sum())
        r['feature_statistics']=json.loads(x.describe().to_json())
        if 'label' in df:
            tmp=x.assign(label=df.label).dropna(); r['identical_feature_groups_with_conflicting_labels']=int((tmp.groupby(FEATURES)['label'].nunique()>1).sum())
    report['datasets'][name]=r
path=out/'dataset_audit.json'; path.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
print(json.dumps(report,indent=2,allow_nan=False)); print('\nSaved:',path)
print('Note: statistics do not establish dataset provenance, label validity, or absence of leakage.')
