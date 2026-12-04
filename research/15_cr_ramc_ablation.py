"""STRIKE E15: paired simulation ablation with empirical service resampling."""
import argparse,csv,json,random,statistics,math,hashlib,importlib.util
from pathlib import Path
from collections import deque
from itertools import product
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('e14',HERE/'14_cr_ramc_controlled.py'); e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
POLICIES=('deadline_only','ramc','adaptive_only','gate_only','cr_ramc')

def simulate(rows,policy,stall,services):
    pending=deque(); queued=deque(); active=None; end=math.inf; i=0;t=0.;seq=0; estimate=e.SERVICE; jobs=[]; records=[];peak=0;peak_records=0
    gate=policy in ('gate_only','cr_ramc'); adaptive=policy in ('adaptive_only','cr_ramc')
    def start(batch,release):
        nonlocal active,end,seq,peak
        duration=services[seq]+(stall if seq==0 else 0.)
        active=(seq,batch,release,t,duration);seq+=1;end=t+duration;peak=max(peak,1+len(queued))
    def release():
        nonlocal peak
        batch=[pending.popleft() for _ in range(min(e.CAP,len(pending)))];
        if active is None:start(batch,t)
        else:queued.append((batch,t));peak=max(peak,1+len(queued))
    def due():
        if not pending or (gate and active is not None):return math.inf
        reserve=max(e.RESERVE,estimate+e.MARGIN) if adaptive else e.RESERVE
        q=int(active is not None)+len(queued) if policy in ('ramc','adaptive_only') else 0
        return min(r[1]+r[4] for r in pending)-(q+1)*reserve
    while i<len(rows) or pending or active is not None or queued:
        if active is not None and end<=t:
            j,b,r,s,duration=active;jobs.append((j,len(b),r,s,t,duration))
            for idx,a,p,w,d in b:records.append((idx,p,w,t-a,int(t-a>d+1e-9)))
            estimate=e.ALPHA*duration+(1-e.ALPHA)*estimate;active=None;end=math.inf
            if queued:
                b,r=queued.popleft();start(b,r)
            continue
        allowed=not gate or active is None
        if pending and allowed and (len(pending)>=e.CAP or due()<=t or i==len(rows)):
            release();continue
        if i<len(rows) and rows[i][1]<=t:
            pending.append(rows[i]);i+=1;peak_records=max(peak_records,len(pending)+sum(len(b) for b,_ in queued));continue
        nxt=min(end,rows[i][1] if i<len(rows) else math.inf,due() if allowed else math.inf)
        if not math.isfinite(nxt) or nxt<t:raise RuntimeError('Event loop stalled')
        t=nxt
    assert sorted(r[0] for r in records)==list(range(len(rows))) and sum(j[1] for j in jobs)==len(rows)
    assert all(1<=j[1]<=e.CAP for j in jobs)
    if gate:assert peak==1
    high=[r for r in records if r[1]=='high']; n=len(rows); gas=90422+73322*(len(jobs)-1)
    return dict(records=n,transactions=len(jobs),misses=sum(r[4] for r in records),miss_rate=sum(r[4] for r in records)/n,high_count=len(high),high_misses=sum(r[4] for r in high),estimated_gas_per_incident=gas/n,weighted_latency_s=sum(r[2]*r[3] for r in records)/sum(r[2] for r in records),peak_outstanding_jobs=peak,peak_unsent_records=peak_records,finish_s=t)

def selftest():
    rows=e.workload(54,5,'poisson',123)
    for stall in (0,25):
        for p in ('deadline_only','ramc','cr_ramc'):
            a=simulate(rows,p,stall,[e.SERVICE]*len(rows));b=e.simulate(rows,p,stall)[0]
            for k in ('transactions','misses','high_misses','weighted_latency_s','peak_outstanding_jobs','peak_unsent_records','finish_s'):
                assert math.isclose(a[k],b[k],abs_tol=1e-9),(p,k,a[k],b[k])
        for p in POLICIES:simulate(rows,p,stall,[e.SERVICE]*len(rows))
    print('E15 self-test PASSED; E14 parity checked')

