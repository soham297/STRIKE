"""STRIKE E08: legacy Merkle scalability and count-bound binary alternative.
Standard library only. Does not modify original logs or contact blockchain.
"""
import argparse, csv, datetime, hashlib, json, os, platform, random, ssl, statistics, time, tracemalloc
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
H=lambda b: hashlib.sha256(b).digest()
def encode(r): return json.dumps(r,sort_keys=True,allow_nan=False).encode('utf-8')
def leaf(b,scheme): return H(b).hex() if scheme=='legacy_hex' else H(b'\x00'+b)
def parent(a,b,scheme): return H((a+b).encode('ascii')).hex() if scheme=='legacy_hex' else H(b'\x01'+a+b)
def levels(leaves,scheme):
    if not leaves: raise ValueError('Empty batch')
    result=[list(leaves)]
    while len(result[-1])>1:
        row=result[-1]; result.append([parent(row[i],row[min(i+1,len(row)-1)],scheme) for i in range(0,len(row),2)])
    return result

def commit(root,n,scheme): return root if scheme=='legacy_hex' else H(b'\x02'+n.to_bytes(8,'big')+root).hex()
def root(leaves,scheme):
    row=list(leaves); n=len(row)
    if not n: raise ValueError('Empty batch')
    while len(row)>1: row=[parent(row[i],row[min(i+1,len(row)-1)],scheme) for i in range(0,len(row),2)]
    return commit(row[0],n,scheme)
def proof(tree,index):
    out=[]
    for row in tree[:-1]:
        out.append(row[min(index^1,len(row)-1)]); index//=2
    return out

def verify(payload,index,n,siblings,expected,scheme):
    if not 0<=index<n: return False
    v=leaf(payload,scheme); width=n; pos=index
    for s in siblings:
        if width<=1: return False
        if pos%2==0 and pos+1==width and s!=v: return False
        v=parent(s,v,scheme) if pos%2 else parent(v,s,scheme)
        pos//=2; width=(width+1)//2
    return width==1 and commit(v,n,scheme)==expected

def percentile(a,q):
    a=sorted(a); p=(len(a)-1)*q; i=int(p); return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(p-i)
