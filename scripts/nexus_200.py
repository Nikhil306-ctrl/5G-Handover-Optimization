"""NEXUS 200 paired-policy benchmark. Run from the project root."""
import csv, time, subprocess as sp, hashlib
from pathlib import Path
import nexus_multi as multi
from nexus import ns

def generate(text):
    s=multi.generate(text)
    def replace(a,b):
        nonlocal s
        if s.count(a)!=1:raise ValueError('Check generated code near '+a)
        s=s.replace(a,b)
    replace('cli.Parse(argc, argv);','''
    double speedKmh=108, spacingM=500, shiftM=0;
    uint32_t gapMs=2, trial=1;
    cli.AddValue("speedKmh","Shared UE speed",speedKmh);
    cli.AddValue("spacingM","Cell spacing",spacingM);
    cli.AddValue("shiftM","Starting position shift",shiftM);
    cli.AddValue("gapMs","UDP interval",gapMs);
    cli.AddValue("trial","RNG run",trial);
    cli.Parse(argc, argv);
    RngSeedManager::SetRun(trial);''')
    replace('RngSeedManager::SetRun(1);','')
    replace('Vector(500, 0, 10)','Vector(spacingM, 0, 10)')
    replace('Vector(1000,0,10)','Vector(2*spacingM,0,10)')
    replace('20+80*i','shiftM+20+80*i')
    replace('30-3*i','speedKmh/3.6')
    replace('UintegerValue(15000)','UintegerValue(30000/gapMs)')
    replace('"Interval",TimeValue(MilliSeconds(2))','"Interval",TimeValue(MilliSeconds(gapMs))')
    return '// NEXUS paired trials\n'+s

# Keep both policies and both RNG runs of a configuration together for ML splits.
cases=[(v,d,10*((i+2*j+k)%5),gap,r)
       for r in (11,12)
       for i,v in enumerate((99,102,105,108,111))
       for j,d in enumerate((400,425,450,475,500))
       for k,gap in enumerate((2,1))]
assert len(set(cases))==100
def write(path,header,rows):
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(header.split());w.writerows(rows)
    tmp.replace(path)

def main():
    code=generate(Path('simulations/handover.cc').read_text())
    dst=ns/'scratch/nexus-dataset.cc'
    if dst.is_symlink() or (dst.exists() and not dst.read_text().startswith('// NEXUS paired trials')):
        raise SystemExit('Protected: '+str(dst))
    if not dst.exists() or dst.read_text()!=code: dst.write_text(code)
    key=hashlib.sha256(code.encode()+Path(__file__).read_bytes()).hexdigest()[:10]
    folder=Path('datasets')/('benchmark200-'+key)
    folder.mkdir(parents=True,exist_ok=True)
    print('Output:',folder,flush=True)
    sp.run(['./ns3','build','nexus-dataset','-j','1'],cwd=ns,check=True)
    users=[];events=[];summary=[];times=[]
    for i,(v,d,x,g,r) in enumerate(cases):
        for flag,mode in enumerate(['A3','A2-A4']):
            tag=f'{i+1:02}-{mode}'
            path=folder/(tag+'.log')
            print(f'[{2*i+flag+1}/200] {tag}',flush=True)
            if path.exists(): data=path.read_text();print('  cached',flush=True)
            else:
                args=f'nexus-dataset --a2={flag} --speedKmh={v} --spacingM={d} --shiftM={x} --gapMs={g} --trial={r}'
                start=time.monotonic()
                p=sp.run(['./ns3','run',args,'--no-build'],cwd=ns,text=True,stdout=sp.PIPE,stderr=sp.STDOUT)
                data=p.stdout
                if p.returncode:raise SystemExit(data[-1800:])
                times.append(time.monotonic()-start)
                print(f'  {times[-1]:.1f} s elapsed for this run',flush=True)
            rows,ev=multi.parse(mode,data)
            if any(row[4]!=30000//g for row in rows):raise ValueError('Unexpected sent count')
            if not path.exists():
                tmp=path.with_suffix('.tmp');tmp.write_text(data);tmp.replace(path)
            for row in rows:
                row[2]+=x;row[3]=v
                users.append([i+1,d,g,r]+row)
            events.extend([[i+1]+e for e in ev])
            sent=sum(z[4] for z in rows);rx=sum(z[5] for z in rows)
            summary.append([i+1,v,d,x,g,r,mode,sent,rx,round(100*(sent-rx)/sent,5),
                round(sum(z[8]*z[5] for z in rows if z[5])/rx,6) if rx else '',sum(z[11] for z in rows)])
        write(folder/'users.csv','case spacing_m gap_ms rng_run algorithm imsi start_x_m speed_kmh tx rx loss_pct ip_mbps delay_ms jitter_ms starts completed mean_ho_ms',users)
        write(folder/'events.csv','case algorithm imsi source target start_s end_s delay_ms',events)
        write(folder/'summary.csv','case speed_kmh spacing_m shift_m gap_ms rng_run algorithm tx rx loss_pct delay_ms completed',summary)
    assert len(users)==600 and len(summary)==200
    pairs=[]
    for i in range(0,200,2):
        left,right=summary[i:i+2]
        assert left[:6]==right[:6] and left[7]==right[7]
        diff=left[8]-right[8]
        pairs.append([i//2%50+1]+left[:6]+[left[9],right[9],diff,"A3" if diff>0 else "A2-A4" if diff<0 else "tie"])
    write(folder/'pairs.csv','group_id case speed_kmh spacing_m shift_m gap_ms rng_run a3_loss_pct a2a4_loss_pct extra_rx_a3 lower_loss',pairs)
    print('200 runs | 600 user records | 100 pairs | 50 distinct configurations')
    for label in ['A3','A2-A4','tie']:
        print(label, sum(row[-1]==label for row in pairs))
    print("New runs:",len(times),"| Reused:",200-len(times))
    print('Saved:',folder)
if __name__=='__main__':main()