def writecsv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def run(root,runid,profile):
    cal=root/'research_results/distributed_ramc/e13-calibration-01/pi_calibration/transactions.csv'
    with cal.open(newline='',encoding='utf-8') as f: raw=list(csv.DictReader(f))
    samples=[float(r['service_ms'])/1000 for r in raw if r['warmup'].lower()=='false']
    assert len(samples)==50 and all(math.isfinite(x) and x>0 for x in samples)
    assert math.isclose(statistics.median(samples),e.SERVICE,abs_tol=1e-9)
    seeds=list(range(6600,6620)) if profile=='full' else [6600,6601]; n=200 if profile=='full' else 54
    out=root/'research_results/cr_ramc_ablation'/runid;out.mkdir(parents=True,exist_ok=False)
    config=dict(seeds=seeds,records=n,patterns=['poisson','bursty'],rates=[1,5,20],stalls=[0,1,5,10,25],service_models=['constant','empirical'],policies=POLICIES,calibration_values_s=samples,calibration_content_sha256=hashlib.sha256(json.dumps(samples,separators=(',',':')).encode()).hexdigest(),note='IID empirical pooled E13-A service resampling, common random numbers by job ordinal; first job stall; no hardware transactions. Same capacity, priority and deadlines as E14. Gate is idle-only dispatch; adaptive is EWMA; adaptive_only retains RAMC queue multiplier. Bootstrap resamples seed clusters across all scenarios, descriptive conditional uncertainty, not hardware confidence intervals.')
    (out/'configuration.json').write_text(json.dumps(config,indent=2)+'\n')
    result=[]
    for pattern,rate,seed,model,stall in product(config['patterns'],config['rates'],seeds,config['service_models'],config['stalls']):
        rows=e.workload(n,rate,pattern,seed);rng=random.Random(seed+rate*10000+(1000000 if pattern=='bursty' else 0));services=[rng.choice(samples) for _ in rows] if model=='empirical' else [e.SERVICE]*n
        for policy in POLICIES:
            result.append(dict(pattern=pattern,rate=rate,seed=seed,service_model=model,stall_s=stall,policy=policy,**simulate(rows,policy,stall,services)))
    writecsv(out/'benchmark_summary.csv',result)
    metrics=('miss_rate','estimated_gas_per_incident','weighted_latency_s','peak_outstanding_jobs','peak_unsent_records')
    groups=[]; contrasts=[]
    for model in config['service_models']:
        for policy in POLICIES:
            v=[r for r in result if r['service_model']==model and r['policy']==policy];groups.append(dict(service_model=model,policy=policy,cases=len(v),**{k:statistics.mean(r[k] for r in v) for k in metrics}))
        for baseline in POLICIES[:-1]:
            for metric in metrics:
                diffs=[]
                for seed in seeds:
                    a=[r[metric] for r in result if r['service_model']==model and r['policy']=='cr_ramc' and r['seed']==seed];b=[r[metric] for r in result if r['service_model']==model and r['policy']==baseline and r['seed']==seed];assert len(a)==len(b)==30;diffs.append(statistics.mean(x-y for x,y in zip(a,b)))
                rng=random.Random(1500);boot=sorted(statistics.mean(rng.choices(diffs,k=len(diffs))) for _ in range(2000));contrasts.append(dict(service_model=model,baseline=baseline,metric=metric,mean_difference=statistics.mean(diffs),bootstrap_lower=boot[50],bootstrap_upper=boot[1949],seed_clusters=len(seeds)))
    writecsv(out/'policy_summary.csv',groups);writecsv(out/'paired_bootstrap.csv',contrasts)
    (out/'run_status.json').write_text(json.dumps(dict(complete=True,cases=len(result),incident_executions=len(result)*n,simulation=True),indent=2)+'\n');print('E15 completed:',len(result),'cases',len(result)*n,'incident executions');print(out)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=['self-test','run']);a.add_argument('--profile',choices=['pilot','full'],default='full');a.add_argument('--run-id',default='e15-ablation-01');args=a.parse_args();selftest()
    if args.mode=='run':
        assert args.run_id and all(c.isascii() and (c.isalnum() or c in '_-') for c in args.run_id);run(HERE.parent,args.run_id,args.profile)
