"""STRIKE E10-A: reproducible discrete-event policy simulation, no live chain.
Uses measured E09 compact-contract gas and explicit receipt-service assumptions.
All times seconds; priorities and deadlines are synthetic, not classifier confidence.
"""
import argparse, csv, hashlib, json, math, platform, random, statistics, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def quantile(v,q):
    v=sorted(v); i=(len(v)-1)*q; a=int(i); return v[a]+(v[min(a+1,len(v)-1)]-v[a])*(i-a)

def write(p,rows):
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rows)

def workload(seed,n,rate,kind):
    rng=random.Random(seed); t=0.; out=[]
    for i in range(n):
        multiplier= (4 if (i//50)%2==0 else .4) if kind=='bursty' else 1
        t+=rng.expovariate(rate*multiplier)
        priority=rng.choices(['low','medium','high'],[.7,.2,.1])[0]
        weight,deadline={'low':(1,5.),'medium':(3,2.),'high':(10,.5)}[priority]
        out.append(dict(id=i,arrival=t,priority=priority,weight=weight,deadline=t+deadline))
    return out

def schedule(events,policy,capacity,period,service,reserve):
    """Arrival order preserved. Independent timer; one FIFO blockchain server.
    RAMC releases on capacity or earliest deadline less reserve; reserve accounts
    for nominal service and currently queued work. No clairvoyant future arrivals.
    """
    pending=[]; batches=[]; i=0; available=0.; t=0.; eps=1e-10
    while i<len(events) or pending:
        arrival=events[i]['arrival'] if i<len(events) else math.inf
        timer=math.inf
        if pending:
            if policy=='periodic': timer=pending[0]['arrival']+period
            elif policy=='hybrid': timer=pending[0]['arrival']+period
            elif policy=='ramc': timer=max(t,min(e['deadline'] for e in pending)-reserve)
            if policy=='ramc' and available+reserve>=min(e['deadline'] for e in pending): timer=t
            if i==len(events): timer=min(timer,t) # explicit end-of-stream flush
        if arrival<=timer+eps:
            t=arrival;pending.append(events[i]);i+=1
            full=policy in ('fixed','hybrid','ramc','individual') and len(pending)>=capacity
            urgent=policy=='ramc' and max(t,available)+reserve>=min(e['deadline'] for e in pending)
            if not(full or urgent):continue
            trigger='capacity' if full else 'deadline'
        else:
            t=timer;trigger='end' if i==len(events) else 'deadline' if policy=='ramc' else 'timer'
        start=max(t,available); finish=start+service;available=finish
        batches.append(dict(release=t,start=start,finish=finish,trigger=trigger,events=pending));pending=[]
    assert [e['id'] for b in batches for e in b['events']]==[e['id'] for e in events]
    return batches

def evaluate(events,batches):
    delays=[];weighted=0.;miss=0;highmiss=0;high=0;wait=[];queue=[];details=[]
    for j,b in enumerate(batches):
        for e in b['events']:
            delay=b['finish']-e['arrival']; bad=b['finish']>e['deadline']+1e-10
            delays.append(delay);weighted+=e['weight']*delay;miss+=bad;high+=e['priority']=='high';highmiss+=bad and e['priority']=='high';wait.append(b['release']-e['arrival']);queue.append(b['start']-b['release'])
            details.append(dict(incident_id=e['id'],priority=e['priority'],weight=e['weight'],arrival_s=e['arrival'],deadline_s=e['deadline'],batch=j,release_s=b['release'],start_s=b['start'],confirmation_s=b['finish'],latency_s=delay,missed=int(bad),trigger=b['trigger']))
    k=len(batches);gas=90422+73322*(k-1) if k else 0
    return dict(records=len(events),transactions=k,estimated_gas=gas,gas_per_incident=gas/len(events),mean_latency_s=statistics.mean(delays),p95_latency_s=quantile(delays,.95),risk_weighted_latency_s=weighted/sum(e['weight'] for e in events),deadline_misses=miss,miss_rate=miss/len(events),high_count=high,high_misses=highmiss,high_miss_rate=highmiss/high if high else '',mean_batch_wait_s=statistics.mean(wait),mean_queue_wait_s=statistics.mean(queue)),details

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--records',type=int,default=1000);p.add_argument('--seeds',type=int,default=10);p.add_argument('--output',type=Path);p.add_argument('--e09',type=Path,default=ROOT/'research_results/blockchain_benchmark/windows_AMD64_20261203_160023_612083/transactions.csv');a=p.parse_args()
    if a.records<1 or a.seeds<1:p.error('positive counts required')
    with a.e09.open(newline='',encoding='utf-8') as f: tx=list(csv.DictReader(f))
    compact=[r for r in tx if r['scheme']=='compact'];assert compact and all(r['readback_ok']=='True' for r in compact)
    assert {int(r['gas_used']) for r in compact if int(r['batch_index'])==0}=={90422}
    assert max(int(r['gas_used']) for r in compact if int(r['batch_index'])>0)==73322
    lat=[float(r['total_receipt_ms'])/1000 for r in compact];services={'median':statistics.median(lat),'p95':quantile(lat,.95)}
    out=a.output or ROOT/'research_results/ramc_simulation'/f'{platform.system().lower()}_{time.strftime("%Y%m%d_%H%M%S")}_{time.time_ns()%1000000000}';out.mkdir(parents=True,exist_ok=False)
    configs=[('individual',1,0),*[('fixed',b,0) for b in (5,10,20,32,54)],*[('periodic',0,p) for p in (.25,.5,1,2,5)],*[('hybrid',20,p) for p in (.25,.5,1,2,5)],('ramc',20,0),('ramc',54,0)]
    summary=[];sample=[]
    for kind in ('poisson','bursty'):
        for rate in (1,5,20):
            for seed in range(a.seeds):
                events=workload(4200+seed,a.records,rate,kind)
                for service_label,service in services.items():
                    for policy,b,p in configs:
                        batches=schedule(events,policy,b,p,service,services['p95']);metrics,details=evaluate(events,batches)
                        key=dict(workload=kind,rate_parameter=rate,seed=4200+seed,service_case=service_label,service_s=service,policy=policy,capacity=b,period_s=p)
                        summary.append(dict(**key,**metrics))
                        if seed==0 and rate==5 and kind=='poisson' and service_label=='p95' and (policy=='ramc' or policy=='fixed' and b==20):sample.extend(dict(**key,**d) for d in details)
    write(out/'benchmark_summary.csv',summary);write(out/'sample_incident_latency.csv',sample)
    (out/'configuration.json').write_text(json.dumps(dict(records=a.records,seeds=a.seeds,e09_sha256=hashlib.sha256(a.e09.read_bytes()).hexdigest(),services_s=services,gas_first=90422,gas_later_upper=73322,priority_probabilities=[.7,.2,.1],priority_weights=[1,3,10],deadline_seconds=[5,2,.5],policy='FIFO release at capacity or independent earliest deadline timer minus pooled E09 P95 reserve; outstanding work may force earlier release; end-of-stream flush shared',limitations='simulation only; deterministic service per scenario; no cryptography preparation, RPC contention, failures or live sensor data; bursty rate is index-modulated not time-modulated; periodic timer starts at first pending arrival; no cap for periodic'),indent=2),encoding='utf-8')
    print('Completed',len(summary),'cases. Saved:',out)

if __name__=='__main__':main()
