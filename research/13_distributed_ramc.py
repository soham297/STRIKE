"""E13-A: remote transaction service calibration. No scheduler comparison yet."""
import argparse, importlib.util, random, time, statistics, platform, json, re
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('e12',HERE/'12_integrated_edge_pipeline.py')
e=importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
BASE=e.ROOT/'research_results/distributed_ramc'
SIZES=[1,5,10,20,54]

def workload(n,i):
    return [dict(incident_id=f'E13A-{i:04d}-{j:04d}',source='controlled_synthetic',priority='calibration',features={'temperature':75.0+j/10,'vibration':1.1,'current':14.0},padding='x'*256) for j in range(n)]

def schedule():
    rng=random.Random(42); order=SIZES*10; rng.shuffle(order)
    return [(True,n) for n in SIZES]+[(False,n) for n in order]

def calibrate(a,run):
    d=e.load(run/'deployment.json'); w=e.connect(a.rpc_url); c=e.bound(w,d)
    e.check(c.functions.totalCommitments().call()==0,'Contract already used; inspect before retry')
    e.check(d['owner'].lower() in [x.lower() for x in w.eth.accounts],'Owner unavailable')
    out=run/'pi_calibration'; out.mkdir(exist_ok=False)
    e.save(out/'configuration.json',dict(run_id=a.run_id,platform=platform.platform(),python=platform.python_version(),rpc_url=a.rpc_url,chain_id=w.eth.chain_id,genesis_hash=e.GENESIS,contract=d['contract_address'],seed=42,sizes=SIZES,repetitions=10,warmup=5,measurement='service includes commitment, evidence writes, submit, receipt, readback and event validation; excludes input generation and deployment; sequential no queue; synthetic workload; receipt not finality',utc=e.now()))
    rows=[]
    try:
        for i,(warm,n) in enumerate(schedule()):
            records=workload(n,i); start=time.perf_counter(); digest=e.commitment(records); prepared=time.perf_counter()
            p=out/f'batch_{i:04d}.json'; evidence=dict(index=i,records=records,commitment=digest.hex(),warmup=warm,status='prepared'); e.save(p,evidence)
            t=time.perf_counter(); tx=c.functions.storeCommitment(digest,n).transact({'from':d['owner']}); submitted=time.perf_counter(); evidence.update(status='submitted',tx_hash=e.hx(tx)); e.save(p,evidence)
            r=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05); confirmed=time.perf_counter(); e.check(r['status']==1,'Transaction reverted')
            v=c.functions.getCommitment(i).call(); ev=c.events.Committed().process_receipt(r)
            e.check(bytes(v[0])==digest and int(v[1])==n and len(ev)==1 and int(ev[0]['args']['index'])==i and bytes(ev[0]['args']['commitment'])==digest and int(ev[0]['args']['count'])==n,'Readback/event mismatch')
            read=time.perf_counter(); evidence.update(status='verified',block=int(r['blockNumber']),gas=int(r['gasUsed'])); e.save(p,evidence); end=time.perf_counter()
            row=dict(index=i,warmup=warm,records=n,tx_hash=e.hx(tx),block=int(r['blockNumber']),gas=int(r['gasUsed']),commitment_ms=(prepared-start)*1000,submission_ms=(submitted-t)*1000,receipt_ms=(confirmed-t)*1000,readback_and_event_ms=(read-confirmed)*1000,service_ms=(end-start)*1000,readback_ok=True)
            rows.append(row); e.csvwrite(out/'transactions.csv',rows)
            print(f'{i+1}/55 batch={n} warmup={warm} service={row["service_ms"]:.2f} ms',flush=True)
        e.check(c.functions.totalCommitments().call()==len(rows)==55,'Count mismatch')
        measured=[r for r in rows if not r['warmup']]; groups=[]
        for n in SIZES+[0]:
            subset=[r for r in measured if n==0 or r['records']==n]; v=[r['service_ms'] for r in subset]
            groups.append(dict(batch_size=n or 'pooled',n=len(v),median_ms=statistics.median(v),p95_ms=e.pct(v,.95),p99_ms=e.pct(v,.99),max_ms=max(v),mean_ms=statistics.mean(v)))
        e.csvwrite(out/'service_summary.csv',groups)
        e.save(out/'summary.json',dict(complete=True,measured=50,warmup=5,total_transactions=55,total_gas=sum(r['gas'] for r in rows),pilot_p95_reserve_s=groups[-1]['p95_ms']/1000,all_readbacks_ok=True,note='Provisional pooled reserve only; small pilot, no guarantee; independent evaluation required'))
        print('E13-A PASSED:',out)
    finally:
        if not (out/'summary.json').exists():e.save(out/'summary.json',dict(complete=False,verified_transactions=len(rows),note='Do not retry until chain and evidence inspected'))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['self-test','deploy','calibrate']);p.add_argument('--run-id',default='e13-calibration-01');p.add_argument('--rpc-url',default='http://127.0.0.1:8545');a=p.parse_args()
    e.check(bool(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',a.run_id)),'Invalid run id')
    if a.mode=='self-test':
        s=schedule();e.check(len(s)==55 and all(sum(not w and k==n for w,k in s)==10 for n in SIZES),'Schedule failure');r=workload(5,0);e.check(e.commitment(r)!=e.commitment(r+[r[-1]]) and e.commitment(r)!=e.commitment(r[::-1]),'Commitment failure');print('E13-A self-test PASSED');return
    run=BASE/a.run_id
    if a.mode=='deploy':e.deploy(a,run)
    else:calibrate(a,run)
if __name__=='__main__':main()
