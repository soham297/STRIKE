"""STRIKE E04: independent AI4I benchmark, not cross-dataset model transfer.
Run from C:\\STRIKE. Requires pandas, numpy, scikit-learn, matplotlib.
Optional xgboost. Download ai4i2020.csv from UCI and place in dataset/.
"""
from pathlib import Path
import hashlib, json, platform, time
import numpy as np
import pandas as pd
import sklearn
import matplotlib.pyplot as plt
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, average_precision_score, matthews_corrcoef, confusion_matrix)

ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT / 'dataset' / 'ai4i2020.csv'
OUT = ROOT / 'research_results' / 'external_benchmark'
OUT.mkdir(parents=True, exist_ok=True)
SEED = 42
NUM = ['Air temperature [K]', 'Process temperature [K]', 'Rotational speed [rpm]', 'Torque [Nm]', 'Tool wear [min]']
CAT = ['Type']
TARGET = 'Machine failure'

def main():
    if not PATH.exists():
        raise SystemExit(f'Download ai4i2020.csv from https://archive.ics.uci.edu/dataset/601/ai4i and save to {PATH}')
    df = pd.read_csv(PATH)
    needed = NUM + CAT + [TARGET]
    if not set(needed).issubset(df.columns):
        raise ValueError(f'Missing columns: {set(needed)-set(df.columns)}')
    if df[needed].isna().any().any():
        raise ValueError('Unexpected missing values; investigate before evaluation.')
    X = df[NUM + CAT].copy()
    if not np.isfinite(X[NUM].to_numpy(dtype=float)).all():
        raise ValueError('Non-finite sensor readings')
    y = df[TARGET].to_numpy()
    if set(np.unique(y)) != {0, 1}:
        raise ValueError('Expected binary 0/1 labels')
    idx = np.arange(len(df))
    dev, test = train_test_split(idx, test_size=.2, stratify=y, random_state=SEED)
    folds = [(f'cv_{i+1}',dev[a],dev[b]) for i,(a,b) in enumerate(StratifiedKFold(5,shuffle=True,random_state=SEED).split(X.iloc[dev],y[dev]))]
    folds += [('holdout',dev,test)]
    pre = ColumnTransformer([('numeric',StandardScaler(),NUM),('type',OneHotEncoder(handle_unknown='ignore',sparse_output=False),CAT)])
    models = {'Dummy':DummyClassifier(strategy='most_frequent'), 'LR':LogisticRegression(max_iter=2000,random_state=SEED),
        'DT':DecisionTreeClassifier(random_state=SEED), 'KNN':KNeighborsClassifier(n_neighbors=5),
        'SVM':SVC(probability=True,random_state=SEED), 'RF':RandomForestClassifier(n_estimators=100,random_state=SEED,n_jobs=1),
        'HGB':HistGradientBoostingClassifier(random_state=SEED), 'MLP':MLPClassifier(hidden_layer_sizes=(32,),max_iter=500,random_state=SEED)}
    try:
        from xgboost import XGBClassifier
        models['XGB'] = XGBClassifier(n_estimators=100,random_state=SEED,n_jobs=1,eval_metric='logloss')
    except ImportError:
        print('Optional XGBoost unavailable; skipping.')
    rows=[]; predictions=[]; membership=[]
    for name,tr,te in folds:
        for role,ids in [('train',tr),('test',te)]:
            membership.extend({'split':name,'row_index':int(i),'role':role} for i in ids)
        print(f'\n{name}: train={len(tr)}, test={len(te)}, test failures={y[te].sum()}')
        for model,est in models.items():
            pipe=Pipeline([('pre',clone(pre)),('classifier',clone(est))])
            t=time.perf_counter_ns(); pipe.fit(X.iloc[tr],y[tr]); train_ms=(time.perf_counter_ns()-t)/1e6
            xt=X.iloc[te]; pred=pipe.predict(xt); score=pipe.predict_proba(xt)[:,list(pipe.classes_).index(1)]
            times=[]
            for _ in range(5):
                t=time.perf_counter_ns(); pipe.predict(xt); times.append((time.perf_counter_ns()-t)/len(te)/1000)
            tn,fp,fn,tp=confusion_matrix(y[te],pred,labels=[0,1]).ravel()
            r=dict(split=name,model=model,train_n=len(tr),test_n=len(te),test_faults=int(y[te].sum()),accuracy=accuracy_score(y[te],pred),precision=precision_score(y[te],pred,zero_division=0),recall=recall_score(y[te],pred,zero_division=0),f1=f1_score(y[te],pred,zero_division=0),roc_auc=roc_auc_score(y[te],score),average_precision=average_precision_score(y[te],score),mcc=matthews_corrcoef(y[te],pred),tn=tn,fp=fp,fn=fn,tp=tp,train_ms=train_ms,batch_predict_us_per_sample=float(np.median(times)))
            rows.append(r)
            predictions.extend(dict(split=name,model=model,row_index=int(i),actual=int(a),predicted=int(p),score=float(s)) for i,a,p,s in zip(te,y[te],pred,score))
            print(f'{model:5s} accuracy={r["accuracy"]:.4f} F1={r["f1"]:.4f} recall={r["recall"]:.4f} AP={r["average_precision"]:.4f}')
    metrics=pd.DataFrame(rows); metrics.to_csv(OUT/'metrics.csv',index=False)
    hold=metrics[metrics.split=='holdout']; hold.to_csv(OUT/'holdout_metrics.csv',index=False)
    cols=['accuracy','precision','recall','f1','roc_auc','average_precision','mcc','train_ms','batch_predict_us_per_sample']
    summary=metrics[metrics.split.str.startswith('cv_')].groupby('model')[cols].agg(['mean','std']); summary.columns=['_'.join(c) for c in summary.columns]; summary.to_csv(OUT/'cv_summary.csv')
    pd.DataFrame(predictions).to_csv(OUT/'predictions.csv',index=False)
    pd.DataFrame(membership).to_csv(OUT/'split_membership.csv',index=False)
    config=dict(source='https://doi.org/10.24432/C5HS5C',dataset_sha256=hashlib.sha256(PATH.read_bytes()).hexdigest(),rows=len(df),class_counts={str(k):int(v) for k,v in pd.Series(y).value_counts().items()},features=NUM+CAT,excluded_columns=[c for c in df.columns if c not in needed],target=TARGET,seed=SEED,protocol='80:20 stratified holdout; 5-fold stratified CV within development set; fixed untuned models; no threshold optimization',python=platform.python_version(),platform=platform.platform(),sklearn=sklearn.__version__,pandas=pd.__version__,numpy=np.__version__,model_parameters={k:v.get_params() for k,v in models.items()})
    (OUT/'configuration.json').write_text(json.dumps(config,indent=2,default=str),encoding='utf-8')
    for metric in ['f1','recall','average_precision','mcc']:
        fig,ax=plt.subplots(figsize=(7,3.6)); ax.bar(hold.model,hold[metric]); ax.set_ylabel(metric.replace('_',' ').upper()); ax.set_ylim(-1 if metric=='mcc' else 0,1.05); ax.grid(axis='y',alpha=.2); fig.tight_layout()
        for ext in ['png','pdf']: fig.savefig(OUT/f'holdout_{metric}.{ext}',dpi=400)
        plt.close(fig)
    print(f'\nSaved results: {OUT}')

if __name__=='__main__': main()
