"""Pilot: paired network-wide handover policy trials. Run from project root."""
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

# One factor varies at a time. trial is a random run, not a predictor.
cases=[(108,500,0,2,1),(99,500,0,2,1),(108,500,0,1,1),
       (108,450,0,2,1),(108,500,30,2,1),(108,500,0,2,2)]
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
    folder=Path('datasets')/('pilot-'+key)
    folder.mkdir(parents=True,exist_ok=True)
    print('Output:',folder,flush=True)
    sp.run(['./ns3','build','nexus-dataset','-j','1'],cwd=ns,check=True)
    users=[];events=[];summary=[];times=[]
    for i,(v,d,x,g,r) in enumerate(cases):
        for flag,mode in enumerate(['A3','A2-A4']):
            tag=f'{i+1:02}-{mode}'
            path=folder/(tag+'.log')
            print(f'[{2*i+flag+1}/12] {tag}',flush=True)
            if path.exists(): data=path.read_text()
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
    print((folder/'summary.csv').read_text())
    print('Saved:',folder)
if __name__=='__main__':main()
