"""STRIKE E05: exploratory AI4I optimization; preserves E04 holdout.
Nested development CV, training-only weighting/preprocessing, OOF thresholds.
Run from STRIKE; requires pandas, numpy, sklearn, matplotlib, joblib, threadpoolctl.
"""
from pathlib import Path
import json, hashlib, time, platform
import numpy as np
import pandas as pd
import sklearn
import matplotlib.pyplot as plt
import joblib
from threadpoolctl import threadpool_limits
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.model_selection import StratifiedKFold, train_test_split, GridSearchCV, cross_val_predict
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score, fbeta_score, roc_auc_score, average_precision_score, matthews_corrcoef, confusion_matrix, precision_recall_curve)
ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'dataset/ai4i2020.csv'
PREV=ROOT/'research_results/external_benchmark'
OUT=ROOT/'research_results/model_optimization'
SEED=42
NUM=['Air temperature [K]','Process temperature [K]','Rotational speed [rpm]','Torque [Nm]','Tool wear [min]']
CAT=['Type']; TARGET='Machine failure'

def choose_threshold(y,p,beta):
    precision,recall,thresholds=precision_recall_curve(y,p)
    a,b=precision[:-1],recall[:-1]; den=beta**2*a+b
    scores=np.divide((1+beta**2)*a*b,den,out=np.zeros_like(a),where=den>0)
    return float(thresholds[np.flatnonzero(np.isclose(scores,scores.max(),rtol=0,atol=1e-12))[-1]])

