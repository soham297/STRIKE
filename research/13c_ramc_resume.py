"""E13-C recovery: preserve original policies, resume only unused contracts.
Run with the original 13b script and E12 helper in the same directory.
No automatic retry, no deployments, no modification of existing completed cases.
"""
import argparse, importlib.util, shutil, time, statistics, csv
from pathlib import Path
spec=importlib.util.spec_from_file_location('original',Path(__file__).with_name('13b_ramc_comparison.py'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
e=m.e; BASE=m.BASE; CAL=m.CAL; plan=m.plan; workload=m.workload; schedule=m.schedule

def checkpoint(out,summaries,total):
    if summaries:
        tmp=out/'benchmark_summary.csv.tmp'; e.csvwrite(tmp,summaries); tmp.replace(out/'benchmark_summary.csv')
    e.save(out/'run_status.json',dict(complete=len(summaries)==total,completed=len(summaries),expected=total))

def preflight(p,run,out,w):
    cfg=e.load(out/'configuration.json'); status=e.load(out/'run_status.json')
    e.check(cfg['plan_sha256']==e.sha(run/'plan.json'),'Original plan byte fingerprint mismatch')
    e.check(not status['complete'] and status['expected']==len(p['cases']),'Not an interrupted run')
    summaries=[]; remaining=[]; interrupted=None; addresses=set(); owners=set()
    for case in p['cases']:
        cid=case['case_id']; folder=out/cid; d=e.load(run/cid/'deployment.json'); c=e.bound(w,d)
        addr=c.address.lower(); e.check(addr not in addresses,'Duplicate contract'); addresses.add(addr); owners.add(d['owner'])
        count=c.functions.totalCommitments().call()
        if (folder/'summary.json').exists():
            e.check(not remaining,'Completed cases are not a contiguous prefix')
            s=e.load(folder/'summary.json'); rows=workload(case['records'],case['rate'],case['pattern'],case['seed'])
            e.check(all(s[k]==v for k,v in case.items()) and s['all_readbacks_ok'],'Summary mismatch '+cid)
            e.check(e.H(e.encode(rows)).hex()==case['workload_sha256'] and e.load(folder/'workload.json')==rows,'Workload mismatch '+cid)
            files=sorted(folder.glob('batch_*.json')); e.check(len(files)==count==s['transactions'],'Count mismatch '+cid)
            actual=[]; gas=0
            for i,f in enumerate(files):
                b=e.load(f); digest=e.commitment(b['records']); e.check(b['index']==i and b['status']=='verified' and digest.hex()==b['commitment'],'Local batch mismatch '+cid)
                actual.extend(b['records']);gas+=b['gas']
            e.check(actual==rows and gas==s['gas'],'Coverage/gas mismatch '+cid)
            for name,n in [('transactions.csv',count),('incident_latency.csv',len(rows))]:
                with (folder/name).open(newline='',encoding='utf-8') as f: e.check(len(list(csv.DictReader(f)))==n,'CSV count mismatch '+cid)
            summaries.append(s)
        else:
            e.check(count==0,'Nonempty unfinished contract; stop and reconcile '+cid)
            if folder.exists():
                e.check(not remaining and interrupted is None,'Unexpected partial folder '+cid); interrupted=cid
                for f in folder.glob('batch_*.json'):
                    b=e.load(f);e.check(b['status']=='prepared' and not b.get('tx_hash'),'Uncertain submission; stop '+cid)
            remaining.append(case)
        if int(cid.split('_')[-1])%12==0: print('Preflight checked',cid,flush=True)
    e.check(len(summaries)==status['completed'],'Checkpoint count mismatch')
    with (out/'benchmark_summary.csv').open(newline='',encoding='utf-8') as f:
        old=list(csv.DictReader(f))
    e.check([x['case_id'] for x in old]==[x['case_id'] for x in summaries],'Summary CSV mismatch')
    for owner in owners:
        e.check(w.eth.get_transaction_count(owner,'latest')==w.eth.get_transaction_count(owner,'pending'),'Pending nonce mismatch')
    e.check(bool(remaining),'Nothing to resume')
    return summaries,remaining,interrupted

def resume(a,run):
    p=e.load(run/'plan.json');e.check(p['cases']==plan(p['profile']),'Plan mismatch');e.check(p['calibration_sha256']==e.sha(CAL),'Calibration mismatch')
    out=run/'pi_comparison'; w=e.connect(a.rpc_url)
    summaries, remaining, interrupted = preflight(p,run,out,w)
    archive=run/'interruption_history'; archive.mkdir(exist_ok=True)
    attempt=archive/('resume_'+str(time.time_ns())); attempt.mkdir()
    for name in ('run_status.json','benchmark_summary.csv','configuration.json'):
        if (out/name).exists(): shutil.copy2(out/name,attempt/name)
    e.save(attempt/'recovery.json',dict(utc=e.now(),completed_before=len(summaries),remaining=len(remaining),interrupted=interrupted,block=w.eth.block_number,timeout_s=30,note='Original scheduling and RPC timeout retained; failed evidence archived; no transaction retries.'))
    if interrupted: (out/interrupted).rename(attempt/interrupted)
    checkpoint(out,summaries,len(p['cases']))
    print('Resuming:',len(summaries),'complete;',len(remaining),'remaining',flush=True)
    try:
        for case in remaining:
            cid=case['case_id'];d=e.load(run/cid/'deployment.json');c=e.bound(w,d);e.check(c.functions.totalCommitments().call()==0,'Contract already used');folder=out/cid;folder.mkdir()
            rows=workload(case['records'],case['rate'],case['pattern'],case['seed']);e.check(e.H(e.encode(rows)).hex()==case['workload_sha256'],'Workload mismatch')
            e.save(folder/'workload.json',rows)
            def send(idx,events):
                start=time.perf_counter(); records=[{k:v for k,v in x.items() if k not in ('arrival_s','deadline_s')} for x in events];digest=e.commitment(records);path=folder/f'batch_{idx:04d}.json';b=dict(index=idx,records=records,commitment=digest.hex(),status='prepared');e.save(path,b)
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
            e.csvwrite(folder/'transactions.csv',transactions);e.csvwrite(folder/'incident_latency.csv',incidents);e.save(folder/'summary.json',s);summaries.append(s);checkpoint(out,summaries,len(p['cases']))
            print(cid,case['policy'],'rate',case['rate'],'tx',len(batches),'misses',s['misses'],'gas',gas,flush=True)
    finally:checkpoint(out,summaries,len(p['cases']))
    print('E13-B PASSED:',out)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=['self-test','resume']);parser.add_argument('--run-id',default='e13b-full-01');parser.add_argument('--rpc-url',default='http://127.0.0.1:8545');a=parser.parse_args()
    if a.mode=='self-test':
        m.selftest(); print('Recovery module import PASSED; live preflight not tested')
    else:
        import re
        e.check(bool(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',a.run_id)),'Invalid run ID');resume(a,BASE/a.run_id)
