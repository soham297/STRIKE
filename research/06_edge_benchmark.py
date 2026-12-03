"""STRIKE E06: benchmark E05 pipelines on the actual edge host.
Run from STRIKE. Only load trusted, self-generated joblib artifacts.
--refit reconstructs selected E05 configurations on the development partition
instead of loading possibly incompatible Windows artifacts. Refit is recorded.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import argparse, hashlib, json, platform, time, sys, subprocess, threading
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn, joblib, psutil
from threadpoolctl import threadpool_limits
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import f1_score, recall_score, precision_score, confusion_matrix
ROOT=Path(__file__).resolve().parent.parent
NUM=['Air temperature [K]','Process temperature [K]','Rotational speed [rpm]','Torque [Nm]','Tool wear [min]']
CAT=['Type']; TARGET='Machine failure'
E05=ROOT/'research_results/model_optimization'; E04=ROOT/'research_results/external_benchmark'
DATA=ROOT/'dataset/ai4i2020.csv'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read_json(p):
    return json.loads(p.read_text(encoding='utf-8'))
def device():
    p=Path('/proc/device-tree/model')
    return p.read_text(errors='replace').strip('\x00\n') if p.exists() else platform.machine()
def temp():
    p=Path('/sys/class/thermal/thermal_zone0/temp')
    try: return float(p.read_text().strip())/1000
    except (OSError,ValueError): return None

def prepare():
    config=read_json(E05/'configuration.json')
    if sha(DATA)!=config['dataset_sha256']: raise ValueError('Dataset fingerprint mismatch')
    df=pd.read_csv(DATA); X=df[NUM+CAT]; y=df[TARGET].to_numpy(dtype=int)
    mem=pd.read_csv(E04/'split_membership.csv'); h=mem[mem.split=='holdout']
    dev=h.loc[h.role=='train','row_index'].to_numpy(dtype=int)
    test=h.loc[h.role=='test','row_index'].to_numpy(dtype=int)
    if len(test)!=config['holdout_n'] or len(set(dev)&set(test)) or len(set(dev)|set(test))!=len(df):
        raise ValueError('Invalid E04 split')
    params={r['model']:r for r in read_json(E05/'selected_parameters.json') if r['stage']=='full_development'}
    return config,X,y,dev,test,params

def reconstruct(name,params,X,y,dev):
    seed=42
    if name=='LR': clf=LogisticRegression(max_iter=2000,random_state=seed)
    elif name=='RF': clf=RandomForestClassifier(n_estimators=100,random_state=seed,n_jobs=1)
    elif name=='HGB': clf=HistGradientBoostingClassifier(random_state=seed,early_stopping=False)
    elif name=='XGB':
        from xgboost import XGBClassifier
        clf=XGBClassifier(n_estimators=100,random_state=seed,n_jobs=1,eval_metric='logloss')
    else: raise ValueError(name)
    pre=ColumnTransformer([('numeric',StandardScaler(),NUM),('type',OneHotEncoder(handle_unknown='ignore',sparse_output=False),CAT)])
    pipe=Pipeline([('pre',pre),('clf',clf)]).set_params(**params['best_params'])
    return pipe.fit(X.iloc[dev],y[dev])

def worker(args):
    config,X,y,dev,test,params=prepare(); name=args.model; p=params[name]
    out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    proc=psutil.Process(); baseline=proc.memory_info().rss; before_temp=temp()
    if args.refit:
        pipe=reconstruct(name,p,X,y,dev); artifact=out/f'{name}_refit.joblib'; joblib.dump(pipe,artifact)
    else:
        if sklearn.__version__!=config['sklearn']:
            raise RuntimeError(f"scikit-learn mismatch: E05={config['sklearn']}, local={sklearn.__version__}. Use matching environment or --refit.")
        artifact=E05/f'{name}_pipeline.joblib'
        pipe=joblib.load(artifact)
    loaded_rss=proc.memory_info().rss
    xt=X.iloc[test]; scores=pipe.predict_proba(xt)[:,list(pipe.classes_).index(1)]
    reference=pd.read_csv(E05/'holdout_predictions.csv')
    reference=reference[(reference.model==name)&(reference.policy=='default')].set_index('row_index').loc[test]
    if not np.array_equal(reference.actual.to_numpy(),y[test]): raise ValueError('Reference label mismatch')
    delta=np.abs(scores-reference.score.to_numpy()); checks=[]
    for policy,threshold in p['thresholds'].items():
        pred=(scores>=threshold).astype(int); tn,fp,fn,tp=confusion_matrix(y[test],pred,labels=[0,1]).ravel()
        prev=pd.read_csv(E05/'holdout_predictions.csv'); prev=prev[(prev.model==name)&(prev.policy==policy)].set_index('row_index').loc[test]
        checks.append(dict(model=name,policy=policy,threshold=threshold,f1=f1_score(y[test],pred),recall=recall_score(y[test],pred),precision=precision_score(y[test],pred,zero_division=0),tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),decision_agreement=float(np.mean(pred==prev.predicted.to_numpy())),max_probability_difference=float(delta.max())))
    rng=np.random.default_rng(42); rows=[]; measurements=[]
    threshold=p['thresholds']['F1']; positive_index=list(pipe.classes_).index(1)
    for size in [1,32,128,len(test)]:
        n= args.single_repeats if size==1 else args.batch_repeats
        # Prebuild a small deterministic pool to exclude DataFrame slicing from latency.
        pool=[xt.iloc[rng.choice(len(xt),size=size,replace=False)].copy() for _ in range(min(16,n))]
        def infer(batch): return pipe.predict_proba(batch)[:,positive_index]>=threshold
        for i in range(10): infer(pool[i%len(pool)])
        peak=[proc.memory_info().rss]; stop=threading.Event()
        def sample():
            while not stop.wait(.02): peak[0]=max(peak[0],proc.memory_info().rss)
        sampler=threading.Thread(target=sample,daemon=True); sampler.start()
        cpu_start=time.process_time(); wall_start=time.perf_counter(); times=[]
        try:
            for i in range(n):
                t=time.perf_counter_ns(); infer(pool[i%len(pool)]); times.append((time.perf_counter_ns()-t)/1e6)
        finally:
            wall=time.perf_counter()-wall_start; cpu=time.process_time()-cpu_start; stop.set(); sampler.join()
        peak[0]=max(peak[0],proc.memory_info().rss)
        a=np.array(times); measurements.extend(dict(model=name,batch_size=size,iteration=i+1,latency_ms=float(v)) for i,v in enumerate(a))
        rows.append(dict(model=name,batch_size=size,repeats=n,mean_ms=float(a.mean()),median_ms=float(np.median(a)),p95_ms=float(np.percentile(a,95)),std_ms=float(a.std(ddof=1)),throughput_samples_s=float(size*1000/a.mean()),mean_ms_per_sample=float(a.mean()/size),process_cpu_percent_one_core=100*cpu/wall,rss_baseline_bytes=baseline,rss_loaded_bytes=loaded_rss,rss_sampled_peak_bytes=peak[0],model_bytes=artifact.stat().st_size,temperature_before_c=before_temp,temperature_after_c=temp(),mode='refit' if args.refit else 'load'))
        print(f'{name} batch={size} median={np.median(a):.3f} ms P95={np.percentile(a,95):.3f} ms',flush=True)
    pd.DataFrame(rows).to_csv(out/f'{name}_timings.csv',index=False)
    pd.DataFrame(measurements).to_csv(out/f'{name}_raw_timings.csv',index=False)
    pd.DataFrame(checks).to_csv(out/f'{name}_agreement.csv',index=False)
    (out/f'{name}_artifact.json').write_text(json.dumps({'model':name,'sha256':sha(artifact),'mode':'refit' if args.refit else 'load'},indent=2))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refit',action='store_true',help='Refit E05 selected parameters locally; separately report version differences')
    parser.add_argument('--model',choices=['LR','RF','HGB','XGB'])
    parser.add_argument('--single-repeats',type=int,default=300)
    parser.add_argument('--batch-repeats',type=int,default=30)
    parser.add_argument('--output',default=None)
    args=parser.parse_args()
    if min(args.single_repeats,args.batch_repeats)<2: parser.error('At least two repetitions required')
    if args.model:
        with threadpool_limits(limits=1): worker(args)
        return
    config,X,y,dev,test,params=prepare()
    import datetime, importlib.metadata
    label='raspberry_pi' if 'raspberry pi' in device().lower() else platform.system().lower()+'_'+platform.machine()
    out=Path(args.output) if args.output else ROOT/'research_results'/'edge_benchmark'/f'{label}_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")}'
    out.mkdir(parents=True,exist_ok=False)
    versions={}
    for package in ['scikit-learn','numpy','pandas','joblib','psutil','xgboost','threadpoolctl']:
        try: versions[package]=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError: versions[package]=None
    info=dict(device=device(),platform=platform.platform(),processor=platform.processor(),python=platform.python_version(),cpu_logical=psutil.cpu_count(),ram_bytes=psutil.virtual_memory().total,versions=versions,source_sklearn=config['sklearn'],dataset_sha256=sha(DATA),source_parameters_sha256=sha(E05/'selected_parameters.json'),mode='refit' if args.refit else 'load',thread_limit=1,models=list(params),single_repeats=args.single_repeats,batch_repeats=args.batch_repeats,measurement='prebuilt DataFrame -> preprocessing -> predict_proba -> F1 threshold; excludes acquisition, hashing and blockchain; RSS sampled every 20 ms; CPU percent relative to one core')
    (out/'hardware_configuration.json').write_text(json.dumps(info,indent=2))
    completed=[]; failed={}
    for name in params:
        cmd=[sys.executable,str(Path(__file__).resolve()),'--model',name,'--output',str(out),'--single-repeats',str(args.single_repeats),'--batch-repeats',str(args.batch_repeats)]
        if args.refit: cmd.append('--refit')
        result=subprocess.run(cmd)
        if result.returncode==0: completed.append(name)
        else: failed[name]=result.returncode
    for suffix,filename in [('timings','benchmark_summary.csv'),('raw_timings','raw_timings.csv'),('agreement','prediction_agreement.csv')]:
        if completed: pd.concat([pd.read_csv(out/f'{n}_{suffix}.csv') for n in completed],ignore_index=True).to_csv(out/filename,index=False)
    (out/'run_status.json').write_text(json.dumps({'completed':completed,'failed':failed},indent=2))
    print('Saved:',out,'Completed:',completed,'Failed:',failed)
    if failed: sys.exit(1)
if __name__=='__main__': main()
