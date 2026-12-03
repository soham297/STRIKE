"""STRIKE E09: sequential local Ganache gas and receipt latency benchmark.
Requires web3 and compiled Hardhat artifacts. Fresh contract per case/repetition.
No existing contracts or logs modified. Only loopback RPC and unlocked test account.
"""
import argparse, csv, datetime, hashlib, json, platform, statistics, time, random
from pathlib import Path
from web3 import Web3
ROOT=Path(__file__).resolve().parent.parent
H=lambda b:hashlib.sha256(b).digest()
def encode(x):return json.dumps(x,sort_keys=True,allow_nan=False).encode('utf-8')
def commitment(records,legacy=False):
    row=[H(encode(r)).hex() if legacy else H(b'\x00'+encode(r)) for r in records]
    while len(row)>1:
        row=[H((row[i]+row[min(i+1,len(row)-1)]).encode('ascii')).hex() if legacy else H(b'\x01'+row[i]+row[min(i+1,len(row)-1)]) for i in range(0,len(row),2)]
    return row[0] if legacy else H(b'\x02'+len(records).to_bytes(8,'big')+row[0])
def percentile(a,q):
    a=sorted(a);p=(len(a)-1)*q;i=int(p);return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(p-i)
def write(p,rows):
    if not rows:return
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def artifact(name):
    p=ROOT/'artifacts_e09/contracts'/f'{name}.sol'/f'{name}.json'
    a=json.loads(p.read_text(encoding='utf-8'));return a, H(p.read_bytes()).hex()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--records',type=int,default=54);p.add_argument('--repeats',type=int,default=3);p.add_argument('--sizes',nargs='+',type=int,default=[1,5,10,20,32,54]);p.add_argument('--port',type=int,default=8545);p.add_argument('--output',type=Path);a=p.parse_args()
    if a.records<1 or a.repeats<1 or min(a.sizes)<1 or max(a.sizes)>a.records:p.error('Invalid sizes/repeats')
    w=Web3(Web3.HTTPProvider(f'http://127.0.0.1:{a.port}',request_kwargs={'timeout':60}))
    if not w.is_connected():raise SystemExit('Start local Ganache first')
    client=w.client_version
    if 'ganache' not in client.lower() and 'testrpc' not in client.lower():raise SystemExit('Expected Ganache local test node, got '+client)
    accounts=w.eth.accounts
    if not accounts:raise SystemExit('No unlocked Ganache test accounts')
    account=accounts[0]; source=json.loads((ROOT/'logs/incidents.json').read_text(encoding='utf-8'))
    fingerprint=H(encode(source)).hex()
    if fingerprint!='a220a2548e8c5da028ef9718df359c147fabc6313253b99b8edfb5587603d726':raise ValueError('E08 source fingerprint mismatch')
    records=[dict(source[i%len(source)],incident_id=f'E09-{i:08d}') for i in range(a.records)]
    legacy,lsha=artifact('IndustrialAudit'); compact,csha=artifact('StrikeBenchmarkAudit')
    out=a.output or ROOT/'research_results/blockchain_benchmark'/f'{platform.system().lower()}_{platform.machine()}_{datetime.datetime.now():%Y%m%d_%H%M%S_%f}'
    out.mkdir(parents=True,exist_ok=False)
    config=dict(client=client,chain_id=w.eth.chain_id,network_id=w.net.version,block_gas_limit=w.eth.get_block('latest')['gasLimit'],python=platform.python_version(),platform=platform.platform(),processor=platform.processor(),source_fingerprint=fingerprint,workload_fingerprint=H(encode(records)).hex(),records=a.records,repeats=a.repeats,sizes=a.sizes,artifact_sha256={'legacy':lsha,'compact':csha},measurement='serial submit to receipt; includes RPC and web3 transaction preparation/estimation; one receipt, not finality; deployment and commitment generation separately measured; no batching wait; fresh contract per case/repetition',workload='synthetic unique IDs from existing incident templates; legacy metadata fixed placeholders, not actual severity',rpc='loopback Ganache',start_block=w.eth.block_number)
    (out/'configuration.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    txs=[]; deployments=[]; summaries=[]; checks=[]
    cases=[('raw',1)]+[(s,n) for s in ('legacy','compact') for n in sorted(set(a.sizes))]
    def send(fn):
        t=time.perf_counter_ns();tx=fn.transact({'from':account});submitted=time.perf_counter_ns();r=w.eth.wait_for_transaction_receipt(tx,timeout=120,poll_latency=.05);end=time.perf_counter_ns()
        if r['status']!=1:raise RuntimeError('Transaction reverted: '+tx.hex())
        return r,(submitted-t)/1e6,(end-submitted)/1e6,(end-t)/1e6
    try:
        for rep in range(1,a.repeats+1):
            order=cases.copy();random.Random(42+rep).shuffle(order)
            for scheme,n in order:
                art=legacy if scheme=='legacy' else compact
                factory=w.eth.contract(abi=art['abi'],bytecode=art['bytecode']);dr,ds,dw,dt=send(factory.constructor());address=dr['contractAddress']; c=w.eth.contract(address=address,abi=art['abi'])
                deployments.append(dict(repeat=rep,scheme=scheme,batch_size=n,address=address,gas_used=dr['gasUsed'],receipt_ms=dt,tx_hash=dr['transactionHash'].hex()))
                group=[]; start=time.perf_counter()
                for j,i in enumerate(range(0,len(records),n)):
                    batch=records[i:i+n];t=time.perf_counter_ns()
                    if scheme=='raw': payload=encode(batch[0]);fn=c.functions.storeRaw(payload)
                    elif scheme=='legacy':
                        payload=commitment(batch,True);fn=c.functions.storeBatch(f'E09-{j:08d}',payload,'2026-12-03T00:00:00Z','MIXED','MIXED',len(batch),0,'UNASSESSED',0,'BENCHMARK')
                    else:payload=commitment(batch);fn=c.functions.storeCommitment(payload,len(batch))
                    prep=(time.perf_counter_ns()-t)/1e6
                    r,submit,wait,total=send(fn);gas=int(r['gasUsed']);price=int(r.get('effectiveGasPrice',0));
                    if scheme=='raw': valid=bytes(c.functions.getRaw(j).call())==payload
                    elif scheme=='legacy':
                        v=c.functions.getBatch(j).call();valid=v[0]==f'E09-{j:08d}' and v[1]==payload and v[5]==len(batch)
                    else:
                        v=c.functions.getCommitment(j).call();valid=bytes(v[0])==payload and v[1]==len(batch)
                    if not valid:raise RuntimeError('Readback mismatch')
                    row=dict(repeat=rep,scheme=scheme,batch_size=n,batch_index=j,records=len(batch),gas_used=gas,effective_gas_price_wei=price,fee_wei=gas*price,preparation_ms=prep,submit_ms=submit,receipt_wait_ms=wait,total_receipt_ms=total,block_number=r['blockNumber'],tx_hash=r['transactionHash'].hex(),readback_ok=valid);txs.append(row);group.append(row)
                elapsed=time.perf_counter()-start
                count=c.functions.totalBatches().call() if scheme=='legacy' else c.functions.totalRaw().call() if scheme=='raw' else c.functions.totalCommitments().call()
                if count!=len(group):raise RuntimeError('Contract entry count mismatch')
                checks.append(dict(repeat=rep,scheme=scheme,batch_size=n,expected_entries=len(group),actual_entries=count,all_readbacks_ok=True))
                gas=sum(x['gas_used'] for x in group); lat=[x['total_receipt_ms'] for x in group]
                summaries.append(dict(repeat=rep,scheme=scheme,batch_size=n,records=len(records),transactions=len(group),total_gas=gas,gas_per_incident=gas/len(records),deployment_gas=int(dr['gasUsed']),total_fee_wei=sum(x['fee_wei'] for x in group),median_receipt_ms=statistics.median(lat),p95_receipt_ms=percentile(lat,.95),sum_receipt_ms=sum(lat),sum_preparation_ms=sum(x['preparation_ms'] for x in group),case_wall_s=elapsed,incidents_per_s_including_readback=len(records)/elapsed))
                print(f'{scheme} n={n} rep={rep}: tx={len(group)} gas/incident={gas/len(records):.1f} median receipt={statistics.median(lat):.2f} ms',flush=True)
                write(out/'transactions.csv',txs);write(out/'deployment.csv',deployments);write(out/'benchmark_summary.csv',summaries);write(out/'integrity_checks.csv',checks)
    finally:
        write(out/'transactions.csv',txs);write(out/'deployment.csv',deployments);write(out/'benchmark_summary.csv',summaries);write(out/'integrity_checks.csv',checks)
        (out/'run_status.json').write_text(json.dumps(dict(completed_cases=len(summaries),expected_cases=len(cases)*a.repeats,complete=len(summaries)==len(cases)*a.repeats),indent=2),encoding='utf-8')
    print('Saved:',out)
if __name__=='__main__':main()
