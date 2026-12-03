"""STRIKE E12: closed-loop AI4I holdout replay on Pi, fresh Ganache contract.
Deploy on Windows, run on Pi, verify on Windows. No live sensor claims.
Only use trusted, self-generated joblib artifacts. Never rerun a partial write.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import argparse, csv, hashlib, json, math, platform, statistics, time, re
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
BASE=ROOT/'research_results/integrated_pipeline'
EDGE=ROOT/'research_results/edge_benchmark/raspberry_pi_20261203_120817_347299'
E05=ROOT/'research_results/model_optimization'
NUM=['Air temperature [K]','Process temperature [K]','Rotational speed [rpm]','Torque [Nm]','Tool wear [min]']
CAT=['Type']; FEATURES=NUM+CAT
GENESIS='412aff869eeb5a59bb6cd21ef7d7c5239cef942b33e0f5bb4a82f9fdd59c9ed8'

def H(b): return hashlib.sha256(b).digest()
def sha(p): return H(p.read_bytes()).hex()
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def save(p,x):
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(x,indent=2,allow_nan=False),encoding='utf-8'); tmp.replace(p)
def encode(x): return json.dumps(x,sort_keys=True,allow_nan=False).encode('utf-8')
def hx(x): return x.hex().removeprefix('0x')
def now(): return datetime.now(timezone.utc).isoformat()
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def commitment(records):
    check(bool(records),'Empty batch')
    level=[H(b'\x00'+encode(r)) for r in records]
    while len(level)>1:
        level=[H(b'\x01'+level[i]+level[min(i+1,len(level)-1)]) for i in range(0,len(level),2)]
    return H(b'\x02'+len(records).to_bytes(8,'big')+level[0])
def connect(url):
    from web3 import Web3
    w=Web3(Web3.HTTPProvider(url,request_kwargs={'timeout':30}))
    check(w.is_connected(),'RPC unavailable'); check(w.eth.chain_id==1337,'Wrong chain ID')
    check('ganache' in w.client_version.lower(),'Not Ganache')
    check(hx(w.eth.get_block(0)['hash'])==GENESIS,'Wrong genesis')
    return w

def bound(w,d):
    a=w.to_checksum_address(d['contract_address']); code=bytes(w.eth.get_code(a))
    check(bool(code) and H(code).hex()==d['runtime_sha256'],'Runtime code mismatch')
    c=w.eth.contract(address=a,abi=d['abi']); check(c.functions.owner().call().lower()==d['owner'].lower(),'Owner mismatch')
    return c

def deploy(a,run):
    w=connect(a.rpc_url); p=ROOT/'artifacts_e09/contracts/StrikeBenchmarkAudit.sol/StrikeBenchmarkAudit.json'
    art=load(p); check(art['contractName']=='StrikeBenchmarkAudit','Wrong artifact')
    run.mkdir(parents=True,exist_ok=False)
    owner=w.eth.accounts[0]; factory=w.eth.contract(abi=art['abi'],bytecode=art['bytecode'])
    tx=factory.constructor().transact({'from':owner}); save(run/'deployment_pending.json',{'tx_hash':hx(tx)})
    r=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05)
    check(r['status']==1,'Deployment reverted'); addr=r['contractAddress']; code=bytes(w.eth.get_code(addr)); check(bool(code),'Empty code')
    d=dict(run_id=a.run_id,chain_id=1337,genesis_hash=GENESIS,contract_address=addr,owner=owner,abi=art['abi'],runtime_sha256=H(code).hex(),artifact_sha256=sha(p),deployment_tx=hx(tx),deployment_block=int(r['blockNumber']),deployment_gas=int(r['gasUsed']),created_utc=now())
    c=bound(w,d); check(c.functions.totalCommitments().call()==0,'Nonempty deployment')
    save(run/'deployment.json',d); print('E12 deployment:',addr,'block',r['blockNumber'],'Saved:',run)

def pct(v,q):
    if not v:return None
    s=sorted(v); x=(len(s)-1)*q; i=int(x); return s[i]+(s[min(i+1,len(s)-1)]-s[i])*(x-i)
def csvwrite(p,rows):
    if rows:
        with p.open('w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def replay(a,run):
    import joblib, pandas as pd, numpy as np, sklearn, psutil
    from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
    from threadpoolctl import threadpool_limits
    d=load(run/'deployment.json'); w=connect(a.rpc_url); c=bound(w,d)
    check(c.functions.totalCommitments().call()==0,'Contract already used; do not rerun')
    check(d['owner'].lower() in [x.lower() for x in w.eth.accounts],'Owner not available')
    cfg=load(E05/'configuration.json'); data=ROOT/'dataset/ai4i2020.csv'; check(sha(data)==cfg['dataset_sha256'],'Dataset fingerprint mismatch')
    hw=load(EDGE/'hardware_configuration.json'); check(sklearn.__version__==hw['versions']['scikit-learn'],'Wrong sklearn version')
    model=EDGE/f'{a.model}_refit.joblib'; fingerprint=sha(model); check(fingerprint==load(EDGE/f'{a.model}_artifact.json')['sha256'],'Model fingerprint mismatch')
    # Read only the original holdout; labels are evaluation-only.
    df=pd.read_csv(data); mem=pd.read_csv(ROOT/'research_results/external_benchmark/split_membership.csv'); h=mem[mem.split=='holdout']; ids=h.loc[h.role=='test','row_index'].astype(int).tolist(); dev=set(h.loc[h.role=='train','row_index'].astype(int))
    check(len(ids)==cfg['holdout_n'] and len(set(ids))==len(ids) and not (set(ids)&dev) and set(ids)|dev==set(range(len(df))),'Invalid holdout membership')
    p=next(x for x in load(E05/'selected_parameters.json') if x['model']==a.model and x['stage']=='full_development'); threshold=float(p['thresholds']['F1'])
    pipe=joblib.load(model); pos=list(pipe.classes_).index(1)
    out=run/'pi_replay'; out.mkdir(exist_ok=False)
    save(out/'configuration.json',dict(run_id=a.run_id,model=a.model,model_sha256=fingerprint,threshold=threshold,policy='fixed_count_flush_at_end',batch_size=a.batch_size,source='AI4I synthetic benchmark holdout replay',dataset_sha256=sha(data),split_sha256=sha(ROOT/'research_results/external_benchmark/split_membership.csv'),selected_parameters_sha256=sha(E05/'selected_parameters.json'),platform=platform.platform(),python=platform.python_version(),sklearn=sklearn.__version__,numpy=np.__version__,pandas=pd.__version__,joblib=joblib.__version__,rpc_url=a.rpc_url,contract=d['contract_address'],chain_id=1337,genesis_hash=GENESIS,observations=len(ids),thread_limit=1,measurement='closed-loop unpaced replay; synchronous send/readback pauses input; no independent arrival process, no RAMC or deadline claims; arrival is observed start of row processing',start_utc=now()))
    predictions=[]; incidents=[]; batches=[]; pending=[]; arrivals={}; proc=psutil.Process(); start=time.perf_counter(); initial_rss=proc.memory_info().rss; peak=initial_rss
    def flush():
        if not pending:return
        idx=len(batches); records=list(pending); t=time.perf_counter(); digest=commitment(records); prep=(time.perf_counter()-t)*1000
        # Durable evidence of intended write, before submitting.
        target=out/f'batch_{idx:04d}.json'; save(target,dict(index=idx,records=records,commitment=digest.hex(),status='prepared'))
        submit=time.perf_counter(); tx=c.functions.storeCommitment(digest,len(records)).transact({'from':d['owner']}); submitted=time.perf_counter()
        save(target,dict(index=idx,records=records,commitment=digest.hex(),status='submitted',tx_hash=hx(tx)))
        receipt=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05); confirmed=time.perf_counter(); check(receipt['status']==1,'Transaction reverted')
        v=c.functions.getCommitment(idx).call(); read=time.perf_counter(); check(bytes(v[0])==digest and int(v[1])==len(records),'Readback mismatch')
        events=c.events.Committed().process_receipt(receipt); check(len(events)==1 and int(events[0]['args']['index'])==idx and bytes(events[0]['args']['commitment'])==digest and int(events[0]['args']['count'])==len(records),'Event mismatch')
        b=dict(batch_index=idx,records=len(records),commitment=digest.hex(),tx_hash=hx(tx),block=int(receipt['blockNumber']),gas=int(receipt['gasUsed']),commitment_ms=prep,submission_ms=(submitted-submit)*1000,receipt_wait_ms=(confirmed-submitted)*1000,receipt_ms=(confirmed-submit)*1000,readback_ms=(read-confirmed)*1000,readback_ok=True)
        save(target,dict(index=idx,records=records,commitment=digest.hex(),status='verified',transaction=b)); batches.append(b)
        for r in records:
            incidents.append(dict(incident_id=r['incident_id'],row_index=r['row_index'],batch_index=idx,score=r['fault_score'],arrival_to_receipt_ms=(confirmed-arrivals[r['incident_id']])*1000))
        pending.clear(); print('Batch',idx,'records',len(records),'gas',b['gas'],'receipt ms',round(b['receipt_ms'],2),flush=True)
    try:
        with threadpool_limits(limits=1):
            # Warm up only; no audit writes and no measurements.
            for _ in range(5):pipe.predict_proba(df.iloc[[ids[0]]][FEATURES])
            start=time.perf_counter()
            with (out/'predictions.csv').open('w',newline='',encoding='utf-8') as f:
                fields=['row_index','actual','score','predicted','inference_ms','row_processing_ms']; writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader()
                for j,i in enumerate(ids):
                    arrival=time.perf_counter(); x=df.iloc[[i]][FEATURES]; t=time.perf_counter(); score=float(pipe.predict_proba(x)[0,pos]); infer=(time.perf_counter()-t)*1000
                    check(math.isfinite(score) and 0<=score<=1,'Invalid probability'); pred=int(score>=threshold)
                    if pred:
                        iid=f'E12-{a.run_id}-{i}'; features={k:float(df.iloc[i][k]) for k in NUM}; features['Type']=str(df.iloc[i]['Type'])
                        record=dict(incident_id=iid,row_index=i,source='AI4I_holdout_replay',observed_utc=now(),features=features,fault_score=score,threshold=threshold,model=a.model,model_sha256=fingerprint,status='PREDICTED_FAULT'); pending.append(record); arrivals[iid]=arrival
                    row=dict(row_index=i,actual=int(df.iloc[i]['Machine failure']),score=score,predicted=pred,inference_ms=infer,row_processing_ms=(time.perf_counter()-arrival)*1000); predictions.append(row); writer.writerow(row); f.flush()
                    if len(pending)>=a.batch_size:flush()
                    peak=max(peak,proc.memory_info().rss)
                    if (j+1)%200==0:print('Processed',j+1,'/',len(ids),flush=True)
            flush()
        check(c.functions.totalCommitments().call()==len(batches),'On-chain count mismatch')
        check(sum(x['predicted'] for x in predictions)==len(incidents)==sum(b['records'] for b in batches),'Missing incidents')
        y=[r['actual'] for r in predictions]; pred=[r['predicted'] for r in predictions]; tn,fp,fn,tp=map(int,confusion_matrix(y,pred,labels=[0,1]).ravel()); wall=time.perf_counter()-start
        inf=[r['inference_ms'] for r in predictions]; lat=[r['arrival_to_receipt_ms'] for r in incidents]; txlat=[r['receipt_ms'] for r in batches]; gas=sum(b['gas'] for b in batches)
        save(out/'summary.json',dict(complete=True,observations=len(y),incidents=len(incidents),transactions=len(batches),tn=tn,fp=fp,fn=fn,tp=tp,f1=float(f1_score(y,pred,zero_division=0)),precision=float(precision_score(y,pred,zero_division=0)),recall=float(recall_score(y,pred,zero_division=0)),total_gas=gas,gas_per_incident=gas/len(incidents) if incidents else None,median_inference_ms=statistics.median(inf),p95_inference_ms=pct(inf,.95),median_receipt_ms=statistics.median(txlat) if txlat else None,p95_receipt_ms=pct(txlat,.95),median_observed_arrival_to_receipt_ms=statistics.median(lat) if lat else None,p95_observed_arrival_to_receipt_ms=pct(lat,.95),wall_s=wall,observations_per_s=len(y)/wall,rss_initial_bytes=initial_rss,rss_sampled_peak_bytes=peak,all_readbacks_ok=True))
        print('E12 replay PASSED:',out)
    finally:
        csvwrite(out/'transactions.csv',batches); csvwrite(out/'incident_latency.csv',incidents)
        if not (out/'summary.json').exists():save(out/'summary.json',dict(complete=False,observations=len(predictions),verified_transactions=len(batches),note='Inspect batch files and chain before any retry'))

def verify(a,run):
    d=load(run/'deployment.json'); w=connect(a.rpc_url); c=bound(w,d); out=run/'pi_replay'; s=load(out/'summary.json'); check(s['complete'],'Replay incomplete')
    files=sorted(out.glob('batch_*.json')); check(len(files)==s['transactions']==c.functions.totalCommitments().call(),'Batch count mismatch'); ids=[]; gas=0
    for i,p in enumerate(files):
        b=load(p); check(b['index']==i and b['status']=='verified','Invalid batch evidence'); records=b['records']; v=c.functions.getCommitment(i).call(); digest=commitment(records)
        check(digest==bytes(v[0]) and len(records)==int(v[1]) and digest.hex()==b['commitment'],'Commitment mismatch')
        t=b['transaction']; r=w.eth.get_transaction_receipt(w.to_bytes(hexstr=t['tx_hash'])); check(r['status']==1 and r['to'].lower()==d['contract_address'].lower() and int(r['blockNumber'])==t['block'] and int(r['gasUsed'])==t['gas'],'Receipt mismatch')
        ev=c.events.Committed().process_receipt(r); check(len(ev)==1 and int(ev[0]['args']['index'])==i and bytes(ev[0]['args']['commitment'])==digest and int(ev[0]['args']['count'])==len(records),'Event mismatch'); gas+=int(r['gasUsed']); ids.extend(x['row_index'] for x in records)
    with (out/'predictions.csv').open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    expected=[int(r['row_index']) for r in rows if int(r['predicted'])==1]; check(ids==expected and len(ids)==len(set(ids))==s['incidents'] and gas==s['total_gas'],'Incident coverage/gas mismatch')
    dest=run/'windows_verification.json'; check(not dest.exists(),'Verification already recorded'); save(dest,dict(verified=True,run_id=a.run_id,batches=len(files),incidents=len(ids),gas=gas,method='recomputed commitments and matched receipts/events/readback; coverage against recorded predictions, not independent classifier validation',utc=now())); print('E12 verification PASSED:',dest)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('mode',choices=['deploy','replay','verify','self-test']); p.add_argument('--run-id',default='e12-pilot-01');p.add_argument('--rpc-url',default='http://127.0.0.1:8545');p.add_argument('--model',choices=['RF','HGB','XGB'],default='XGB');p.add_argument('--batch-size',type=int,default=20); a=p.parse_args()
    if a.mode=='self-test':
        r=[{'id':i} for i in range(5)]; check(commitment(r)!=commitment(r+[r[-1]]),'Count binding failed');check(commitment(r)!=commitment(r[::-1]),'Order binding failed');print('E12 cryptographic smoke test PASSED');return
    check(bool(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',a.run_id)) and 1<=a.batch_size<=1000,'Invalid arguments');run=BASE/a.run_id
    {'deploy':deploy,'replay':replay,'verify':verify}[a.mode](a,run)
if __name__=='__main__':main()