def evaluate(y,p,t):
    pred=(p>=t).astype(int); tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return dict(threshold=t,accuracy=accuracy_score(y,pred),precision=precision_score(y,pred,zero_division=0),recall=recall_score(y,pred,zero_division=0),f1=f1_score(y,pred,zero_division=0),f2=fbeta_score(y,pred,beta=2,zero_division=0),roc_auc=roc_auc_score(y,p),average_precision=average_precision_score(y,p),mcc=matthews_corrcoef(y,pred),tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp))

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    df=pd.read_csv(DATA); X=df[NUM+CAT]; y=df[TARGET].to_numpy(dtype=int)
    assert not X.isna().any().any() and np.isfinite(X[NUM].to_numpy()).all() and set(y)=={0,1}
    sha=hashlib.sha256(DATA.read_bytes()).hexdigest()
    config=json.loads((PREV/'configuration.json').read_text(encoding='utf-8'))
    if sha!=config['dataset_sha256']: raise ValueError('Dataset differs from E04')
    dev,test=train_test_split(np.arange(len(y)),test_size=.2,stratify=y,random_state=SEED)
    membership=pd.read_csv(PREV/'split_membership.csv'); hold=membership[membership.split=='holdout']
    assert set(dev)==set(hold.loc[hold.role=='train','row_index']) and set(test)==set(hold.loc[hold.role=='test','row_index']), 'E04 partition mismatch'
    pre=ColumnTransformer([('numeric',StandardScaler(),NUM),('type',OneHotEncoder(handle_unknown='ignore',sparse_output=False),CAT)])
    models={
      'LR':(LogisticRegression(max_iter=2000,random_state=SEED),{'C':[.1,1,10],'class_weight':[None,'balanced']}),
      'RF':(RandomForestClassifier(n_estimators=100,random_state=SEED,n_jobs=1),{'max_depth':[6,None],'min_samples_leaf':[1,4],'class_weight':[None,'balanced']}),
      'HGB':(HistGradientBoostingClassifier(random_state=SEED,early_stopping=False),{'max_leaf_nodes':[15,31],'learning_rate':[.05,.1],'class_weight':[None,'balanced']})}
    try:
        from xgboost import XGBClassifier
        models['XGB']=(XGBClassifier(n_estimators=100,random_state=SEED,n_jobs=1,eval_metric='logloss'),{'max_depth':[3,6],'learning_rate':[.05,.1],'scale_pos_weight':[1,10,28]})
    except ImportError: print('XGBoost unavailable: skipping optional model')
    outer=StratifiedKFold(5,shuffle=True,random_state=SEED)
    rows=[]; final=[]; params=[]; predictions=[]; oofrows=[]
    def search_model(est,grid,ids,seed):
        pipe=Pipeline([('pre',clone(pre)),('clf',clone(est))])
        inner=StratifiedKFold(3,shuffle=True,random_state=seed)
        search=GridSearchCV(pipe,{'clf__'+k:v for k,v in grid.items()},scoring='average_precision',cv=inner,n_jobs=1,error_score='raise',refit=True)
        search.fit(X.iloc[ids],y[ids]); return search,inner
    for name,(est,grid) in models.items():
        print('\nMODEL',name,flush=True)
        for fold,(a,b) in enumerate(outer.split(X.iloc[dev],y[dev]),1):
            tr,va=dev[a],dev[b]; search,inner=search_model(est,grid,tr,SEED+fold)
            p_oof=cross_val_predict(clone(search.best_estimator_),X.iloc[tr],y[tr],cv=inner,method='predict_proba',n_jobs=1)[:,1]
            thresholds={'default':.5,'F1':choose_threshold(y[tr],p_oof,1),'F2':choose_threshold(y[tr],p_oof,2)}
            p=search.best_estimator_.predict_proba(X.iloc[va])[:,1]
            for policy,t in thresholds.items():
                r=evaluate(y[va],p,t); rows.append(dict(model=name,fold=fold,policy=policy,**r))
                print(f'fold={fold} {policy} threshold={t:.4f} F1={r["f1"]:.4f} recall={r["recall"]:.4f}',flush=True)
            params.append(dict(model=name,stage=f'outer_{fold}',best_params=search.best_params_,inner_ap=search.best_score_,thresholds=thresholds))
            oofrows.extend(dict(model=name,fold=fold,row_index=int(i),actual=int(y[i]),score=float(s)) for i,s in zip(va,p))
        start=time.perf_counter(); search,inner=search_model(est,grid,dev,SEED+99)
        p_oof=cross_val_predict(clone(search.best_estimator_),X.iloc[dev],y[dev],cv=inner,method='predict_proba',n_jobs=1)[:,1]
        thresholds={'default':.5,'F1':choose_threshold(y[dev],p_oof,1),'F2':choose_threshold(y[dev],p_oof,2)}
        selection_s=time.perf_counter()-start
        model=search.best_estimator_; xt=X.iloc[test]; p=model.predict_proba(xt)[:,1]
        times=[]
        for _ in range(10):
            start=time.perf_counter_ns(); model.predict_proba(xt); times.append((time.perf_counter_ns()-start)/len(test)/1000)
        artifact=OUT/f'{name}_pipeline.joblib'; joblib.dump(model,artifact)
        for policy,t in thresholds.items():
            r=evaluate(y[test],p,t); final.append(dict(model=name,policy=policy,selection_s=selection_s,batch_probability_us_per_sample=float(np.median(times)),model_bytes=artifact.stat().st_size,**r))
            predictions.extend(dict(model=name,policy=policy,row_index=int(i),actual=int(y[i]),score=float(s),predicted=int(s>=t)) for i,s in zip(test,p))
            print(f'FOLLOW-UP HOLDOUT {policy}: F1={r["f1"]:.4f} recall={r["recall"]:.4f} FP={r["fp"]} FN={r["fn"]}',flush=True)
        params.append(dict(model=name,stage='full_development',best_params=search.best_params_,inner_ap=search.best_score_,thresholds=thresholds))
    outer_df=pd.DataFrame(rows); outer_df.to_csv(OUT/'nested_cv_metrics.csv',index=False)
    cols=['accuracy','precision','recall','f1','f2','roc_auc','average_precision','mcc']
    summary=outer_df.groupby(['model','policy'])[cols].agg(['mean','std']); summary.columns=['_'.join(c) for c in summary.columns]; summary.to_csv(OUT/'nested_cv_summary.csv')
    f=pd.DataFrame(final); f.to_csv(OUT/'holdout_metrics.csv',index=False)
    pd.DataFrame(predictions).to_csv(OUT/'holdout_predictions.csv',index=False); pd.DataFrame(oofrows).to_csv(OUT/'outer_predictions.csv',index=False)
    (OUT/'selected_parameters.json').write_text(json.dumps(params,indent=2),encoding='utf-8')
    (OUT/'configuration.json').write_text(json.dumps(dict(dataset_sha256=sha,seed=SEED,python=platform.python_version(),sklearn=sklearn.__version__,numpy=np.__version__,pandas=pd.__version__,platform=platform.platform(),protocol='5 outer development folds, 3 inner folds, AP grid selection, inner OOF F1/F2 thresholds, E04 holdout reused for exploratory follow-up; no independent confirmation',thread_limit=1,models=list(models),grids={k:v[1] for k,v in models.items()},holdout_n=len(test)),indent=2),encoding='utf-8')
    for metric in ['f1','recall','precision']:
        ax=f.pivot(index='model',columns='policy',values=metric)[['default','F1','F2']].plot.bar(figsize=(7,4),rot=0); ax.set_ylim(0,1.05); ax.set_ylabel(metric.upper()); ax.grid(axis='y',alpha=.2); ax.figure.tight_layout()
        for ext in ['png','pdf']: ax.figure.savefig(OUT/f'holdout_{metric}.{ext}',dpi=400)
        plt.close(ax.figure)
    print('Saved:',OUT)
if __name__=='__main__':
    with threadpool_limits(limits=1): main()
