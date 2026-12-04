"""STRIKE E14-B: paired distributed scheduling experiment, pilot/full.
Windows deploy; Pi run; Windows verify. Local Ganache only. Synthetic priorities.
No live sensing, inference, hard deadline guarantee or production finality claims.
"""
import subprocess, argparse, importlib.util, random, time, statistics, platform, math, queue, threading, re, csv
from pathlib import Path
spec=importlib.util.spec_from_file_location('e12',Path(__file__).with_name('12_integrated_edge_pipeline.py'))
e=importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
BASE=e.ROOT/'research_results/cr_ramc_physical'
CAL=e.ROOT/'research_results/distributed_ramc'/'e13-calibration-01/pi_calibration/summary.json'
POLICIES=['hybrid','deadline_only','ramc','gate_only','cr_ramc']
CAP=20; PERIOD=1.0

def workload(n,rate,pattern,seed):
    rng=random.Random(seed); t=0.; rows=[]
    for i in range(n):
        t+=rng.expovariate(rate) if pattern=='poisson' else rng.expovariate(rate*(4 if i%10<8 else .25))
        priority=rng.choices(['high','medium','low'],weights=[20,30,50])[0]
        weight,budget={'high':(10,1.5),'medium':(3,4.),'low':(1,10.)}[priority]
        rows.append(dict(incident_id=f'I{i:05d}',scheduled_s=t,priority=priority,weight=weight,budget_s=budget,source='controlled_synthetic',features={'temperature':75+i/10,'vibration':1.1,'current':14.},padding='x'*256))
    return rows

def plan(profile):
    n=54; out=[]
    for rate in (5,20):
        for seed in (7700,7701):
            for stall in (0,5):
                rows=workload(n,rate,'poisson',seed); order=POLICIES.copy(); random.Random(seed+rate+stall*100).shuffle(order)
                for policy in order:
                    out.append(dict(case_id=f'case_{len(out):03d}',policy=policy,rate=rate,pattern='poisson',seed=seed,stall_s=stall,records=n,workload_sha256=e.H(e.encode(rows)).hex()))
    return out

def timer(policy,pending,backlog,reserve):
    if not pending:return math.inf
    if policy in ('periodic','hybrid'):return pending[0]['arrival_s']+PERIOD
    if policy in ('deadline_only','ramc','gate_only','cr_ramc'):
        return min(x['deadline_s'] for x in pending)-reserve*(1+backlog if policy=='ramc' else 1)
    return math.inf

def schedule(rows,policy,reserve,send):
    jobs=queue.Queue(); done=[]; errors=[]; lock=threading.Lock(); outstanding=0; estimate=.4815837290007039; peak=0; pending=[]; i=0; seq=0
    origin=time.perf_counter()
    def now():return time.perf_counter()-origin
    def worker():
        nonlocal outstanding,estimate
        while True:
            job=jobs.get()
            if job is None:return
            try:
                if errors:continue
                start=now(); result=send(job['index'],job['events']); end=now()
                done.append(dict(**job,start_s=start,worker_end_s=end,confirmation_s=result.pop('confirmed_abs')-origin,**result))
            except Exception as exc:errors.append(exc)
            finally:
                with lock:
                    if not errors: estimate=.2*(end-start)+.8*estimate
                    outstanding-=1
    th=threading.Thread(target=worker);th.start()
    def release(reason):
        nonlocal pending,seq,outstanding,peak
        with lock:
            q=outstanding; outstanding+=1; peak=max(peak,outstanding)
        jobs.put(dict(index=seq,events=pending[:cap],release_s=now(),trigger=reason,backlog_at_release=q));seq+=1;pending=pending[cap:]
    cap=1 if policy=='individual' else len(rows) if policy=='periodic' else CAP
    try:
        while i<len(rows) or pending:
            if errors:raise RuntimeError('Worker failed; inspect evidence') from errors[0]
            with lock:q=outstanding; est=estimate
            allowed=policy not in ('gate_only','cr_ramc') or q==0
            t=now(); due=timer(policy,pending,q,max(reserve,est+.04118956544953112) if policy=='cr_ramc' else reserve) if allowed else math.inf
            if pending and allowed and len(pending)>=cap:release('capacity');continue
            if pending and t>=due:release('timer');continue
            if i<len(rows) and t>=rows[i]['scheduled_s']:
                r=dict(rows[i]);r['arrival_s']=now();r['deadline_s']=r['arrival_s']+r['budget_s'];pending.append(r);i+=1
                if allowed and len(pending)>=cap:release('capacity')
                continue
            if i==len(rows) and pending and allowed:release('end');continue
            next_time=min(due,rows[i]['scheduled_s'] if i<len(rows) else math.inf)
            time.sleep(max(0,min(.002,next_time-now())))
    finally:
        jobs.put(None);th.join()
    if errors:raise RuntimeError('Worker failed; inspect evidence') from errors[0]
    e.check([x['incident_id'] for b in done for x in b['events']]==[x['incident_id'] for x in rows],'Coverage mismatch')
    return done,peak,now()

