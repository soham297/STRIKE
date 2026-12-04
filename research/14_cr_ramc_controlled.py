"""STRIKE E14: deterministic discrete-event simulation, not live blockchain measurements."""
import argparse, csv, gzip, json, math, random, statistics, hashlib
from pathlib import Path
from collections import deque
from itertools import product
POLICIES=('individual','fixed','periodic','hybrid','deadline_only','ramc','cr_ramc')
CAP=20; PERIOD=1.; RESERVE=.522773294450235; SERVICE=.4815837290007039
ALPHA=.2; MARGIN=RESERVE-SERVICE; SEEDS=range(5500,5510)

def workload(n,rate,pattern,seed):
    rng=random.Random(seed); t=0.; rows=[]
    for i in range(n):
        t+=rng.expovariate(rate if pattern=='poisson' else rate*(4 if i%10<8 else .25))
        p=rng.choices(('high','medium','low'),weights=(20,30,50))[0]
        w,d={'high':(10,1.5),'medium':(3,4.),'low':(1,10.)}[p]
        rows.append((i,t,p,w,d))
    return rows

def simulate(rows,policy,stall):
    # Full worker service is the simulated completion endpoint, not receipt-only latency.
    pending=deque(); queued=deque(); active=None; end=math.inf; i=0; t=0.; seq=0
    records=[]; jobs=[]; peak_jobs=0; peak_unsent=0; estimate=SERVICE
    def start(batch,release):
        nonlocal active,end,seq,peak_jobs
        duration=SERVICE+(stall if seq==0 else 0.)
        active=(seq,batch,release,t,duration);seq+=1;end=t+duration
        peak_jobs=max(peak_jobs,1+len(queued))
    def release(n):
        nonlocal peak_jobs
        batch=[pending.popleft() for _ in range(n)]
        if active is None:start(batch,t)
        else:queued.append((batch,t));peak_jobs=max(peak_jobs,1+len(queued))
    def due():
        if not pending:return math.inf
        if policy in ('periodic','hybrid'):return pending[0][1]+PERIOD
        if policy in ('deadline_only','ramc','cr_ramc'):
            if policy=='cr_ramc' and active is not None:return math.inf
            reserve=max(RESERVE,estimate+MARGIN) if policy=='cr_ramc' else RESERVE
            q=(int(active is not None)+len(queued)) if policy=='ramc' else 0
            return min(r[1]+r[4] for r in pending)-(q+1)*reserve
        return math.inf
    cap=1 if policy=='individual' else len(rows) if policy=='periodic' else CAP
    while i<len(rows) or pending or active is not None or queued:
        if active is not None and end<=t:
            j,b,r,s,duration=active
            jobs.append((j,len(b),r,s,t,duration,90422 if j==0 else 73322))
            for idx,a,p,w,d in b:records.append((idx,p,w,a,d,j,r,s,t,t-a,int(t-a>d+1e-9)))
            estimate=ALPHA*duration+(1-ALPHA)*estimate
            active=None;end=math.inf
            if queued:
                b,r=queued.popleft();start(b,r)
            continue
        # Release only when worker idle for CR; retain all unsent records until then.
        allowed=policy!='cr_ramc' or active is None
        if pending and allowed and (len(pending)>=cap or due()<=t or i==len(rows)):
            release(min(cap,len(pending)));continue
        if i<len(rows) and rows[i][1]<=t:
            pending.append(rows[i]);i+=1
            peak_unsent=max(peak_unsent,len(pending)+sum(len(b) for b,_ in queued));continue
        nxt=min(end,rows[i][1] if i<len(rows) else math.inf,due() if allowed else math.inf)
        if not math.isfinite(nxt) or nxt<t:raise RuntimeError('Event loop stalled')
        t=nxt
    assert sorted(r[0] for r in records)==list(range(len(rows)))
    assert sum(j[1] for j in jobs)==len(rows)
    assert all(j[1]<=cap for j in jobs)
    assert all(r[8]>=r[7]>=r[3] for r in records)
    if policy=='cr_ramc':assert peak_jobs<=1
    lat=[r[9] for r in records];high=[r for r in records if r[1]=='high'];gas=sum(j[6] for j in jobs)
    def pct(v,p):
        x=sorted(v); k=(len(x)-1)*p; lo=int(k);return x[lo]+(x[min(lo+1,len(x)-1)]-x[lo])*(k-lo)
    s=dict(transactions=len(jobs),estimated_gas=gas,estimated_gas_per_incident=gas/len(rows),misses=sum(r[10] for r in records),miss_rate=sum(r[10] for r in records)/len(rows),high_count=len(high),high_misses=sum(r[10] for r in high),weighted_latency_s=sum(r[2]*r[9] for r in records)/sum(r[2] for r in records),median_latency_s=statistics.median(lat),p95_latency_s=pct(lat,.95),peak_outstanding_jobs=peak_jobs,peak_unsent_records=peak_unsent,mean_queue_wait_s=statistics.mean(j[3]-j[2] for j in jobs),finish_s=t,first_worker_end_s=jobs[0][4],drain_after_first_completion_s=t-jobs[0][4],mean_batch_size=len(rows)/len(jobs))
    return s,records,jobs

