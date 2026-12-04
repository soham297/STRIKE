"""STRIKE E16: read-only audit of verified E14-B evidence; no transaction submissions."""
import argparse, copy, importlib.util, time
from pathlib import Path

spec=importlib.util.spec_from_file_location('e14b',Path(__file__).with_name('14b_cr_ramc_physical.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
e=m.e

def mutations(rows):
    edited=copy.deepcopy(rows);edited[0]['incident_id']+='-edited'
    inserted=copy.deepcopy(rows);inserted.insert(0,dict(rows[0],incident_id='INSERTED'))
    variants={'modification':edited,'insertion':inserted,'duplication':rows+[rows[-1]]}
    if len(rows)>1:variants.update(deletion=rows[:-1],reordering=rows[::-1])
    return variants

def matches(rows,digest,count):
    return bool(rows) and len(rows)==count and e.commitment(rows)==digest

def selftest():
    rows=[{'incident_id':str(i)} for i in range(5)];d=e.commitment(rows)
    assert matches(rows,d,5)
    for r in mutations(rows).values():assert not matches(r,d,5)
    assert e.commitment(rows+[rows[-1]])!=d
    print('E16 offline self-test PASSED')

def run(a):
    from web3.exceptions import ContractLogicError, Web3RPCError
    run=m.BASE/'e14b-physical-01';out=run/'pi_comparison';p=e.load(run/'plan.json');v=e.load(run/'windows_verification.json')
    e.check(v['verified'] and v['cases']==40 and v['incidents']==2160 and e.load(out/'run_status.json')['complete'],'Unverified input')
    e.check(p['cases']==m.plan(p['profile']),'Plan mismatch')
    w=e.connect(a.rpc_url);height=w.eth.block_number;tests=[];controls=[];total=0;gas=0;nb=0
    def test(cid,idx,name,accepted,expected):
        tests.append(dict(case_id=cid,batch=idx,test=name,accepted=accepted,expected_acceptance=expected,passed=accepted==expected))
        e.check(accepted==expected,'Unexpected evidence result: '+cid+' '+name)
    for case in p['cases']:
        cid=case['case_id'];folder=out/cid;d=e.load(run/cid/'deployment.json');c=e.bound(w,d);s=e.load(folder/'summary.json');files=sorted(folder.glob('batch_*.json'));count=c.functions.totalCommitments().call();e.check(len(files)==count==s['transactions'],'Batch count mismatch')
        actual=[];batches=[]
        for i,f in enumerate(files):
            b=e.load(f);rows=b['records'];on=c.functions.getCommitment(i).call();digest=bytes(on[0]);n=int(on[1]);e.check(b['index']==i and b['status']=='verified' and b['commitment']==digest.hex(),'Evidence mismatch')
            test(cid,i,'original',matches(rows,digest,n),True)
            for name,changed in mutations(rows).items():test(cid,i,name,matches(changed,digest,n),False)
            actual.extend(rows);batches.append(rows);gas+=b['gas'];nb+=1
        expected=m.workload(case['records'],case['rate'],case['pattern'],case['seed']);e.check(actual==expected,'Workload mismatch');total+=len(actual)
        def manifest_ok(groups):return len(groups)==count and [r for batch in groups for r in batch]==expected
        test(cid,-1,'complete_manifest',manifest_ok(batches),True)
        test(cid,-1,'missing_tail_batch',manifest_ok(batches[:-1]),False)
        test(cid,-1,'duplicate_batch',manifest_ok(batches+[batches[-1]]),False)
        if len(batches)>1:test(cid,-1,'reordered_batches',manifest_ok(batches[::-1]),False)
        if not controls:
            b=e.load(files[0]);digest=bytes.fromhex(b['commitment']);n=len(b['records']);owner=d['owner'];outsider=next(x for x in w.eth.accounts if x.lower()!=owner.lower())
            def probe(name,fn,sender,expected_revert=None):
                try:fn.call({'from':sender});observed='accepted';detail=''
                except (ContractLogicError, ValueError, Web3RPCError) as ex:
                    detail=str(ex);observed='reverted' if expected_revert and expected_revert in detail.lower() else 'unexpected_error'
                expected_outcome='reverted' if expected_revert else 'accepted'
                controls.append(dict(test=name,observed=observed,expected=expected_outcome,passed=observed==expected_outcome,detail=detail))
                e.check(observed==expected_outcome,'Unexpected eth_call result: '+name+' '+detail)
            probe('owner_duplicate_commitment_replay_permitted',c.functions.storeCommitment(digest,n),owner)
            probe('non_owner_commitment_rejected',c.functions.storeCommitment(digest,n),outsider,'owner only')
            probe('owner_empty_batch_rejected',c.functions.storeCommitment(digest,0),owner,'empty batch')
            probe('non_owner_raw_write_rejected',c.functions.storeRaw(b'test'),outsider,'owner only')
            e.check(c.functions.totalCommitments().call()==count,'eth_call changed chain state')
        print(cid,'read-only audit passed',flush=True)
    e.check(total==v['incidents'] and gas==v['gas'] and height==w.eth.block_number,'Input totals or block height changed')
    dest=e.ROOT/'research_results/security_audit'/a.run_id;dest.mkdir(parents=True,exist_ok=False)
    e.csvwrite(dest/'tamper_checks.csv',tests);e.csvwrite(dest/'contract_call_checks.csv',controls)
    e.save(dest/'summary.json',dict(complete=True,cases=len(p['cases']),batches=nb,incidents=total,gas_reference=gas,checks=len(tests),contract_call_checks=len(controls),all_expected_outcomes=True,block_before=height,block_after=w.eth.block_number,utc=e.now(),scope='Read-only commitment and trusted regenerated workload comparison; contract eth_call simulations on case_000 only; duplicate owner commitment permitted is a limitation; no sensor authenticity, availability or production finality guarantee.'))
    print('E16 PASSED:',dest)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['self-test','run']);p.add_argument('--rpc-url',default='http://127.0.0.1:8545');p.add_argument('--run-id',default='e16-security-01');a=p.parse_args();selftest()
    if a.mode=='run':
        import re
        e.check(bool(re.fullmatch(r'[A-Za-z0-9_-]{1,64}',a.run_id)),'Invalid run ID');run(a)
