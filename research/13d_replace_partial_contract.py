"""One-time Windows recovery of E13-C case 062; preserve original evidence.
Run only after Pi stopped and its partial results are committed/pushed/pulled.
"""
import argparse, importlib.util, shutil
from pathlib import Path
spec=importlib.util.spec_from_file_location('comparison',Path(__file__).with_name('13b_ramc_comparison.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
e=m.e

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Deploy one replacement after read-only checks')
    a=parser.parse_args();a.run_id='e13b-full-01';a.rpc_url='http://127.0.0.1:8545'
    run=m.BASE/a.run_id; out=run/'pi_comparison'; cid='case_062'; folder=out/cid; dep=run/cid
    archive=run/'interruption_history'/'replacement_case_062'
    e.check(not archive.exists(),'Recovery archive exists; inspect before any retry')
    p=e.load(run/'plan.json');status=e.load(out/'run_status.json')
    e.check(p['cases']==m.plan(p['profile']) and len(p['cases'])==108,'Plan mismatch')
    e.check(status==dict(complete=False,completed=62,expected=108),'Unexpected checkpoint')
    case=p['cases'][62];rows=m.workload(case['records'],case['rate'],case['pattern'],case['seed'])
    e.check(e.load(folder/'workload.json')==rows and e.H(e.encode(rows)).hex()==case['workload_sha256'],'Workload mismatch')
    files=sorted(folder.glob('batch_*.json'));e.check([f.name for f in files]==['batch_0000.json','batch_0001.json'],'Unexpected partial evidence')
    b0,b1=map(e.load,files)
    e.check(b0['status']=='verified' and b0['index']==0 and b1['status']=='prepared' and b1['index']==1 and not b1.get('tx_hash'),'Unexpected batch status')
    for b in (b0,b1):e.check(e.commitment(b['records']).hex()==b['commitment'],'Local commitment mismatch')
    prefix=b0['records']+b1['records'];e.check(prefix==rows[:len(prefix)],'Partial coverage mismatch')
    w=e.connect(a.rpc_url);d=e.load(dep/'deployment.json');c=e.bound(w,d)
    e.check(c.functions.totalCommitments().call()==1,'Unexpected old contract count')
    e.check(w.eth.get_transaction_count(d['owner'],'latest')==w.eth.get_transaction_count(d['owner'],'pending'),'Pending nonce mismatch')
    r=w.eth.get_transaction_receipt(w.to_bytes(hexstr=b0['tx_hash']));v=c.functions.getCommitment(0).call();ev=c.events.Committed().process_receipt(r)
    e.check(r['status']==1 and r['to'].lower()==c.address.lower() and int(r['blockNumber'])==b0['block'] and int(r['gasUsed'])==b0['gas'] and bytes(v[0]).hex()==b0['commitment'] and int(v[1])==len(b0['records']) and len(ev)==1 and int(ev[0]['args']['index'])==0 and bytes(ev[0]['args']['commitment']).hex()==b0['commitment'] and int(ev[0]['args']['count'])==len(b0['records']),'Old on-chain evidence mismatch')
    print('Verified old contract:',c.address,'block:',w.eth.block_number,'committed records:',len(b0['records']))
    if not a.apply:print('Read-only checks PASSED; no changes');return
    archive.mkdir(parents=True,exist_ok=False)
    shutil.copytree(dep,archive/'original_deployment');shutil.copytree(folder,archive/'failed_attempt')
    for name in ('configuration.json','run_status.json','benchmark_summary.csv'):shutil.copy2(out/name,archive/name)
    e.save(archive/'recovery.json',dict(status='preparing_replacement',utc=e.now(),case_id=cid,old_address=c.address,old_commitments=1,old_tx=b0['tx_hash'],old_gas=b0['gas'],note='Failed attempt excluded from completed-case performance metrics; retained separately. Power/browser remediation before next segment. Original scheduling and timeout unchanged.'))
    new=archive/'replacement_deployment';e.deploy(a,new);nd=e.load(new/'deployment.json')
    e.check(nd['owner'].lower()==d['owner'].lower() and nd['runtime_sha256']==d['runtime_sha256'] and nd['artifact_sha256']==d['artifact_sha256'] and nd['contract_address'].lower()!=d['contract_address'].lower(),'Replacement mismatch')
    for f in new.iterdir():shutil.copy2(f,dep/f.name)
    shutil.rmtree(folder) # original already preserved in archive and Git history
    meta=e.load(archive/'recovery.json');meta.update(status='replacement_ready',new_address=nd['contract_address'],deployment_block=nd['deployment_block'],completed_before=62);e.save(archive/'recovery.json',meta)
    print('Replacement ready:',nd['contract_address'],'original evidence preserved; resume on Pi after Git synchronization')
if __name__=='__main__':main()
