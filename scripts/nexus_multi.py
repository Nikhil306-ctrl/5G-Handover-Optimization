from pathlib import Path
import csv, subprocess as sp, datetime
import nexus,nexus_traffic

def generate(src):
    s=nexus_traffic.generate(nexus.generate(src))
    def sub(a,b):
        nonlocal s
        if s.count(a)!=1:raise ValueError("Unexpected source near "+a)
        s=s.replace(a,b)
    def block(a,b,new):
        i=s.index(a)
        sub(s[i:s.index(b,i)],new+'\n')
    sub('gnbNodes.Create(2);','gnbNodes.Create(3);')
    sub('ueNodes.Create(1);','ueNodes.Create(3);')
    sub('MobilityHelper towerMobility;', 'positions->Add(Vector(1000,0,10)); MobilityHelper towerMobility;')
    block('auto mobile =','nrHelper->SetUeAntennaTypeId','''
    for(uint32_t i=0;i<3;++i){
        auto m=ueNodes.Get(i)->GetObject<ConstantVelocityMobilityModel>();
        m->SetPosition(Vector(20+80*i,5*i,1.5));
        m->SetVelocity(Vector(30-3*i,0,0));
    }''')
    block('const uint16_t port=9000;', 'PacketSinkHelper sink','for(uint32_t i=0;i<3;++i){const uint16_t port=9000+i;')
    sub('sink.Install(ueNodes.Get(0))','sink.Install(ueNodes.Get(i))')
    sub('ips.GetAddress(0)','ips.GetAddress(i)')
    sub('UintegerValue(6500)','UintegerValue(15000)')
    sub('tx.Stop(Seconds(14));','tx.Stop(Seconds(31)); }')
    sub('endpoints.Add(ueNodes.Get(0));','endpoints.Add(ueNodes);')
    sub('auto rrc = ueDevices.Get(0)','for(uint32_t i=0;i<3;++i){ auto rrc = ueDevices.Get(i)')
    block('nrHelper->AttachToGnb(', 'Simulator::Run();','''
        nrHelper->AttachToGnb(ueDevices.Get(i),gnbDevices.Get(0));
        std::cout<<"@id "<<i<<" "<<ueDevices.Get(i)->GetObject<NrUeNetDevice>()->GetImsi()<<std::endl;
    }
    Simulator::Stop(Seconds(32));''')
    sub('tuple.destinationPort!=port','tuple.destinationPort<9000 || tuple.destinationPort>9002')
    sub('"@udp "<<s.txPackets','"@udp "<<(tuple.destinationPort-9000)<<" "<<s.txPackets')
    sub('static Time startTime;', 'static std::map<uint64_t,Time> timestamps;')
    s=s.replace('startTime','timestamps[imsi]')
    return '// NEXUS multi pilot\n#include <map>\n'+s

def parse(mode,data):
    ids={};flows={};events=[];pending={}
    for line in data.splitlines():
        if not line.startswith(('@id ','@udp ','@start ','@end ')):continue
        tag,*args=line.split();n=list(map(int,args))
        if tag=='@id':ids[n[0]]=n[1]
        elif tag=='@udp':flows[n[0]]=n[1:]
        elif tag=='@start':
            t,u,a,b=n
            e=[mode,u,a,b,t/1e9,'','']
            events.append(e);pending[u]=e,t
        else:
            t,u,cell=n
            e,start=pending.pop(u)
            if cell!=e[3]:raise ValueError('Unexpected target')
            e[5:]=[t/1e9,(t-start)/1e6]
    if set(ids)!={0,1,2} or set(flows)!=set(ids) or len(set(ids.values()))!=3:
        raise ValueError('Missing user or flow. Inspect log.')
    rows=[]
    for i in range(3):
        u=ids[i];tx,rx,b,d,j=flows[i]
        if not tx or rx>tx:raise ValueError('Invalid packet counts')
        ev=[e for e in events if e[1]==u];ds=[e[-1] for e in ev if e[-1]!='']
        rows.append([mode,u,20+80*i,round(3.6*(30-3*i),1),tx,rx,round(100*(tx-rx)/tx,5),
          round(8*b/30e6,6),round(d/1e6/rx,6) if rx else '',round(j/1e6/(rx-1),6) if rx>1 else '',
          len(ev),len(ds),round(sum(ds)/len(ds),6) if ds else ''])
    return rows,events

def main():
    code=generate(Path('simulations/handover.cc').read_text())
    dst=nexus.ns/'scratch/nexus-multi.cc'
    if dst.is_symlink() or (dst.exists() and not dst.read_text().startswith('// NEXUS multi pilot')):
        raise SystemExit('Protected '+str(dst))
    if not dst.exists() or dst.read_text()!=code: dst.write_text(code)
    sp.run(['./ns3','build','nexus-multi','-j','1'],cwd=nexus.ns,check=True)
    folder=Path('results')/datetime.datetime.now().strftime('multi-%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    print(folder,flush=True)
    with (folder/'users.csv').open('w',newline='') as f,(folder/'events.csv').open('w',newline='') as g:
        a,b=csv.writer(f),csv.writer(g)
        a.writerow('algorithm imsi start_x_m speed_kmh tx rx loss_pct ip_mbps delay_ms jitter_ms starts completed mean_ho_ms'.split())
        b.writerow('algorithm imsi source target start_s end_s delay_ms'.split())
        for i,name in enumerate(['A3','A2-A4']):
            print('Running',name,flush=True)
            p=sp.run(['./ns3','run',f'nexus-multi --a2={i}','--no-build'],cwd=nexus.ns,stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
            (folder/(name+'.log')).write_text(p.stdout)
            if p.returncode: raise SystemExit(p.stdout[-1200:])
            rows,events=parse(name,p.stdout)
            a.writerows(rows);b.writerows(events);f.flush();g.flush()
    for path in ('users.csv','events.csv'):print((folder/path).read_text())
if __name__=='__main__':main()
