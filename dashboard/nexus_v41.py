"""Local NEXUS-5G lab. Place in dashboard/ and run with Python 3 on WSL."""
import os,sys,json,threading,subprocess as sp,csv,math,fcntl
from pathlib import Path
from datetime import datetime
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
ROOT=Path(__file__).resolve().parents[1]
NS=Path.home()/'ns-3-dev'
sys.path.insert(0,str(ROOT/'scripts'))
os.chdir(ROOT)
status={'busy':False,'message':'Ready'}
lock=threading.Lock()
def read(p):
    with p.open() as f:return list(csv.DictReader(f))
def saved():
    result={}
    for pat in ('results/lab-*','results/multi-*','datasets/pilot-*','datasets/benchmark200-*'):
        for path in sorted(ROOT.glob(pat),reverse=True):
            if not all((path/f).is_file() for f in ['users.csv','events.csv']):continue
            users,events=read(path/'users.csv'),read(path/'events.csv')
            for case in dict.fromkeys(u.get('case','') for u in users):
                us=[r for r in users if r.get('case','')==case]
                es=[r for r in events if r.get('case','')==case]
                if len(es)!=sum(int(r['starts']) for r in us):continue
                name=path.name+(' / Case '+case if case else '')
                result[name]=[us,es]
    return result

def source():
    import nexus_dataset
    s=nexus_dataset.generate((ROOT/'simulations/handover.cc').read_text())
    def sub(old,new,count=1):
        nonlocal s
        if s.count(old)!=count:raise ValueError('Generator mismatch: '+old)
        s=s.replace(old,new)
    sub('cli.Parse(argc, argv);','''
    uint32_t cars=3, sites=3, duration=32;
    cli.AddValue("cars","Vehicle count",cars);
    cli.AddValue("sites","Base stations",sites);
    cli.AddValue("duration","Seconds",duration);
    double vehicleSpeed[10]={};
    for(uint32_t k=0;k<10;++k)
        cli.AddValue("velocity"+std::to_string(k),"Vehicle km/h",vehicleSpeed[k]);
    cli.Parse(argc, argv);
    if(cars<1 || cars>10 || sites<2 || sites>5 || duration<10 || duration>60 || !gapMs) return 3;''')
    sub('gnbNodes.Create(3);','gnbNodes.Create(sites);')
    sub('ueNodes.Create(3);','ueNodes.Create(cars);')
    sub('positions->Add(Vector(2*spacingM,0,10));','for(uint32_t j=2;j<sites;++j) positions->Add(Vector(j*spacingM,0,10));')
    sub('i<3;++i','i<cars;++i',3)
    sub('shiftM+20+80*i','20.0+i*std::min(80.0,(0.45*spacingM-20.0)/std::max(1u,cars-1))')
    sub('speedKmh/3.6','vehicleSpeed[i]/3.6')
    sub('30000/gapMs','(duration-2)*1000/gapMs')
    sub('tx.Stop(Seconds(31))','tx.Stop(Seconds(duration-1))')
    sub('Simulator::Stop(Seconds(32))','Simulator::Stop(Seconds(duration))')
    sub('tuple.destinationPort>9002','tuple.destinationPort>=9000+cars')
    return '// NEXUS lab v3\n#include <algorithm>\n#include <string>\n'+s

def validate(p):
    for k,lo,hi in [('sites',2,5),('duration',10,60),('spacing',200,1000),('gap',1,4)]:
        if type(p.get(k))!=int or not lo<=p[k]<=hi:raise ValueError('Invalid '+k)
    v=p.get('speeds')
    if type(v)!=list or not 1<=len(v)<=10 or any(type(x) not in (float,int) or not 10<=x<=150 for x in v):raise ValueError('Use 1–10 speeds from 10 to 150 km/h.')
    if p['gap'] not in (1,2,4) or p.get('mode') not in ('Both','A3','A2-A4'):raise ValueError('Invalid mode or load')
    return p