def deploy(a,run):
    cal=e.load(CAL);e.check(cal['complete'] and cal['all_readbacks_ok'],'Calibration incomplete')
    cases=plan(a.profile);run.mkdir(parents=True,exist_ok=False)
    e.save(run/'plan.json',dict(profile=a.profile,cases=cases,reserve_s=cal['pilot_p95_reserve_s'],calibration_sha256=e.H(e.encode(cal)).hex(),capacity=CAP,period_s=PERIOD,priority_budgets_s={'high':1.5,'medium':4,'low':10},note='Synthetic priority weights and budgets; fixed before evaluation. Periodic timer from first pending arrival; final partial flush for all policies. Bursty generator uses eight fast and two slow gaps, nominal rate parameter, not exact realized rate.'))
    for case in cases:e.deploy(a,run/case['case_id'])
    print('E14-B deployment complete:',len(cases),'cases')

def execute(a,run):
    p=e.load(run/'plan.json');e.check(p['cases']==plan(p['profile']),'Plan mismatch');e.check(p['calibration_sha256']==e.H(e.encode(e.load(CAL))).hex(),'Calibration mismatch')
    out=run/'pi_comparison';out.mkdir(exist_ok=True); w=e.connect(a.rpc_url); summaries=[]
    power=powercheck()
    if not (out/'configuration.json').exists(): e.save(out/'configuration.json',dict(power=power,platform=platform.platform(),python=platform.python_version(),rpc_url=a.rpc_url,plan_sha256=e.sha(run/'plan.json'),utc=e.now(),measurement='Independent scheduled arrivals and FIFO worker; latency from observed arrival to receipt; scheduled-arrival latency also recorded; service includes commitment/evidence writes/receipt/readback/event validation; no ML; receipt not finality.'))
    try:
        for case in p['cases']:
            cid=case['case_id'];d=e.load(run/cid/'deployment.json');c=e.bound(w,d);folder=out/cid
            if (folder/'summary.json').exists():
                old=e.load(folder/'summary.json');e.check(all(old[k]==v for k,v in case.items()) and c.functions.totalCommitments().call()==old['transactions'],'Checkpoint mismatch');summaries.append(old);continue
            e.check(not folder.exists(),'Partial case exists; preserve and reconcile before resuming '+cid);e.check(c.functions.totalCommitments().call()==0,'Contract already used');powercheck();folder.mkdir()
            rows=workload(case['records'],case['rate'],case['pattern'],case['seed']);e.check(e.H(e.encode(rows)).hex()==case['workload_sha256'],'Workload mismatch')
            e.save(folder/'workload.json',rows)
            def send(idx,events):
                start=time.perf_counter();
                if idx==0:time.sleep(case['stall_s'])
                records=[{k:v for k,v in x.items() if k not in ('arrival_s','deadline_s')} for x in events];digest=e.commitment(records);path=folder/f'batch_{idx:04d}.json';b=dict(index=idx,records=records,commitment=digest.hex(),status='prepared');e.save(path,b)
                tx=c.functions.storeCommitment(digest,len(records)).transact({'from':d['owner']});b.update(status='submitted',tx_hash=e.hx(tx));e.save(path,b)
                receipt=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05);confirmed=time.perf_counter();e.check(receipt['status']==1,'Reverted')
                v=c.functions.getCommitment(idx).call();ev=c.events.Committed().process_receipt(receipt);e.check(bytes(v[0])==digest and int(v[1])==len(records) and len(ev)==1 and int(ev[0]['args']['index'])==idx and bytes(ev[0]['args']['commitment'])==digest and int(ev[0]['args']['count'])==len(records),'Readback mismatch')
                b.update(status='verified',block=int(receipt['blockNumber']),gas=int(receipt['gasUsed']));e.save(path,b)
                return dict(confirmed_abs=confirmed,tx_hash=e.hx(tx),block=b['block'],gas=b['gas'],commitment=digest.hex(),service_s=time.perf_counter()-start,readback_ok=True)
            batches,peak,wall=schedule(rows,case['policy'],p['reserve_s'],send);e.check(c.functions.totalCommitments().call()==len(batches),'Count mismatch')
            incidents=[];transactions=[]
            for b in batches:
                transactions.append(dict(**{k:v for k,v in b.items() if k!='events'},records=len(b['events'])))
                for r in b['events']:
                    lat=b['confirmation_s']-r['arrival_s'];incidents.append(dict(incident_id=r['incident_id'],priority=r['priority'],weight=r['weight'],scheduled_s=r['scheduled_s'],arrival_s=r['arrival_s'],deadline_s=r['deadline_s'],batch=b['index'],release_s=b['release_s'],confirmation_s=b['confirmation_s'],latency_s=lat,scheduled_latency_s=b['confirmation_s']-r['scheduled_s'],jitter_s=r['arrival_s']-r['scheduled_s'],missed=int(lat>r['budget_s'])))
            lat=[r['latency_s'] for r in incidents];high=[r for r in incidents if r['priority']=='high'];gas=sum(b['gas'] for b in batches)
            s=dict(**case,transactions=len(batches),gas=gas,gas_per_incident=gas/len(rows),median_latency_s=statistics.median(lat),p95_latency_s=e.pct(lat,.95),p99_latency_s=e.pct(lat,.99),weighted_latency_s=sum(r['weight']*r['latency_s'] for r in incidents)/sum(r['weight'] for r in incidents),misses=sum(r['missed'] for r in incidents),miss_rate=sum(r['missed'] for r in incidents)/len(rows),high_count=len(high),high_misses=sum(r['missed'] for r in high),high_miss_rate=sum(r['missed'] for r in high)/len(high) if high else None,peak_outstanding=peak,wall_s=wall,throughput=len(rows)/wall,realized_arrival_rate=(len(rows)-1)/(incidents[-1]['arrival_s']-incidents[0]['arrival_s']),max_jitter_s=max(r['jitter_s'] for r in incidents),all_readbacks_ok=True)
            e.csvwrite(folder/'transactions.csv',transactions);e.csvwrite(folder/'incident_latency.csv',incidents);e.save(folder/'summary.json',s);summaries.append(s);e.csvwrite(out/'benchmark_summary.csv',summaries);e.save(out/'run_status.json',dict(complete=len(summaries)==len(p['cases']),completed=len(summaries),expected=len(p['cases'])))
            print(cid,case['policy'],'rate',case['rate'],'tx',len(batches),'misses',s['misses'],'gas',gas,flush=True)
    finally:e.save(out/'run_status.json',dict(complete=len(summaries)==len(p['cases']),completed=len(summaries),expected=len(p['cases'])))
    print('E14-B PASSED:',out)