def selftest():
    rows=[(i,i*.1,'high',10,1.5) for i in range(54)]
    for p in POLICIES:
        for stall in (0,25):simulate(rows,p,stall)
    assert simulate(rows,'individual',0)[0]['transactions']==54
    assert simulate(rows,'fixed',0)[0]['transactions']==3
    assert simulate(rows,'cr_ramc',25)[0]['peak_outstanding_jobs']==1
    # Sparse arrivals: deadline timer fires before final arrival.
    sparse=[(0,0.,'high',10,1.5),(1,10.,'high',10,1.5)]
    for p in ('deadline_only','ramc','cr_ramc'):
        assert simulate(sparse,p,0)[1][0][8]<1.5
    print('E14 self-test PASSED')

def run(out,profile):
    out.mkdir(parents=True,exist_ok=False)
    seeds=list(SEEDS) if profile=='full' else [5500]; n=200 if profile=='full' else 54
    config=dict(profile=profile,seeds=seeds,records=n,rates=[1,5,20],patterns=['poisson','bursty'],stalls=[0,1,5,10,25],policies=POLICIES,capacity=CAP,period_s=PERIOD,calibration_median_s=SERVICE,calibration_p95_s=RESERVE,alpha=ALPHA,margin_s=MARGIN,service_model='constant calibrated median plus one injected delay on first worker operation per case; job-relative not wall-clock matched; completion is full service, not receipt',gas_model='estimated first 90422 subsequent 73322; excludes deployment',cr_policy='FIFO unsent records; dispatch only when idle; max 20 per job; EWMA with calibrated floor; no dropping; finite workload buffer; no hard deadlines',bursty='eight fast gaps and two slow gaps, nominal rate parameter not exact mean',source='E13-A pooled measured service summary; 50 samples; no new blockchain transactions')
    (out/'configuration.json').write_text(json.dumps(config,indent=2)+'\n')
    summaries=[]
    with gzip.open(out/'incident_latency.csv.gz','wt',newline='',encoding='utf-8') as fi,gzip.open(out/'transactions.csv.gz','wt',newline='',encoding='utf-8') as fj:
        wi=csv.writer(fi);wj=csv.writer(fj)
        wi.writerow(['case_id','incident_id','priority','weight','arrival_s','budget_s','batch','release_s','start_s','completion_s','latency_s','missed'])
        wj.writerow(['case_id','batch','records','release_s','start_s','completion_s','service_s','estimated_gas'])
        for pattern,rate,seed,stall in product(config['patterns'],config['rates'],seeds,config['stalls']):
            rows=workload(n,rate,pattern,seed);fingerprint=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
            for policy in POLICIES:
                cid=f'case_{len(summaries):04d}';s,rec,jobs=simulate(rows,policy,stall)
                summaries.append(dict(case_id=cid,pattern=pattern,rate=rate,seed=seed,stall_s=stall,policy=policy,records=n,workload_sha256=fingerprint,**s))
                wi.writerows((cid,*r) for r in rec);wj.writerows((cid,*j) for j in jobs)
    with (out/'benchmark_summary.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]));w.writeheader();w.writerows(summaries)
    (out/'run_status.json').write_text(json.dumps(dict(complete=True,cases=len(summaries),incident_executions=len(summaries)*n,simulation=True),indent=2)+'\n')
    print('E14 simulation completed:',len(summaries),'cases;',len(summaries)*n,'incident executions')
    for p in POLICIES:
        v=[s for s in summaries if s['policy']==p];print(p,'miss_rate',round(statistics.mean(s['miss_rate'] for s in v),4),'estimated gas/incident',round(statistics.mean(s['estimated_gas_per_incident'] for s in v),2))
    print('Results:',out)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=['self-test','run']);a.add_argument('--profile',choices=['pilot','full'],default='full');a.add_argument('--run-id',default='e14-controlled-01');args=a.parse_args();selftest()
    if args.mode=='run':
        if not args.run_id or not all(c.isascii() and (c.isalnum() or c in '_-') for c in args.run_id):raise ValueError('Invalid run ID')
        run(Path(__file__).resolve().parent.parent/'research_results'/'cr_ramc_controlled'/args.run_id,args.profile)