def parse(log,p,alg):
    ids={};flows={};events=[];pending={}
    for line in log.splitlines():
        if not line.startswith(('@id ','@start ','@end ','@udp ')):continue
        typ,*args=line.split();values=list(map(int,args))
        if typ=='@id':ids[values[0]]=values[1]
        elif typ=='@udp':flows[values[0]]=values[1:]
        elif typ=='@start':
            t,u,a,b=values
            ev=dict(algorithm=alg,imsi=u,source=a,target=b,start_s=t/1e9,end_s='',delay_ms='')
            pending[u]=(ev,t);events.append(ev)
        else:
            t,u,b=values
            ev,start=pending.pop(u)
            if ev['target']!=b:raise ValueError('Unexpected target')
            ev.update(end_s=t/1e9,delay_ms=(t-start)/1e6)
    n=len(p['speeds']);span=p['duration']-2
    if set(ids)!=set(range(n)) or set(flows)!=set(ids) or len(set(ids.values()))!=n:raise ValueError('Missing IMSI or UDP flow. Inspect run log.')
    rows=[]
    for i,v in enumerate(p['speeds']):
        uid=ids[i];tx,rx,b,d,j=flows[i]
        if tx!=span*1000//p['gap'] or not 0<=rx<=tx:raise ValueError('Unexpected UDP counts')
        ev=[e for e in events if e['imsi']==uid];ds=[e['delay_ms'] for e in ev if e['end_s']!='']
        rows.append(dict(algorithm=alg,imsi=uid,start_x_m=20+i*min(80,(.45*p['spacing']-20)/max(1,n-1)),speed_kmh=v,
            sites=p['sites'],duration=p['duration'],spacing_m=p['spacing'],gap_ms=p['gap'],tx=tx,rx=rx,loss_pct=100*(tx-rx)/tx,
            ip_mbps=8*b/span/1e6,delay_ms=d/1e6/rx if rx else '',jitter_ms=j/1e6/(rx-1) if rx>1 else '',
            starts=len(ev),completed=len(ds),mean_ho_ms=sum(ds)/len(ds) if ds else ''))
    return rows,events

def busy():
    for file in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            if int(file.parent.name)==os.getpid():continue
            parts=file.read_bytes().split(b'\0')[:3]
            if any(Path(arg.decode(errors='ignore')).name in ('nexus_200.py','nexus_dataset.py','ninja','ns3','nexus_multi.py','nexus_traffic.py') or b'ns3.49-nexus-' in arg for arg in parts):return True
        except OSError:pass
    return False

def execute(p):
    try:
        with (ROOT/'.git'/'nexus-lab.lock' if (ROOT/'.git').is_dir() else ROOT/'.nexus.lock').open('a') as guard:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if busy():raise RuntimeError('A benchmark or build is active. Use Demo until the terminal finishes.')
            code=source();dst=NS/'scratch/nexus-lab.cc'
            if dst.is_symlink() or (dst.exists() and not dst.read_text().startswith('// NEXUS lab v3')):raise ValueError('Existing scratch file protected.')
            if not dst.exists() or dst.read_text()!=code:dst.write_text(code)
            folder=ROOT/'results'/datetime.now().strftime('lab-%Y%m%d-%H%M%S-%f')
            folder.mkdir(parents=True)
            (folder/'settings.json').write_text(json.dumps(p,indent=2))
            def command(args,name):
                log=folder/(name+'.log')
                with log.open('w') as f:
                    with sp.Popen(['./ns3']+args,cwd=NS,stdout=sp.PIPE,stderr=sp.STDOUT,text=True) as proc:
                        for line in proc.stdout:
                            f.write(line)
                            if line.startswith('@tick '):status['message']=f"{name} • {line.split()[1]} / {p['duration']} simulated seconds"
                data=log.read_text()
                if proc.returncode:raise RuntimeError(str(log)+'\n'+data[-900:])
                return data
            status['message']='Building with one compiler job…'
            command(['build','nexus-lab','-j','1'],'build')
            rows=[];events=[]
            for alg in (['A3','A2-A4'] if p['mode']=='Both' else [p['mode']]):
                args="nexus-lab --a2={} --sites={} --cars={} --spacingM={} --gapMs={} --duration={}".format(int(alg=='A2-A4'),p['sites'],len(p['speeds']),p['spacing'],p['gap'],p['duration'])
                args+=''.join(f' --velocity{i}={v}' for i,v in enumerate(p['speeds']))
                us,es=parse(command(['run',args,'--no-build'],alg),p,alg)
                rows.extend(us);events.extend(es)
            for name,data,fields in [('events',events,'algorithm imsi source target start_s end_s delay_ms'.split()),('users',rows,list(rows[0]))]:
                tmp=folder/(name+'.tmp')
                with tmp.open('w',newline='') as f:
                    writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(data)
                tmp.replace(folder/(name+'.csv'))
            status.update(message='Saved '+folder.name,done=folder.name)
    except Exception as ex:status.update(message='Stopped • '+str(ex))
    finally:status['busy']=False

