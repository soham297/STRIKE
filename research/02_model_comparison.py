"""STRIKE baseline evaluation. Run from any directory. Does not modify existing models."""
from pathlib import Path
import json, time, platform, warnings
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.model_selection import train_test_split, LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, average_precision_score, matthews_corrcoef, confusion_matrix)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'research_results' / 'model_comparison'
FEATURES = ['temperature','vibration','acoustic','current']
SEED=42

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df=pd.read_csv(ROOT/'dataset'/'selected_dataset.csv')
    X=df[FEATURES].apply(pd.to_numeric,errors='raise').to_numpy()
    y=pd.to_numeric(df.label,errors='raise').to_numpy()
    if not np.isfinite(X).all() or set(np.unique(y)) != {0,1}: raise ValueError('Expected finite features and binary labels 0/1')
    groups=df.machine_id.to_numpy()
    times=pd.to_datetime(df.timestamp,errors='raise')
    idx=np.arange(len(df))
    train,test=train_test_split(idx,test_size=.2,random_state=SEED,stratify=y)
    splits=[('random_stratified','holdout',train,test)]
    for tr,te in LeaveOneGroupOut().split(X,y,groups):
        splits.append(('machine_disjoint',str(groups[te[0]]),tr,te))
    unique_times=np.sort(times.unique()); cutoff=unique_times[int(.8*len(unique_times))]
    splits.append(('chronological','latest_20pct_timestamps',idx[times<cutoff],idx[times>=cutoff]))
    models={
      'Dummy':DummyClassifier(strategy='most_frequent'),
      'LR':make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000,random_state=SEED)),
      'DT':DecisionTreeClassifier(random_state=SEED),
      'KNN':make_pipeline(StandardScaler(),KNeighborsClassifier(n_neighbors=5)),
      'SVM':make_pipeline(StandardScaler(),SVC(kernel='rbf',probability=True,random_state=SEED)),
      'RF':RandomForestClassifier(n_estimators=100,random_state=SEED,n_jobs=1),
      'HGB':HistGradientBoostingClassifier(random_state=SEED),
      'MLP':make_pipeline(StandardScaler(),MLPClassifier(hidden_layer_sizes=(32,16),max_iter=1000,random_state=SEED))}
    try:
        from xgboost import XGBClassifier
        models['XGB']=XGBClassifier(n_estimators=100,max_depth=4,learning_rate=.1,random_state=SEED,n_jobs=1,eval_metric='logloss')
    except ImportError:
        print('Optional XGBoost not installed; HGB remains the boosting baseline.')
    rows=[]; preds=[]; memberships=[]; skips=[]
    for protocol,fold,tr,te in splits:
        for role,ids in [('train',tr),('test',te)]:
            memberships.extend(dict(protocol=protocol,fold=fold,row=int(i),role=role) for i in ids)
        if len(np.unique(y[tr]))<2 or not len(te):
            skips.append(dict(protocol=protocol,fold=fold,reason='Single-class or empty training set, or empty test set')); continue
        print(f'\n{protocol} / {fold}: train={len(tr)}, test={len(te)}, test faults={sum(y[te]==1)}')
        for name,base in models.items():
            model=clone(base)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                t=time.perf_counter(); model.fit(X[tr],y[tr]); fit=time.perf_counter()-t
                pred=model.predict(X[te]); prob=model.predict_proba(X[te])[:,list(model.classes_).index(1)]
            # Warmed, repeated batch prediction: desktop timing, not Pi latency.
            model.predict(X[te]); durations=[]
            for _ in range(15):
                t=time.perf_counter_ns(); model.predict(X[te]); durations.append((time.perf_counter_ns()-t)/1e6/len(te))
            tn,fp,fn,tp=confusion_matrix(y[te],pred,labels=[0,1]).ravel()
            both=len(np.unique(y[te]))==2
            row=dict(protocol=protocol,fold=fold,model=name,train_n=len(tr),test_n=len(te),test_faults=int(sum(y[te]==1)),accuracy=accuracy_score(y[te],pred),precision=precision_score(y[te],pred,zero_division=0),recall=recall_score(y[te],pred,zero_division=0) if tp+fn else np.nan,f1=f1_score(y[te],pred,zero_division=0) if tp+fn else np.nan,roc_auc=roc_auc_score(y[te],prob) if both else np.nan,average_precision=average_precision_score(y[te],prob) if both else np.nan,mcc=matthews_corrcoef(y[te],pred) if both else np.nan,false_negative_rate=fn/(fn+tp) if fn+tp else np.nan,tn=tn,fp=fp,fn=fn,tp=tp,fit_seconds=fit,batch_predict_ms_per_sample_median=float(np.median(durations)),warnings=' | '.join(str(w.message) for w in caught))
            rows.append(row)
            preds.extend(dict(protocol=protocol,fold=fold,model=name,row=int(i),actual=int(a),predicted=int(p),fault_probability=float(s)) for i,a,p,s in zip(te,y[te],pred,prob))
            print(f'{name:6s} accuracy={row["accuracy"]:.4f} F1={row["f1"]:.4f} recall={row["recall"]:.4f}')
    results=pd.DataFrame(rows)
    results.to_csv(OUT/'metrics.csv',index=False)
    pd.DataFrame(preds).to_csv(OUT/'predictions.csv',index=False)
    pd.DataFrame(memberships).to_csv(OUT/'split_membership.csv',index=False)
    metrics=['accuracy','precision','recall','f1','roc_auc','average_precision','mcc','false_negative_rate','fit_seconds','batch_predict_ms_per_sample_median']
    results.groupby(['protocol','model'])[metrics].agg(['mean','std','count']).to_csv(OUT/'summary.csv')
    (OUT/'configuration.json').write_text(json.dumps(dict(python=platform.python_version(),platform=platform.platform(),sklearn=sklearn.__version__,seed=SEED,features=FEATURES,chronological_cutoff=str(cutoff),models={k:repr(v) for k,v in models.items()},skipped=skips,notes='Untuned baselines; machine means are unweighted; undefined metrics are blank; no independent final test after model selection; timing is warmed batch prediction only.'),indent=2))
    for metric in ['f1','recall','mcc','average_precision']:
        table=results.groupby(['model','protocol'])[metric].mean().unstack()
        ax=table.plot(kind='bar',figsize=(10,5),color=['#D98245','#308A83','#537AB5'][:len(table.columns)],width=.8)
        ax.set_ylabel(metric.replace('_',' ').upper()); ax.set_xlabel('Classifier'); ax.set_ylim(-1 if metric=='mcc' else 0,1.05); ax.legend(title='Evaluation protocol',fontsize=8); ax.grid(axis='y',alpha=.2); plt.xticks(rotation=0); plt.tight_layout()
        plt.savefig(OUT/f'{metric}_comparison.png',dpi=600); plt.savefig(OUT/f'{metric}_comparison.pdf'); plt.close()
    print('\nSaved results:',OUT)

if __name__=='__main__': main()
