"""Offline configuration-level policy selection. Run after nexus_200.py finishes."""
from pathlib import Path
import sys, os, hashlib, json, datetime
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']: os.environ[k]='1'
import numpy as np
import pandas as pd
import joblib, sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold

features=['speed_kmh','spacing_m','shift_m','gap_ms']
def check(ok,msg):
    if not ok: raise ValueError(msg)
def train(folder):
    file=folder/'pairs.csv'
    df=pd.read_csv(file).sort_values('case').reset_index(drop=True)
    s=pd.read_csv(folder/'summary.csv')
    check(len(df)==100 and set(df.case)==set(range(1,101)) and len(s)==200,'Expected 100 pairs and 200 runs.')
    check(not df.isna().any().any(),'Missing pair data.')
    check(df.gap_ms.isin([1,2]).all(),'Unexpected packet interval.')
    check(df.groupby(features).ngroups==50 and df.group_id.nunique()==50,'Expected 50 configurations.')
    for _,g in df.groupby(features):
        check(len(g)==2 and set(g.rng_run)=={11,12} and g.group_id.nunique()==1,'Bad repeat grouping.')
    raw=[]
    for alg in ['A3','A2-A4']:
        z=s[s.algorithm==alg].sort_values('case').reset_index(drop=True)
        check(len(z)==100 and (z[['case','rng_run']+features]==df[['case','rng_run']+features]).all().all(),'Unmatched conditions.')
        check(((z.tx==90000//z.gap_ms)&(z.rx>=0)&(z.rx<=z.tx)).all(),'Invalid packet counts.')
        raw.append(z.rx.to_numpy())
    a,b=raw
    check(np.array_equal(a-b,df.extra_rx_a3),'Pair counts disagree with summary.')
    tx=90000//df.gap_ms.to_numpy()
    la,lb=100*(tx-a)/tx,100*(tx-b)/tx
    check(np.allclose(la,df.a3_loss_pct,atol=0.000006) and np.allclose(lb,df.a2a4_loss_pct,atol=0.000006),'Loss validation failed.')
    X=df[features];y=lb-la
    def model():
        return RandomForestRegressor(n_estimators=250,min_samples_leaf=4,random_state=43,n_jobs=1)
    pred=np.zeros(len(df));fold=np.zeros(len(df),dtype=int)
    for i,(tr,te) in enumerate(GroupKFold(5,shuffle=True,random_state=43).split(X,y,df.group_id),1):
        check(set(df.group_id.iloc[tr]).isdisjoint(df.group_id.iloc[te]),'Group leakage.')
        pred[te]=model().fit(X.iloc[tr],y[tr]).predict(X.iloc[te]);fold[te]=i
    use=pred>=0
    chosen=np.where(use,la,lb)
    df['fold']=fold;df['predicted_a3_advantage_pp']=pred
    df['selected']=np.where(use,'A3','A2-A4');df['selected_loss_pct']=chosen
    table=pd.DataFrame([dict(policy=name,mean_loss_pct=float(loss.mean()),lost_packets=int(np.rint(loss*tx/100).sum())) for name,loss in [('Always A3',la),('Always A2-A4',lb),('Random Forest',chosen)]])
    out=Path('results')/('ml-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    out.mkdir(parents=True)
    df.to_csv(out/'predictions.csv',index=False)
    table.to_csv(out/'comparison.csv',index=False)
    final=model().fit(X,y)
    joblib.dump(dict(model=final,features=features,rule='A3 if prediction >= 0 else A2-A4',target='A2-A4 loss minus A3 loss in percentage points'),out/'selector.joblib',compress=3)
    meta=dict(data=str(folder),pairs_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),sklearn=sklearn.__version__,seed=43,validation='5-fold grouped by configuration',metric='Mean packet loss percent across paired cases')
    (out/'metadata.json').write_text(json.dumps(meta,indent=2))
    print('NEXUS-5G | 5-fold validation | 50 configurations | 100 paired trials')
    print(table.to_string(index=False,float_format=lambda x:f'{x:.6f}'))
    delta=min(la.mean(),lb.mean())-chosen.mean()
    print(f'Loss reduction vs best fixed policy: {delta:+.6f} percentage points (positive is better)')
    print(f'RF choices: A3 {use.sum()}, A2-A4 {(~use).sum()} | Observed ties: {(a==b).sum()}')
    print('Saved:',out)
if __name__=='__main__':
    try:
        if len(sys.argv)>1:folder=Path(sys.argv[1])
        else:
            folders=list(Path('datasets').glob('benchmark200-*'))
            check(len(folders)==1,'Specify one dataset: python scripts/nexus_train.py datasets/benchmark200-...')
            folder=folders[0]
        check((folder/'pairs.csv').is_file(),'Wait for all 200 simulations to finish and pairs.csv to be saved.')
        train(folder)
    except (ValueError,OSError,KeyError) as e:sys.exit(str(e))
