from pathlib import Path
import itertools
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split, LeaveOneGroupOut

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research_results' / 'feature_separability'
OUT.mkdir(parents=True, exist_ok=True)
F = ['temperature', 'vibration', 'acoustic', 'current']
df = pd.read_csv(ROOT / 'dataset' / 'selected_dataset.csv')
X = df[F].astype(float)
y = df['label'].astype(int).to_numpy()
assert set(y) == {0,1} and np.isfinite(X.to_numpy()).all()
groups = df['machine_id'].to_numpy()
idx = np.arange(len(df))
tr, te = train_test_split(idx, test_size=.2, random_state=42, stratify=y)
folds = [('random_stratified','holdout',tr,te)]
for a,b in LeaveOneGroupOut().split(X,y,groups):
    folds.append(('machine_disjoint',str(groups[b[0]]),a,b))
ts = pd.to_datetime(df['timestamp'], errors='raise')
u = sorted(ts.unique()); cutoff = u[int(.8*len(u))]
folds.append(('chronological','latest_20pct_timestamps',idx[ts < cutoff],idx[ts >= cutoff]))
rows=[]
for f in F:
    a=X.loc[y==0,f]; b=X.loc[y==1,f]
    auc=roc_auc_score(y,X[f])
    rows.append(dict(feature=f,normal_min=a.min(),normal_max=a.max(),fault_min=b.min(),fault_max=b.max(),normal_mean=a.mean(),fault_mean=b.mean(),range_overlap=max(0,min(a.max(),b.max())-max(a.min(),b.min())),raw_auc=auc,absolute_direction_auc=max(auc,1-auc)))
pd.DataFrame(rows).to_csv(OUT/'class_feature_statistics.csv',index=False)
fig, axes=plt.subplots(2,2,figsize=(10,7))
for ax,f in zip(axes.flat,F):
    bins=np.linspace(X[f].min(),X[f].max(),36)
    for c,name in [(0,'Normal'),(1,'Fault')]:
        ax.hist(X.loc[y==c,f],bins=bins,density=True,alpha=.55,label=name)
    ax.set(xlabel=f, ylabel='Density'); ax.legend()
fig.tight_layout(); fig.savefig(OUT/'class_feature_distributions.png',dpi=400); fig.savefig(OUT/'class_feature_distributions.pdf'); plt.close(fig)
results=[]
for protocol,fold,a,b in folds:
    for k in range(1,5):
        for fs in itertools.combinations(F,k):
            cols=list(fs)
            models={'LR':make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000,random_state=42)), 'RF':RandomForestClassifier(n_estimators=100,random_state=42,n_jobs=1)}
            if k==1: models['Stump']=DecisionTreeClassifier(max_depth=1,random_state=42)
            for name,model in models.items():
                model.fit(X.iloc[a][cols],y[a]); pred=model.predict(X.iloc[b][cols]); prob=model.predict_proba(X.iloc[b][cols])[:,list(model.classes_).index(1)]
                row=dict(protocol=protocol,fold=fold,model=name,features='+'.join(cols),n_features=k,test_n=len(b),test_faults=int(y[b].sum()),accuracy=accuracy_score(y[b],pred),f1=f1_score(y[b],pred,zero_division=0),recall=recall_score(y[b],pred,zero_division=0),roc_auc=roc_auc_score(y[b],prob) if len(np.unique(y[b]))==2 else np.nan)
                if name=='Stump': row['threshold']=model.tree_.threshold[0] if model.tree_.node_count>1 else np.nan
                results.append(row)
r=pd.DataFrame(results); r.to_csv(OUT/'feature_subset_metrics.csv',index=False)
s=r.groupby(['protocol','model','features','n_features'],as_index=False).agg(mean_f1=('f1','mean'),std_f1=('f1','std'),mean_accuracy=('accuracy','mean'),mean_recall=('recall','mean'),mean_auc=('roc_auc','mean'),folds=('fold','count'))
s.to_csv(OUT/'feature_subset_summary.csv',index=False)
# Negative control: shuffle training labels only, keep the real held-out labels.
controls=[]
for protocol,fold,a,b in folds:
    for seed in range(10):
        shuffled=np.random.default_rng(seed).permutation(y[a])
        model=make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000,random_state=42))
        model.fit(X.iloc[a],shuffled); p=model.predict(X.iloc[b]); q=model.predict_proba(X.iloc[b])[:,1]
        controls.append(dict(protocol=protocol,fold=fold,seed=seed,accuracy=accuracy_score(y[b],p),f1=f1_score(y[b],p,zero_division=0),roc_auc=roc_auc_score(y[b],q) if len(np.unique(y[b]))==2 else np.nan))
pd.DataFrame(controls).to_csv(OUT/'shuffled_label_control.csv',index=False)
print('\nCLASS FEATURE STATISTICS\n',pd.DataFrame(rows).to_string(index=False))
print('\nSINGLE FEATURE MACHINE-DISJOINT RESULTS\n',s[(s.protocol=='machine_disjoint') & (s.n_features==1)].to_string(index=False))
print('\nSHUFFLED LABEL CONTROL (MEANS)\n',pd.DataFrame(controls).groupby('protocol')[['accuracy','f1','roc_auc']].mean().to_string())
print('\nSaved:',OUT)
print('Exploratory analysis only: subset selection on these results requires fresh independent validation. High separability does not establish label leakage or physical provenance.')
