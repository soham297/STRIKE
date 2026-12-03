"""STRIKE E07: local hash microbenchmark and incident integrity checks.
Run from the repository; standard library only. No original logs modified.
"""
import argparse, csv, datetime, hashlib, hmac, json, math, os, platform
import random, ssl, statistics, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALGORITHMS = {'SHA-256': hashlib.sha256, 'SHA3-256': hashlib.sha3_256, 'BLAKE2s-256': hashlib.blake2s}

def encode(record):
    # Exact legacy STRIKE hash_generator.py serialization for valid JSON records.
    return json.dumps(record, sort_keys=True, allow_nan=False).encode('utf-8')

def percentile(values, q):
    a = sorted(values); i = (len(a)-1)*q; lo = int(i); hi = min(lo+1,len(a)-1)
    return a[lo]+(a[hi]-a[lo])*(i-lo)

def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)

def temp():
    try: return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
    except (OSError, ValueError): return None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rounds',type=int,default=100)
    p.add_argument('--operations',type=int,default=200)
    p.add_argument('--output',type=Path)
    args=p.parse_args()
    if args.rounds<2 or args.operations<1: p.error('Require rounds >= 2 and operations >= 1')
    source=ROOT/'logs/incidents.json'
    records=json.loads(source.read_text(encoding='utf-8'))
    if not isinstance(records,list) or not records or not all(isinstance(x,dict) for x in records): raise ValueError('Expected nonempty incident list')
    payloads=[encode(r) for r in records]
    label='raspberry_pi' if Path('/proc/device-tree/model').exists() else platform.system().lower()+'_'+platform.machine()
    out=args.output or ROOT/'research_results/crypto_benchmark'/f'{label}_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")}'
    out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(42)
    cases=[]
    for size in (64,128,256,512,1024,4096):
        data=[rng.randbytes(size) for _ in range(16)]
        for name,fn in ALGORITHMS.items(): cases.append(('raw_hash',name,str(size),data,lambda x,fn=fn:fn(x).digest(),size))
    avg=statistics.mean(map(len,payloads))
    for name,fn in ALGORITHMS.items():
        cases.append(('incident_hash',name,'variable',payloads,lambda x,fn=fn:fn(x).hexdigest(),avg))
        cases.append(('serialize_and_hash',name,'variable',records,lambda x,fn=fn:fn(encode(x)).hexdigest(),avg))
        cases.append(('verify_incident',name,'variable',[(x,fn(x).hexdigest()) for x in payloads],lambda x,fn=fn:hmac.compare_digest(fn(x[0]).hexdigest(),x[1]),avg))
    cases.append(('serialize_only','none','variable',records,encode,avg))
    # Use a fixed, balanced cyclic input pool per measurement block.
    rng.shuffle(cases); summary=[]; raw=[]; before=temp()
    for stage,name,size,items,operation,avg_bytes in cases:
        pool=[items[i%len(items)] for i in range(max(args.operations,len(items)))]
        for item in pool[:min(200,len(pool))]: operation(item)
        times=[]; cpu0=time.process_time(); wall0=time.perf_counter()
        total_bytes=0
        for j in range(args.rounds):
            batch=[pool[(j*args.operations+i)%len(pool)] for i in range(args.operations)]
            if size=='variable':
                total_bytes+=sum(len(encode(x)) if isinstance(x,dict) else len(x[0]) if isinstance(x,tuple) else len(x) for x in batch)
            else: total_bytes+=int(size)*len(batch)
            start=time.perf_counter_ns()
            for item in batch: operation(item)
            elapsed=time.perf_counter_ns()-start
            times.append(elapsed/args.operations/1000)
            raw.append(dict(stage=stage,algorithm=name,input_bytes=size,round=j+1,operations=args.operations,elapsed_ns=elapsed,amortized_us=times[-1]))
        cpu=time.process_time()-cpu0; wall=time.perf_counter()-wall0
        mean=statistics.mean(times); actual_avg=total_bytes/(args.rounds*args.operations)
        summary.append(dict(stage=stage,algorithm=name,input_bytes=size,mean_input_bytes=actual_avg,rounds=args.rounds,operations_per_round=args.operations,mean_us=mean,median_us=statistics.median(times),p95_us=percentile(times,.95),p99_us=percentile(times,.99),std_us=statistics.stdev(times),operations_s=1e6/mean,processed_MB_s=actual_avg/mean,case_cpu_percent_one_core=100*cpu/wall,temperature_after_c=temp()))
        print(f'{stage:20s} {name:12s} {size:8s} median={statistics.median(times):.3f} us/op',flush=True)
    checks=[]
    for name,fn in ALGORITHMS.items():
        counts={'unchanged':0,'reordered_keys':0,'modified_status':0,'removed_field':0}
        for record,data in zip(records,payloads):
            expected=fn(data).hexdigest()
            variants={'unchanged':record,'reordered_keys':dict(reversed(list(record.items()))),'modified_status':dict(record,status=str(record.get('status',''))+'__TAMPERED__'),'removed_field':{k:v for k,v in record.items() if k!='incident_id'}}
            if 'incident_id' not in record: raise ValueError('Missing incident_id')
            for kind,v in variants.items():
                match=hmac.compare_digest(fn(encode(v)).hexdigest(),expected)
                counts[kind]+=int(match==(kind in ('unchanged','reordered_keys')))
        for kind,n in counts.items(): checks.append(dict(algorithm=name,test=kind,expected='accept' if kind in ('unchanged','reordered_keys') else 'reject',correct=n,total=len(records)))
    write_csv(out/'benchmark_summary.csv',summary); write_csv(out/'raw_timings.csv',raw); write_csv(out/'integrity_checks.csv',checks)
    # Canonical record sequence fingerprint, insensitive to outer file line endings.
    canonical=json.dumps(records,sort_keys=True,allow_nan=False).encode('utf-8')
    config=dict(platform=platform.platform(),processor=platform.processor(),python=platform.python_version(),openssl=ssl.OPENSSL_VERSION,cpu_logical=os.cpu_count(),device=Path('/proc/device-tree/model').read_text(errors='replace').strip('\x00\n') if Path('/proc/device-tree/model').exists() else platform.machine(),source_file_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),canonical_records_sha256=hashlib.sha256(canonical).hexdigest(),incident_count=len(records),incident_bytes_min=min(map(len,payloads)),incident_bytes_max=max(map(len,payloads)),incident_bytes_mean=avg,rounds=args.rounds,operations_per_round=args.operations,temperature_before_c=before,temperature_after_c=temp(),measurement='block amortized latency includes Python loop and function call; percentiles across block means, not individual operation tail latency; CPU includes case preparation; no network or storage I/O in timed loop',serialization='json.dumps(sort_keys=True, allow_nan=False), UTF-8, default separators and ASCII escaping',security_scope='trusted reference digest, not authentication, deletion/reordering of incident sequence, or blockchain verification')
    (out/'configuration.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    print('Saved:',out)
    if any(r['correct']!=r['total'] for r in checks): raise SystemExit('Integrity test failure')
if __name__=='__main__': main()