def write(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def temp():
    try:return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
    except (OSError,ValueError):return None

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--rounds',type=int,default=30); p.add_argument('--output',type=Path); p.add_argument('--sizes',nargs='+',type=int,default=[1,2,5,10,20,32,64,128,256,512,1024,2048,4096]); a=p.parse_args()
    if a.rounds<2 or min(a.sizes)<1:p.error('Require positive sizes and >=2 rounds')
    records=json.loads((ROOT/'logs/incidents.json').read_text(encoding='utf-8')); assert records
    fingerprint=H(encode(records)).hex(); expected='a220a2548e8c5da028ef9718df359c147fabc6313253b99b8edfb5587603d726'
    if fingerprint!=expected:raise ValueError('E07 incident sequence fingerprint mismatch')
    device=Path('/proc/device-tree/model'); label='raspberry_pi' if device.exists() else platform.system().lower()+'_'+platform.machine()
    out=a.output or ROOT/'research_results/merkle_benchmark'/f'{label}_{datetime.datetime.now():%Y%m%d_%H%M%S_%f}'; out.mkdir(parents=True,exist_ok=False)
    summary=[]; raw=[]; checks=[]; roots=[]; before=temp()
    # Legacy compatibility with original 20-record batches, recomputed from original incidents.
    for start in range(0,len(records),20):
        payloads=[encode(r) for r in records[start:start+20]]; ls=[leaf(b,'legacy_hex') for b in payloads]
        roots.append(dict(batch=start//20+1,count=len(ls),root=root(ls,'legacy_hex')))
    for scheme in ['legacy_hex','binary_count_bound']:
        b=[encode(dict(records[i%len(records)],incident_id=f'E08-{i:08d}')) for i in range(3)]; ls=[leaf(x,scheme) for x in b]; r=root(ls,scheme); tree=levels(ls,scheme); pr=proof(tree,2)
        variants={'valid_proof':verify(b[2],2,3,pr,r,scheme),'modified_payload_rejected':not verify(b[2]+b'!',2,3,pr,r,scheme),'wrong_index_rejected':not verify(b[2],0,3,pr,r,scheme),'reordered_records_rejected':root(ls[::-1],scheme)!=r,'deleted_record_rejected':root(ls[:-1],scheme)!=r,'duplicate_last_changes_commitment':root(ls+[ls[-1]],scheme)!=r}
        for test,observed in variants.items():
            expected_result=not(scheme=='legacy_hex' and test=='duplicate_last_changes_commitment'); checks.append(dict(scheme=scheme,test=test,observed=observed,expected=expected_result,passed=observed==expected_result))
    cases=[(s,n) for s in ['legacy_hex','binary_count_bound'] for n in a.sizes]; random.Random(42).shuffle(cases)
    for scheme,n in cases:
        rs=[dict(records[i%len(records)],incident_id=f'E08-{i:08d}') for i in range(n)]; payloads=[encode(r) for r in rs]; ls=[leaf(b,scheme) for b in payloads]; tree=levels(ls,scheme); expected_root=root(ls,scheme); index=n//2; pr=proof(tree,index)
        assert verify(payloads[index],index,n,pr,expected_root,scheme)
        assert expected_root==commit(tree[-1][0],n,scheme)
        parents=sum(len(row) for row in tree[1:]); depth=len(tree)-1
        stages={'root_prehashed':lambda:root(ls,scheme),'serialize_leaf_root':lambda:root([leaf(encode(r),scheme) for r in rs],scheme),'full_tree_prehashed':lambda:levels(ls,scheme),'proof_extract':lambda:proof(tree,index),'proof_verify':lambda:verify(payloads[index],index,n,pr,expected_root,scheme)}
        for stage,fn in stages.items():
            for _ in range(3):fn()
            times=[]; c0=time.process_time(); w0=time.perf_counter()
            for i in range(a.rounds):
                t=time.perf_counter_ns(); fn(); elapsed=time.perf_counter_ns()-t; times.append(elapsed/1000); raw.append(dict(scheme=scheme,batch_size=n,stage=stage,round=i+1,elapsed_ns=elapsed))
            cpu=100*(time.process_time()-c0)/(time.perf_counter()-w0)
            # Separate allocation measurement, never included in timing. Python allocations only.
            tracemalloc.start(); fn(); _,peak=tracemalloc.get_traced_memory(); tracemalloc.stop()
            mean=statistics.mean(times); summary.append(dict(scheme=scheme,batch_size=n,stage=stage,rounds=a.rounds,mean_us=mean,median_us=statistics.median(times),p95_us=percentile(times,.95),p99_us=percentile(times,.99),std_us=statistics.stdev(times),operations_s=1e6/mean,records_s=(n*1e6/mean if stage in ('root_prehashed','serialize_leaf_root','full_tree_prehashed') else ''),parent_hashes=parents,depth=depth,proof_siblings=len(pr),proof_digest_payload_bytes=sum(len(x) for x in pr),python_peak_alloc_bytes=peak,cpu_percent_one_core=cpu,temperature_c=temp(),root=expected_root))
        print(f'{scheme} n={n} root median={summary[-5]["median_us"]:.3f} us',flush=True)
    write(out/'benchmark_summary.csv',summary); write(out/'raw_timings.csv',raw); write(out/'integrity_checks.csv',checks); write(out/'legacy_roots.csv',roots)
    config=dict(device=device.read_text(errors='replace').strip('\x00\n') if device.exists() else platform.machine(),platform=platform.platform(),processor=platform.processor(),python=platform.python_version(),openssl=ssl.OPENSSL_VERSION,cpu_logical=os.cpu_count(),canonical_records_sha256=fingerprint,source_records=len(records),sizes=a.sizes,rounds=a.rounds,temperature_before_c=before,temperature_after_c=temp(),workload='deterministic repeated incident templates with unique synthetic IDs; original 54 records for legacy roots',measurement='single operation timings including Python calls; allocation peak measured separately using tracemalloc, not RSS; proof payload excludes index/count/framing; no I/O or blockchain',legacy='SHA256 UTF-8 sorted JSON, ASCII hex parent concatenation, duplicate odd last',alternative='SHA256(00||payload), SHA256(01||left||right), SHA256(02||uint64be(count)||root); duplicate odd last; experimental not claimed novel')
    (out/'configuration.json').write_text(json.dumps(config,indent=2),encoding='utf-8'); print('Saved:',out)
    if not all(x['passed'] for x in checks):raise SystemExit('Integrity check failed')
if __name__=='__main__':main()
