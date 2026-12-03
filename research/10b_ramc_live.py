"""STRIKE E10-B: real-time synthetic arrivals, actual local Ganache receipts.
Uses the E09 compact contract for ALL policies. No public chain or old contract writes.
Run from research/ alongside 10_ramc_simulation.py and 09_blockchain_benchmark.py.
"""
import argparse, csv, hashlib, importlib.util, json, math, platform, queue, random, statistics, threading, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def load(name, path):
    spec=importlib.util.spec_from_file_location(name,path); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

def write(path, rows):
    if rows:
        with path.open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def qtile(v,q):
    v=sorted(v); i=(len(v)-1)*q; lo=int(i); return v[lo]+(v[min(lo+1,len(v)-1)]-v[lo])*(i-lo)

def run_case(events, policy, cap, period, reserve, send):
    """Producer/timer independent of serialized blockchain worker. All times monotonic seconds.
    send(batch) returns gas, transaction hash, receipt timestamp (absolute perf_counter), preparation and readback durations, and public transaction metadata.
    Actual arrival is the producer's observed release of a scheduled synthetic event.
    """
    jobs=queue.Queue(); results=[]; errors=[]; lock=threading.Lock(); outstanding=0
    origin=time.perf_counter(); pending=[]; i=0; seq=0
    def worker():
        nonlocal outstanding
        while True:
            job=jobs.get()
            if job is None:return
            if errors: continue
            try:
                start=time.perf_counter()-origin
                gas,tx,receipt,prep,readback,metadata=send(job['events'])
                results.append(dict(**job,start_s=start,confirmation_s=receipt-origin,gas=gas,tx_hash=tx,preparation_s=prep,readback_s=readback,**metadata))
            except Exception as exc: errors.append(exc)
            finally:
                with lock:outstanding-=1
    th=threading.Thread(target=worker,daemon=True);th.start()
    def release(reason):
        nonlocal pending,seq,outstanding
        t=time.perf_counter()-origin
        job=dict(batch=seq,release_s=t,trigger=reason,events=pending)
        with lock:outstanding+=1
        jobs.put(job);seq+=1;pending=[]
    try:
        while i<len(events) or pending:
            if errors:raise RuntimeError('Blockchain worker failed') from errors[0]
            now=time.perf_counter()-origin
            # Process due deadline before a later arrival; capacity can trigger on arrival.
            timer=math.inf
            if pending:
                if policy=='hybrid':timer=pending[0]['arrival']+period
                elif policy=='ramc':
                    with lock: backlog=outstanding
                    timer=min(e['deadline'] for e in pending)-reserve*(1+backlog)
                if i==len(events):release('end');continue
            if pending and now>=timer:
                release('deadline' if policy=='ramc' else 'timer');continue
            if i<len(events) and now>=events[i]['arrival']:
                e=dict(events[i]); e['scheduled_arrival']=e['arrival']; delay=e['deadline']-e['arrival'];e['arrival']=time.perf_counter()-origin;e['deadline']=e['arrival']+delay
                pending.append(e);i+=1
                if len(pending)>=cap:release('capacity')
                continue
            next_arrival=events[i]['arrival'] if i<len(events) else math.inf
            time.sleep(max(0,min(.005,min(next_arrival,timer)-now)))
    finally:
        jobs.put(None);th.join()
    if errors:raise RuntimeError('Blockchain worker failed') from errors[0]
    ids=[e['id'] for b in results for e in b['events']]
    if ids!=[e['id'] for e in events]:raise RuntimeError('Missing/reordered/duplicate incident')
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--records',type=int,default=54);p.add_argument('--seeds',type=int,default=3);p.add_argument('--rates',type=float,nargs='+',default=[5,20]);p.add_argument('--patterns',nargs='+',choices=['poisson','bursty'],default=['poisson','bursty']);p.add_argument('--reserve',type=float,default=.1213947);p.add_argument('--port',type=int,default=8545);p.add_argument('--output',type=Path);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    if a.self_test:
        def fake(es):time.sleep(.005);return 100,'fake',time.perf_counter(),0,0,{}
        ev=[dict(id=0,arrival=.01,deadline=.04,priority='high',weight=10),dict(id=1,arrival=.12,deadline=.15,priority='high',weight=10)]
        b=run_case(ev,'ramc',20,0,.01,fake);assert len(b)==2 and b[0]['release_s']<.12 and b[0]['trigger']=='deadline';print('Independent timer and FIFO smoke test passed');return
    if a.records<1 or a.seeds<1 or min(a.rates)<=0 or a.reserve<=0:p.error('positive settings required')
    from web3 import Web3
    sim=load('sim',ROOT/'research/10_ramc_simulation.py');e09=load('e09',ROOT/'research/09_blockchain_benchmark.py')
    w=Web3(Web3.HTTPProvider(f'http://127.0.0.1:{a.port}',request_kwargs={'timeout':60}))
    if not w.is_connected() or 'ganache' not in w.client_version.lower() or w.eth.chain_id!=1337:raise SystemExit('Start local Ganache chain 1337 first')
    account=w.eth.accounts[0]; art,artifact_sha=e09.artifact('StrikeBenchmarkAudit')
    source=json.loads((ROOT/'logs/incidents.json').read_text(encoding='utf-8'));fingerprint=hashlib.sha256(e09.encode(source)).hexdigest()
    if fingerprint!='a220a2548e8c5da028ef9718df359c147fabc6313253b99b8edfb5587603d726':raise ValueError('Incident fingerprint mismatch')
    out=a.output or ROOT/'research_results/ramc_live'/f'{platform.system().lower()}_{time.strftime("%Y%m%d_%H%M%S")}_{time.time_ns()%1000000000}';out.mkdir(parents=True,exist_ok=False)
    policies=[('individual',1,0),('fixed',20,0),('periodic',a.records,.25),('hybrid',20,.25),('ramc',20,0),('ramc',54,0)]
    # Periodic uses cap equal to entire workload, equivalent to no practical cap.
    config=dict(records=a.records,seeds=a.seeds,rates=a.rates,patterns=a.patterns,reserve_s=a.reserve,policies=policies,policy_notes='E10-A uses exact simulated server availability; E10-B estimates remaining queued service conservatively as reserve times outstanding jobs. This live scheduling variant must be distinguished from exact simulation.',client=w.client_version,chain_id=w.eth.chain_id,platform=platform.platform(),python=platform.python_version(),artifact_sha256=artifact_sha,source_fingerprint=fingerprint,measurement='real-time synthetic arrivals; actual observed arrival and receipt monotonic timestamps; producer independent of FIFO worker; readback blocks worker; deployment excluded; RAMC reserve includes estimated outstanding job count; no retry or network faults',scope='local Ganache only; synthetic priorities/deadlines; no sensor acquisition or inference; receipt is not finality; periodic timer from first pending arrival')
    (out/'configuration.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    summary=[];txs=[];incidents=[];expected=len(policies)*len(a.rates)*len(a.patterns)*a.seeds
    try:
        for kind in a.patterns:
            for rate in a.rates:
                for seed in range(4200,4200+a.seeds):
                    events=sim.workload(seed,a.records,rate,kind); order=policies.copy();random.Random(seed).shuffle(order)
                    for policy,cap,period in order:
                        key=dict(workload=kind,rate=rate,seed=seed,policy=policy,capacity=cap,period_s=period)
                        factory=w.eth.contract(abi=art['abi'],bytecode=art['bytecode']);dr=w.eth.wait_for_transaction_receipt(factory.constructor().transact({'from':account}),timeout=120)
                        if dr['status']!=1:raise RuntimeError('Deployment reverted')
                        c=w.eth.contract(address=dr['contractAddress'],abi=art['abi']);idx=0
                        def send(es):
                            nonlocal idx
                            t=time.perf_counter();records=[dict(source[e['id']%len(source)],incident_id=f'E10-{e["id"]:08d}',priority=e['priority'],priority_weight=e['weight'],deadline_budget_s=round(e['deadline']-e['arrival'],6)) for e in es];commit=e09.commitment(records);prep=time.perf_counter()-t
                            tx=c.functions.storeCommitment(commit,len(es)).transact({'from':account});r=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05);receipt=time.perf_counter()
                            if r['status']!=1:raise RuntimeError('Commitment reverted')
                            v=c.functions.getCommitment(idx).call();idx+=1
                            if bytes(v[0])!=commit or v[1]!=len(es):raise RuntimeError('Readback mismatch')
                            return int(r['gasUsed']),tx.hex(),receipt,prep,time.perf_counter()-receipt,dict(contract_address=dr['contractAddress'],commitment_hex=commit.hex(),block_number=int(r['blockNumber']))
                        # Use hybrid timer with effectively unlimited cap for periodic.
                        batches=run_case(events,'hybrid' if policy=='periodic' else policy,cap,period,a.reserve,send)
                        if c.functions.totalCommitments().call()!=len(batches):raise RuntimeError('Count mismatch')
                        details=[]
                        for b in batches:
                            es=b['events'];txs.append(dict(**key,**{k:v for k,v in b.items() if k!='events'},records=len(es),readback_ok=True))
                            for e in es:
                                latency=b['confirmation_s']-e['arrival'];details.append(dict(**key,incident_id=e['id'],priority=e['priority'],weight=e['weight'],scheduled_arrival_s=e['scheduled_arrival'],arrival_s=e['arrival'],deadline_s=e['deadline'],batch=b['batch'],release_s=b['release_s'],start_s=b['start_s'],confirmation_s=b['confirmation_s'],latency_s=latency,missed=int(b['confirmation_s']>e['deadline']),arrival_jitter_s=e['arrival']-e['scheduled_arrival']))
                        incidents.extend(details);lat=[d['latency_s'] for d in details];high=[d for d in details if d['priority']=='high'];gas=sum(b['gas'] for b in batches);estimated=90422+73322*(len(batches)-1)
                        row=dict(**key,records=len(details),transactions=len(batches),actual_gas=gas,estimated_gas=estimated,gas_per_incident=gas/len(details),deployment_gas=int(dr['gasUsed']),mean_latency_s=statistics.mean(lat),p95_latency_s=qtile(lat,.95),risk_weighted_latency_s=sum(d['weight']*d['latency_s'] for d in details)/sum(d['weight'] for d in details),deadline_misses=sum(d['missed'] for d in details),miss_rate=sum(d['missed'] for d in details)/len(details),high_count=len(high),high_misses=sum(d['missed'] for d in high),high_miss_rate=sum(d['missed'] for d in high)/len(high) if high else '',max_arrival_jitter_s=max(d['arrival_jitter_s'] for d in details),all_readbacks_ok=True)
                        summary.append(row);print(f'{kind} rate={rate} seed={seed} {policy} B={cap}: tx={len(batches)} gas={gas} misses={row["deadline_misses"]}',flush=True)
                        write(out/'benchmark_summary.csv',summary);write(out/'transactions.csv',txs);write(out/'incident_latency.csv',incidents)
    finally:
        write(out/'benchmark_summary.csv',summary);write(out/'transactions.csv',txs);write(out/'incident_latency.csv',incidents);(out/'run_status.json').write_text(json.dumps(dict(completed=len(summary),expected=expected,complete=len(summary)==expected),indent=2),encoding='utf-8')
    print('Saved:',out)
if __name__=='__main__':main()