def verify(a,run):
    p=e.load(run/'plan.json');out=run/'pi_comparison';e.check(e.load(out/'run_status.json')['complete'],'Incomplete run');w=e.connect(a.rpc_url);total=0;gas=0
    for case in p['cases']:
        cid=case['case_id'];d=e.load(run/cid/'deployment.json');c=e.bound(w,d);folder=out/cid;s=e.load(folder/'summary.json');rows=workload(case['records'],case['rate'],case['pattern'],case['seed']);files=sorted(folder.glob('batch_*.json'));e.check(len(files)==s['transactions']==c.functions.totalCommitments().call(),'Count mismatch');actual=[];g=0
        for i,f in enumerate(files):
            b=e.load(f);digest=e.commitment(b['records']);v=c.functions.getCommitment(i).call();r=w.eth.get_transaction_receipt(w.to_bytes(hexstr=b['tx_hash']));ev=c.events.Committed().process_receipt(r)
            e.check(b['index']==i and b['status']=='verified' and digest.hex()==b['commitment'] and digest==bytes(v[0]) and len(b['records'])==int(v[1]) and r['status']==1 and r['to'].lower()==d['contract_address'].lower() and int(r['blockNumber'])==b['block'] and int(r['gasUsed'])==b['gas'] and len(ev)==1 and int(ev[0]['args']['index'])==i and bytes(ev[0]['args']['commitment'])==digest and int(ev[0]['args']['count'])==len(b['records']),'Evidence mismatch');actual.extend(b['records']);g+=b['gas']
        e.check(actual==rows and g==s['gas'],'Coverage/gas mismatch');total+=len(actual);gas+=g
    dest=run/'windows_verification.json';e.check(not dest.exists(),'Already verified');e.save(dest,dict(verified=True,cases=len(p['cases']),incidents=total,gas=gas,utc=e.now(),scope='Workload, commitments, receipts and gas; not independent verification of timing measurements'));print('E14-B verification PASSED:',dest)

def powercheck():
    try:
        status = subprocess.check_output(
            ['vcgencmd', 'get_throttled'],
            text=True
        ).strip()

        if int(status.split('=')[1], 16) & 15:
            print(
                "WARNING: Active power/throttling flags:",
                status,
                flush=True
            )

        return status

    except Exception as exc:
        print("Power diagnostics unavailable:", exc)
        return "unavailable"

def selftest():
    e.check(len(plan('full'))==40,'Plan size')
    rows=workload(54,1000,'poisson',42)
    def fake(i,events):time.sleep(.01);return dict(confirmed_abs=time.perf_counter(),gas=1)
    for policy in POLICIES:
        b,peak,_=schedule(rows,policy,.01,fake)
        e.check(sum(len(x['events']) for x in b)==54 and all(len(x['events'])<=20 for x in b),'Coverage/capacity')
        if policy in ('gate_only','cr_ramc'):e.check(peak==1,'Gate invariant')
    print('E14-B mock self-test PASSED')

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=['self-test','deploy','run','verify']);parser.add_argument('--run-id',default='e14b-physical-01');parser.add_argument('--profile',choices=['full'],default='full');parser.add_argument('--rpc-url',default='http://127.0.0.1:8545');a=parser.parse_args()
    if a.mode=='self-test':selftest();return
    e.check(bool(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',a.run_id)),'Invalid run ID');run=BASE/a.run_id;{'deploy':deploy,'run':execute,'verify':verify}[a.mode](a,run)
if __name__=='__main__':main()