PAGE=r'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NEXUS-5G · Handover lab</title>
<style>
*{box-sizing:border-box}body{background:radial-gradient(ellipse at top left,#0c2531,transparent 55%),#070e16;color:#edf6fc;font:15px Arial;margin:auto;max-width:1210px;padding:18px 3vw;--g:#50efb3;--c:#50d7ff}
header,.row,.ctrl{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{margin:0;font:bold 32px Arial;letter-spacing:-1px}b,em{color:var(--g);font-style:normal}em{color:var(--c)}small,label{color:#a2b8cb;font:12px monospace;letter-spacing:.5px}h2{font-size:19px;margin:0 0 12px}section,.tile{background:#0c1925ec;border:1px solid #213648;border-radius:16px;padding:15px;margin-top:10px}button,select{background:#132939;border:1px solid #305267;color:white;padding:10px;border-radius:8px;max-width:100%;cursor:pointer}button:hover,.on{color:#061b19;background:var(--g)}.grid,.cols{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.cols{grid-template-columns:1fr 1fr}.val{font:bold 27px Arial;margin:10px 0 6px}svg{width:100%;display:block}input{flex:1;accent-color:var(--g)}.bar{height:10px;border-radius:4px;margin:6px 0;background:#1f3446}.bar div{height:100%;border-radius:4px}table{width:100%;text-align:left;font:13px monospace;border-collapse:collapse}td,th{padding:9px 3px;border-bottom:1px solid #203447}th{color:#92acbd}tr.active{background:#144343}tbody tr{cursor:pointer}tbody tr:hover{background:#21445b}p{color:#acc0d0;font-size:13px;line-height:1.5}#settings{margin-top:10px}#legend{margin-top:14px}
@media(max-width:780px){.grid{grid-template-columns:1fr 1fr}.cols{display:block}.tile,section{padding:12px}.val{font-size:21px}header>*{max-width:100%}td,th{font-size:11px}}
input[type=number]{background:#07121b;border:1px solid #36536a;border-radius:7px;padding:10px;color:white;width:100px}#config label{display:flex;flex-direction:column;gap:7px}#config .row{justify-content:flex-start;margin:14px 0}#message{white-space:pre-wrap;color:#ffc570;overflow-wrap:anywhere}button:disabled{opacity:.4;cursor:default}#marks button{font:12px monospace}section{overflow:auto}#controls{margin-top:14px}#scene{min-width:580px}summary{cursor:pointer;color:var(--c)}#stats{margin-bottom:16px}td,th{white-space:nowrap;padding:10px}#run{width:min(380px,100%)}#sceneBox{overflow:auto}
:root{--g:#00ff88;--c:#00d9ff}
body{background:radial-gradient(ellipse at 15% 0,#0b2731,transparent 46rem),#080c10;font-family:Inter,system-ui,sans-serif}
header{padding:12px 0 20px;border-bottom:1px solid #23505c}
h1{letter-spacing:-2px;font-size:36px}h2{letter-spacing:-.4px}
section,.tile{border-radius:12px;background:linear-gradient(115deg,#0d1c26,#0c141c);padding:clamp(13px,1.6vw,24px);margin-top:16px}
.tile{border-top:2px solid var(--c);background:#08131b}.tile:nth-child(even){border-top-color:var(--g)}
.val,#clock,#state{font-variant-numeric:tabular-nums;color:#e6fbff}
button{transition:background .16s,color .16s}button.on{font-weight:650}
#sceneBox{background:linear-gradient(#18344644 1px,transparent 1px),linear-gradient(90deg,#18344644 1px,transparent 1px),#07111a;background-size:32px 32px;border-radius:10px;margin:10px 0 18px}
#ml{border-left:3px solid var(--c);background:#08232e;padding:12px 16px;border-radius:4px 10px 10px 4px}
#advice{color:#dbf9ff;font-size:15px;margin:4px 0}
#ml button{padding:8px 12px}#message{color:#ffb800}
#settings{margin-top:22px}#marks button{color:#a8e8f5}#marks button:hover{color:#08131b}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
[hidden]{display:none!important}
body{max-width:1320px;padding-top:12px;font-size:14px}
header{padding:5px 0 14px}h1{font-size:29px}header small{font-size:10px}
nav{display:flex;gap:3px;background:#080f16;border:1px solid #243746;padding:4px;border-radius:11px}
nav button{background:transparent;border:none;padding:10px 17px;color:#c1d2db}
button,select{padding:9px 12px;font:inherit}
#controls{margin:0}#run{width:min(27vw,286px);font:12px monospace}
#settings{margin:14px 0 0}#info{color:#c1d2db}
section{margin-top:12px;padding:18px}h2{margin:0;font-size:18px}
#sceneBox{margin:14px 0}#play{background:var(--g);color:#031c16;font-weight:700;min-width:85px}
#time{min-width:100px}#clock{font:14px monospace}
summary{font-weight:600;padding:5px 0}#guide{margin-top:10px}#guide summary{font-weight:400;font-size:13px;color:#a4bbca}
#stats{margin:0}#stats .tile{padding:15px 18px;margin-top:10px;border-top:1px solid #254154}
.val{margin:7px 0 0;font-size:clamp(19px,2vw,27px);color:#f6fcff}
.tile:first-child .val{color:var(--g)}.tile:last-child .val{color:var(--c)}
#resultTitle{margin:16px 0 0;color:#a9bdcb;font-size:13px}
#plot{margin:18px 0}.series{display:grid;grid-template-columns:58px 1fr 75px;gap:10px;align-items:center;margin:8px 0;font:13px monospace}
#study table{margin-top:12px}#study summary{color:#e6f6ff}
#config summary{font-size:17px}#ml{gap:8px}#ml>div{flex:1;min-width:190px}
#settings button:not(.on),#refresh,#wide{background:transparent;color:#bbd0df}
@media(max-width:900px){header{gap:10px}#run{width:min(56vw,300px)}#controls{width:100%}nav button{padding:9px}section{padding:12px}}
@media(max-width:540px){#stats .tile{padding:12px}#info{font-size:12px}.ctrl{gap:6px}#time{order:5;flex-basis:100%}}
</style>
<header><div><h1>NEXUS<em>-5G</em></h1><small>HANDOVER LAB · V4.1 &nbsp; / &nbsp; NS-3 + 5G-LENA</small></div><nav aria-label="Workspace"><button id="demo" class="on">Demo</button><button id="sim">Simulation</button><button id="research">Research</button></nav>
<div class="row" id="controls"><select id="run" aria-label="Saved run"></select><button id="refresh" title="Refresh saved runs" aria-label="Refresh saved runs">↻</button><button id="wide">Full screen</button></div></header>
<p id="empty" hidden>No saved runs yet. Open Simulation to create one.</p>
<section id="config" hidden><details open><summary>Configure a new ns-3 run</summary>
<div class="row">
<label>Towers<input type="number" id="sites" min="2" max="5" value="3"></label>
<label>Cars<input type="number" id="cars" min="1" max="10" value="3"></label>
<label>Spacing (m)<input type="number" id="spacing" min="200" max="1000" value="500"></label>
<label>Duration (s)<input type="number" id="duration" min="10" max="60" value="32"></label>
<label>UDP load<select id="gap"><option value="4">Low · 4 ms</option><option value="2" selected>Medium · 2 ms</option><option value="1">High · 1 ms</option></select></label>
<label>Policy<select id="mode"><option value="Both">Compare both</option><option>A3</option><option>A2-A4</option></select></label>
</div><small>VEHICLE SPEEDS • 10–150 km/h</small><div class="row" id="vel"></div>
<p id="route"></p><div id="ml" class="row"><div><small>RANDOM FOREST &nbsp; / &nbsp; PACKET LOSS</small><p id="advice" aria-live="polite"></p></div><button id="preset">ML preset</button><button id="apply" disabled>Apply recommendation</button></div></details><div class="row"><button class="on" id="go">Run simulation</button><button id="reset">Restore 3-car setup</button><span id="message"></span></div>
<p>Short routes may have no handovers. When the run finishes, Demo opens the saved result.</p></section>
<div class="row" id="settings"><span id="info"></span><div><button id="a">A3-RSRP</button> <button id="b">A2/A4-RSRP</button></div></div>
<main id="replay"><section><div class="row"><h2>Handover replay</h2><small id="state"></small></div>
<div id="sceneBox"><svg viewBox="0 0 1000 218" id="scene"></svg></div>
<div class="ctrl"><button id="play">▶ Play</button><button id="restart" aria-label="Restart replay">↺</button><input id="time" type="range" min="0" max="32" value="0" step=".0001" aria-label="Simulation time"><span id="clock"></span><select id="speed" aria-label="Speed"><option value=".25">0.25×</option><option selected value="1">1×</option><option value="3">3×</option></select></div>
<details id="guide"><summary>Replay options &amp; handover timestamps</summary><div class="row" style="margin-bottom:12px"><label><input type="checkbox" id="hold"> Pause at each handover</label><span id="statusline" style="color:var(--c)"></span></div><div class="row" id="marks" style="margin-top:12px;justify-content:flex-start"></div><p>Solid lines show serving cells. Dotted lines preview the next recorded switch up to 2 s ahead. Shading is illustrative. Replay uses recorded handover times. Positions follow each user’s starting point and speed. Lanes are separated for visibility.</p></details></section>
<div id="resultTitle">Full-run results · selected policy</div><div class="grid" id="stats"></div></main>
<div id="study" hidden><section id="selected"><div class="row"><h2>Selected run · packet loss</h2><details><summary>Export CSV</summary><button id="csv">Users CSV</button> <button id="ecsv">Events CSV</button></details></div><div id="plot"></div><details><summary>All performance metrics</summary>
<table><thead><tr><th>Algorithm</th><th>Loss</th><th>IP Mbps</th><th>Delay (ms)</th><th>Jitter (ms)</th><th>HO delay (ms)</th><th>Completed / started</th></tr></thead><tbody id="matrix"></tbody></table>
<p>Delay and jitter are weighted by received packets and successive packet pairs respectively. HO delay averages completed handovers. A dash means unavailable.</p></details></section><div class="cols" id="more"><section><details><summary>Per-user comparison</summary><div class="row"><select id="metric"><option value="loss_pct">Packet loss (%)</option><option value="delay_ms">Mean delay (ms)</option><option value="ip_mbps">IP throughput (Mbps)</option><option value="jitter_ms">Jitter (ms)</option></select><span><b>● A3</b> &nbsp; <em>● A2/A4</em></span></div><div id="bars"></div></details></section>
<section><details><summary>Handover events</summary><small>Select a row to open the switch in Demo.</small><table><thead><tr><th>Time (s)</th><th>UE</th><th>Cells</th><th>Delay (ms)</th></tr></thead><tbody id="events"></tbody></table></details></section></div>
<section><small>REFERENCE BENCHMARK &nbsp; / &nbsp; 200 RUNS · 100 PAIRS · 50 CONFIGURATIONS</small><h2 style="margin-top:10px">Mean packet loss across paired trials</h2><div style="display:flex;height:9px;margin:18px 0 8px;border-radius:6px;overflow:hidden"><div style="width:94%;background:var(--g)"></div><div style="width:6%;background:var(--c)"></div></div><small>Lower loss per pair &nbsp; <b>A3 · 94</b> &nbsp; <em>A2/A4 · 6</em></small>
<table><thead><tr><th>Policy</th><th>Mean loss</th><th>Packets lost</th></tr></thead><tbody>
<tr><td>Always A3</td><td>2.472289%</td><td>212,857</td></tr>
<tr><td>Always A2/A4</td><td>2.826367%</td><td>241,094</td></tr>
<tr><td><b>Random Forest</b></td><td>2.472289%</td><td>212,857</td></tr></tbody></table>
<p>In grouped five-fold validation the model chose A3 in all 100 trials and matched its mean loss. A3 had lower loss in 94 pairs and A2/A4 in 6. These fixed results come from benchmark200-928d156960 and are independent of the selected replay.</p></section>
<p id="note"></p></div>
<script>
const runs=DATA, $=id=>document.getElementById(id), cols=['#50efb3','#50d7ff','#ffbf68','#c4a2ff','#ffa2bc'];
for(const key in runs)$('run').add(new Option(key==='multi-demo'?'3 users · 17 Dec 2026':key,key));
let sites,duration,modes;let alg='A3',u,e,all,playing=false,last=0;
const num=(v,n=3)=>v===''?'—':Number(v).toFixed(n);
function load(){
stop();all=runs[$('run').value][0];modes=[...new Set(all.map(v=>v.algorithm))];if(!modes.includes(alg))alg=modes[0];
$('a').disabled=!modes.includes('A3');$('b').disabled=!modes.includes('A2-A4');
u=all.filter(v=>v.algorithm===alg);
e=runs[$('run').value][1].filter(v=>v.algorithm===alg).sort((x,y)=>x.start_s-y.start_s);
$('a').className=alg==='A3'?'on':'';$('b').className=alg==='A3'?'':'on';
sites=+(u[0].sites||3);duration=+(u[0].duration||32);$('time').max=duration;
$('scene').setAttribute('viewBox','0 0 1000 '+(100+40*u.length));
$('info').textContent=sites+' towers · '+u.length+(u.length===1?' car · ':' cars · ')+duration+' s · '+(u[0].spacing_m||500)+' m spacing   ·   UDP every '+(u[0].gap_ms||2)+' ms';
let sum=k=>u.reduce((a,x)=>a+Number(x[k]),0),tx=sum('tx'),rx=sum('rx');
let delay=u.reduce((s,x)=>s+x.delay_ms*x.rx,0)/rx;
$('stats').innerHTML=[['Packet loss',num(100*(1-rx/tx))+'%',(tx-rx)+' of '+tx+' packets'],['Mean delay',rx?num(delay)+' ms':'—','Weighted by received packets'],['IP throughput',num(sum('ip_mbps'))+' Mbps','Combined across users'],['Handovers',sum('completed')+' / '+sum('starts'),'Completed / started']].map(([l,v,n])=>'<div class="tile" title="'+n+'"><small>'+l+'</small><div class="val">'+v+'</div></div>').join('');
$('events').innerHTML=e.map(x=>'<tr><td>'+num(x.start_s,4)+'</td><td>'+Number(x.imsi)+'</td><td>'+Number(x.source)+' → '+Number(x.target)+'</td><td>'+num(x.delay_ms)+'</td></tr>').join('');
[...$('events').children].forEach((tr,i)=>tr.onclick=()=>{config(false);stop();$('time').value=+e[i].start_s+.0001;draw()});
$('note').textContent='Saved simulation • '+Object.keys(runs).length+' saved comparison'+(Object.keys(runs).length===1?'':'s')+' • Select a time to inspect a handover.';
$('marks').innerHTML=e.map((z,i)=>'<button onclick="jump('+i+')">'+num(z.start_s,3)+' s · UE '+Number(z.imsi)+'</button>').join('');
$('matrix').innerHTML=modes.map(a=>{
 let rows=all.filter(v=>v.algorithm===a),sum=k=>rows.reduce((s,v)=>s+Number(v[k]),0);
 function avg(k,weight){let w=0,total=0;for(let r of rows)if(r[k]!==''){let n=weight(r);total+=n*r[k];w+=n}return w?num(total/w):'—'}
 return '<tr>'+[a,num(100*(1-sum('rx')/sum('tx')))+'%',num(sum('ip_mbps')),avg('delay_ms',r=>+r.rx),avg('jitter_ms',r=>Math.max(0,r.rx-1)),avg('mean_ho_ms',r=>+r.completed),sum('completed')+' / '+sum('starts')].map(x=>'<td>'+x+'</td>').join('')+'</tr>'}).join('');
$('ecsv').disabled=!runs[$('run').value][1].length;
if(!e.length)$('events').innerHTML='<tr><td colspan="4">No handovers started</td></tr>';
const losses=modes.map(a=>{const rows=all.filter(v=>v.algorithm===a),total=k=>rows.reduce((s,r)=>s+Number(r[k]),0);return total('tx')?100*(1-total('rx')/total('tx')):null});
$('plot').innerHTML=modes.map((a,i)=>'<div class="series">'+a+'<div class="bar"><div style="background:'+cols[a==='A3'?0:1]+';width:'+100*losses[i]/Math.max(.001,...losses)+'%"></div></div>'+(losses[i]===null?'—':num(losses[i])+'%')+'</div>').join('');
$('resultTitle').textContent='Full-run results · '+alg;
bars();draw()}
function jump(i){stop();$('time').value=Number(e[i].start_s)+.0001;draw()}
function bars(){let k=$('metric').value,max=Math.max(...all.map(x=>+x[k]),.000001);
$('bars').innerHTML=u.map(v=>'<div style="margin-top:18px">UE '+Number(v.imsi)+' · '+Number(v.speed_kmh)+' km/h</div>'+modes.map((a)=>{let i=a==='A3'?0:1,x=all.find(w=>w.imsi===v.imsi&&w.algorithm===a)[k];return '<div class="row"><div class="bar" style="flex:1"><div style="background:'+cols[i]+';width:'+100*x/max+'%"></div></div><small>'+(x===''?'—':num(x,4))+'</small></div>'}).join('')).join('')}
function draw(){
let t=+$('time').value,d=+(u[0].spacing_m||500),scale=860/Math.max((sites-1)*d,...u.map(v=>+v.start_x_m+duration*v.speed_kmh/3.6)),X=i=>93+i*d*scale,s='',labels='';
$('clock').textContent=t.toFixed(4)+' s';
for(let i=0;i<sites;i++){let x=X(i);s+='<ellipse cx="'+x+'" cy="100" rx="'+(d*scale*.55)+'" ry="70" fill="'+cols[i]+'" opacity=".05"/>';labels+='<g transform="translate('+x+',56)" stroke="'+cols[i]+'" stroke-width="2" fill="none"><circle r="'+(7+(t*12)%15)+'" opacity="'+(.55*(1-(t*12)%15/15))+'" stroke-width="1"/><path d="M-13 33L0 0L13 33M-8 20H8M-12 -9Q-21 0 -12 9M12 -9Q21 0 12 9"/><circle r="4" fill="'+cols[i]+'"/><text y="-26" stroke="none" text-anchor="middle" fill="'+cols[i]+'">CELL '+(i+1)+'</text></g>'}
let switching=[];let live=[];
u.forEach((v,i)=>{let y=117+i*40,x=93+(+v.start_x_m+t*v.speed_kmh/3.6)*scale,cell=1;
for(let z of e.filter(o=>o.imsi===v.imsi)){
let dt=+z.start_s-t;
if(dt>0&&dt<=2&&z.end_s)s+='<path d="M'+X(z.target-1)+' 56 L'+x+' '+y+'" stroke="'+cols[z.target-1]+'" stroke-width="2" stroke-dasharray="3 6" opacity="'+(.9-.32*dt)+'"/>';
if(z.end_s && t>=+z.end_s)cell=+z.target;else if(t>=+z.start_s&&z.end_s){switching.push('UE '+v.imsi+' switching');s+='<path d="M'+X(z.target-1)+' 56 L'+x+' '+y+'" stroke="orange" stroke-dasharray="6 5"/>'}}
live.push('UE '+Number(v.imsi)+' → Cell '+cell);let color=cols[cell-1];s+='<path d="M80 '+y+'H980" stroke="#31465b" stroke-dasharray="9 7"/><path d="M'+X(cell-1)+' 56 L'+x+' '+y+'" stroke="'+color+'" stroke-width="2" opacity=".8"/><text x="5" y="'+(y-1)+'" fill="'+color+'">UE '+Number(v.imsi)+'</text><text x="5" y="'+(y+12)+'" fill="#adc4d2" font-size="10">'+Number(v.speed_kmh)+' km/h</text><g transform="translate('+x+','+y+')"><path fill="'+color+'" d="M-19 5V-8L-16 -11H6L13 -4L19 -3V5Z"/><path fill="#0a1822" d="M-16 -9H-6V-4H-16ZM-4 -9H3V-4H-4ZM5 -9L11 -4H5Z"/><path stroke="white" stroke-width="2" d="M18 -3V2"/><path stroke="#ff5f65" stroke-width="2" d="M-18 -6V2"/><circle cx="-10" cy="5" r="4" fill="#06111c" stroke="white"/><circle cx="10" cy="5" r="4" fill="#06111c" stroke="white"/></g>'});
$('scene').innerHTML=s+labels;
$('statusline').textContent=live.join('   ·   ');
[...$('marks').children].forEach((btn,i)=>btn.className=t>=+e[i].start_s&&t<+e[i].end_s?'on':'');$('state').textContent=switching.join(' · ')||alg+'  /  '+e.filter(z=>z.end_s&&t>=+z.end_s).length+' completed';
[...$('events').children].forEach((r,i)=>r.className=e[i]&&t>=e[i].start_s&&t<+e[i].end_s?'active':'')}
function stop(){playing=false;$('play').textContent='▶ Play'}
function tick(now){if(!playing)return;let t=+$('time').value+(now-last)*$('speed').value/1000;last=now;let idx=e.findIndex(z=>+z.start_s>+$('time').value && +z.start_s<=t);if($('hold').checked&&idx>=0){jump(idx);return}$('time').value=t;draw();if(t>=duration)stop();else requestAnimationFrame(tick)}
$('play').onclick=()=>{if(playing)return stop();if(+$('time').value>=duration)$('time').value=0;playing=true;last=performance.now();$('play').textContent='Ⅱ Pause';requestAnimationFrame(tick)};
$('time').oninput=()=>{stop();draw()};$('a').onclick=()=>{alg='A3';load()};$('b').onclick=()=>{alg='A2-A4';load()};$('run').onchange=()=>{$('time').value=0;load()};$('metric').onchange=bars;if(Object.keys(runs).length){load();config(false)}else config(true);
function config(show){
 const have=Object.keys(runs).length>0;
 const tab=show===true?'sim':show==='research'?'research':'demo';
 if(tab!=='demo')stop();
 for(const id of ['demo','sim','research']){$(id).className=id===tab?'on':'';$(id).setAttribute('aria-pressed',String(id===tab))}
 $('config').hidden=tab!=='sim';$('study').hidden=tab!=='research';$('replay').hidden=tab!=='demo'||!have;
 $('settings').hidden=!have||tab==='sim';$('run').hidden=!have||tab==='sim';$('empty').hidden=have||tab!=='demo';
 for(const id of ['selected','more','note'])$(id).hidden=!have;
}
$('demo').onclick=()=>config(false);$('sim').onclick=()=>config(true);$('research').onclick=()=>config('research');
$('wide').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
$('refresh').onclick=()=>location.reload();
$('restart').onclick=()=>{stop();$('time').value=0;draw()};
function getParams(){
 let p={mode:$('mode').value,speeds:[...$('vel').querySelectorAll('input')].map(i=>+i.value)};
 for(let k of ['duration','sites','spacing','gap'])p[k]=+$(k).value;
 return p;
}
const advice=ADVICE_VALUES;function route(){
 const p=getParams(),span=(p.sites-1)*p.spacing;
 const end=Math.max(...p.speeds.map((v,i)=>20+i*Math.min(80,(.45*p.spacing-20)/Math.max(1,p.speeds.length-1))+p.duration*v/3.6));
 const pick=p.sites===3&&p.duration===32&&p.speeds.length===3&&p.speeds.every(v=>v===p.speeds[0])?advice[[p.speeds[0],p.spacing,p.gap].join(',')]:null;
 $('advice').textContent=pick?'Recommended policy · '+pick+'   /   Selected · '+(p.mode==='Both'?'Compare both':p.mode):Object.keys(advice).length?'Outside the supported settings. Use ML preset for a compatible run.':'Model offline. Start with --model to enable recommendations.';
 $('apply').disabled=!pick||pick===p.mode;
 $('apply').textContent=pick?(pick===p.mode?pick+' selected':'Apply '+pick):'Apply recommendation';
 $('apply').onclick=()=>{if(pick){$('mode').value=pick;route()}};
 $('route').textContent='Last tower at '+span+' m · Farthest vehicle ends at '+Math.round(end)+' m.'+(end>span+p.spacing/2?' Vehicles may leave coverage. Consider adding towers or shortening the run.':'');
}
function fields(reset=false){
 let n=Math.max(1,Math.min(10,Math.floor(+$('cars').value)));
 let old=reset?[]:getParams().speeds;
 $('vel').innerHTML=Array.from({length:n},(_,i)=>'<label>Car '+(i+1)+'<input type="number" min="10" max="150" step="0.1" value="'+(old[i]||[108,97.2,86.4][i]||90)+'"></label>').join('');
 route()
}
$('cars').onchange=()=>fields();$('config').oninput=route;
$('reset').onclick=()=>{for(let [k,v] of Object.entries({sites:3,cars:3,spacing:500,duration:32,gap:2,mode:'Both'}))$(k).value=v;fields(true)};fields();
$('preset').onclick=()=>{
 $('reset').onclick();
 for(const input of $('vel').querySelectorAll('input'))input.value=108;
 route()
};
function download(i){
 let rows=runs[$('run').value][i];if(!rows.length)return;
 let keys=Object.keys(rows[0]),data=[keys.join(','),...rows.map(r=>keys.map(k=>r[k]).join(','))].join('\n');
 let link=document.createElement('a');link.href=URL.createObjectURL(new Blob([data],{type:'text/csv'}));link.download=i?'events.csv':'users.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
$('csv').onclick=()=>download(0);$('ecsv').onclick=()=>download(1);
async function poll(){
 try{
 let st=await (await fetch('/status')).json();
 $('message').textContent=st.message;$('go').disabled=st.busy;
 if(st.busy){setTimeout(poll,1200)}
 else if(st.done&&!runs[st.done])location.reload()
 }catch(err){$('message').textContent='Connection lost. Check the Ubuntu terminal.'}
}
$('go').onclick=async()=>{
 for(let el of $('config').querySelectorAll('input'))if(!el.value||!el.reportValidity())return;
 fields();stop();$('go').disabled=true;
 try{let r=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json','X-Nexus':'TOKEN_VALUE'},body:JSON.stringify(getParams())});
 if(!r.ok)throw Error(await r.text());poll()}catch(err){$('go').disabled=false;$('message').textContent=err.message}
};
poll()
</script>
'''
import secrets
token=secrets.token_hex(24)
advice={}
def recommend(file):
    # Only load an explicitly supplied, locally trained model.
    import joblib,pandas as pd
    bundle=joblib.load(file)
    X=pd.DataFrame([(v,d,0,g) for v in (99,102,105,108,111) for d in (450,475,500) for g in (1,2)],columns=['speed_kmh','spacing_m','shift_m','gap_ms'])
    out=bundle['model'].predict(X)
    for (v,d,_,g),score in zip(X.itertuples(index=False,name=None),out):
        advice[f'{v},{d},{g}']='A3' if score>=0 else 'A2-A4'

class Handler(BaseHTTPRequestHandler):
    def reply(self,text,mime='text/plain',code=200):
        raw=text.encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    def local(self):
        return self.headers.get('Host') in ('localhost:8765','127.0.0.1:8765')
    def do_GET(self):
        if not self.local():return self.reply('Local only',code=403)
        if self.path=='/status':return self.reply(json.dumps(status),'application/json')
        if self.path!='/':return self.reply('Unknown page',code=404)
        html=PAGE.replace('TOKEN_VALUE',token).replace('ADVICE_VALUES',json.dumps(advice)).replace('const runs=DATA','const runs='+json.dumps(saved()).replace('<',r'\u003c'))
        self.reply(html,'text/html')
    def do_POST(self):
        if self.path!='/run' or not self.local() or self.headers.get('X-Nexus')!=token or self.headers.get('Origin')!='http://'+self.headers['Host']:
            return self.reply('Invalid local request',code=403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<2048:raise ValueError('Invalid size')
            p=validate(json.loads(self.rfile.read(n)))
        except Exception as ex:return self.reply(str(ex),code=400)
        with lock:
            if status['busy']:return self.reply('Simulation in progress',code=409)
            status.update(busy=True,message='Checking simulator…',done=None)
            threading.Thread(target=execute,args=(p,),daemon=True).start()
        self.reply('Started')
    def log_message(self,*args):pass
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--model':recommend(sys.argv[2])
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    print('NEXUS-5G V4.1 • Open http://localhost:8765 in Windows. Ctrl+C to close.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
